# -*- coding: utf-8 -*-
from datetime import timedelta

from lxml import etree

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestGigEvent(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({'gig_tz': 'America/Los_Angeles', 'gig_buffer_hours': 2})
        cls.client = cls.env['res.partner'].create({'name': 'Maya & Jordan'})
        cls.performer = new_test_user(
            cls.env, 'gig_performer', groups='sales_team.group_sale_salesman_all_leads,event.group_event_user')
        cls.seller = new_test_user(cls.env, 'gig_seller', groups='sales_team.group_sale_salesman_all_leads')
        cls.helper = new_test_user(cls.env, 'gig_helper', groups='event.group_event_user')
        cls.day = fields.Date.today() + timedelta(days=60)

    def _gig(self, book=True, **vals):
        order = self.env['sale.order'].create({
            'partner_id': self.client.id, 'gig_date': self.day, 'gig_start_hour': 19, 'gig_end_hour': 23,
            'gig_type': 'wedding', 'venue_name': 'Ledson Winery', 'company_id': self.env.company.id, **vals})
        if book:
            order.with_context(gig_conflict_ok=True).action_confirm()
        return order

    def _private(self, **vals):
        order = self._gig(**vals)
        order.with_user(self.performer).action_create_gig_event()
        return order, order.gig_event_id

    def test_create_event_is_private(self):
        order, event = self._private()
        self.assertEqual(event.name, 'Wedding: Maya & Jordan')
        self.assertEqual((event.date_begin, event.date_end), (order.gig_start, order.gig_end))
        self.assertTrue(event.gig_private and event.is_appearance)
        self.assertFalse(event.website_published)
        self.assertFalse(event.event_registrations_open)
        with self.assertRaisesRegex(ValidationError, 'private gig'):
            event.website_published = True
            event.flush_recordset()
        # pressing it again opens the same one
        self.assertEqual(order.action_create_gig_event()['res_id'], event.id)

    def test_only_a_booked_gig_gets_an_event(self):
        with self.assertRaisesRegex(UserError, 'Book the gig first'):
            self._gig(book=False).action_create_gig_event()

    def test_the_timeline_is_the_same_on_both(self):
        order, event = self._private()
        order.gig_timeline_ids = [(0, 0, {'hour': 19, 'moment': 'Grand entrance'})]
        with Form(event.with_user(self.performer)) as form:
            self.assertEqual(len(form.gig_timeline_ids), 1)
            with form.gig_timeline_ids.new() as line:
                line.hour, line.moment = 20, 'First dance'
            with form.gig_timeline_ids.edit(0) as line:
                line.note = 'Doors open'
            form.gig_contact_name = 'Sam'
        self.assertEqual(order.gig_timeline_ids.mapped('moment'), ['Grand entrance', 'First dance'])
        self.assertEqual(order.gig_timeline_ids[0].note, 'Doors open')
        self.assertEqual(order.gig_contact_name, 'Sam')
        with Form(event.with_user(self.performer)) as form:
            form.gig_timeline_ids.remove(0)
        self.assertEqual(order.gig_timeline_ids.mapped('moment'), ['First dance'])

    def test_the_order_hands_over_only_to_people_who_can_open_the_event(self):
        order = self._gig()
        self.assertFalse(order.with_user(self.performer).gig_on_event)
        order.with_user(self.performer).action_create_gig_event()
        self.assertTrue(order.with_user(self.performer).gig_on_event)
        self.assertFalse(order.with_user(self.seller).gig_on_event)

    def test_event_staff_without_sales_see_no_booking(self):
        _order, event = self._private()
        with Form(event.with_user(self.helper)) as form:
            self.assertNotIn('gig_timeline_ids', form._view['fields'])
            self.assertNotIn('gig_order_id', form._view['fields'])
            form.note = 'Fine to edit'

    def test_an_order_someone_cant_open_stays_hidden(self):
        order, event = self._private(user_id=self.env.ref('base.user_admin').id)
        own_only = new_test_user(self.env, 'own_only', groups='sales_team.group_sale_salesman,event.group_event_user')
        self.assertEqual(event.gig_order_id, order)
        self.env.invalidate_all()
        self.assertFalse(event.with_user(own_only).gig_order_id)
        self.assertFalse(event.with_user(own_only).gig_timeline_ids)
        Form(event.with_user(own_only))

    def test_an_ordinary_event_is_untouched(self):
        event = self.env['event.event'].create({
            'name': 'Open day', 'date_begin': fields.Datetime.now(), 'date_end': fields.Datetime.now()})
        with Form(event.with_user(self.performer)) as form:
            self.assertFalse(form.gig_order_id)
            form.name = 'Open day 2'
        self.assertEqual(event.name, 'Open day 2')
        Form(self.env['event.event'].with_user(self.performer))

    def test_an_appearance_keeps_the_gig_tabs(self):
        arch = self.env['event.event'].get_view(
            self.env.ref('event.view_event_form').id, 'form')['arch']
        pages = {p.get('name'): p.get('invisible') or '' for p in etree.fromstring(arch).xpath('//page')}
        self.assertNotIn('is_appearance', pages['gig'])
        self.assertNotIn('is_appearance', pages['gig_timeline'])
        self.assertIn('is_appearance', pages['tickets'])

    def test_promoting_a_private_event_drops_the_clients_name(self):
        order, event = self._private()
        order.gig_timeline_ids = [(0, 0, {'hour': 19, 'moment': 'Grand entrance'})]
        event.with_user(self.performer).action_promote_gig()
        self.assertEqual(order.gig_event_id, event)
        self.assertFalse(event.gig_private or event.website_published)
        self.assertNotIn('Maya', event.name)
        self.assertIn('Ledson Winery', event.name)
        self.assertEqual(event.gig_timeline_ids.moment, 'Grand entrance')
        event.website_published = True

    def test_promoting_keeps_what_was_typed(self):
        _order, event = self._private()
        event.write({'name': 'Harvest Party', 'description': '<p>Bring boots</p>', 'subtitle': 'All night'})
        event.action_promote_gig()
        self.assertEqual((event.name, event.subtitle), ('Harvest Party', 'All night'))
        self.assertIn('Bring boots', event.description)

    def test_the_event_follows_the_gig(self):
        order, event = self._private()
        order.write({'gig_date': self.day + timedelta(days=1), 'gig_start_hour': 20})
        self.assertEqual((event.date_begin, event.date_end), (order.gig_start, order.gig_end))
        # a festival: the event is longer than the set, and stays put
        event.date_end += timedelta(days=2)
        before = event.date_begin
        order.gig_start_hour = 21
        self.assertEqual(event.date_begin, before)
        self.assertFalse(event.gig_outside_event)
        order.gig_date = self.day - timedelta(days=3)
        self.assertTrue(event.gig_outside_event)

    def test_a_cancelled_gig_frees_the_date(self):
        order, event = self._private()
        order._action_cancel()
        self.assertEqual(event.kanban_state, 'cancel')
        self.assertFalse(self._gig(book=False).gig_has_conflict)
        order.action_draft()
        order.action_confirm()
        self.assertEqual(event.kanban_state, 'normal')

    def test_a_public_event_is_left_alone_when_its_gig_is_cancelled(self):
        order = self._gig()
        order.action_promote_gig()
        order._action_cancel()
        self.assertNotEqual(order.gig_event_id.kanban_state, 'cancel')

    def test_the_booked_order_wins(self):
        order, event = self._private()
        self._gig(book=False, gig_event_id=event.id)
        self.env.invalidate_all()
        self.assertEqual(event.gig_order_id, order)

    def test_booked_dates_links_the_event_once(self):
        order, event = self._private()
        self.env.flush_all()
        slot = self.env['gig.booking.slot'].search(
            ['|', ('order_id', '=', order.id), ('event_id', '=', event.id)])
        self.assertEqual((len(slot), slot.event_id, slot.kind), (1, event, 'gig'))

    def test_gig_sheet_prints_from_the_event(self):
        order, event = self._private()
        action = event.with_user(self.performer).action_print_gig_sheet()
        self.assertEqual(action['context']['active_ids'], order.ids)
