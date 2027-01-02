# -*- coding: utf-8 -*-
import logging
import re

import requests

from odoo import _, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import consteq, hmac

from odoo.addons.social_media_facebook.social_facebook_utils import _GRAPH_VERSION, _URL_GRAPH

_logger = logging.getLogger(__name__)
PAGES = 5   # of up to 100 comments on Facebook, and 50 on Instagram


class CommentProblem(Exception):
    """Something to tell the person in the window."""


class SocialPostAccount(models.Model):
    """The comments on a Facebook or Instagram post. They're asked for each time
    the window opens and never saved: the privacy policy promises that."""
    _inherit = 'social.post.account'

    def action_open_comments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client', 'tag': 'social_media_meta.comments', 'target': 'new',
            'name': _("Comments on %s", self.account_id.name), 'params': {'line_id': self.id},
        }

    # ------------------------------------------------------------------
    # What the window calls
    # ------------------------------------------------------------------
    def comments_read(self):
        """The comments, newest first, each with its replies, oldest first."""
        self._comments_check()
        try:
            comments, more = self._comments_fetch()
        except CommentProblem as problem:
            return {'problem': str(problem)}
        return {
            'comments': comments, 'more': more, 'network': self.media_id.name, 'post': self.message or '',
            'url': self.post_account_url or '', 'can_answer': self.has_access('write'),
        }

    def comments_send(self, text, comment_id=None, key=None):
        """Answer one comment, or comment on the post itself."""
        self._comments_check('write')
        text = (text or '').strip()
        if not text:
            return {'problem': _("Write something first.")}
        path = self.remote_ref + '/comments'
        if comment_id:
            self._comments_check_key(comment_id, key)
            path = '%s/%s' % (comment_id, 'comments' if self.media_type == 'facebook' else 'replies')
        return self._comments_do('POST', path, {'message': text})

    def comments_delete(self, comment_id, key):
        self._comments_check('write')
        self._comments_check_key(comment_id, key)
        return self._comments_do('DELETE', comment_id, {})

    # ------------------------------------------------------------------
    # Behind it
    # ------------------------------------------------------------------
    def _comments_check(self, operation='read'):
        self.ensure_one()
        self.check_access(operation)
        if self.media_type not in ('facebook', 'instagram') or not self.remote_ref or self.state != 'posted':
            raise UserError(_("Comments can be read on Facebook and Instagram posts that are online."))

    def _comments_key(self, comment_id):
        """Goes along with each comment. The account's access reaches further
        than this post, so only comments that were shown on it come back."""
        return hmac(self.env(su=True), 'social_media_meta.comment', (self.id, comment_id))

    def _comments_check_key(self, comment_id, key):
        if not (isinstance(comment_id, str) and isinstance(key, str) and consteq(self._comments_key(comment_id), key)):
            raise AccessError(_("This comment isn't on this post."))

    def _comments_do(self, method, path, values):
        try:
            self._comments_call(method, path, values)
        except CommentProblem as problem:
            return {'problem': str(problem)}
        return {}

    def _comments_call(self, method, path, values):
        """One call to Meta. Its address holds the account's access, so that
        never gets into a message or the log."""
        account = self.account_id.sudo()
        if self.media_type == 'facebook':
            graph, token = _URL_GRAPH + _GRAPH_VERSION, account.facebook_access_token
        else:
            graph, token = account._instagram_graph_url(), account.instagram_access_token
        values = {**values, 'access_token': token}
        try:
            response = requests.request(
                method, '%s/%s' % (graph, path), timeout=30, **{'data' if method == 'POST' else 'params': values})
        except requests.RequestException as error:
            _logger.info("Comments of post %s: %s", self.id, type(error).__name__)
            if method == 'GET':
                raise CommentProblem(_("Meta couldn't be reached. Please try again in a few minutes.")) from None
            raise CommentProblem(_(
                "Meta didn't answer, so this may or may not have worked. Press Refresh and look before you try again.")) from None
        try:
            answer = response.json()
        except ValueError:
            answer = {}
        answer = answer if isinstance(answer, dict) else {}
        if response.status_code == 200:
            return answer
        error = answer.get('error') or {}
        code = error.get('code') or 0
        _logger.info("Comments of post %s: Meta's error %s (%s)", self.id, code, response.status_code)
        if code == 190:
            raise CommentProblem(_("Meta no longer accepts this account's sign-in. Connect the account again."))
        if code == 10 or 200 <= code < 300:
            raise CommentProblem(_(
                "Meta didn't allow this. Connect the account again, and leave all the permissions on. "
                "Meta says: %s", error.get('message') or code))
        raise CommentProblem(_("Meta says: %s", error.get('message') or response.status_code))

    def _comments_fetch(self):
        facebook = self.media_type == 'facebook'
        if facebook:
            # Everything in one list, with replies pointing at their comment.
            values = {'fields': 'id,message,created_time,from,parent{id}', 'filter': 'stream',
                      'order': 'reverse_chronological', 'limit': 100}
        else:
            values = {'fields': 'id,text,timestamp,username,replies{id,text,timestamp,username}', 'limit': 50}
        found, more = [], False
        for _page in range(PAGES):
            answer = self._comments_call('GET', self.remote_ref + '/comments', values)
            found += answer.get('data') or []
            paging = answer.get('paging') or {}
            after = (paging.get('cursors') or {}).get('after')
            more = bool(paging.get('next') and after)
            if not more:
                break
            values = {**values, 'after': after}
        if facebook:
            comments = {item['id']: self._comments_line(item) for item in found}
            top = []
            for item in found:
                parent = comments.get((item.get('parent') or {}).get('id'))
                (parent['replies'] if parent else top).append(comments[item['id']])
        else:
            top = []
            for item in found:
                line = self._comments_line(item)
                line['replies'] = [self._comments_line(reply) for reply in (item.get('replies') or {}).get('data') or []]
                top.append(line)
        for line in top:
            line['replies'].sort(key=lambda reply: reply['time'])
        top.sort(key=lambda line: line['time'], reverse=True)
        return top, more

    def _comments_line(self, item):
        account = self.account_id.sudo()
        if self.media_type == 'facebook':
            sender = item.get('from') or {}
            name, text, time = sender.get('name'), item.get('message'), item.get('created_time')
            ours = bool(sender.get('id')) and sender['id'] == account.facebook_account_id
        else:
            name, text, time = item.get('username'), item.get('text'), item.get('timestamp')
            ours = bool(name) and name == account.username
        return {
            'id': item['id'], 'key': self._comments_key(item['id']), 'name': name or '', 'text': text or '',
            # Meta writes +0000, browsers want +00:00.
            'time': re.sub(r'([+-]\d\d)(\d\d)$', r'\1:\2', time or ''), 'ours': ours, 'replies': [],
        }
