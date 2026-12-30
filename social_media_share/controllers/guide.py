# -*- coding: utf-8 -*-
from odoo import _, http
from odoo.http import request

from ..models.social_share_mixin import SOCIAL_USER


class SocialMediaGuide(http.Controller):

    def _pages(self):
        """[(key, title)], without the networks that aren't installed."""
        kinds = set(request.env['social.media'].search([]).mapped('media_type'))
        meta = kinds & {'facebook', 'instagram'}
        pages = [
            ('start', _("Start here"), True),
            ('bluesky', "Bluesky", 'bluesky' in kinds),
            ('meta', _("Make your Meta app"), meta),
            ('facebook', "Facebook", 'facebook' in kinds),
            ('instagram', "Instagram", 'instagram' in kinds),
            ('mastodon', "Mastodon", 'mastodon' in kinds),
            ('fediverse', _("The Fediverse"), 'fediverse' in kinds),
            ('share', _("Share a post or event"), True),
            ('problems', _("If something goes wrong"), True),
        ]
        return [(key, title) for key, title, shown in pages if shown]

    @http.route(['/social-media/guide', '/social-media/guide/<string:page>'], type='http', auth='user', readonly=True)
    def guide(self, page='start'):
        pages = self._pages() if request.env.user.has_group(SOCIAL_USER) else []
        keys = [key for key, _title in pages]
        if page not in keys:
            raise request.not_found()
        place = keys.index(page)
        return request.render('social_media_share.guide', {
            'page': page, 'pages': pages, 'keys': keys, 'title': pages[place][1],
            'before': pages[place - 1] if place else None,
            'after': pages[place + 1] if place + 1 < len(pages) else None,
            'base': request.env['social.account'].get_base_url().rstrip('/'),
        })
