# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class WizardSocialAccount(models.TransientModel):
    _inherit = 'wizard.social.account'

    mastodon_server = fields.Char(string="Server")
    mastodon_token = fields.Char(string="Access Token")

    def _mastodon_connect(self):
        """Checks the sign-in there before saving anything. The secret
        doesn't stay behind on the wizard."""
        if not (self.mastodon_server and self.mastodon_token):
            raise UserError(_("Fill in both fields first."))
        account = self.account_id._mastodon_connect(self.mastodon_server, self.mastodon_token)
        self.mastodon_token = False
        return account

    def _action_add_account(self):
        if self.media_type != 'mastodon':
            return super()._action_add_account()
        account = self._mastodon_connect()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'social.account', 'res_id': account.id,
            'views': [[False, 'form']], 'target': 'current',
        }

    def _update_account(self):
        if self.media_type != 'mastodon':
            return super()._update_account()
        if self.mastodon_server or self.mastodon_token:
            self._mastodon_connect()
        else:
            self.account_id._update_account_data()
        return {'type': 'ir.actions.act_window_close'}
