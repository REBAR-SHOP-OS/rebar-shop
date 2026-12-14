from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSendStampGate(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        approver_group = cls.env.ref("rebar_send_stamp_gate.group_send_approver")
        agent_group = cls.env.ref("rebar_send_stamp_gate.group_send_agent")
        salesman = cls.env.ref("sales_team.group_sale_salesman")
        cls.human = cls.env["res.users"].create({
            "name": "Stamp Human", "login": "stamp_human",
            "groups_id": [(6, 0, (salesman | approver_group).ids)],
        })
        cls.plain = cls.env["res.users"].create({
            "name": "Stamp Plain", "login": "stamp_plain", "groups_id": [(6, 0, salesman.ids)],
        })
        cls.agent = cls.env["res.users"].create({
            "name": "Stamp Agent", "login": "stamp_agent",
            "groups_id": [(6, 0, (salesman | approver_group | agent_group).ids)],
        })
        partner = cls.env["res.partner"].create({"name": "Gate Customer"})
        product = cls.env["product.product"].create({"name": "Bar", "list_price": 100.0})
        cls.order = cls.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [(0, 0, {"product_id": product.id, "product_uom_qty": 2, "price_unit": 100.0})],
        })

    def test_unstamped_quote_cannot_send(self):
        with self.assertRaises(UserError):
            self.order.with_user(self.human).action_quotation_send()

    def test_human_stamp_unlocks_send(self):
        self.order.with_user(self.human).action_send_stamp_approve()
        self.assertEqual(self.order.send_stamp_user_id, self.human)
        self.assertTrue(self.order.send_stamp_valid)
        self.order.with_user(self.human).action_quotation_send()  # no raise

    def test_non_approver_and_agent_cannot_stamp(self):
        with self.assertRaises(AccessError):
            self.order.with_user(self.plain).action_send_stamp_approve()
        with self.assertRaises(AccessError):
            self.order.with_user(self.agent).action_send_stamp_approve()

    def test_agent_cannot_send_even_when_stamped(self):
        self.order.with_user(self.human).action_send_stamp_approve()
        with self.assertRaises(UserError):
            self.order.with_user(self.agent).action_quotation_send()

    def test_stamp_fields_not_writable_directly(self):
        with self.assertRaises(AccessError):
            self.order.with_user(self.human).write({"send_stamp_user_id": self.human.id})

    def test_total_change_voids_stamp(self):
        self.order.with_user(self.human).action_send_stamp_approve()
        self.order.order_line.price_unit = 150.0
        self.assertFalse(self.order.send_stamp_valid)
        with self.assertRaises(UserError):
            self.order.with_user(self.human).action_quotation_send()

    def test_composer_post_is_gated(self):
        with self.assertRaises(UserError):
            self.order.with_context(mark_so_as_sent=True).message_post(body="quote")
        self.order.message_post(body="internal note")  # plain notes stay free


@tagged("post_install", "-at_install")
class TestSendStampGateV2(TransactionCase):
    """v2 roads: the NO-BID/HOLD lead override and the portal Share wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        approver_group = cls.env.ref("rebar_send_stamp_gate.group_send_approver")
        salesman = cls.env.ref("sales_team.group_sale_salesman")
        cls.human = cls.env["res.users"].create({
            "name": "Gate V2 Human", "login": "gate_v2_human",
            "groups_id": [(6, 0, (salesman | approver_group).ids)],
        })
        cls.partner = cls.env["res.partner"].create({"name": "Gate V2 Customer"})
        product = cls.env["product.product"].create({"name": "Bar", "list_price": 100.0})
        cls.lead = cls.env["crm.lead"].create({
            "name": "Gate V2 Lead", "partner_id": cls.partner.id, "type": "opportunity",
        })
        cls.order = cls.env["sale.order"].create({
            "partner_id": cls.partner.id,
            "opportunity_id": cls.lead.id,
            "order_line": [(0, 0, {"product_id": product.id, "product_uom_qty": 1, "price_unit": 100.0})],
        })
        cls.order.with_user(cls.human).action_send_stamp_approve()

    def test_stamped_quote_sends_with_clean_lead(self):
        self.order.with_user(self.human).action_quotation_send()  # no raise

    def test_no_bid_tag_blocks_even_when_stamped(self):
        tag = self.env["crm.tag"].create({"name": "NO-BID"})
        self.lead.tag_ids = [(4, tag.id)]
        with self.assertRaises(UserError):
            self.order.with_user(self.human).action_quotation_send()

    def test_hold_tag_blocks_even_when_stamped(self):
        tag = self.env["crm.tag"].create({"name": "Hold"})
        self.lead.tag_ids = [(4, tag.id)]
        with self.assertRaises(UserError):
            self.order.with_user(self.human).action_quotation_send()

    def test_lost_lead_blocks_even_when_stamped(self):
        self.lead.action_set_lost()
        self.assertFalse(self.lead.active)
        with self.assertRaises(UserError):
            self.order.with_user(self.human).action_quotation_send()

    def test_invoice_inherits_lead_block_from_origin_order(self):
        tag = self.env["crm.tag"].create({"name": "NO-BID"})
        self.lead.tag_ids = [(4, tag.id)]
        self.order.action_confirm()
        invoice = self.order._create_invoices()
        invoice.action_post()
        invoice.with_user(self.human).action_send_stamp_approve()
        wizard = self.env["account.move.send"].with_context(
            active_model="account.move", active_ids=invoice.ids,
        ).create({"move_ids": [(6, 0, invoice.ids)], "checkbox_send_mail": True})
        with self.assertRaises(UserError):
            wizard.action_send_and_print()

    def _share_wizard(self, record):
        return self.env["portal.share"].with_context(
            active_model=record._name, active_id=record.id,
        ).create({"partner_ids": [(6, 0, self.partner.ids)]})

    def test_portal_share_blocked_without_stamp(self):
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "order_line": [(0, 0, {
                "product_id": self.env["product.product"].create({"name": "Bar 2", "list_price": 50.0}).id,
                "product_uom_qty": 1, "price_unit": 50.0,
            })],
        })
        wizard = self._share_wizard(order)
        self.assertEqual(wizard.res_model, "sale.order")
        with self.assertRaises(UserError):
            wizard.with_user(self.human).action_send_mail()

    def test_portal_share_allowed_with_stamp(self):
        wizard = self._share_wizard(self.order)  # stamped in setUpClass
        wizard.with_user(self.human).action_send_mail()  # no raise
