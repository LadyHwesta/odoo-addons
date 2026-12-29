# -*- coding: utf-8 -*-
from odoo import models


class SocialPostAccount(models.Model):
    _inherit = 'social.post.account'

    def _action_post(self, post_id):
        res = super()._action_post(post_id)
        if 'fediverse' in post_id.account_ids.mapped('media_type'):
            for line in post_id._filter_by_media_types(['fediverse']):
                with line._publish_guard():
                    line._check_publishable()
                    uri = line._publish_attempt(line.account_id._post_fediverse, post_account=line)
                    line._register_publish_success(uri, uri, False, False)
        return res

    def _delete_post_account(self):
        if self.media_type != 'fediverse':
            return super()._delete_post_account()
        note = self.env['activitypub.object'].sudo().search([('uri', '=', self.remote_ref)], limit=1)
        note.actor_id and note.actor_id._ap_retract('social.post.account', self.id)
        return {'success': True, 'message': ''}
