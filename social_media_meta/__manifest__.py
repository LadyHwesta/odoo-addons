# -*- coding: utf-8 -*-
{
    'name': 'Social Media: Shared Meta App, Views and Comments',
    'version': '19.0.1.1.0',
    'category': 'Social Network',
    'summary': "Connect Facebook and Instagram through your provider's Meta app, count how often posts are seen, and answer comments",
    'author': 'Tiesa',
    'license': 'AGPL-3',
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['social_media_share', 'social_media_facebook', 'social_media_instagram_unified'],
    'data': [
        'wizards/wizard_social_account_views.xml',
        'views/res_config_settings_views.xml',
        'views/social_statistics_views.xml',
        'views/social_comments_views.xml',
        'views/guide.xml',
    ],
    'assets': {'web.assets_backend': ['social_media_meta/static/src/**/*']},
    'installable': True,
    'auto_install': True,
}
