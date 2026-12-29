# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request

from odoo.addons.activitypub.models.activitypub_object import federation_enabled


class SocialFediverseController(http.Controller):

    @http.route('/social_fediverse/<int:line_id>/<int:attachment_id>', type='http', auth='public',
                methods=['GET'], sitemap=False)
    def picture(self, line_id, attachment_id, **kw):
        """A picture in a public post. Other servers fetch it whenever they
        need it, so it's there for as long as the post is, and only then."""
        line = request.env['social.post.account'].sudo().browse(line_id).exists()
        picture = line.post_id.image_ids.filtered(lambda image: image.id == attachment_id)
        if not (federation_enabled(request.env) and picture
                and line.media_type == 'fediverse' and line.state == 'posted'):
            raise request.not_found()
        return request.env['ir.binary'].sudo()._get_stream_from(picture).get_response()
