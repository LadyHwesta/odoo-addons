# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMusicStores(TransactionCase):

    def setUp(self):
        super().setUp()
        gig = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Maya'}).id,
            'gig_date': fields.Date.today() + timedelta(days=30), 'gig_start_hour': 18, 'gig_end_hour': 23})
        self.song = self.env['gig.song.request'].create({
            'order_id': gig.id, 'song': 'What\'s Up & "Down" <b>?', 'artist': 'Björk'})

    def test_every_store_gets_the_song(self):
        links = self.song.store_links
        for store in self.env['gig.music.store'].search([]):
            self.assertIn(store.name, links)
        self.assertIn('https://www.beatport.com/search?q=Bj%C3%B6rk%20What%27s%20Up%20%26%20%22Down%22%20%3Cb%3E%3F', links)
        self.assertNotIn('<b>', links)  # a guest's text is never markup
        self.env.ref('sale_gig_song_requests.music_store_qobuz').active = False
        self.song.invalidate_recordset(['store_links'])
        self.assertNotIn('Qobuz', self.song.store_links)

    def test_got_it_remembers_the_store(self):
        self.assertEqual(self.song.action_find()['res_id'], self.song.id)
        self.song.store_id = self.env.ref('sale_gig_song_requests.music_store_beatport')
        self.song.with_context(from_find=True).action_got_it()
        self.assertEqual((self.song.acquire_state, self.song.store_id.name), ('got', 'Beatport'))
        self.song.action_reset_acquire()
        self.assertFalse(self.song.store_id)

    def test_a_store_needs_a_real_search_address(self):
        Store = self.env['gig.music.store']
        for url in ('javascript:alert({song})', 'https://example.com/search', 'https://{song}/x', 'example.com/{song}'):
            with self.assertRaises(ValidationError):
                Store.create({'name': 'Bad', 'url': url})
