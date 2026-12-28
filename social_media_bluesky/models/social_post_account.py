# -*- coding: utf-8 -*-
from odoo import _, models


class SocialPostAccount(models.Model):
    _inherit = 'social.post.account'

    def _action_post(self, post_id):
        res = super()._action_post(post_id)
        if 'bluesky' in post_id.account_ids.mapped('media_type'):
            for line in post_id._filter_by_media_types(['bluesky']):
                with line._publish_guard():
                    line._check_publishable()
                    ref, url = line._publish_attempt(line.account_id._post_bluesky, post_account=line)
                    if ref:
                        line._register_publish_success(ref, url, False, False)
                    else:
                        line._register_publish_refused(_("Bluesky didn't say whether it was posted."))
        return res

    def _delete_post_account(self):
        if self.media_type != 'bluesky':
            return super()._delete_post_account()
        return self.account_id._delete_bluesky(self)
