# -*- coding: utf-8 -*-
{
    'name': 'Payroll Service Link',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': "Bring each payroll from your payroll service into the books",
    'description': """
Payroll Service Link
====================

For organizations that run payroll with an outside service (Gusto, QuickBooks
Payroll, ADP and others). Upload the file the service gives for a payroll, and
it becomes one draft journal entry with the wages, taxes and take-home pay in
the right accounts. The accounts are chosen once and remembered.

It doesn't calculate pay or taxes, and doesn't file anything. Only totals are
kept: no names, no individual pay, and not the file itself.
""",
    'author': 'Meskis Works',
    'website': 'https://meskis.net',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'security/ir.model.access.csv',
        'security/rules.xml',
        'wizard/payroll_import_views.xml',
        'views/payroll_service_views.xml',
    ],
    'installable': True,
}
