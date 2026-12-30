# -*- coding: utf-8 -*-
import json
import logging
from urllib.parse import urlsplit

import requests

from odoo import _, api, models
from odoo.exceptions import UserError

from odoo.addons.social_media_facebook.social_facebook_utils import _GRAPH_VERSION, _URL_GRAPH

_logger = logging.getLogger(__name__)
SHARED = 'shared:'


class SocialAccount(models.Model):
    _inherit = 'social.account'

    # ------------------------------------------------------------------
    # Signing in through the provider's Meta app
    # ------------------------------------------------------------------
    @api.model
    def _meta_shared(self):
        """(address, key) of whoever shares their Meta app with this Odoo."""
        get = self.env['ir.config_parameter'].sudo().get_param
        parts = urlsplit((get('social_media_meta.relay_url') or '').strip())
        host = parts.hostname or ''
        # The key goes along with every call.
        safe = parts.scheme == 'https' or (parts.scheme == 'http' and (host == 'localhost' or host.endswith('.localhost')))
        key = (get('social_media_meta.relay_key') or '').strip()
        return ('%s://%s' % (parts.scheme, parts.netloc), key) if host and safe and key else (False, False)

    @api.model
    def _meta_shared_ready(self):
        return bool(self._meta_shared()[0])

    @api.model
    def _meta_shared_call(self, step, values):
        url, key = self._meta_shared()
        if not url:
            raise UserError(_("Connecting to Meta isn't set up. An administrator can do that in Settings, Social Media."))
        try:
            response = requests.post('%s/meta_connect/%s' % (url, step), json=values, timeout=60,
                                     headers={'Authorization': 'Bearer ' + key}, allow_redirects=False)
            answer = response.json()
        except requests.RequestException as error:
            raise UserError(_("%(site)s couldn't be reached (%(error)s). Please try again in a few minutes.",
                              site=urlsplit(url).netloc, error=type(error).__name__)) from None
        answer = answer if isinstance(answer, dict) else {}
        if response.status_code != 200:
            raise UserError(_("%(site)s says: %(message)s", site=urlsplit(url).netloc,
                              message=answer.get('error') or response.status_code))
        return answer

    def get_access_token_facebook(self, code, state):
        wizard = self._get_facebook_oauth_wizard(state)
        if not wizard.meta_shared:
            return super().get_access_token_facebook(code, state)
        answer = self._meta_shared_call('collect', {'code': code})
        wizard.meta_answer = json.dumps(answer.get('pages') or [])
        # The pages come with their own tokens: there's no other one to pass on.
        return answer.get('app_id'), False, SHARED + state

    def _get_facebook_pages(self, access_token):
        if not (access_token or '').startswith(SHARED):
            return super()._get_facebook_pages(access_token)
        return json.loads(self._get_facebook_oauth_wizard(access_token[len(SHARED):]).meta_answer or '[]')

    def _get_facebook_granted_pages(self, app_id, app_secret, access_token):
        if not (access_token or '').startswith(SHARED):
            return super()._get_facebook_granted_pages(app_id, app_secret, access_token)
        return []

    def get_access_token_instagram(self, code, state):
        wizard = self._get_instagram_oauth_wizard(state)
        if not wizard.meta_shared:
            return super().get_access_token_instagram(code, state)
        answer = self._meta_shared_call('collect', {'code': code})
        if not answer.get('access_token') or not answer.get('config_id'):
            raise UserError(_("Meta didn't finish the sign-in. Please connect again."))
        wizard.instagram_config_id = answer['config_id']
        return answer.get('app_id'), False, answer['access_token'], answer.get('expires_in')

    def write(self, vals):
        result = super().write(vals)
        if vals.get('facebook_access_token') or vals.get('instagram_access_token'):
            # Connected again, so the warning about the old access can go.
            self._clear_credentials_flag()
        return result

    # ------------------------------------------------------------------
    # How often posts were seen
    # ------------------------------------------------------------------
    def _refresh_post_statistics(self, post_accounts):
        refreshed = super()._refresh_post_statistics(post_accounts)
        for account in refreshed.account_id.filtered(lambda account: account.media_type in ('facebook', 'instagram')):
            account._meta_count_views(refreshed.filtered(lambda line: line.account_id == account))
        return refreshed

    def _meta_count_views(self, lines):
        """An extra: whatever goes wrong here, the likes and comments that
        were just read stay."""
        account = self.sudo()
        if self.media_type == 'facebook':
            graph, token, metric = _URL_GRAPH + _GRAPH_VERSION, account.facebook_access_token, 'post_media_view'
        else:
            graph, token, metric = self._instagram_graph_url(), account.instagram_access_token, 'views'
        for line in lines:
            try:
                response = requests.get('%s/%s/insights' % (graph, line.remote_ref),
                                        params={'metric': metric, 'access_token': token}, timeout=20)
                answer = response.json()
            except requests.RequestException as error:
                # Not the message: it has the address in it, with the token.
                _logger.info("No views for account %s: %s", self.id, type(error).__name__)
                return
            answer = answer if isinstance(answer, dict) else {}
            if response.status_code != 200:
                code = (answer.get('error') or {}).get('code') or 0
                if code in (4, 10, 17, 32, 190, 613) or 200 <= code < 300:
                    # Not allowed, or too many calls: the same for every post.
                    _logger.info("No views for account %s: Meta's error %s", self.id, code)
                    return
                continue
            views = self._meta_views(answer)
            if views is not None and views != line.impression_count:
                line.sudo().impression_count = views

    @api.model
    def _meta_views(self, answer):
        """The number in Meta's answer. None if it has none: that isn't zero."""
        for metric in answer.get('data') or []:
            values = metric.get('values') or []
            value = values[-1].get('value') if values else (metric.get('total_value') or {}).get('value')
            if isinstance(value, int):
                return value
        return None
