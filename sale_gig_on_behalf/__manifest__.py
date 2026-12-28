# -*- coding: utf-8 -*-
{
    'name': 'Gigs on Behalf of an Organization',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': "Run an event for another organization: hold their ticket money, take out costs and your fee, pay them the rest",
    'description': """
Gigs on Behalf of an Organization
=================================

Sometimes a gig is a whole event you run for someone else. Tick **Run on
Their Behalf** on the gig and the money that belongs to the organization is
kept apart from yours: ticket sales are held for them instead of counted as
your income, the bills you pay for them come out of that money, and Settle
Up takes your fee and drafts the payout. The organization follows it all,
in totals, from the customer portal.
""",
    'author': 'Meskis Works',
    'website': 'https://meskis.net',
    'license': 'LGPL-3',
    'support': 'sales@meskis.net',
    'depends': ['sale_gig_booking', 'event_sale', 'account'],
    'data': [
        'security/gig_settlement_security.xml',
        'security/ir.model.access.csv',
        'data/product_data.xml',
        'data/ir_cron.xml',
        'report/gig_settlement_report.xml',
        'views/gig_settlement_views.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
}
