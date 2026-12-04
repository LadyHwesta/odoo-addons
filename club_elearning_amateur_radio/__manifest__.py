# -*- coding: utf-8 -*-
{
    "name": "eLearning: Amateur Radio Club Pack",
    "version": "19.0.1.3.0",
    "category": "Website/eLearning",
    "summary": "eLearning course: FCC call-sign lookup, licence expiry tracking and evacuation zones",
    "description": """
eLearning: Amateur Radio Club Pack
==================================

A short, self-contained eLearning course (Odoo's *eLearning* app) for
whoever keeps member licence records current - looking up a call sign
from the FCC (callook.info), what a lookup fills in versus leaves alone,
the daily expiry-warning sweep and its settings, evacuation zones, and
what the pack adds to the Club app's roster and member portal. Install
this module
and the course appears in eLearning already built.

Only depends on ``club_amateur_radio``.
""",
    "author": "Tiesa",
    "license": "LGPL-3",
    "website": "https://github.com/LadyHwesta/odoo-addons",
    "depends": ["website_slides", "club_elearning_theme", "club_amateur_radio"],
    "data": [
        "data/slide_channel_data.xml",
    ],
    "application": False,
}
