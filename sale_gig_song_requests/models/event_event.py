# -*- coding: utf-8 -*-
from odoo import api, fields, models

from odoo.addons.sale_gig_booking.models.event_event import gig_field


class EventEvent(models.Model):
    _inherit = 'event.event'

    song_requests_enabled = gig_field(fields.Boolean, 'song_requests_enabled')
    song_requests_auto_approve = gig_field(fields.Boolean, 'song_requests_auto_approve')
    song_request_url = gig_field(fields.Char, 'song_request_url', readonly=True)
    song_guest_ids = gig_field(fields.One2many, 'song_guest_ids')
    song_must_ids = gig_field(fields.One2many, 'song_must_ids')
    song_never_ids = gig_field(fields.One2many, 'song_never_ids')

    @api.model
    def _appearance_form_pages(self):
        return super()._appearance_form_pages() | {'gig_music'}

    def action_print_song_card(self):
        self.ensure_one()
        return self.gig_order_id.action_print_song_card()
