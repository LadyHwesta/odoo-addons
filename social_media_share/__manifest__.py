# -*- coding: utf-8 -*-
{
    'name': 'Share on Social Media',
    'version': '19.0.1.5.0',
    'category': 'Social Network',
    'summary': 'A Share button that writes a post for each of your social media accounts',
    'author': 'Tiesa',
    'license': 'AGPL-3',
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['social_media_base', 'website'],
    'data': ['security/social_media_groups.xml', 'security/ir.model.access.csv', 'security/social_share_security.xml', 'wizards/social_share_views.xml', 'wizards/connect_account_views.xml', 'views/guide.xml', 'views/social_post_views.xml', 'views/social_account_views.xml', 'views/social_statistics_views.xml'],
    'assets': {'web.assets_backend': ['social_media_share/static/src/**/*']},
    'installable': True,
}
