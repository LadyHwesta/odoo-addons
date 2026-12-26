# -*- coding: utf-8 -*-
import importlib.util
from datetime import timedelta
from unittest.mock import MagicMock

from odoo import fields
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path

from ..models.caldav_service import CalDAVClient, CalDAVSyncTokenInvalidError, canonical_href

BASE = 'https://dav.example/me%40example.com/cal/'
# What a phone puts at the top of every event it saves.
TIMEZONE = (
    'BEGIN:VTIMEZONE\r\nTZID:America/Los_Angeles\r\n'
    'BEGIN:DAYLIGHT\r\nDTSTART:20070311T020000\r\nRRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU\r\n'
    'TZNAME:PDT\r\nTZOFFSETFROM:-0800\r\nTZOFFSETTO:-0700\r\nEND:DAYLIGHT\r\n'
    'BEGIN:STANDARD\r\nDTSTART:20071104T020000\r\nRRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU\r\n'
    'TZNAME:PST\r\nTZOFFSETFROM:-0700\r\nTZOFFSETTO:-0800\r\nEND:STANDARD\r\nEND:VTIMEZONE\r\n')


class FakeServer:
    """A calendar server that lists addresses its own way ("%40" for "@")."""

    def __init__(self):
        self.files, self.version, self.dead_token, self.fetched = {}, 0, False, 0

    def client(self):
        client = CalDAVClient(BASE, 'me', 'pw')
        client.put_event = self.put_event
        client.sync_collection = self.sync_collection
        client.multiget = self.multiget
        client.list_all_events = lambda: [
            {'href': href, 'etag': etag} for href, (etag, _ics) in self.files.items()]
        client.get_ctag = lambda: 'ctag'
        return client

    def put_event(self, href_or_uid, ics, etag=None, create=False):
        real = CalDAVClient(BASE, 'me', 'pw')
        real._request = MagicMock(return_value=MagicMock(headers={}))
        url, _etag = real.put_event(href_or_uid, ics, etag=etag, create=create)
        self.save(url, ics)
        return url, self.files[url.replace('@', '%40')][0]

    def save(self, url, ics):
        self.version += 1
        self.files[url.replace('@', '%40')] = (f'"{self.version}"', ics)

    def sync_collection(self, token=None):
        if token and self.dead_token:
            raise CalDAVSyncTokenInvalidError('gone')
        since = int(token or 0)
        return ([{'href': href, 'etag': etag, 'deleted': False}
                 for href, (etag, _ics) in self.files.items() if int(etag.strip('"')) > since],
                str(self.version))

    def multiget(self, hrefs):
        self.fetched += len(hrefs)
        return [{'href': h, 'etag': self.files[h][0], 'ics': self.files[h][1]} for h in hrefs]


