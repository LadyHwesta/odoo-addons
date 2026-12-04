# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api
from odoo.tools import convert_file


def migrate(cr, version):
    """The course now covers evacuation zones and the Club app's roster and
    portal (moved here from the membership course). Course data is
    noupdate: reload it so installed courses get the new lessons."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    convert_file(
        env, "club_elearning_amateur_radio", "data/slide_channel_data.xml", {},
        mode="init", noupdate=True)
