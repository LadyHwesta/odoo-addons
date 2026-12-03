# -*- coding: utf-8 -*-
{
    'name': 'Payment Failed Notice',
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'summary': "A declined Apple Pay, Google Pay or card payment says so on the checkout page, "
               "instead of leaving the customer guessing",
    'author': 'Tiesa',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'support': 'sales@meskis.net',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['website_sale', 'payment'],
    'data': ['views/templates.xml'],
    'assets': {
        'web.assets_frontend': [
            'website_sale_payment_failed_notice/static/src/interactions/express_checkout.js',
        ],
    },
    'installable': True,
}
