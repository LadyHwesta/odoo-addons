# -*- coding: utf-8 -*-
import base64
import hashlib
import ipaddress
import re
import socket
import time

import requests

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import file_open

from odoo.addons.social_media_base.exceptions import SocialCredentialsError

DEFAULT_CHARACTERS = 500
MAX_IMAGES = 4
SERVER_RE = re.compile(r'^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$')


class SocialAccount(models.Model):
    _inherit = 'social.account'

    mastodon_server = fields.Char(groups='base.group_system')
    mastodon_token = fields.Char(groups='base.group_system')
    mastodon_characters = fields.Integer(default=DEFAULT_CHARACTERS)

    def _mastodon_check_server(self, server):
        """The server is typed in by a user, so only ever call a public one,
        never something on our own network."""
        try:
            found = {info[4][0] for info in socket.getaddrinfo(server, 443, proto=socket.IPPROTO_TCP)}
        except OSError as error:
            raise UserError(_("There's no server called %s.", server)) from error
        if not all(ipaddress.ip_address(address.split('%')[0]).is_global for address in found):
            raise UserError(_("%s isn't a public server.", server))

    def _mastodon_call(self, verb, path, server=None, token=None, **kwargs):
        server = server or self.sudo().mastodon_server
        token = token or self.sudo().mastodon_token
        self._mastodon_check_server(server)
        headers = dict(kwargs.pop('headers', {}), Authorization=f'Bearer {token}')
        try:
            response = requests.request(verb, f'https://{server}{path}', headers=headers, timeout=30,
                                        allow_redirects=False, **kwargs)
        except requests.RequestException as error:
            raise UserError(_("%s couldn't be reached. Try again in a few minutes.", server)) from error
        try:
            answer = response.json()
        except ValueError:
            answer = {}
        if response.status_code in (200, 202, 206):
            return response.status_code, answer
        if response.status_code == 401:
            raise SocialCredentialsError(
                _("%s didn't accept the access token. Make a new one there and update the account.", server))
        reason = answer.get('error') if isinstance(answer, dict) else None
        raise UserError(_("%(server)s said no: %(reason)s", server=server,
                          reason=reason or response.status_code))

    def _mastodon_connect(self, server, token):
        """Check the access token, then add the account (or update it)."""
        server = re.sub(r'^https?://', '', (server or '').strip().lower()).strip('/')
        token = (token or '').strip()
        if not SERVER_RE.match(server):
            raise UserError(_("Type just the server's name, like mastodon.social."))
        profile = self._mastodon_call(
            'GET', '/api/v1/accounts/verify_credentials', server=server, token=token)[1]
        if not profile.get('id'):
            raise UserError(_("%s doesn't look like a Mastodon server.", server))
        ref = f"{profile['id']}@{server}"
        if self and self.remote_ref != ref:
            raise UserError(_("That's a different Mastodon account. Add it as a new one instead."))
        values = {
            'media_id': self.env.ref('social_media_mastodon.social_media_mastodon').id, 'remote_ref': ref,
            'mastodon_server': server, 'mastodon_token': token,
            **self._mastodon_profile_values(profile, server),
        }
        if self:
            self._check_can_associate()
            self.sudo().write(values)
            account = self
        else:
            with file_open('social_media_mastodon/static/description/icon.png', 'rb') as icon:
                picture = base64.b64encode(icon.read())
            account = self._associate_account('mastodon', ref, values, create_values={'image_1920': picture})
        account._mastodon_read_limit()
        return account

    def _mastodon_profile_values(self, profile, server):
        username = f"{profile.get('username')}@{server}"
        return {'name': profile.get('display_name') or username, 'username': username,
                'follower_count': profile.get('followers_count') or 0}

    def _mastodon_read_limit(self):
        """Servers choose how long a post can be. Ones that don't say get the
        usual 500."""
        try:
            instance = self._mastodon_call('GET', '/api/v2/instance')[1]
        except UserError:
            return
        limit = instance.get('configuration', {}).get('statuses', {}).get('max_characters')
        if isinstance(limit, int) and limit > 0:
            self.sudo().mastodon_characters = limit

    def _fields_account_url(self):
        urls = super()._fields_account_url()
        if self.media_type == 'mastodon' and self.username:
            name, server = self.username.split('@', 1)
            urls['mastodon'] = f'https://{server}/@{name}'
        return urls

    def _get_removal_values(self):
        return dict(super()._get_removal_values(), mastodon_server=False, mastodon_token=False)

    def validate_access_token(self):
        res = super().validate_access_token()
        if self.media_type == 'mastodon' and self.env.context.get('check_remote_token'):
            self._mastodon_call('GET', '/api/v1/accounts/verify_credentials')
        return res

    def _update_account_data(self):
        if self.media_type != 'mastodon':
            return super()._update_account_data()
        profile = self._mastodon_call('GET', '/api/v1/accounts/verify_credentials')[1]
        self.sudo().write(self._mastodon_profile_values(profile, self.sudo().mastodon_server))
        self._mastodon_read_limit()

    def _mastodon_upload(self, attachment):
        status, media = self._mastodon_call(
            'POST', '/api/v2/media', files={'file': ('picture', attachment.raw, attachment.mimetype)},
            data={'description': attachment.description or ''})
        # 202: still being prepared. Posting before it's ready is refused.
        for _attempt in range(10):
            if status == 200:
                return media['id']
            time.sleep(1)
            status, answer = self._mastodon_call('GET', f"/api/v1/media/{media['id']}")
        raise UserError(_("The picture is taking too long to process there. Try again in a few minutes."))

    def _post_mastodon(self, post_account):
        images = post_account.post_id._medias_for_publication()[0]
        text = post_account.message or ''
        values = {'status': text, 'visibility': 'public'}
        if images:
            values['media_ids'] = [self._mastodon_upload(image) for image in images]
        # Sending the same line again after a hiccup can't post it twice.
        database = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        key = hashlib.sha256(f'{database}:{post_account.id}:{text}'.encode()).hexdigest()
        status = self._mastodon_call('POST', '/api/v1/statuses', json=values, headers={'Idempotency-Key': key})[1]
        return status.get('id'), status.get('url')

    def _delete_mastodon(self, post_account):
        if post_account.remote_ref:
            self._mastodon_call('DELETE', f'/api/v1/statuses/{post_account.remote_ref}')
        return {'success': True, 'message': ''}

    def _refresh_post_statistics(self, post_accounts):
        lines = post_accounts.filtered(lambda line: line.account_id.media_type == 'mastodon')
        refreshed = super()._refresh_post_statistics(post_accounts - lines)
        for line in lines:
            status = self._mastodon_call('GET', f'/api/v1/statuses/{line.remote_ref}')[1]
            line.sudo().write({
                'like_count': status.get('favourites_count', 0), 'comment_count': status.get('replies_count', 0),
                'share_count': status.get('reblogs_count', 0), 'statistics_date': fields.Datetime.now(),
            })
            refreshed |= line
        return refreshed
