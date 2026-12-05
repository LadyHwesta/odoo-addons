# -*- coding: utf-8 -*-
from textwrap import shorten

from markupsafe import Markup

from odoo import _, models, tools
from odoo.tools import html2plaintext
from odoo.tools.urls import urljoin

EXCERPT = 280


class Digest(models.Model):
    _inherit = 'digest.digest'

    def _compute_tips(self, company, user, tips_count=1, consumed=True):
        """Tips the company wrote first, then lessons from the reader's own
        courses. Odoo's stock tips (the ones that come with modules, so have
        an XML id) are left out."""
        tips = self._own_written_tips(user, tips_count)
        descriptions = [
            tools.html_sanitize(self.env['mail.render.mixin'].sudo()._render_template(
                tip.tip_description, 'digest.tip', tip.ids, engine='qweb',
                options={'post_process': True})[tip.id])
            for tip in tips
        ]
        if consumed:
            tips.user_ids += user
        missing = tips_count - len(descriptions)
        if missing > 0:
            lessons = self._course_tip_lessons(user, missing)
            descriptions += [self._course_tip_html(lesson) for lesson in lessons]
            if consumed and lessons:
                user.sudo().digest_tip_slide_ids = [(4, lesson.id) for lesson in lessons]
        return descriptions

    def _own_written_tips(self, user, limit):
        Tip = self.env['digest.tip']
        stock = self.env['ir.model.data'].sudo().search(
            [('model', '=', 'digest.tip')]).mapped('res_id')
        return Tip.search([
            ('id', 'not in', stock), ('user_ids', '!=', user.id),
            '|', ('group_id', 'in', user.all_group_ids.ids), ('group_id', '=', False),
        ], limit=limit)

    def _course_tip_lessons(self, user, limit):
        """Published article lessons of published courses the reader is a
        member of, not sent to them yet, in course order. When every one has
        been sent, start again."""
        Slide = self.env['slide.slide'].with_user(user)
        domain = [('slide_category', '=', 'article'), ('is_published', '=', True),
                  ('channel_id.is_published', '=', True), ('channel_id.is_member', '=', True)]
        candidates = Slide.search(domain).sorted(
            lambda s: (s.channel_id.sequence, s.channel_id.id, s.sequence, s.id))
        sent = user.sudo().digest_tip_slide_ids
        fresh = candidates.filtered(lambda s: s.id not in sent.ids)
        if not fresh and candidates:
            user.sudo().digest_tip_slide_ids = [(3, s.id) for s in candidates]
            fresh = candidates
        return fresh[:limit].sudo()

    def _course_tip_html(self, lesson):
        url = urljoin(self.get_base_url(), lesson.website_url)
        excerpt = shorten(html2plaintext(lesson.html_content or '').replace('\n', ' '),
                          EXCERPT, placeholder='...') if lesson.html_content else ''
        return Markup(
            '<div>'
            '<p class="tip_title">%(label)s</p>'
            '<p class="tip_content"><strong>%(title)s</strong><br/>%(excerpt)s</p>'
            '<div style="padding-top: 16px;">'
            '<a href="%(url)s" class="tip_button" target="_blank">'
            '<span class="tip_button_text">%(read)s</span></a></div>'
            '</div>'
        ) % {
            'label': _("From your training: %s", lesson.channel_id.name),
            'title': lesson.name, 'excerpt': excerpt, 'url': url,
            'read': _("Read the lesson"),
        }
