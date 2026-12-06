# -*- coding: utf-8 -*-
{
    'name': 'Calendar Sync from Your Sign-In',
    'version': '19.0.1.0.0',
    'category': 'Productivity/Calendar',
    'summary': "Each person's CalDAV calendar is set up and kept signed in from their mailbox sign-in",
    'description': """
Calendar Sync from Your Sign-In
===============================

For systems where the calendar server signs people in with their mailbox
login, the same one IMAP Authentication checks when they sign in to Odoo
(for example Radicale with IMAP sign-in).

* Staff set the calendar server once, on the IMAP Authentication server
  (Settings > Users > IMAP Authentication).
* The first time someone signs in to Odoo with their mailbox password,
  their calendar account is made for them, their calendar is found, and
  syncing starts. Nothing to type.
* When they change their mail password, the next Odoo sign-in (which needs
  the new one) updates the calendar too.
* Anyone can turn it off for themselves in Preferences.

The password is kept encrypted (see CalDAV Calendar Sync). Installs itself
when both CalDAV Calendar Sync and IMAP Authentication are installed.
""",
    'author': 'Tiesa',
    'license': 'LGPL-3',
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['caldav_calendar', 'auth_imap'],
    'data': [
        'data/ir_cron.xml',
        'views/res_company_imap_views.xml',
        'views/caldav_account_views.xml',
        'views/res_users_views.xml',
    ],
    'installable': True,
    'auto_install': True,
    'application': False,
}
