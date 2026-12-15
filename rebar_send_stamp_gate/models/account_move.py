from odoo import models


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "rebar.send.stamp.mixin"]

    def _stamp_line_rows(self):
        # Product invoice lines only, in id order: (product, quantity, unit price).
        lines = self.invoice_line_ids.filtered("product_id").sorted(key=lambda line: line.id)
        return [(line.product_id.id, line.quantity, line.price_unit) for line in lines]

