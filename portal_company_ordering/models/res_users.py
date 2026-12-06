# -*- coding: utf-8 -*-
from odoo import models


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _portal_can_order(self):
        """Staff are never limited; portal users per their contact's tick."""
        self.ensure_one()
        if self._is_public():
            return True  # visitors check out as themselves; their order makes them a contact
        if not self.share:
            return True
        return self.partner_id._portal_can_order()
