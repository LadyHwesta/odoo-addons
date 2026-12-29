# -*- coding: utf-8 -*-
from odoo import models


class SocialAccount(models.Model):
    _inherit = 'social.account'

    def _social_share_covered(self, record):
        """Whether something else already announces this record from this very
        account. Then only reminders are suggested for it."""
        self.ensure_one()
        return False
