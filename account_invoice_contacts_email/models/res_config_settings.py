# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    invoice_auto_email = fields.Boolean(
        string='Email System Invoices Automatically',
        config_parameter='account_invoice_contacts_email.auto_send', default=True)
