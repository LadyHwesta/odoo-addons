# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    mark_spam_model_ids = fields.Many2many(
        'ir.model', string="Mark as Spam On", compute='_compute_mark_spam_model_ids', readonly=False,
        domain=[('is_mail_thread', '=', True), ('transient', '=', False)],
        help="Records that get Mark as Spam and Not Spam in their Action menu.")
    mark_spam_blocked_count = fields.Integer(compute='_compute_mark_spam_blocked_count')

    @api.depends('company_id')
    def _compute_mark_spam_model_ids(self):
        models_ = self.env['mail.spam.report']._spam_models()
        for settings in self:
            settings.mark_spam_model_ids = models_

    def _compute_mark_spam_blocked_count(self):
        count = self.env['mail.spam.sender'].sudo().search_count([])
        for settings in self:
            settings.mark_spam_blocked_count = count

    def set_values(self):
        super().set_values()
        if self.env.user.has_group('base.group_system'):
            self.env['mail.spam.report']._set_spam_models(self.mark_spam_model_ids.mapped('model'))
