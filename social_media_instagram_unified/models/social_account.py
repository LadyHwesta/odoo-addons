# -*- coding: utf-8 -*-
import requests

from odoo import _, fields, models
from odoo.exceptions import UserError

from odoo.addons.social_media_base.exceptions import SocialCredentialsError

GRAPH_VERSION = 'v27.0'
GRAPH_URL = 'https://graph.facebook.com/' + GRAPH_VERSION


class SocialAccount(models.Model):
    _inherit = 'social.account'

    # Set on the accounts connected through Unified login. Their token belongs
    # to the business portfolio, and only works on graph.facebook.com.
    instagram_config_id = fields.Char(string="Instagram Configuration ID", groups='base.group_system')

    def _get_removal_values(self):
        return {**super()._get_removal_values(), 'instagram_config_id': False}

    def _instagram_is_unified(self):
        return len(self) == 1 and self.media_type == 'instagram' and bool(self.sudo().instagram_config_id)

    def _instagram_graph_url(self):
        return GRAPH_URL if self._instagram_is_unified() else super()._instagram_graph_url()

    def _instagram_unified_call(self, method, path, values, problem):
        """One call to Meta, answered as a dict."""
        # A failed connection's message has the whole address in it, and with
        # it the token: say what happened without it.
        try:
            response = requests.request(
                method, '%s/%s' % (GRAPH_URL, path), timeout=30,
                **{'params' if method == 'GET' else 'data': values})
        except requests.RequestException as error:
            raise UserError(_("%(problem)s: Meta couldn't be reached (%(error)s).",
                              problem=problem, error=type(error).__name__)) from None
        try:
            answer = response.json()
        except ValueError:
            answer = {}
        if response.status_code != 200:
            error = answer.get('error') or {}
            message = error.get('message') or _("error %s", response.status_code)
            if response.status_code == 401 or error.get('code') == 190:
                raise SocialCredentialsError('%s: %s' % (problem, message))
            raise UserError('%s: %s' % (problem, message))
        return answer

    # ------------------------------------------------------------------
    # Signing in
    # ------------------------------------------------------------------
    def get_access_token_instagram(self, code, state):
        wizard = self._get_instagram_oauth_wizard(state)
        if not wizard.instagram_config_id:
            return super().get_access_token_instagram(code, state)
        app_id = (wizard.instagram_app_id or '').strip()
        secret = (wizard.instagram_app_secret or '').strip()
        answer = self._instagram_unified_call('POST', 'oauth/access_token', {
            'client_id': app_id,
            'client_secret': secret,
            'code': code,
            'redirect_uri': self._instagram_redirect_uri(),
        }, _("Meta didn't accept the sign-in"))
        if not answer.get('access_token'):
            raise UserError(_("Meta didn't send an access token. Please try connecting again."))
        return app_id, secret, answer['access_token'], answer.get('expires_in')

    def create_instagram_accounts(self, app_id, app_secret, access_token, expires_in=None):
        """One account for each Instagram account shared while signing in."""
        config = self._get_instagram_oauth_wizard(
            self.env.context.get('instagram_oauth_state')).instagram_config_id
        if not config:
            super().create_instagram_accounts(app_id, app_secret, access_token, expires_in)
            # One that used Unified login before doesn't any more.
            self.sudo().search([
                ('media_type', '=', 'instagram'), ('instagram_config_id', '!=', False),
                ('instagram_access_token', '=', access_token)]).instagram_config_id = False
            return
        shared = self._instagram_unified_call(
            'GET', 'me/assigned_instagram_accounts',
            {'fields': 'id,username', 'limit': 100, 'access_token': access_token},
            _("Meta didn't list your Instagram accounts")).get('data') or []
        if not shared:
            raise UserError(_(
                "No Instagram account was shared with Odoo. It has to be a Business or Creator account in the "
                "business portfolio you picked. Connect again, and choose it on Meta's screens."))
        for item in shared:
            existing = self._find_account_to_associate('instagram', item['id'], username=item.get('username'))
            if existing:
                existing._check_can_associate()
                # Before anything is read with the new token. A token that
                # never expires has no date, so an old one mustn't stay.
                existing.sudo().write({'instagram_config_id': config, 'expire_access_token_date': False})
            super(SocialAccount, self.with_context(
                default_instagram_config_id=config, instagram_unified_ref=item['id'],
            )).create_instagram_accounts(app_id, app_secret, access_token, expires_in)

    def _get_instagram_profile(self, access_token):
        # “me” is the business's integration here, not the Instagram account.
        ref = self.sudo().instagram_account_id if self._instagram_is_unified() \
            else self.env.context.get('instagram_unified_ref')
        if not ref:
            return super()._get_instagram_profile(access_token)
        return self._instagram_unified_call(
            'GET', ref, {'fields': 'id,username,profile_picture_url,followers_count', 'access_token': access_token},
            _("Instagram profile lookup failed"))

    # ------------------------------------------------------------------
    # Keeping the token
    # ------------------------------------------------------------------
    def _refresh_instagram_token(self):
        """Meta only renews these with a permission posting doesn't need, so
        they're used until they run out. The configuration can say “never”."""
        self.ensure_one()
        if not self._instagram_is_unified():
            return super()._refresh_instagram_token()
        expires = self.sudo().expire_access_token_date
        if expires and expires <= fields.Date.today():
            raise SocialCredentialsError(_(
                "The Instagram sign-in has run out. Connect the account again. To stop this happening, choose a "
                "token that never expires in your Meta app's configuration."))
        return self.sudo().instagram_access_token

    def _refresh_credentials(self):
        # Nothing new to try again with.
        return False if self._instagram_is_unified() else super()._refresh_credentials()
