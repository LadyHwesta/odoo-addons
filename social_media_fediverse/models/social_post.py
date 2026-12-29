# -*- coding: utf-8 -*-
from odoo import _, models

MAX_IMAGES = 4


class SocialPost(models.Model):
    _inherit = 'social.post'

    def _get_post_errors(self, media_type, account=None):
        errors = super()._get_post_errors(media_type, account=account)
        if media_type != 'fediverse':
            return errors
        for one in account or self.account_ids.filtered(lambda a: a.media_type == 'fediverse'):
            problem = one._fediverse_problem()
            if problem:
                errors.append(problem)
        if len(self.image_ids) > MAX_IMAGES:
            errors.append(_("Most Fediverse servers show %s pictures at most.", MAX_IMAGES))
        if self.video_ids:
            errors.append(_("Videos can't be posted to the Fediverse from here yet."))
        return errors
