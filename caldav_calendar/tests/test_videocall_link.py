# -*- coding: utf-8 -*-
from datetime import timedelta

import vobject

from odoo import fields
from odoo.tests import TransactionCase, tagged

LINK = 'https://meet.example/abc-123'


@tagged('post_install', '-at_install')
class TestVideocallLink(TransactionCase):
    """The video meeting link reaches the calendar app, and doesn't come
    back into the Odoo description when the event is synced back."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        start = fields.Datetime.now() + timedelta(days=5)
        cls.event = cls.env['calendar.event'].create({
            'name': 'Planning call', 'start': start, 'stop': start + timedelta(hours=1),
            'description': '<p>Agenda: launch</p>', 'videocall_location': LINK,
        })

    def _vevent(self, event):
        return vobject.readOne(event._caldav_build_ics()).vevent

    def test_link_is_in_the_calendar_event(self):
        vevent = self._vevent(self.event)
        self.assertEqual(vevent.url.value, LINK)
        self.assertIn('Agenda: launch', vevent.description.value)
        self.assertTrue(vevent.description.value.rstrip().endswith(LINK))

    def test_link_alone_when_there_is_no_description(self):
        self.event.description = False
        vevent = self._vevent(self.event)
        self.assertTrue(vevent.description.value.endswith(LINK))
        self.assertNotIn('\n', vevent.description.value)

    def test_link_does_not_come_back_into_the_description(self):
        vals, _emails = self.env['calendar.event']._caldav_vevent_to_vals(self._vevent(self.event))
        self.assertIn('Agenda: launch', vals['description'])
        self.assertNotIn(LINK, vals['description'])

    def test_link_only_comes_back_as_no_description(self):
        self.event.description = False
        vals, _emails = self.env['calendar.event']._caldav_vevent_to_vals(self._vevent(self.event))
        self.assertFalse(vals['description'])

    def test_other_links_in_the_notes_are_kept(self):
        text = 'Slides: https://slides.example/1'
        self.assertEqual(
            self.env['calendar.event']._caldav_strip_videocall_line(text, LINK), text)

    def test_adding_a_link_sends_the_event_again(self):
        self.event.with_context(caldav_no_sync=True).need_caldav_sync = False
        self.event.videocall_location = 'https://meet.example/new'
        self.assertTrue(self.event.need_caldav_sync)
