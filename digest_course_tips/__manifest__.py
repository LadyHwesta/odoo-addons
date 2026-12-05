# -*- coding: utf-8 -*-
{
    'name': 'Digest Tips from Your Courses',
    'version': '19.0.1.0.0',
    'category': 'Productivity',
    'summary': "The periodic digest's tips come from your own eLearning courses, not Odoo's",
    'description': """
Digest Tips from Your Courses
=============================

The periodic digest email ends with a tip. Odoo's own tips are about
features a company may not use, and link to odoo.com. With this module the
tips come from the company's own system instead:

* **Tips the company writes** (Settings > Technical > Digest Tips) come first.
* **Then a lesson from the reader's own training:** an article lesson from
  an eLearning course they're enrolled in, with its opening lines and a link
  to read it. Each lesson is sent to each person once, in course order; when
  they've had them all, it starts again.
* **Odoo's stock tips are left out.**
""",
    'author': 'Meskis Works',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'license': 'LGPL-3',
    'depends': ['digest', 'website_slides'],
    'installable': True,
}
