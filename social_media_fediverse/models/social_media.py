# -*- coding: utf-8 -*-
from odoo import _, fields, models


class SocialMedia(models.Model):
    _inherit = 'social.media'

    media_type = fields.Selection(selection_add=[('fediverse', 'Fediverse')])

    def action_open_account(self):
        res = super().action_open_account()
        if self.media_type != 'fediverse':
            return res
        return {
            'type': 'ir.actions.act_window', 'name': _("Add a Fediverse address"),
            'res_model': 'wizard.social.account', 'views': [[False, 'form']], 'target': 'new',
            'context': {'default_media_id': self.id},
        }
