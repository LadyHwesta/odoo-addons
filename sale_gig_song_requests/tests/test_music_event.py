# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMusicOnEvent(TransactionCase):

    def setUp(self):
        super().setUp()
        self.gig = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Maya'}).id,
            'gig_date': fields.Date.today() + timedelta(days=60), 'gig_start_hour': 18, 'gig_end_hour': 23})
        self.gig.with_context(gig_conflict_ok=True).action_confirm()

    def _add(self, record):
        with Form(record) as form:
            with form.song_must_ids.new() as line:
                line.song = 'At Last'
            with form.song_never_ids.new() as line:
                line.song = 'Macarena'

    def _check(self):
        self.env.invalidate_all()
        self.assertEqual(self.gig.song_must_ids.mapped('song'), ['At Last'])
        self.assertEqual(self.gig.song_never_ids.mapped('song'), ['Macarena'])
        self.assertFalse(self.gig.song_guest_ids)

    def test_songs_added_on_the_order_land_in_the_right_list(self):
        self._add(self.gig)
        self._check()

    def test_songs_added_on_the_event_are_the_gigs(self):
        self.gig.action_create_gig_event()
        event = self.gig.gig_event_id
        self._add(event)
        self._check()
        self.env['gig.song.request'].create({'order_id': self.gig.id, 'song': 'macarena!'})
        self.env.invalidate_all()
        self.assertTrue(event.song_guest_ids.on_do_not_play)
        with Form(event) as form:
            form.song_requests_enabled = False
        self.assertFalse(self.gig.song_requests_enabled)
        self.env.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        self.assertEqual(event.action_print_song_card()['context']['active_ids'], self.gig.ids)
