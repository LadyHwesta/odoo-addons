# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class WizardSocialAccount(models.TransientModel):
    _inherit = 'wizard.social.account'

    fediverse_actor_id = fields.Many2one('activitypub.actor', string="Address")
    fediverse_handle = fields.Char(related='fediverse_actor_id.handle', string="People Follow")

    def _action_add_account(self):
        if self.media_type != 'fediverse':
            return super()._action_add_account()
        if not self.fediverse_actor_id:
            raise UserError(_("Choose an address, or make a new one."))
        account = self.env['social.account']._fediverse_connect(self.fediverse_actor_id)
        return {
            'type': 'ir.actions.act_window', 'res_model': 'social.account', 'res_id': account.id,
            'views': [[False, 'form']], 'target': 'current',
        }

    def _update_account(self):
        if self.media_type != 'fediverse':
            return super()._update_account()
        self.account_id._update_account_data()
        return {'type': 'ir.actions.act_window_close'}
