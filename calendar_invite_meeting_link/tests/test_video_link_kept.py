# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestVideoLinkKept(HttpCase):
    """The video link shown in the form is the one that's saved."""

    def _vals(self, **more):
        start = fields.Datetime.now() + timedelta(days=3)
        return {'name': 'Call', 'start': start, 'stop': start + timedelta(hours=1), **more}

    def _shown_link(self):
        return self.env['calendar.event'].get_discuss_videocall_location()

    def test_a_new_meeting_keeps_the_link(self):
        link = self._shown_link()
        event = self.env['calendar.event'].create(self._vals(videocall_location=link))
        self.assertEqual(event.videocall_location, link)
        self.assertEqual(event.access_token, link.rsplit('/', 1)[-1])
        self.assertNotEqual(self.url_open(f'/calendar/join_videocall/{event.access_token}').status_code, 404)

    def test_a_link_added_later_is_kept(self):
        event = self.env['calendar.event'].create(self._vals())
        link = self._shown_link()
        event.write({'videocall_location': link})
        self.assertEqual(event.videocall_location, link)
        self.assertEqual(event.access_token, link.rsplit('/', 1)[-1])
        event.write({'name': 'Call, renamed'})
        self.assertEqual(event.videocall_location, link)

    def test_two_meetings_never_share_a_link(self):
        link = self._shown_link()
        first = self.env['calendar.event'].create(self._vals(videocall_location=link))
        second = self.env['calendar.event'].create(self._vals(videocall_location=link))
        self.assertEqual(first.videocall_location, link)
        self.assertNotEqual(second.access_token, first.access_token)

    def test_two_made_at_once_never_share_a_link(self):
        link = self._shown_link()
        both = self.env['calendar.event'].create([self._vals(videocall_location=link) for _n in range(2)])
        self.assertEqual(len(set(both.mapped('access_token'))), 2)

    def test_other_links_are_left_alone(self):
        event = self.env['calendar.event'].create(self._vals(videocall_location='https://meet.example/abc'))
        self.assertEqual(event.videocall_location, 'https://meet.example/abc')

    def test_a_series_still_works(self):
        link = self._shown_link()
        event = self.env['calendar.event'].create(self._vals(
            videocall_location=link, recurrency=True, rrule_type='daily',
            interval=1, end_type='count', count=3))
        events = event.recurrence_id.calendar_event_ids
        self.assertEqual(len(events), 3)
        self.env.flush_all()  # Odoo makes the links when it saves
        self.env.invalidate_all()
        self.assertEqual(len(set(events.mapped('access_token'))), 3)
        self.assertEqual(event.videocall_location, link)
        for one in events:
            self.assertTrue(one.videocall_location.endswith(one.access_token))
