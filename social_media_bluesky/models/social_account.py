# -*- coding: utf-8 -*-
import base64
import io
import re

import requests
from PIL import Image

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import file_open

from odoo.addons.social_media_base.exceptions import SocialCredentialsError

SERVICE = 'https://bsky.social'
MAX_CHARACTERS = 300
MAX_IMAGES = 4
MAX_IMAGE_BYTES = 1000000
URL_RE = re.compile(r'https?://[^\s<>"]+')
TAG_RE = re.compile(r'(?<![\w#/&])#(\w*[^\W\d]\w*)')


def text_facets(text):
    """Bluesky doesn't make links or hashtags by itself: each one is marked
    by where it starts and ends, counted in bytes."""
    def span(start, end):
        return {'byteStart': len(text[:start].encode()), 'byteEnd': len(text[:end].encode())}

    facets, links = [], []
    for match in URL_RE.finditer(text):
        url = match.group().rstrip('.,;:!?)\'')
        end = match.start() + len(url)
        links.append((match.start(), end))
        facets.append({'index': span(match.start(), end),
                       'features': [{'$type': 'app.bsky.richtext.facet#link', 'uri': url}]})
    for match in TAG_RE.finditer(text):
        if any(start <= match.start() < end for start, end in links):
            continue
        facets.append({'index': span(match.start(), match.end()),
                       'features': [{'$type': 'app.bsky.richtext.facet#tag', 'tag': match.group(1)}]})
    return facets


def small_enough(raw, mimetype):
    """The picture as Bluesky takes it: under its size limit, shrunk if it
    isn't. Returns the bytes, their type and the width and height."""
    image = Image.open(io.BytesIO(raw))
    if len(raw) <= MAX_IMAGE_BYTES:
        return raw, mimetype, image.size
    image = image.convert('RGB')
    for side in (2000, 1600, 1200, 900, 600):
        image.thumbnail((side, side))
        out = io.BytesIO()
        image.save(out, 'JPEG', quality=85, optimize=True)
        if out.tell() <= MAX_IMAGE_BYTES:
            break
    return out.getvalue(), 'image/jpeg', image.size


