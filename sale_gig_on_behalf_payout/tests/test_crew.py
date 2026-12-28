# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo.tests import tagged

from odoo.addons.sale_gig_on_behalf.tests.common import GigOnBehalfCommon


@tagged('post_install', '-at_install')
class TestCrewBills(GigOnBehalfCommon):

    def _performance(self, fee):
        event = self.order.gig_event_id
        performer = self.env['event.performer'].sudo().create({
            'name': 'The Trio', 'partner_id': self.env['res.partner'].create({'name': 'The Trio'}).id})
        stage = self.env['event.entertainment.stage'].sudo().create({
            'name': 'Main', 'event_id': event.id, 'start_time': event.date_begin})
        return self.env['event.run_of_show.line'].sudo().create({
            'stage_id': stage.id, 'line_type': 'performance', 'performer_id': performer.id,
            'booking_state': 'confirmed', 'fee': fee})

    def test_performers_come_out_of_their_money(self):
        line = self._performance(150)
        line.action_create_bills()
        self.assertEqual(line.bill_id.gig_settlement_id, self.settlement)
        line.bill_id.invoice_date = self.day - timedelta(days=60)
        line.bill_id.action_post()
        self.assertEqual((self._fresh().costs, self._held_balance()), (150, -150))

    def test_unless_your_fee_covers_them(self):
        self.settlement.charge_crew = False
        line = self._performance(150)
        line.action_create_bills()
        self.assertFalse(line.bill_id.gig_settlement_id)
