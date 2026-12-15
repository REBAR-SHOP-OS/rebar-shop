from odoo import models


class PortalShare(models.TransientModel):
    _inherit = "portal.share"

    def action_send_mail(self):
        # The Share wizard emails the customer a live link to the record
        # (Odoo 17 portal.share: action_send_mail -> _send_public_link /
        # _send_signup_link). That is a customer send of the document
        # itself, so it takes the same gate as the send wizards.
        if self.res_model in ("sale.order", "account.move") and self.res_id:
            record = self.env[self.res_model].browse(self.res_id).exists()
            if record:
                record._send_stamp_check()
        return super().action_send_mail()
