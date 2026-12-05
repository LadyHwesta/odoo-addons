# -*- coding: utf-8 -*-
from odoo import api, models

STOCK_DIGEST_NAME = 'Your Odoo Periodic Digest'


class DigestDigest(models.Model):
    _inherit = 'digest.digest'

    @api.model
    def _debranding_rename_digests(self):
        """The default digest is called "Your Odoo Periodic Digest", which is
        its email's title and subject. Only that stock name is replaced."""
        for digest in self.with_context(active_test=False).search(
                [('name', '=', STOCK_DIGEST_NAME)]):
            digest.name = self.env._("Your Periodic Digest")
