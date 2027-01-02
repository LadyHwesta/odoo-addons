# -*- coding: utf-8 -*-
import re
from datetime import datetime, time, timedelta
from io import BytesIO

from lxml import html
from openpyxl import Workbook

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import HttpCase, tagged
from odoo.tools import file_open


@tagged('post_install', '-at_install')
class TestGigTimelineImport(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        client = cls.env['res.partner'].create({'name': 'Maya Example', 'email': 'maya.import@example.com'})
        cls.gig = cls.env['sale.order'].create({
            'partner_id': client.id, 'gig_date': fields.Date.today() + timedelta(days=30), 'state': 'sent',
            'gig_start_hour': 18.0, 'gig_end_hour': 1.0, 'venue_name': 'Example Hall'})

    def _excel(self, *sheets):
        book = Workbook()
        book.remove(book.active)
        for rows in sheets:
            sheet = book.create_sheet()
            for row in rows:
                sheet.append(row)
        stream = BytesIO()
        book.save(stream)
        return stream.getvalue()

    def _read(self, name, content):
        rows = self.gig._gig_read_timeline(self.gig._gig_sheets_from_file(name, content))
        return [(' '.join(r['time'].split()), r['moment'], r['note'], r['add']) for r in rows]

    def _paste(self, text):
        rows = self.gig._gig_read_timeline(self.gig._gig_sheets_from_text(text))
        return [(' '.join(r['time'].split()), r['moment']) for r in rows]

    def test_planner_excel(self):
        """A title, other sheets, its own column names, real Excel times."""
        content = self._excel(
            [['Vendor', 'Phone'], ['Florist', '555-0100']],
            [['Maya & Jordan'], [], ['#', 'Start', 'End', 'Activity', 'Who', 'Notes'],
             [1, time(18, 30), time(18, 45), 'Grand entrance', 'Everyone', 'September'],
             [2, datetime(2027, 1, 31, 19, 0), None, 'Dinner', None, None],
             [None, None, None, 'DANCING', None, None],
             [3, '9:15 pm', None, 'First dance', None, 'At Last'],
             [4, 0.0, None, 'Last song', None, None]])
        self.assertEqual(self._read('Run of show.xlsx', content), [
            ('6:30 PM', 'Grand entrance', 'Everyone · September', True), ('7:00 PM', 'Dinner', '', True),
            ('', 'DANCING', '', False), ('9:15 PM', 'First dance', 'At Last', True),
            ('12:00 AM', 'Last song', '', True)])

    def test_csv_without_headings(self):
        self.assertEqual(self._read('t.csv', 'Dinner;7:00\r\nCaf\xe9;8:30 PM\r\n'.encode('cp1252')),
                         [('7:00 PM', 'Dinner', '', True), ('8:30 PM', 'Caf\xe9', '', True)])
        self.assertEqual(self._read('t.csv', b'Time,Event,Details\n19:00:00,"Toasts, cake",Two\n'),
                         [('7:00 PM', 'Toasts, cake', 'Two', True)])

    def test_pasted(self):
        self.assertEqual(self._paste('Time\tWhat\n6:00 - 6:30 PM\tDoors\n7 PM to 8 PM\tDinner'),
                         [('6:00 PM', 'Doors'), ('7:00 PM', 'Dinner')])
        self.assertEqual(self._paste('6:30 PM Grand entrance\n7:00 - Dinner, then cake\n9pm: Dancing'),
                         [('6:30 PM', 'Grand entrance'), ('7:00 PM', 'Dinner, then cake'), ('9:00 PM', 'Dancing')])

    def test_example_file(self):
        with file_open('sale_gig_booking/static/files/timeline-example.csv', 'rb') as f:
            rows = self._read('timeline-example.csv', f.read())
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row[3] for row in rows))

    def test_what_it_cannot_read(self):
        for name, content in (('a.pdf', b'%PDF-1.4'), ('a.xlsx', b'PK not really'), ('a.xls', b'\xd0\xcf'),
                              ('a.xlsx', b'hello'), ('a.csv', b'Name,Phone\nSam,none\n'), ('a.csv', b''),
                              ('a.csv', b'x' * (2 * 1024 * 1024 + 1)), ('a.xlsx', self._excel([]))):
            with self.assertRaises(UserError):
                self._read(name, content)

    # ---- in the portal ----

    def _post(self, files=None, **data):
        page = self.url_open(self.gig.get_portal_url(suffix='/timeline')).text
        token = re.search(r'name="csrf_token" value="([^"]+)"', page)
        token = token or re.search(r'name="csrf_token" value="([^"]+)"', self.url_open('/web/login').text)
        data = {'csrf_token': token.group(1), 'access_token': self.gig.access_token, **data}
        return self.url_open(f'/my/orders/{self.gig.id}/timeline/import', data=data, files=files)

    def test_checked_before_it_is_added(self):
        Line = self.env['gig.timeline.line']
        mine = Line.create({'order_id': self.gig.id, 'hour': 19, 'moment': 'Dinner', 'added_by_client': True})
        ours = Line.create({'order_id': self.gig.id, 'hour': 17, 'moment': 'Sound check'})
        content = self._excel([['Time', 'Event'], ['7:00 PM', 'Dinner'], ['5:30', '<b>Toasts</b>']])
        page = self._post(files={'file': ('t.xlsx', content)}).text
        self.assertIn('Already on your timeline', page)
        self.assertIn('AM or PM', page)
        self.assertNotIn('<b>Toasts', page)
        self.assertEqual(self.gig.gig_timeline_ids, mine + ours)
        rows = {'time': ['7:00 PM', '5:30', ''], 'moment': ['Dinner', 'Toasts', 'Heading'], 'note': ['', '', '']}
        self.assertIn('need another look', self._post(step='save', add=['0', '1'], **rows).text)
        self.assertEqual(self.gig.gig_timeline_ids, mine + ours)
        rows['time'][1] = '5:30 PM'
        self._post(step='save', add=['0', '1'], replace='1', **rows)
        self.assertFalse(mine.exists())
        self.assertEqual(set(self.gig.gig_timeline_ids.mapped('moment')), {'Sound check', 'Dinner', 'Toasts'})

    def test_every_row_of_the_check_page_is_sent_back(self):
        page = html.fromstring(self._post(text='6:00 PM\tDoors\n7:00 PM\tDinner').text)
        sent = {name: page.xpath(f'//ul[@id="import_rows"]//input[@name="{name}"]/@value')
                for name in ('add', 'time', 'moment')}
        self.assertEqual(sent['add'], ['0', '1'])
        self._post(step='save', note=['', ''], **sent)
        self.assertEqual(self.gig.gig_timeline_ids.mapped('moment'), ['Doors', 'Dinner'])

    def test_limits_and_access(self):
        rows = {'time': ['7:00 PM'] * 61, 'moment': ['X'] * 61, 'note': [''] * 61}
        self.assertIn('holds 60 moments', self._post(step='save', add=[str(n) for n in range(61)], **rows).text)
        self.assertFalse(self.gig.gig_timeline_ids)
        one = {'step': 'save', 'add': ['0'], 'time': ['7:00 PM'], 'moment': ['X'], 'note': ['']}
        self._post(**one, access_token='wrong')
        self.assertFalse(self.gig.gig_timeline_ids)
        self.gig.gig_date = fields.Date.today() - timedelta(days=3)
        self._post(**one)
        self.assertFalse(self.gig.gig_timeline_ids)
        self.assertIn('Choose a file', self._again().text)

    def _again(self):
        self.gig.gig_date = fields.Date.today() + timedelta(days=30)
        return self._post(text='')
