{
    "name": "NetControl for Clubs",
    "version": "19.0.1.3.0",
    "category": "Association",
    "summary": "Members sign in to NetControl Online with their club account and "
               "sign up for net control from My Club, and net reports come here",
    "description": """
NetControl for Clubs
====================

Connects an amateur radio club's Odoo to NetControl Online, so members sign
in there with the account they already have here. A portal account is enough.

* **One sign-in** - NetControl sends the member here to sign in, and this
  Odoo tells it who they are: name, email, call sign and whether they're a
  current member. Passwords never leave Odoo, and any two-step sign-in set
  up here applies.
* **My Club** gets a button that opens NetControl, already signed in.
* **Net sign-ups** - My Club > Net sign-ups lists the club's upcoming nets.
  Members take or give up a net control date there or in NetControl, and it
  shows in both at once: NetControl keeps the only list.
* **Net reports** - finished nets come over from NetControl with their
  check-ins, matched to contacts by call sign. Club > Net Reports lists them,
  Reporting > Net Participation counts them by person and month, and a
  contact shows how often they checked in. Members read them in the portal,
  with their own check-ins; a setting decides who can.
* Set up under Settings > Amateur Radio Club, with a connection key that the
  club's NetControl admin enters on their side.
""",
    "author": "Tiesa",
    "license": "LGPL-3",
    "website": "https://github.com/LadyHwesta/odoo-addons",
    "depends": ["club_amateur_radio"],
    "data": [
        "security/ir.model.access.csv",
        "views/res_config_settings_views.xml",
        "views/portal_templates.xml",
        "views/club_net_report_views.xml",
        "data/ir_cron.xml",
    ],
    "installable": True,
    "application": False,
}
