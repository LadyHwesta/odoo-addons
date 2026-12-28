# -*- coding: utf-8 -*-
{
    'name': 'Gigs on Behalf: Door Sales',
    'version': '19.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': "Sell another organization's tickets at the door: cards through you, cash kept by them, with a cash report",
    'description': """
Gigs on Behalf: Door Sales
==========================

A register of its own for an event you run for another organization. Card
sales are held for them until you settle up. Cash goes into their own cash
drawer: the sale is recorded with change and a receipt as usual, but the
money never enters your cash, bank or income. The Cash Received report
tells them what should be in the drawer.
""",
    'author': 'Meskis Works',
    'website': 'https://meskis.net',
    'license': 'LGPL-3',
    'support': 'sales@meskis.net',
    'depends': ['sale_gig_on_behalf', 'pos_event'],
    'data': [
        'report/cash_received_report.xml',
        'views/gig_settlement_views.xml',
        'views/pos_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': ['sale_gig_on_behalf_pos/static/src/**/*'],
        'web.assets_tests': ['sale_gig_on_behalf_pos/static/tests/tours/**/*'],
    },
    'auto_install': True,
    'installable': True,
}
