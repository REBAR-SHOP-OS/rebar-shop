from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

STAMP_FIELDS = {"send_stamp_user_id", "send_stamp_at", "send_stamp_amount"}
APPROVER_GROUP = "rebar_send_stamp_gate.group_send_approver"
AGENT_GROUP = "rebar_send_stamp_gate.group_send_agent"


class SendStampMixin(models.AbstractModel):
    """Human APPROVED stamp that must be present before a document is emailed.

    The stamp is a real field, not a chatter word. It can only be written through
    action_send_stamp_approve(), which checks the clicking user is a human approver.
    It binds to the amount at stamp time: change the total and the stamp no longer counts.
    """

    _name = "rebar.send.stamp.mixin"
    _description = "Human send-approval stamp"

    send_stamp_user_id = fields.Many2one("res.users", string="Approved by", readonly=True, copy=False, tracking=True)
    send_stamp_at = fields.Datetime(string="Approved at", readonly=True, copy=False)
    send_stamp_amount = fields.Monetary(string="Approved amount", currency_field="currency_id", readonly=True, copy=False)
    send_stamp_valid = fields.Boolean(string="Send approved", compute="_compute_send_stamp_valid")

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
        if not self.env.su and any(STAMP_FIELDS & set(vals) for vals in vals_list):
            raise AccessError(_("The APPROVED stamp can only be set with the Approve button."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and STAMP_FIELDS & set(vals):
            raise AccessError(_("The APPROVED stamp can only be set with the Approve button."))
        return super().write(vals)

    def _send_stamp_check_human_approver(self):
        user = self.env.user
        if user.share or user.has_group(AGENT_GROUP) or not user.has_group(APPROVER_GROUP):
            raise AccessError(_("Only a human in the Send Approver group can place or clear the APPROVED stamp."))

    def action_send_stamp_approve(self):
        self._send_stamp_check_human_approver()
        now = fields.Datetime.now()
        for rec in self:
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
        if not self.send_stamp_user_id:
            return _("no human APPROVED stamp")
        if not self.send_stamp_valid:
            return _("total changed after the APPROVED stamp (stamped %(old)s, now %(new)s)",
                     old=self.send_stamp_amount, new=self.amount_total)
        return ""

    def _send_stamp_check(self):
        """Raise if any record may not be emailed. Called on every send road this addon closes."""
        problems = [f"{rec.display_name}: {reason}" for rec in self if (reason := rec._send_stamp_blocked_reason())]
        if problems:
            raise UserError(_("Send blocked. Get a human APPROVED stamp first.\n%s", "\n".join(problems)))