class SocialAccount(models.Model):
    _inherit = 'social.account'

    bluesky_handle = fields.Char(groups='base.group_system')
    bluesky_app_password = fields.Char(groups='base.group_system')

    def _bluesky_call(self, method, token=None, **kwargs):
        """One call to Bluesky, with its refusals in plain words."""
        verb = 'GET' if 'params' in kwargs else 'POST'
        headers = dict(kwargs.pop('headers', {}))
        if token:
            headers['Authorization'] = 'Bearer %s' % token
        try:
            response = requests.request(
                verb, f'{SERVICE}/xrpc/{method}', headers=headers, timeout=30, **kwargs)
        except requests.RequestException as error:
            raise UserError(_("Bluesky couldn't be reached. Try again in a few minutes.")) from error
        if response.ok:
            return response.json() if response.content else {}
        try:
            answer = response.json()
        except ValueError:
            answer = {}
        if response.status_code == 401 or answer.get('error') in ('ExpiredToken', 'InvalidToken'):
            raise SocialCredentialsError(
                _("Bluesky didn't accept the handle and app password. Make a new app password on "
                  "Bluesky and update the account."))
        raise UserError(_("Bluesky said no: %s", answer.get('message') or response.status_code))

    def _bluesky_login(self, handle, password):
        return self._bluesky_call(
            'com.atproto.server.createSession', json={'identifier': handle, 'password': password})

    def _bluesky_session(self):
        self.ensure_one()
        account = self.sudo()
        return self._bluesky_login(account.bluesky_handle, account.bluesky_app_password)

    def _bluesky_connect(self, handle, password):
        """Check the sign-in, then add the account (or update it)."""
        handle = (handle or '').strip().lstrip('@').lower()
        password = (password or '').strip()
        session = self._bluesky_login(handle, password)
        if self and self.remote_ref != session['did']:
            raise UserError(_("That's a different Bluesky account. Add it as a new one instead."))
        media = self.env.ref('social_media_bluesky.social_media_bluesky')
        account = self or self.env['social.account']
        values = {
            'media_id': media.id, 'remote_ref': session['did'], 'name': session['handle'],
            'username': session['handle'], 'bluesky_handle': handle, 'bluesky_app_password': password,
        }
        with file_open('social_media_bluesky/static/description/icon.png', 'rb') as icon:
            picture = base64.b64encode(icon.read())
        if self:
            self._check_can_associate()
            self.sudo().write(values)
        else:
            account = account._associate_account(
                'bluesky', session['did'], values, create_values={'image_1920': picture})
        account._update_account_data()
        return account

    def _fields_account_url(self):
        urls = super()._fields_account_url()
        if self.media_type == 'bluesky':
            urls['bluesky'] = f'https://bsky.app/profile/{self.remote_ref}'
        return urls

    def _get_removal_values(self):
        return dict(super()._get_removal_values(), bluesky_handle=False, bluesky_app_password=False)

    def validate_access_token(self):
        res = super().validate_access_token()
        if self.media_type == 'bluesky' and self.env.context.get('check_remote_token'):
            self._bluesky_session()
        return res

    def _update_account_data(self):
        if self.media_type != 'bluesky':
            return super()._update_account_data()
        session = self._bluesky_session()
        profile = self._bluesky_call(
            'app.bsky.actor.getProfile', token=session['accessJwt'], params={'actor': session['did']})
        self.sudo().write({
            'name': profile.get('displayName') or session['handle'], 'username': session['handle'],
            'follower_count': profile.get('followersCount') or 0,
        })

    def _post_bluesky(self, post_account):
        session = self._bluesky_session()
        token, text = session['accessJwt'], post_account.message or ''
        record = {
            '$type': 'app.bsky.feed.post', 'text': text,
            'createdAt': fields.Datetime.now().strftime('%Y-%m-%dT%H:%M:%S.000Z'),
            'langs': [(self.env.lang or 'en_US').split('_')[0]],
        }
        facets = text_facets(text)
        if facets:
            record['facets'] = facets
        images = []
        for attachment in post_account.post_id._medias_for_publication()[0]:
            raw, mimetype, (width, height) = small_enough(attachment.raw, attachment.mimetype)
            blob = self._bluesky_call(
                'com.atproto.repo.uploadBlob', token=token, data=raw, headers={'Content-Type': mimetype})
            images.append({'image': blob['blob'], 'alt': attachment.description or '',
                           'aspectRatio': {'width': width, 'height': height}})
        if images:
            record['embed'] = {'$type': 'app.bsky.embed.images', 'images': images}
        answer = self._bluesky_call('com.atproto.repo.createRecord', token=token, json={
            'repo': session['did'], 'collection': 'app.bsky.feed.post', 'record': record})
        uri = answer.get('uri')
        return uri, uri and 'https://bsky.app/profile/%s/post/%s' % (session['did'], uri.rsplit('/', 1)[-1])

    def _delete_bluesky(self, post_account):
        if post_account.remote_ref:
            session = self._bluesky_session()
            self._bluesky_call('com.atproto.repo.deleteRecord', token=session['accessJwt'], json={
                'repo': session['did'], 'collection': 'app.bsky.feed.post',
                'rkey': post_account.remote_ref.rsplit('/', 1)[-1]})
        return {'success': True, 'message': ''}

    def _refresh_post_statistics(self, post_accounts):
        lines = post_accounts.filtered(lambda line: line.account_id.media_type == 'bluesky')
        refreshed = super()._refresh_post_statistics(post_accounts - lines)
        if not lines:
            return refreshed
        token = self._bluesky_session()['accessJwt']
        for start in range(0, len(lines), 25):
            batch = lines[start:start + 25]
            answer = self._bluesky_call(
                'app.bsky.feed.getPosts', token=token, params={'uris': batch.mapped('remote_ref')})
            found = {post['uri']: post for post in answer.get('posts', [])}
            for line in batch.filtered(lambda line: line.remote_ref in found):
                post = found[line.remote_ref]
                line.sudo().write({
                    'like_count': post.get('likeCount', 0), 'comment_count': post.get('replyCount', 0),
                    'share_count': post.get('repostCount', 0) + post.get('quoteCount', 0),
                    'statistics_date': fields.Datetime.now(),
                })
                refreshed |= line
        return refreshed
