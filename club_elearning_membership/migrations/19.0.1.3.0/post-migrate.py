# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api
from odoo.tools import convert_file


def migrate(cr, version):
    """Evacuation zones moved to the Amateur Radio Club Pack and its course,
    so this course drops its zones section and loses its radio wording.
    Course data is noupdate: reload it, and remove the two zones slides."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid in ("lesson_zones", "section_zones"):
        slide = env.ref(f"club_elearning_membership.{xmlid}", raise_if_not_found=False)
        if slide:
            slide.unlink()
    convert_file(
        env, "club_elearning_membership", "data/slide_channel_data.xml", {},
        mode="init", noupdate=True)
