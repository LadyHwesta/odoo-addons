# -*- coding: utf-8 -*-
{
    'name': 'Gigs on Behalf: Performer and Staff Bills',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': "Performers and staff you book for someone else's event are paid out of their money",
    'description': """
When an event is run for another organization, the bills Event Performer
Payouts makes for its performers and staff come out of the organization's
money. Turn it off on a gig's settlement when your fee covers them.
""",
    'author': 'Meskis Works',
    'website': 'https://meskis.net',
    'license': 'LGPL-3',
    'support': 'sales@meskis.net',
    'depends': ['sale_gig_on_behalf', 'event_performer_payout'],
    'data': ['views/gig_settlement_views.xml'],
    'auto_install': True,
    'installable': True,
}
