# -*- coding: utf-8 -*-
{
    'name': 'Social Media Mastodon',
    'version': '19.0.1.0.0',
    'category': 'Social Network',
    'summary': 'Post to your account on any Mastodon server, now or on a schedule',
    'author': 'Tiesa',
    'license': 'AGPL-3',
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['social_media_base'],
    'data': ['data/social_media_data.xml', 'wizards/wizard_social_account.xml'],
    'installable': True,
    'external_dependencies': {'python': ['requests']},
    'excludes': ['social'],
}
