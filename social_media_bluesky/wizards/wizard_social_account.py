# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class WizardSocialAccount(models.TransientModel):
    _inherit = 'wizard.social.account'

    bluesky_handle = fields.Char(string="Handle")
    bluesky_app_password = fields.Char(string="App Password")

    def _bluesky_connect(self):
        """Checks the sign-in there before saving anything. The secret
        doesn't stay behind on the wizard."""
        if not (self.bluesky_handle and self.bluesky_app_password):
            raise UserError(_("Fill in both fields first."))
        account = self.account_id._bluesky_connect(self.bluesky_handle, self.bluesky_app_password)
        self.bluesky_app_password = False
        return account

    def _action_add_account(self):
        if self.media_type != 'bluesky':
            return super()._action_add_account()
        account = self._bluesky_connect()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'social.account', 'res_id': account.id,
            'views': [[False, 'form']], 'target': 'current',
        }

    def _update_account(self):
        if self.media_type != 'bluesky':
            return super()._update_account()
        if self.bluesky_handle or self.bluesky_app_password:
            self._bluesky_connect()
        else:
            self.account_id._update_account_data()
        return {'type': 'ir.actions.act_window_close'}
