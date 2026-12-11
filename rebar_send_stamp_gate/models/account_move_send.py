import logging

from odoo import _, api, models

_logger = logging.getLogger(__name__)


class AccountMoveSend(models.TransientModel):
    _inherit = "account.move.send"

    def action_send_and_print(self, force_synchronous=False, allow_fallback_pdf=False, **kwargs):
        # Print / download only is not a send; only gate when an email will go out.
        if self.checkbox_send_mail:
            self.move_ids._send_stamp_check()
        return super().action_send_and_print(
            force_synchronous=force_synchronous, allow_fallback_pdf=allow_fallback_pdf, **kwargs
        )

    @api.model
    def _process_send_and_print(self, moves, wizard=None, allow_fallback_pdf=False, **kwargs):
        if wizard:
            if wizard.checkbox_send_mail:
                moves._send_stamp_check()
        else:
            # Cron road (batch sends queued earlier): never raise inside the cron, drop the
            # unstamped ones from the queue and say so on the record and in the log.
            blocked = self.env["account.move"]
            for move in moves:
                values = move.send_and_print_values or {}
                if not values.get("send_mail"):
                    continue
                sender = self.env["res.users"].browse(values.get("sp_user_id")).exists()
                reason = move._send_stamp_blocked_reason(sender=sender or None)
                if reason:
                    blocked |= move
                    move.send_and_print_values = False
                    move.message_post(body=_("Queued email send dropped: %s.", reason))
                    _logger.warning("Send stamp gate dropped queued send of %s: %s", move.display_name, reason)
            moves -= blocked
            if not moves:
                return {"type": "ir.actions.act_window_close"}
        return super()._process_send_and_print(
            moves, wizard=wizard, allow_fallback_pdf=allow_fallback_pdf, **kwargs
        )
