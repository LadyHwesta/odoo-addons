# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.tools.mail import html_to_inner_content


class BlogPost(models.Model):
    _name = 'blog.post'
    _inherit = ['blog.post', 'social.share.mixin']

    def action_open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'blog.post', 'res_id': self.id,
            'views': [(self.env.ref('website_blog.view_blog_post_form').id, 'form')],
        }

    def _social_share_trigger_fields(self):
        return super()._social_share_trigger_fields() | {
            'subtitle', 'teaser', 'teaser_manual', 'content', 'post_date', 'published_date', 'tag_ids', 'blog_id'}

    def _social_share_problem(self, when=None):
        problem = super()._social_share_problem(when)
        if not problem and self.post_date and self.post_date > (when or fields.Datetime.now()):
            return _("“%s” isn't public yet at that time.", self.display_name)
        return problem

    def _social_share_earliest(self):
        return self.post_date if self.post_date and self.post_date > fields.Datetime.now() else False

    def _social_share_company(self):
        return self.website_id.company_id

    def _social_share_summary(self):
        if self.teaser_manual:
            return html_to_inner_content(self.teaser_manual)
        if self.subtitle:
            return self.subtitle
        # Odoo's own teaser is cut mid-word.
        teaser = html_to_inner_content(self.teaser or '').strip()
        return teaser.removesuffix('...').rsplit(' ', 1)[0] + '…' if teaser.endswith('...') else teaser

    def _social_share_tags(self):
        return self.tag_ids.mapped('name')
