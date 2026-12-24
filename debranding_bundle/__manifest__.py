# -*- coding: utf-8 -*-
{
    'name': 'Debranding Bundle',
    'version': '19.0.1.3.0',
    'category': 'Hidden/Tools',
    'summary': "One install for OCA's debranding: no Odoo online links, upsells or branding in emails and the portal",
    'description': """
Debranding Bundle
=================

Installs OCA's server-brand debranding modules together, so customers never
mistake the provider of their Odoo for Odoo S.A.: no Odoo online account
links, no Enterprise upsells in Settings, no "Powered by Odoo" in emails or
the portal. The background account Odoo calls OdooBot is named after the
company ("<Company> Bot", with the company's catch-all email address and
no Odoo picture), unless someone named it already. The periodic digest
email drops its "download the Odoo app" banner, and the default digest is
called "Your Periodic Digest" instead of "Your Odoo Periodic Digest". Links to
video calls and chats show the company's name and logo when they're sent in
a text message, instead of Odoo's. Two companion modules add the Sales portal and Website ones
automatically whenever Sales or Website is installed, now or later.
""",
    'author': 'Meskis Works',
    'website': 'https://meskis.net',
    'license': 'LGPL-3',
    'depends': ['mail', 'digest', 'disable_odoo_online', 'remove_odoo_enterprise', 'mail_debranding', 'portal_debranding'],
    'data': [
        'views/digest_templates.xml',
        'views/discuss_public_templates.xml',
        'views/res_company_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
}
