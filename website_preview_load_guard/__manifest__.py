# -*- coding: utf-8 -*-
{
    'name': 'Website Preview Load Guard',
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'summary': "Stops an error when the Website app opens before its helper frame has loaded",
    'description': """
Website Preview Load Guard
==========================

The Website app shows the site in one frame and keeps a second, hidden frame
for smooth page changes. When the site is ready while the hidden frame is
still loading, Odoo 19 stops with "Cannot read properties of null (reading
'replaceChildren')", and the page can't be edited until it's reloaded.

This module gives the hidden frame the empty document Odoo expects. It does
nothing when the frame loaded in time, and can be removed once Odoo fixes it.
""",
    'author': 'Tiesa',
    'license': 'LGPL-3',
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['website'],
    'assets': {
        'web.assets_backend': [
            'website_preview_load_guard/static/src/website_builder_action_patch.js',
        ],
    },
    'installable': True,
    'auto_install': True,
    'application': False,
}
