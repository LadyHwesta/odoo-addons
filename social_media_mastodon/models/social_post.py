# -*- coding: utf-8 -*-
import re

from odoo import _, models

from .social_account import DEFAULT_CHARACTERS, MAX_IMAGES


class SocialPost(models.Model):
    _inherit = 'social.post'

    def _get_post_errors(self, media_type, account=None):
        errors = super()._get_post_errors(media_type, account=account)
        if media_type != 'mastodon':
            return errors
        accounts = account or self.account_ids.filtered(lambda a: a.media_type == 'mastodon')
        limit = min(accounts.mapped('mastodon_characters') or [DEFAULT_CHARACTERS]) or DEFAULT_CHARACTERS
        # Mastodon counts every link as 23 characters, however long it is.
        length = len(re.sub(r'https?://\S+', 'x' * 23, self._get_checked_message()))
        if length > limit:
            errors.append(_("This Mastodon server takes %(limit)s characters, and this has %(length)s.",
                            limit=limit, length=length))
        if len(self.image_ids) > MAX_IMAGES:
            errors.append(_("Mastodon takes %s pictures at most.", MAX_IMAGES))
        if self.video_ids:
            errors.append(_("Videos can't be posted to Mastodon from here yet."))
        return errors
