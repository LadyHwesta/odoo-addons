# -*- coding: utf-8 -*-
from odoo import api, fields, models


class BlogBlog(models.Model):
    _inherit = 'blog.blog'

    activitypub_actor_id = fields.Many2one(
        'activitypub.actor', string='Federate posts as',
        # "=?": with no website, every address. Odoo hides Website from people
        # with only one, so they couldn't choose it first.
        domain="[('website_id', '=?', website_id)]",
        help='When set, posts published in this blog are announced to this '
             "actor's Fediverse followers - unless the post's author has their "
             'own actor on the same website, which then takes precedence.')

    @api.onchange('website_id')
    def _onchange_website_id_activitypub(self):
        """Another website's address doesn't belong on this one."""
        if self.website_id and self.activitypub_actor_id.website_id != self.website_id:
            self.activitypub_actor_id = False
