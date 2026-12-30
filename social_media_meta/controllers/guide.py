# -*- coding: utf-8 -*-
from odoo.http import request

from odoo.addons.social_media_share.controllers.guide import SocialMediaGuide


class SocialMediaMetaGuide(SocialMediaGuide):

    def _pages(self):
        """Nobody has to make a Meta app if they can use the shared one."""
        shared = request.env['social.account']._meta_shared_ready()
        return [page for page in super()._pages() if page[0] != 'meta' or not shared]
