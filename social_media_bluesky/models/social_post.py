# -*- coding: utf-8 -*-
from odoo import _, models

from .social_account import MAX_CHARACTERS, MAX_IMAGES


class SocialPost(models.Model):
    _inherit = 'social.post'

    def _get_post_errors(self, media_type, account=None):
        errors = super()._get_post_errors(media_type, account=account)
        if media_type != 'bluesky':
            return errors
        length = len(self._get_checked_message())
        if length > MAX_CHARACTERS:
            errors.append(_("Bluesky takes %(limit)s characters, and this has %(length)s.",
                            limit=MAX_CHARACTERS, length=length))
        if len(self.image_ids) > MAX_IMAGES:
            errors.append(_("Bluesky takes %s pictures at most.", MAX_IMAGES))
        if self.video_ids:
            errors.append(_("Videos can't be posted to Bluesky from here yet."))
        return errors
