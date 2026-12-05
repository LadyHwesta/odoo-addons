# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Existing databases: the default digest loses "Odoo" from its name."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['digest.digest']._debranding_rename_digests()
