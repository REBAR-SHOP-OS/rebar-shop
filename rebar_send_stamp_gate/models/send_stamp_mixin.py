import hashlib

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

STAMP_FIELDS = {"send_stamp_user_id", "send_stamp_at", "send_stamp_amount"}
QC_STAMP_FIELDS = {"qc_stamp_user_id", "qc_stamp_at", "qc_stamp_lines"}
ALL_STAMP_FIELDS = STAMP_FIELDS | QC_STAMP_FIELDS
APPROVER_GROUP = "rebar_send_stamp_gate.group_send_approver"
QC_GROUP = "rebar_send_stamp_gate.group_qc_approver"
AGENT_GROUP = "rebar_send_stamp_gate.group_send_agent"


class SendStampMixin(models.AbstractModel):
    """Two human stamps that must both be present before a document is emailed.

    TWO-STAMP RULE (Sattar's ruling, Dec 15 2026, on the Dec 9 rulebook):
    Ben's QC stamp (quantities checked) AND the sender's stamp — one stamp
    alone never releases a send, and the two stamps must come from two
    different people. The stamps are real fields, not chatter words. Each can
    only be written through its own button action, which checks the clicking
    user is a human in the matching group.

    Bindings: the QC stamp binds to a fingerprint of the document lines
    (product, quantity, unit price) — change a line and the QC stamp no
    longer counts, which also blocks the send. The send stamp binds to the
    total, as before. The send stamp can only be placed while a valid QC
    stamp stands, and clearing the QC stamp clears the send stamp with it:
    the sender approved THOSE quantities.
    """

    _name = "rebar.send.stamp.mixin"
    _description = "Human QC + send-approval stamps"

    qc_stamp_user_id = fields.Many2one("res.users", string="QC approved by", readonly=True, copy=False, tracking=True)
    qc_stamp_at = fields.Datetime(string="QC approved at", readonly=True, copy=False)
    qc_stamp_lines = fields.Char(string="QC lines fingerprint", readonly=True, copy=False)
    qc_stamp_valid = fields.Boolean(string="QC approved", compute="_compute_qc_stamp_valid")

    send_stamp_user_id = fields.Many2one("res.users", string="Approved by", readonly=True, copy=False, tracking=True)
    send_stamp_at = fields.Datetime(string="Approved at", readonly=True, copy=False)
    send_stamp_amount = fields.Monetary(string="Approved amount", currency_field="currency_id", readonly=True, copy=False)
    send_stamp_valid = fields.Boolean(string="Send approved", compute="_compute_send_stamp_valid")

    # -- line fingerprint (the QC binding) ---------------------------------

    def _stamp_line_rows(self):
        """Normalized (product_id, qty, price_unit) rows this stamp binds to.

        Each gated model implements it over its own line field. The mixin
        default raises on purpose: a model that cannot say what its lines
        are must never silently pass the QC binding.
        """
        raise NotImplementedError("_stamp_line_rows is not implemented for %s" % self._name)

    def _qc_fingerprint(self):
        self.ensure_one()
        rows = self._stamp_line_rows()
        payload = "|".join("%s:%s:%s" % (pid, qty, price) for pid, qty, price in rows)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _qc_stamp_is_valid(self):
        """Fresh check (never the cached compute): stamp present and lines unchanged."""
        self.ensure_one()
        return bool(self.qc_stamp_user_id) and self.qc_stamp_lines == self._qc_fingerprint()

    @api.depends("qc_stamp_user_id", "qc_stamp_lines")
    def _compute_qc_stamp_valid(self):
        for rec in self:
            rec.qc_stamp_valid = rec._qc_stamp_is_valid()

    @api.depends("send_stamp_user_id", "send_stamp_amount", "amount_total", "currency_id")
    def _compute_send_stamp_valid(self):
        for rec in self:
            rec.send_stamp_valid = bool(rec.send_stamp_user_id) and rec.currency_id.compare_amounts(
                rec.amount_total, rec.send_stamp_amount
            ) == 0

    # Stamp fields are writable only by the stamp actions (sudo). RPC callers control
    # context, so a context flag would not be a gate; env.su is.
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(ALL_STAMP_FIELDS & set(vals) for vals in vals_list):
            raise AccessError(_("The stamps can only be set with the stamp buttons."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and ALL_STAMP_FIELDS & set(vals):
            raise AccessError(_("The stamps can only be set with the stamp buttons."))
        return super().write(vals)

    # -- QC stamp (Ben: quantities) -----------------------------------------

    def _send_stamp_check_qc_approver(self):
        user = self.env.user
        if user.share or user.has_group(AGENT_GROUP) or not user.has_group(QC_GROUP):
            raise AccessError(_("Only a human in the QC Approver group can place or clear the QC stamp."))

    def action_qc_stamp_approve(self):
        self._send_stamp_check_qc_approver()
        now = fields.Datetime.now()
        for rec in self:
            rec.sudo().write({
                "qc_stamp_user_id": self.env.user.id,
                "qc_stamp_at": now,
                "qc_stamp_lines": rec._qc_fingerprint(),
            })
            rec.message_post(body=_(
                "QC APPROVED — quantities stamped by %(user)s.",
                user=self.env.user.name,
            ))
        return True

    def action_qc_stamp_clear(self):
        self._send_stamp_check_qc_approver()
        # Clearing QC clears the send stamp too: the sender approved the
        # quantities this QC stamp stood for.
        self.sudo().write({
            "qc_stamp_user_id": False, "qc_stamp_at": False, "qc_stamp_lines": False,
            "send_stamp_user_id": False, "send_stamp_at": False, "send_stamp_amount": 0.0,
        })
        for rec in self:
            rec.message_post(body=_("QC stamp (and the send stamp on it) cleared by %(user)s.", user=self.env.user.name))
        return True

    # -- Send stamp (the sender) ---------------------------------------------

    def _send_stamp_check_human_approver(self):
        user = self.env.user
        if user.share or user.has_group(AGENT_GROUP) or not user.has_group(APPROVER_GROUP):
            raise AccessError(_("Only a human in the Send Approver group can place or clear the APPROVED stamp."))

    def action_send_stamp_approve(self):
        self._send_stamp_check_human_approver()
        now = fields.Datetime.now()
        for rec in self:
            if not rec._qc_stamp_is_valid():
                raise UserError(_(
                    "%(doc)s has no valid QC stamp. The quantities stamp (Ben) comes first; "
                    "the send stamp can only be placed on quantities that stand QC-approved.",
                    doc=rec.display_name,
                ))
            if rec.qc_stamp_user_id == self.env.user:
                raise UserError(_(
                    "%(doc)s: the send stamp must come from a different person than the QC stamp. "
                    "Two stamps means two people.",
                    doc=rec.display_name,
                ))
            rec.sudo().write({
                "send_stamp_user_id": self.env.user.id,
                "send_stamp_at": now,
                "send_stamp_amount": rec.amount_total,
            })
            rec.message_post(body=_(
                "APPROVED stamp placed by %(user)s for %(amount)s %(currency)s.",
                user=self.env.user.name, amount=rec.amount_total, currency=rec.currency_id.name,
            ))
        return True

    def action_send_stamp_clear(self):
        self._send_stamp_check_human_approver()
        self.sudo().write({"send_stamp_user_id": False, "send_stamp_at": False, "send_stamp_amount": 0.0})
        for rec in self:
            rec.message_post(body=_("APPROVED stamp cleared by %(user)s.", user=self.env.user.name))
        return True

    # A recorded NO-BID / HOLD ruling on the CRM lead blocks outright,
    # stamps or not (T-Q3 spec point 5, the S05375 class). "Recorded"
    # means Odoo data on the lead itself: the lead was set lost
    # (action_set_lost leaves active = False) or it carries a NO-BID /
    # HOLD tag. A chatter opinion is not a ruling and does not block.
    _LEAD_BLOCK_TAGS = {"no-bid", "no bid", "nobid", "hold"}

    def _send_stamp_leads(self):
        """The CRM leads this document answers to (empty when none)."""
        self.ensure_one()
        if self._name == "sale.order" and "opportunity_id" in self._fields:
            return self.opportunity_id
        if self._name == "account.move":
            orders = self.line_ids.sale_line_ids.order_id
            if orders and "opportunity_id" in orders._fields:
                return orders.opportunity_id
        return self.env["crm.lead"]

    def _send_stamp_lead_block_reason(self):
        for lead in self._send_stamp_leads():
            if not lead.active:
                return _("lead %(lead)s is recorded LOST (NO-BID/HOLD ruling)", lead=lead.display_name)
            tags = {tag.name.strip().lower() for tag in lead.tag_ids}
            hit = tags & self._LEAD_BLOCK_TAGS
            if hit:
                return _(
                    "lead %(lead)s carries a %(tag)s ruling (NO-BID/HOLD)",
                    lead=lead.display_name, tag=sorted(hit)[0].upper(),
                )
        return ""

    def _send_stamp_blocked_reason(self, sender=None):
        """Return why this record may not be emailed now, or "" if it may."""
        self.ensure_one()
        sender = sender or self.env.user
        lead_reason = self._send_stamp_lead_block_reason()
        if lead_reason:
            return lead_reason
        if sender.has_group(AGENT_GROUP):
            return _("agent logins can never send; a send is a human act")
        if not self.qc_stamp_user_id:
            return _("no QC stamp (quantities not yet stamped by QC)")
        if not self._qc_stamp_is_valid():
            return _("lines changed after the QC stamp; quantities must be re-stamped")
        if not self.send_stamp_user_id:
            return _("no human APPROVED stamp")
        if self.send_stamp_user_id == self.qc_stamp_user_id:
            return _("QC stamp and send stamp are by the same person; two stamps means two people")
        if not self.send_stamp_valid:
            return _("total changed after the APPROVED stamp (stamped %(old)s, now %(new)s)",
                     old=self.send_stamp_amount, new=self.amount_total)
        return ""

    def _send_stamp_check(self):
        """Raise if any record may not be emailed. Called on every send road this addon closes."""
        problems = [f"{rec.display_name}: {reason}" for rec in self if (reason := rec._send_stamp_blocked_reason())]
        if problems:
            raise UserError(_("Send blocked. Two human stamps are required (QC first, then send).\n%s", "\n".join(problems)))
