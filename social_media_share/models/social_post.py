# -*- coding: utf-8 -*-
from odoo import _, api, fields, models

from .social_share_mixin import shorten


class SocialPost(models.Model):
    _inherit = 'social.post'

    share_model = fields.Char(string="Shared From (type)", readonly=True, copy=False, index='btree_not_null')
    share_id = fields.Many2oneReference(
        string="Shared From (number)", model_field='share_model', readonly=True, copy=False, index='btree_not_null')
    share_name = fields.Char(string="About", compute='_compute_share_name')
    share_moment = fields.Selection(
        [('now', "Announcement"), ('week', "A week before"), ('day', "On the day")],
        string="Kind", readonly=True, copy=False)
    share_suggested = fields.Text(readonly=True, copy=False, help="The wording Odoo suggested.")
    share_accounts = fields.Char(string="Posted As", compute='_compute_share_line')
    share_excerpt = fields.Char(string="Post", compute='_compute_share_line')
    share_result = fields.Html(string="Problem", compute='_compute_share_result')
    share_url = fields.Char(string="See It", compute='_compute_share_result')

    def _share_record(self):
        """What the post is about, if it's still there."""
        self.ensure_one()
        if not self.share_model or self.share_model not in self.env or not self.share_id:
            return None
        return self.env[self.share_model].browse(self.share_id).exists()

    @api.depends('share_model', 'share_id')
    def _compute_share_name(self):
        for post in self:
            record = post.sudo()._share_record()
            post.share_name = record.display_name if record else False

    @api.depends('account_ids', 'message')
    def _compute_share_line(self):
        for post in self:
            post.share_accounts = ', '.join(post.account_ids.mapped('display_name'))
            post.share_excerpt = shorten(post.message, 90)

    @api.depends('post_account_ids.failed_description', 'post_account_ids.state', 'post_account_ids.post_account_url')
    def _compute_share_result(self):
        for post in self:
            lines = post.post_account_ids
            post.share_result = lines.filtered(lambda line: line.state == 'failed')[:1].failed_description
            post.share_url = lines.filtered(lambda line: line.state == 'posted')[:1].post_account_url

    def action_open_share_record(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': self.share_model, 'res_id': self.share_id,
            'views': [[False, 'form']], 'target': 'current',
        }

    def _get_post_errors(self, media_type, account=None):
        """The last check before a post goes out: what it's about must still
        be public, however it changed in the meantime."""
        errors = super()._get_post_errors(media_type, account=account)
        if self.share_model and self.state != 'published':
            record = self.sudo()._share_record()
            when = self.send_post_date if self.state == 'planned' else None
            problem = record._social_share_problem(when) if record else _("What it was about has been deleted.")
            if problem and problem not in errors:
                errors.append(problem)
        return errors

    def _share_cancel(self, reason):
        for post in self:
            post.action_cancel()
            post._share_tell(_("This scheduled post was cancelled: %s", reason))

    def _share_tell(self, body):
        self.ensure_one()
        self.message_post(body=body, partner_ids=self.user_id.partner_id.ids)

    def _share_follow_record(self):
        """What these scheduled posts are about has changed: move them,
        reword them or call them off."""
        for post in self:
            post = post.with_context(lang=post.user_id.lang, tz=post.user_id.tz)
            record = post._share_record()
            if not record:
                post._share_cancel(_("What it was about has been deleted."))
                continue
            if post.share_moment in ('week', 'day'):
                date = record._social_share_reminders().get(post.share_moment)
                problem = record._social_share_problem(date)
                if not problem and not date:
                    problem = _("The time for this reminder has passed.")
            else:
                date = post.send_post_date
                problem = record._social_share_problem(date)
            if problem:
                post._share_cancel(problem)
                continue
            if date != post.send_post_date:
                post.write({'send_post': 'schedule', 'send_post_date': date})
            suggested = record._social_share_text(post.account_ids[:1].media_type, post.share_moment)
            if suggested == post.share_suggested:
                continue
            if post.message == post.share_suggested:
                post.write({'message': suggested, 'share_suggested': suggested})
            else:
                # Your own words: only you can tell if they're still right.
                post.write({'state': 'draft', 'share_suggested': suggested})
                post._share_tell(_(
                    "“%s” has changed, and you'd written this post yourself, so it's on hold. Check the "
                    "wording, then schedule it again.", record.display_name))
