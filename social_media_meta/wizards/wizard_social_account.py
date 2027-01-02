# -*- coding: utf-8 -*-
from urllib.parse import parse_qsl, urlencode, urlsplit

from odoo import _, api, fields, models
from odoo.exceptions import UserError

META = ('facebook', 'instagram')


class WizardSocialAccount(models.TransientModel):
    _inherit = 'wizard.social.account'

    meta_shared_ready = fields.Boolean(compute='_compute_meta_shared')
    meta_shared = fields.Boolean(compute='_compute_meta_shared')
    meta_own_app = fields.Boolean(
        string="Use My Own Meta App", compute='_compute_meta_own_app', store=True, readonly=False,
        help="Only if you've made an app on Meta's website yourself.")
    meta_views = fields.Boolean(
        string="Count Views Too",
        help="Your Meta app needs the read_insights permission for this. Without it, Facebook refuses the sign-in.")
    meta_answer = fields.Text(groups='base.group_system')

    @api.depends('media_id', 'account_id')
    def _compute_meta_own_app(self):
        """An account that's connected with its own app stays with it."""
        for wizard in self:
            account = wizard.account_id.sudo()
            wizard.meta_own_app = wizard.media_type in META and bool(account['%s_app_secret' % wizard.media_type])

    @api.depends('media_id', 'meta_own_app')
    def _compute_meta_shared(self):
        ready = self.env['social.account']._meta_shared_ready()
        for wizard in self:
            wizard.meta_shared_ready = ready and wizard.media_type in META
            wizard.meta_shared = wizard.meta_shared_ready and not wizard.meta_own_app

    def _meta_changes_app(self):
        """Moving between their own app and the shared one. Access given to one
        app doesn't work with the other, so that needs a new sign-in."""
        self.ensure_one()
        return bool(self.account_id and self.meta_shared_ready) and (
            self.meta_own_app != bool(self.account_id.sudo()['%s_app_secret' % self.media_type]))

    @api.onchange('meta_own_app')
    def _onchange_meta_own_app(self):
        if self.account_id and self.meta_shared_ready:
            self.update_token = self._meta_changes_app()

    def _update_account(self):
        if self._meta_changes_app():
            return self._get_url_authorize()
        return super()._update_account()

    def _get_url_authorize(self):
        if not self.meta_shared:
            action = super()._get_url_authorize()
            if self.media_type == 'facebook' and self.meta_views and action.get('type') == 'ir.actions.act_url':
                parts = urlsplit(action['url'])
                values = dict(parse_qsl(parts.query))
                values['scope'] += ',read_insights'
                action['url'] = parts._replace(query=urlencode(values)).geturl()
            return action
        self._set_csrf_state_token()
        Account = self.env['social.account']
        url = Account._meta_shared_call('start', {
            'kind': self.media_type, 'state': self.csrf_state_token, 'base': Account.get_base_url()}).get('url') or ''
        if not url.startswith(Account._meta_shared()[0] + '/'):
            raise UserError(_("The sign-in page couldn't be opened. Please try again."))
        return {'type': 'ir.actions.act_url', 'target': 'self', 'url': url}
