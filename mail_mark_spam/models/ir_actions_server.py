# -*- coding: utf-8 -*-
from odoo import fields, models


class IrActionsServer(models.Model):
    _inherit = 'ir.actions.server'

    # Marks the Mark as Spam / Not Spam actions this module creates per model
    # (Settings > Emails > Mark as Spam), so it can find them again.
    mark_spam_action = fields.Selection(
        [('spam', "Mark as Spam"), ('ham', "Not Spam")], readonly=True, copy=False)
