# -*- coding: utf-8 -*-
from odoo import fields

from . import models

SINCE_PARAM = 'account_invoice_contacts_email.since'


def _post_init_hook(env):
    # Only invoices made from now on are emailed automatically.
    env['ir.config_parameter'].sudo().set_param(SINCE_PARAM, fields.Datetime.to_string(fields.Datetime.now()))
