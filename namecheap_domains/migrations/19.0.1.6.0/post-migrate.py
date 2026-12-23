# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The multi-year prices are new: fetch them once Odoo is up, instead of
    offering one year only until the next daily sync."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    cron = env.ref('namecheap_domains.ir_cron_sync_namecheap_pricing', raise_if_not_found=False)
    if cron:
        cron._trigger()
