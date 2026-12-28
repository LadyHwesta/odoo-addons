# -*- coding: utf-8 -*-
from odoo import _, fields, models


class SocialMedia(models.Model):
    _inherit = 'social.media'

    media_type = fields.Selection(selection_add=[('mastodon', 'Mastodon')])

    def action_open_account(self):
        res = super().action_open_account()
        if self.media_type != 'mastodon':
            return res
        return {
            'type': 'ir.actions.act_window', 'name': _("Add your Mastodon account"),
            'res_model': 'wizard.social.account', 'views': [[False, 'form']], 'target': 'new',
            'context': {'default_media_id': self.id},
        }
