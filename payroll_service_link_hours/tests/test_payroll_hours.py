# -*- coding: utf-8 -*-
import base64
import csv
import io
from datetime import datetime

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPayrollHours(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ada, cls.lou = cls.env['hr.employee'].create([
            {'name': 'Ada May Bear', 'work_email': 'ada@bakery.example', 'tz': 'America/Los_Angeles'},
            {'name': '=Lou', 'tz': 'America/Los_Angeles'}])
        cls.project = cls.env['project.project'].create({'name': 'Baking', 'allow_timesheets': True})
        for employee, date, hours in ((cls.ada, '2031-03-03', 8), (cls.ada, '2031-03-03', 2.5),
                                      (cls.ada, '2031-03-04', 4), (cls.lou, '2031-03-04', 1), (cls.ada, '2031-03-20', 9)):
            cls.env['account.analytic.line'].create({
                'name': 'Work', 'project_id': cls.project.id, 'employee_id': employee.id, 'date': date, 'unit_amount': hours})

    def _rows(self, **values):
        wizard = self.env['payroll.hours'].create({'date_from': '2031-03-02', 'date_to': '2031-03-15', **values})
        wizard.action_make_file()
        text = base64.b64decode(wizard.file).decode('utf-8-sig')
        return list(csv.DictReader(io.StringIO(text)))

    def test_each_day(self):
        rows = [row for row in self._rows() if row['Employee'] == 'Ada May Bear']
        self.assertEqual([(r['Date'], r['Hours Worked']) for r in rows], [('2031-03-03', '10.50'), ('2031-03-04', '4.00')])
        self.assertEqual((rows[0]['First Name'], rows[0]['Last Name']), ('Ada May', 'Bear'))

    def test_each_person_and_no_formulas(self):
        rows = {row['Employee']: row for row in self._rows(by_day=False)}
        self.assertEqual(rows['Ada May Bear']['Hours Worked'], '14.50')
        self.assertIn("'=Lou", rows)

    def test_empty_and_backwards(self):
        with self.assertRaises(UserError):
            self._rows(date_from='2041-01-01', date_to='2041-01-02')
        with self.assertRaises(UserError):
            self._rows(date_to='2031-01-01')

    def test_default_period_is_two_weeks_to_a_saturday(self):
        wizard = self.env['payroll.hours'].create({})
        self.assertEqual(wizard.date_to.weekday(), 5)
        self.assertEqual((wizard.date_to - wizard.date_from).days, 13)

    def test_clock_ins_count_on_the_local_day(self):
        if 'hr.attendance' not in self.env:
            self.skipTest("Attendances isn't installed")
        attendance = self.env['hr.attendance'].create({
            'employee_id': self.ada.id, 'check_in': datetime(2031, 3, 16, 2, 0), 'check_out': datetime(2031, 3, 16, 5, 0)})
        rows = self._rows(source='attendance')  # 6 to 9 PM on the 15th in California
        self.assertEqual([(r['Date'], r['Hours Worked']) for r in rows], [('2031-03-15', '3.00')])
        attendance.check_out = False
        with self.assertRaisesRegex(UserError, 'Not clocked out'):
            self._rows(source='attendance')
