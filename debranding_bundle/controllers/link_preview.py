# -*- coding: utf-8 -*-
"""Video call and chat links that show the company, not Odoo.

A phone that receives a link reads the page's title and its og: tags to draw
the preview. Odoo's public call page has the title "Odoo", Odoo's icon and no
tags at all.
"""
from odoo import _, http
from odoo.http import request

from odoo.addons.mail.controllers.discuss.public_page import PublicPageController

CARD_URL = '/debranding/link-preview.png'
ICON_URL = '/debranding/link-icon.png'


def _company():
    """The company whose address the link uses, whoever is asking, so the
    page and its picture always agree."""
    if 'website' in request.env:
        company = request.env['website'].get_current_website().sudo().company_id
        if company:
            return company
    return request.env.company.sudo()


class LinkPreviewPublicPage(PublicPageController):

    def _response_discuss_public_template(self, store, channel):
        response = super()._response_discuss_public_template(store, channel)
        company = _company()
        # sudo: discuss.channel - only whether it opens as a call. Its name
        # stays out of the preview: a group text isn't the meeting's guest list.
        is_call = channel.sudo().default_display_mode == 'video_full_screen'
        root = request.httprequest.url_root.rstrip('/')
        # The version makes phones fetch a changed picture again.
        version = company._link_preview_version()
        response.qcontext.update({
            'title': (_("Video call with %s", company.name) if is_call
                      else _("Chat with %s", company.name)),
            'x_icon': f'{ICON_URL}?v={version}',
            'link_preview': {
                'site_name': company.name,
                'description': (_("Tap to join the call.") if is_call
                                else _("Tap to join the conversation.")),
                'image': f'{root}{CARD_URL}?v={version}',
            },
        })
        return response


class LinkPreviewImages(http.Controller):

    def _png(self, content):
        return request.make_response(content, headers=[
            ('Content-Type', 'image/png'),
            ('Content-Length', len(content)),
            ('Cache-Control', 'public, max-age=86400'),
        ])

    @http.route(CARD_URL, type='http', auth='public', readonly=True, save_session=False)
    def link_preview_card(self, **kwargs):
        return self._png(_company()._link_preview_card())

    @http.route(ICON_URL, type='http', auth='public', readonly=True, save_session=False)
    def link_preview_icon(self, **kwargs):
        return self._png(_company()._link_preview_icon())
