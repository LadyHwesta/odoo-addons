# -*- coding: utf-8 -*-
{
    'name': 'Social Media: Shared Meta App and Views',
    'version': '19.0.1.0.0',
    'category': 'Social Network',
    'summary': "Connect Facebook and Instagram through your provider's Meta app, and count how often posts are seen",
    'author': 'Tiesa',
    'license': 'AGPL-3',
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['social_media_share', 'social_media_facebook', 'social_media_instagram_unified'],
    'data': [
        'wizards/wizard_social_account_views.xml',
        'views/res_config_settings_views.xml',
        'views/social_statistics_views.xml',
        'views/guide.xml',
    ],
    'installable': True,
    'auto_install': True,
}
