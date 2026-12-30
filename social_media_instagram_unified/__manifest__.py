# -*- coding: utf-8 -*-
{
    'name': 'Social Media Instagram: Unified Login',
    'version': '19.0.1.0.1',
    'category': 'Social Network',
    'summary': "Connect Instagram through Meta's Unified login, the only setup new Meta apps offer besides Facebook login",
    'author': 'Tiesa',
    'license': 'AGPL-3',
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['social_media_instagram'],
    'data': ['wizards/wizard_social_account.xml'],
    'installable': True,
    # Nobody with a new Meta app can connect without it.
    'auto_install': True,
    'external_dependencies': {'python': ['requests']},
    'excludes': ['social'],
}
