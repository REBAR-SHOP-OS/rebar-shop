from odoo import api, models


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ["sale.order", "rebar.send.stamp.mixin"]

    def _stamp_line_rows(self):
        # Product lines only (sections/notes carry no product), in id order:
        # (product, quantity, unit price) is what the QC stamp stands for.
        lines = self.order_line.filtered("product_id").sorted(key=lambda line: line.id)
        return [(line.product_id.id, line.product_uom_qty, line.price_unit) for line in lines]

    def action_quotation_send(self):
        # Fail before the composer opens, so nobody types an email that cannot go.
        self._send_stamp_check()
        return super().action_quotation_send()

    @api.returns("mail.message", lambda value: value.id)
    def message_post(self, **kwargs):
        # The quote email composer posts with mark_so_as_sent; this is the real send point.
        if self.env.context.get("mark_so_as_sent"):
            self._send_stamp_check()
        return super().message_post(**kwargs)
