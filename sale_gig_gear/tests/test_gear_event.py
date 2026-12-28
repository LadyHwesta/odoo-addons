# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestGearOnEvent(TransactionCase):

    def test_pack_from_the_event(self):
        speaker, mic = self.env['gig.gear.item'].create([
            {'name': 'Speaker', 'category': 'sound', 'quantity': 2}, {'name': 'Mic', 'category': 'mics'}])
        product = self.env['product.product'].create({
            'name': 'DJ Set', 'type': 'service', 'gig_gear_default_ids': [(0, 0, {'gear_id': speaker.id, 'quantity': 2})]})
        gig = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Maya'}).id,
            'gig_date': fields.Date.today() + timedelta(days=60), 'gig_start_hour': 18, 'gig_end_hour': 23,
            'order_line': [(0, 0, {'product_id': product.id})]})
        gig.with_context(gig_conflict_ok=True).action_confirm()
        gig.action_create_gig_event()
        event = gig.gig_event_id
        self.assertEqual(event.gig_gear_line_ids.gear_id, speaker)
        with Form(event) as form:
            with form.gig_gear_line_ids.new() as line:
                line.gear_id = mic
                line.quantity = 3
            with form.gig_gear_line_ids.edit(0) as line:
                line.packed = True
        self.assertEqual(len(gig.gig_gear_line_ids), 2)
        self.assertEqual(event.gig_gear_progress, '1 of 2 packed')
        self.assertTrue(event.gig_gear_short)
        event.action_gig_unpack_all()
        self.assertFalse(any(gig.gig_gear_line_ids.mapped('packed')))
        gig.gig_gear_line_ids.unlink()
        event.action_gig_load_gear()
        self.assertEqual(event.gig_gear_line_ids.gear_id, speaker)