@tagged('post_install', '-at_install')
class TestSyncAgain(TransactionCase):
    """Syncing over and over changes nothing (all found live 2026-12-26)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account = cls.env['caldav.account'].create({
            'user_id': cls.env.uid, 'name': 'Mine', 'url': BASE})
        cls.start = (fields.Datetime.now() + timedelta(days=20)).replace(minute=0, second=0, microsecond=0)

    def setUp(self):
        super().setUp()
        self.server = FakeServer()
        self.patch(type(self.account), '_caldav_get_client', lambda _self: self.server.client())

    def _phone_event(self, rule='', uid='walk@phone', start=None):
        start = start or self.start
        self.server.save(f'{BASE}{uid}.ics', (
            f'BEGIN:VCALENDAR\r\nVERSION:2.0\r\n{TIMEZONE}BEGIN:VEVENT\r\nUID:{uid}\r\nSUMMARY:Walk\r\n'
            f'DTSTART;TZID=America/Los_Angeles:{start:%Y%m%dT%H%M%S}\r\n'
            f'DTEND;TZID=America/Los_Angeles:{start + timedelta(hours=1):%Y%m%dT%H%M%S}\r\n'
            f'{rule}END:VEVENT\r\nEND:VCALENDAR\r\n'))

    def _walks(self):
        return self.env['calendar.event'].search([('name', '=', 'Walk')])

    def test_the_clock_change_rule_isnt_the_events(self):
        self._phone_event()
        self.account._caldav_sync()
        self.assertEqual(len(self._walks()), 1)
        self.assertFalse(self._walks().recurrence_id)

    def test_a_real_series_is_made_once(self):
        self._phone_event('RRULE:FREQ=WEEKLY;COUNT=4\r\n')
        for _n in range(3):
            self.account._caldav_sync()
            self._phone_event('RRULE:FREQ=WEEKLY;COUNT=4\r\n')  # saved again on the phone
        self.assertEqual(len(self._walks()), 4)
        self.assertEqual(len(self._walks().recurrence_id), 1)

    def test_an_event_off_its_own_rule_doesnt_pile_up(self):
        other_day = ('MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU')[(self.start.weekday() + 3) % 7]
        for _n in range(3):
            self._phone_event(f'RRULE:FREQ=WEEKLY;BYDAY={other_day};COUNT=4\r\n')
            self.account._caldav_sync()
        self.assertEqual(len(self._walks()), 1)

    def test_a_dead_token_is_replaced(self):
        self._phone_event()
        self.account._caldav_sync()
        self.account.sync_token = '999'
        self.server.dead_token = True
        self.account._caldav_sync()
        self.assertEqual(self.account.sync_token, str(self.server.version))

    def test_a_full_sync_fetches_only_whats_changed(self):
        self._phone_event()
        self.account._caldav_sync()
        self.server.dead_token, self.server.fetched = True, 0
        self.account._caldav_sync()
        self.assertEqual(self.server.fetched, 0)

    def test_events_deleted_while_the_token_was_dead_go(self):
        self._phone_event()
        self.account._caldav_sync()
        self.server.files.clear()
        self.server.dead_token = True
        self.account._caldav_sync()
        self.assertFalse(self._walks())

    def test_a_meeting_made_in_odoo_keeps_its_video_link(self):
        event = self.env['calendar.event'].create({
            'name': 'Video call', 'start': self.start, 'stop': self.start + timedelta(hours=1),
            'caldav_account_id': self.account.id})
        event.set_discuss_videocall_location()
        link = event.videocall_location
        self.account.sync_token = 'old'
        self.server.dead_token = True
        for _n in range(2):
            self.account._caldav_sync()
        self.assertTrue(event.exists(), "the sync deleted it and made it again")
        self.assertEqual(event.videocall_location, link)
        self.assertEqual(self.env['calendar.event'].search_count([('name', '=', 'Video call')]), 1)

    def _meeting_with(self, *partners):
        """Made in Odoo, sent to the server, then saved again on the phone."""
        me = self.env.user.partner_id
        me.email = 'me@example.com'
        event = self.env['calendar.event'].create({
            'name': 'Meeting', 'start': self.start, 'stop': self.start + timedelta(hours=1),
            'partner_ids': [(6, 0, (me | self.env['res.partner'].union(*partners)).ids)],
            'caldav_account_id': self.account.id})
        self.account._caldav_sync()
        self._saved_again(event)
        return event

    def _saved_again(self, event, change=lambda ics: ics):
        self.server.save(event.caldav_href, change(self.server.files[event.caldav_href][1]))
        self.account._caldav_sync()

    def test_a_guest_without_email_stays(self):
        guest = self.env['res.partner'].create({'name': 'No Email', 'phone': '707-802-1234'})
        event = self._meeting_with(guest)
        self.assertIn(guest, event.partner_ids)
        self.assertIn(guest, event.attendee_ids.partner_id)
        self._saved_again(event)
        self.assertIn(guest, event.partner_ids)

    def test_the_contact_that_was_picked_stays(self):
        """Not another one with the same address."""
        others = self.env['res.partner'].create(
            [{'name': 'AAA Company', 'email': 'shared@example.com'},
             {'name': 'ZZZ Person', 'email': 'Shared@example.com'}])
        for picked in others:
            self.assertEqual(
                self._meeting_with(picked).partner_ids - self.env.user.partner_id, picked)

    def test_a_guest_taken_off_on_the_phone_goes(self):
        guest = self.env['res.partner'].create({'name': 'Guest', 'email': 'guest@example.com'})
        event = self._meeting_with(guest)
        self.assertIn(guest, event.partner_ids)
        self._saved_again(event, lambda ics: '\r\n'.join(
            line for line in ics.replace('\r\n ', '').split('\r\n') if 'guest@example.com' not in line))
        self.assertNotIn(guest, event.partner_ids)

    def test_one_address_however_its_written(self):
        self.assertEqual(canonical_href('https://dav.example/me@x.org/a b@c.ics'),
                         'https://dav.example/me%40x.org/a%20b%40c.ics')
        self.assertEqual(canonical_href(f'{BASE}a%2Fb%40c.ics'), f'{BASE}a%2Fb%40c.ics')

    def test_clean_up_removes_only_the_copies(self):
        Event = self.env['calendar.event'].with_context(caldav_no_sync=True)
        guest = self.env['res.partner'].create({'name': 'Guest', 'email': 'guest@example.com'})
        real = Event.create({'name': 'Walk', 'start': self.start, 'stop': self.start,
                             'partner_ids': [(6, 0, guest.ids)],
                             'caldav_uid': 'walk@phone', 'caldav_href': f'{BASE}walk@phone.ics'})
        mine = Event.create({
            'name': 'Mine', 'start': self.start, 'stop': self.start, 'recurrency': True,
            'rrule_type': 'yearly', 'interval': 1, 'end_type': 'count', 'count': 3})
        real._apply_recurrence_values({'rrule': 'FREQ=YEARLY;BYMONTH=11;BYDAY=1SU'})
        self.assertGreater(len(self._walks()), 100)
        self.assertFalse(real.recurrence_id)
        self.env.flush_all()

        path = file_path('caldav_calendar/migrations/19.0.2.8.0/post-migrate.py')
        spec = importlib.util.spec_from_file_location('caldav_clean_up', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, '19.0.2.7.0')
        self.env.invalidate_all()

        self.assertEqual(self._walks(), real)
        self.assertEqual(real.caldav_href, f'{BASE}walk%40phone.ics')
        self.assertEqual(real.partner_ids, guest)
        self.assertEqual(real.attendee_ids.partner_id, guest)
        self.assertEqual(len(mine.recurrence_id.calendar_event_ids), 3)
        self.env.cr.execute("SELECT count(*) FROM pg_constraint WHERE confrelid = 'calendar_event'::regclass")
        self.assertGreater(self.env.cr.fetchone()[0], 5)
