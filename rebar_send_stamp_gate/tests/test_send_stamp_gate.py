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
