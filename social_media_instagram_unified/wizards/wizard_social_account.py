# -*- coding: utf-8 -*-
from urllib.parse import urlencode

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.social_account import GRAPH_VERSION


class WizardSocialAccount(models.TransientModel):
    _inherit = 'wizard.social.account'

    instagram_config_id = fields.Char(
        string="Configuration ID", compute='_compute_instagram_config_id', store=True, readonly=False,
        help="The config_id in the Login URL on your Meta app's “API setup with Unified login” page. "
             "Leave it empty only for an older app that uses “API setup with Instagram login”.")

    @api.depends('account_id')
    def _compute_instagram_config_id(self):
        for wizard in self:
            wizard.instagram_config_id = wizard.account_id.sudo().instagram_config_id

    def _get_url_authorize(self):
        config = (self.instagram_config_id or '').strip()
        if self.media_type != 'instagram' or not config:
            return super()._get_url_authorize()
        if not config.isdecimal():
            raise UserError(_("The Configuration ID is only digits. Copy the number after config_id= in the Login URL."))
        self.instagram_config_id = config
        self._set_csrf_state_token()
        return {
            'type': 'ir.actions.act_url',
            'target': 'self',
            'url': 'https://www.facebook.com/%s/dialog/oauth?%s' % (GRAPH_VERSION, urlencode({
                'client_id': (self.instagram_app_id or '').strip(),
                'config_id': config,
                'redirect_uri': self.env['social.account']._instagram_redirect_uri(),
                'response_type': 'code',
                'state': self.csrf_state_token,
                # Offer Instagram too, even to someone signed in to Facebook.
                'prompt': 'login',
            })),
        }
