# -*- coding: utf-8 -*-
from odoo.http import request, route

from odoo.addons.social_media_instagram.controllers.social_media_instagram import SocialMediaInstagram


class SocialMediaInstagramUnified(SocialMediaInstagram):

    @route()
    def social_instagram(self, code=None, state=None, error=None, **kwargs):
        # The account is made without being told which sign-in it came from.
        request.update_context(instagram_oauth_state=state)
        return super().social_instagram(code=code, state=state, error=error, **kwargs)
