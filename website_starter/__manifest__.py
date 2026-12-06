# -*- coding: utf-8 -*-
{
    'name': 'Website Starter',
    'version': '19.0.1.0.0',
    'category': 'Website',
    'summary': 'One Website Setup screen: brand colours, fonts, live company facts, '
               'starter pages and a menu built from your installed apps',
    'description': """
Website Starter
===============

A new website in one screen (Website > Configuration > Website Setup):

* **Branding:** logo, favicon, a colour palette (or your own two colours) and
  a font pair. Written into the same settings the website editor uses, so
  everything can still be fine-tuned in the editor afterwards.
* **Live company facts:** name, address, phone, email, opening hours, a
  directions link and social links in the footer, on Contact Us and on the
  home page come straight from the company record. Change them in the
  backend and the website follows.
* **Starter pages:** a home page and a Contact Us page. A page someone has
  edited in the website editor is never overwritten.
* **A menu from your installed apps:** Home, the suite's own pages, Shop,
  Events, Blog and Courses (only when there's something public to show)
  and Contact Us. Rebuilding it never touches menu items you added.
* Odoo's website configurator (which fetches text and images from odoo.com)
  is switched off.

Suites add their own pages and menu entries (see practice_website).
""",
    'author': 'Meskis Works',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'license': 'LGPL-3',
    'depends': ['website', 'resource'],
    'data': [
        'views/website_starter_templates.xml',
        'views/website_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'website_starter/static/src/scss/website_starter.scss',
        ],
    },
    'post_init_hook': '_post_init_hook',
    'installable': True,
}
