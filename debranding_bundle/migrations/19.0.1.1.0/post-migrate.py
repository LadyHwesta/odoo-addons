# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Databases that already had the bundle: rename a bot that still
    carries Odoo's name. A name someone chose is left alone."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company']._debranding_rename_bot()
