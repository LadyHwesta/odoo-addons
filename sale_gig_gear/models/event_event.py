# -*- coding: utf-8 -*-
from odoo import api, fields, models

from odoo.addons.sale_gig_booking.models.event_event import gig_field


class EventEvent(models.Model):
    _inherit = 'event.event'

    gig_gear_line_ids = gig_field(fields.One2many, 'gig_gear_line_ids')
    gig_gear_progress = gig_field(fields.Char, 'gig_gear_progress', readonly=True)
    gig_gear_short = gig_field(fields.Boolean, 'gig_gear_short', readonly=True)

    @api.model
    def _appearance_form_pages(self):
        return super()._appearance_form_pages() | {'gig_gear'}

    def action_gig_load_gear(self):
        return self.gig_order_id.action_gig_load_gear()

    def action_gig_unpack_all(self):
        self.gig_order_id.action_gig_unpack_all()
