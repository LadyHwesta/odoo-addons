# -*- coding: utf-8 -*-
{
    'name': 'Meeting Link in Calendar Invitations',
    'version': '19.0.1.0.0',
    'category': 'Productivity/Calendar',
    'summary': 'The video meeting link goes into the calendar file attached to invitations',
    'description': """
Meeting Link in Calendar Invitations
====================================

Odoo's invitation email has a Join button for the meeting's video call, but
the calendar file attached to it (the one an attendee adds to their own
calendar) leaves the link out. With this module it carries the link too:

* in the event's link field, which calendar apps show as a link, and
* as a "Join the video meeting: ..." line at the end of the notes, for the
  apps that don't show the link field.

Installs itself wherever Calendar is installed. Google and Outlook calendar
sync already send the link their own way, so they're left as they are.
""",
    'author': 'Meskis Works',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'support': 'sales@meskis.net',
    'license': 'LGPL-3',
    'depends': ['calendar'],
    'auto_install': True,
    'installable': True,
}
