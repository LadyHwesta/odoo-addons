# -*- coding: utf-8 -*-
from odoo import models


class ActivityPubObject(models.Model):
    _inherit = 'activitypub.object'

    def _social_line(self):
        if self.source_model != 'social.post.account' or not self.source_res_id:
            return self.env['social.post.account']
        return self.env['social.post.account'].browse(self.source_res_id).exists()

    def _human_url(self):
        """Someone opening the post in a browser gets the page it's about."""
        self.ensure_one()
        record = self._social_line().post_id._share_record() if self._social_line() else None
        return record._social_share_url() if record else super()._human_url()

    def _ap_reply_record(self):
        """Replies go with the post, not on the page it's about, where a
        blog would show them to everyone."""
        return self._social_line().post_id or super()._ap_reply_record()
