# -*- coding: utf-8 -*-
{
    'name': 'Mark as Spam',
    'version': '19.0.1.0.0',
    'category': 'Productivity/Discuss',
    'summary': "Mark a lead or ticket as spam: its email moves to the mailbox's Spam folder and the sender is blocked",
    'description': """
Mark as Spam
============

Mark as Spam on a lead, a Helpdesk ticket or any other record that receives
email: the email that created it is moved to the Spam folder of the mailbox
Odoo fetched it from (so a mail server that learns from what people move,
learns from it), the sender is blocked from creating anything new, and the
record is archived (a lead is marked Lost, reason Spam). Not Spam undoes all
three. Replies to your own emails and mail from your own domains are never
moved, so the spam filter never learns your own wording. See ``README.md``.
""",
    'author': 'Tiesa',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'support': 'sales@meskis.net',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'depends': ['mail', 'base_setup'],
    'data': [
        'security/ir.model.access.csv',
        'views/mail_spam_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
}
