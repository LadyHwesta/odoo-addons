# -*- coding: utf-8 -*-
{
    'name': 'Amateur Radio Club Pack',
    'version': '19.0.2.0.0',
    'category': 'Association',
    'summary': 'Add-on for Club Management: call signs, FCC licences with '
               'autofill from the FCC ULS (via callook.info), ARRL and '
               'evacuation zones',
    'description': """
Amateur Radio Club Pack
=======================

The amateur radio add-on for **Club Management** (`club_membership`).
Adds an **Amateur Radio** section to every contact:

* Call sign, FCC Registration Number (FRN), operator class, licence grant
  and **expiry** dates, Maidenhead grid square, licence type (individual /
  club / ...), and for a club station licence its trustee.
* An **ARRL member** flag.

**Look up call sign** on the contact form fills all of the above - and the
name and mailing address when they're still blank - straight from the FCC
Universal Licensing System, using the free `callook.info` JSON API (US
amateur licences; call-sign data is public record). No API key.

A nightly cron re-checks every member's licence, refreshes the expiry date,
and raises a To-Do activity for licences expiring within a configurable
window (default 60 days). The lookup can be turned off entirely in
Settings.

**Evacuation zones**: a zone (name, code, coordinator) on each member's
Membership page, managed under Club > Configuration, for net check-ins and
roster call-downs.

In the Club app it adds call sign, licence class and expiry, evacuation
zone and ARRL columns and filters to the **Member Roster** (on screen and
printed, grouped by zone), and a licence card (with "Renew soon") and the
member's zone to the **My Club** portal page.

Only `requests` (bundled with Odoo) is required.
""",
    'author': 'Tiesa',
    'license': 'LGPL-3',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['contacts', 'mail', 'club_membership'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
        'views/club_evacuation_zone_views.xml',
        'views/club_views.xml',
        'views/res_partner_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
