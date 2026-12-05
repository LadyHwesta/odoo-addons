# -*- coding: utf-8 -*-
from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    digest_tip_slide_ids = fields.Many2many(
        'slide.slide', 'digest_course_tip_sent_rel', 'user_id', 'slide_id',
        string="Lessons Sent as Digest Tips", copy=False)
