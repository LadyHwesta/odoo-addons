# -*- coding: utf-8 -*-
from odoo import models

from .social_share_mixin import SOCIAL_USER


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        return dict(super().session_info(), social_share_models=self._social_share_models())

    def _social_share_models(self):
        """Which pages get the Share button in the website's top bar."""
        if not self.env.user.has_group(SOCIAL_USER):
            return []
        names = self.env.registry.descendants(['social.share.mixin'], '_inherit')
        return sorted(name for name in names if not self.env[name]._abstract)
