# -*- coding: utf-8 -*-
{
    'name': 'Payroll Service Link: Hours',
    'version': '19.0.1.0.0',
    'category': 'Services/Timesheets',
    'summary': "Everyone's hours for a pay period, as a file for your payroll service",
    'description': """
Payroll Service Link: Hours
===========================

Timesheets > Reporting > Hours for Payroll: a CSV with each person's hours
for the pay period, from timesheets or, with the Attendances app, from
clock-ins. It gives hours only: overtime is for the payroll service to work
out, so choose a row for each day when anyone may have worked overtime.
""",
    'author': 'Meskis Works',
    'website': 'https://meskis.net',
    'license': 'LGPL-3',
    'depends': ['payroll_service_link', 'hr_timesheet'],
    'data': ['security/ir.model.access.csv', 'wizard/payroll_hours_views.xml'],
    'auto_install': True,
    'installable': True,
}
