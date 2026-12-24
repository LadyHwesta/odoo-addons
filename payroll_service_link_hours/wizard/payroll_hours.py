# -*- coding: utf-8 -*-
import base64
import csv
import io
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PayrollHours(models.TransientModel):
    _name = 'payroll.hours'
    _description = 'Hours for Payroll'

    @api.model
    def _selection_source(self):
        sources = [('timesheet', _("Timesheets"))]
        if 'hr.attendance' in self.env:
            sources.append(('attendance', _("Attendances (clock-ins)")))
        return sources

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_from = fields.Date("From", required=True)
    date_to = fields.Date("To", required=True)
    source = fields.Selection('_selection_source', string="Hours From", required=True, default='timesheet')
    by_day = fields.Boolean("A Row for Each Day", default=True,
                            help="Your payroll service needs this to work out overtime.")
    file = fields.Binary(readonly=True, attachment=False)
    filename = fields.Char(readonly=True)

    @api.model
    def default_get(self, fields_list):
        """The last full two weeks, Sunday to Saturday."""
        values = super().default_get(fields_list)
        today = fields.Date.context_today(self)
        saturday = today - timedelta(days=(today.weekday() + 2) % 7 or 7)
        values.setdefault('date_to', saturday)
        values.setdefault('date_from', saturday - timedelta(days=13))
        return values

    def _hours(self):
        """{(employee, date): [worked, time off]}, with the user's own rights."""
        hours = defaultdict(lambda: [0.0, 0.0])
        if self.source == 'timesheet':
            lines = self.env['account.analytic.line'].search([
                ('company_id', '=', self.company_id.id), ('employee_id', '!=', False), ('project_id', '!=', False),
                ('date', '>=', self.date_from), ('date', '<=', self.date_to)])
            for line in lines:
                off = 'holiday_id' in line._fields and line.sudo().holiday_id
                hours[line.employee_id, line.date][1 if off else 0] += line.unit_amount
            return hours
        # A clock-in belongs to the day it was where the person works. A day's
        # margin on each side covers every time zone.
        attendances = self.env['hr.attendance'].search([
            ('employee_id.company_id', '=', self.company_id.id),
            ('check_in', '>=', datetime.combine(self.date_from - timedelta(days=1), time.min)),
            ('check_in', '<', datetime.combine(self.date_to + timedelta(days=2), time.min))])
        still_in = self.env['hr.employee']
        for attendance in attendances:
            zone = pytz.timezone(attendance.employee_id.sudo().tz or self.env.user.tz or 'UTC')
            day = pytz.utc.localize(attendance.check_in).astimezone(zone).date()
            if not self.date_from <= day <= self.date_to:
                continue
            if not attendance.check_out:
                still_in |= attendance.employee_id
            hours[attendance.employee_id, day][0] += attendance.worked_hours
        if still_in:
            raise UserError(_("Not clocked out yet: %s. Fix that first, or their hours would be missing.",
                              ', '.join(still_in.mapped('name'))))
        return hours

    def action_make_file(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_("The From date is after the To date."))
        hours = self._hours()
        if not hours:
            raise UserError(_("Nobody has hours in this period."))
        rows = defaultdict(lambda: [0.0, 0.0])
        for (employee, day), (worked, off) in hours.items():
            row = rows[employee, day if self.by_day else False]
            row[0] += worked
            row[1] += off
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Employee', 'First Name', 'Last Name', 'Work Email']
                        + (['Date'] if self.by_day else ['Period Start', 'Period End'])
                        + ['Hours Worked', 'Time Off Hours'])
        for (employee, day), (worked, off) in sorted(
                rows.items(), key=lambda item: (item[0][0].name or '', item[0][0].id, item[0][1] or self.date_from)):
            first, _space, last = (employee.name or '').strip().rpartition(' ')
            writer.writerow([self._plain(text) for text in (employee.name, first or last, last if first else '', employee.work_email)]
                            + ([day] if self.by_day else [self.date_from, self.date_to])
                            + [f'{worked:.2f}', f'{off:.2f}'])
        self.write({
            'file': base64.b64encode(output.getvalue().encode('utf-8-sig')),
            'filename': f'hours-{self.date_from}-to-{self.date_to}.csv',
        })
        return {
            'type': 'ir.actions.act_window', 'name': _("Hours for Payroll"), 'res_model': self._name,
            'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }

    @staticmethod
    def _plain(text):
        """Text a spreadsheet won't run as a formula."""
        text = text or ''
        return f"'{text}" if text[:1] in ('=', '+', '-', '@') else text
