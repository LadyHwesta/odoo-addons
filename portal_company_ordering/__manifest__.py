# -*- coding: utf-8 -*-
{
    'name': 'Portal: Who Can Order for a Company',
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'summary': "Choose which of a company's portal contacts can order and change "
               "services; company administrators manage it themselves",
    'description': """
Portal: Who Can Order for a Company
===================================

Every portal contact of a customer company can see the company's orders,
invoices and services, but only the ones ticked **Can Order and Change
Services** can buy, accept and pay quotes, or change what the company has.

* **Company administrators** (a tick on the contact) manage their
  colleagues' ticks themselves, from **My Team** in the portal.
* **New portal contacts start without it.**
* **Nobody is locked out at the start:** until someone at a company is
  ticked, any of its contacts can order, and the first one who does is
  ticked and made the company's administrator.
* **Enforced on the server,** not just by hiding buttons: checkout, paying
  for a cart or a quote, and signing a quote all refuse a contact without
  the tick. Other modules use ``res.users._portal_can_order()`` for their own
  portal actions.

People without a company (individual customers) always order for
themselves. Staff are never limited.
""",
    'author': 'Meskis Works',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'license': 'LGPL-3',
    'depends': ['website_sale', 'portal'],
    'data': [
        'views/res_partner_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
}
