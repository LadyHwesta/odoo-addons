# -*- coding: utf-8 -*-
import json
import re
from urllib.parse import urlparse

from odoo import _, api, fields, models
from odoo.exceptions import UserError

SOCIAL_USER = 'social_media_base.group_social_media_user'

# How long the text can be. The rest have more room than a summary needs.
LIMITS = {'bluesky': 300, 'mastodon': 500, 'fediverse': 500}
SUMMARY_LENGTH = 400


def shorten(text, length):
    """Cut at a word, with an ellipsis, when it's too long."""
    text = ' '.join((text or '').split())
    if len(text) <= length:
        return text
    if length < 20:
        return ''
    return text[:length - 1].rsplit(' ', 1)[0].rstrip(' ,.;:-') + '…'


class SocialShareMixin(models.AbstractModel):
    """Something with a public page that can be shared on social media."""
    _name = 'social.share.mixin'
    _description = "Can Be Shared on Social Media"

    social_post_count = fields.Integer(
        string="Social Posts", compute='_compute_social_post_count', groups=SOCIAL_USER)

    def _compute_social_post_count(self):
        counts = dict(self.env['social.post']._read_group(
            [('share_model', '=', self._name), ('share_id', 'in', self.ids)], ['share_id'], ['__count']))
        for record in self:
            record.social_post_count = counts.get(record.id, 0)

    # ------------------------------------------------------------------
    # What each kind of record answers
    # ------------------------------------------------------------------
    def _social_share_trigger_fields(self):
        """Changing one of these changes what scheduled posts should say, or
        whether they should go out at all."""
        return {'name', 'active', 'is_published', 'website_published'}

    def _social_share_problem(self, when=None):
        """Why this can't be shared (at that time), or False."""
        self.ensure_one()
        if not self.website_published or ('active' in self._fields and not self.active):
            return _("“%s” isn't published on the website.", self.display_name)
        return False

    def _social_share_company(self):
        return self.env['res.company']

    def _social_share_details(self):
        """Short lines under the title, like the date and the place."""
        return []

    def _social_share_summary(self):
        return ''

    def _social_share_tags(self):
        return []

    def _social_share_earliest(self):
        """When it becomes public, if that's still to come."""
        return False

    def _social_share_reminders(self):
        """{key: when to post it} for the reminders that make sense."""
        return {}

    def _social_share_title(self, moment):
        return self.name or ''

    # ------------------------------------------------------------------
    # The text, the link and the picture
    # ------------------------------------------------------------------
    def _social_share_url(self):
        self.ensure_one()
        return self.get_base_url().rstrip('/') + (self.website_url or '')

    def _social_share_text(self, media_type, moment='now'):
        """The suggested wording for one platform."""
        self.ensure_one()
        url = self._social_share_url()
        if media_type == 'instagram':
            # Nothing in a caption can be clicked, so a long address is no use.
            url = _("More at %s", re.sub(r'^www\.', '', urlparse(url).netloc))
        tags = ' '.join('#' + tag for tag in filter(None, (
            re.sub(r'\W', '', name.title() if ' ' in name else name) for name in self._social_share_tags()[:4])))
        limit = LIMITS.get(media_type)
        title = shorten(self._social_share_title(moment), 200)
        details = '\n'.join(filter(None, self._social_share_details()))
        summary = shorten(self._social_share_summary(), SUMMARY_LENGTH)

        def build(details, summary, tags):
            return '\n\n'.join(filter(None, (
                '\n'.join(filter(None, (title, details))), summary, url, tags)))

        text = build(details, summary, tags)
        if limit and len(text) > limit:
            text = build(details, '', tags)
            summary = shorten(summary, limit - len(text) - 2)
            text = build(details, summary, tags)
        if limit and len(text) > limit:
            text = build(details, '', '')
        if limit and len(text) > limit:
            text = build('', '', '')
        return text

    def _social_share_image(self):
        """The cover picture, unless it's still one of Odoo's stock ones."""
        self.ensure_one()
        Attachment = self.env['ir.attachment']
        if 'cover_properties' not in self._fields:
            return False
        try:
            cover = json.loads(self.cover_properties or '{}').get('background-image') or ''
        except ValueError:
            return False
        found = re.search(r'/web/(?:image|content)/(\d+)', cover)
        if not found:
            return False
        attachment = Attachment.browse(int(found.group(1))).exists()
        # The number is only text in the page's settings: take the picture
        # only if it's a public one, or this person may open it.
        if not attachment or not (attachment.sudo().public or attachment.has_access('read')):
            return False
        attachment = attachment.sudo()
        return attachment.datas if (attachment.mimetype or '').startswith('image/') \
            and attachment.mimetype != 'image/svg+xml' else False

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def action_social_share(self):
        self.ensure_one()
        self.check_access('read')
        problem = self._social_share_problem(self._social_share_earliest() or None)
        if problem:
            raise UserError(_("%s Publish it first, then share it.", problem) if not self.website_published
                            else problem)
        share = self.env['social.share']._start(self)
        return {
            'type': 'ir.actions.act_window', 'name': _("Share"), 'res_model': 'social.share',
            'res_id': share.id, 'views': [[False, 'form']], 'target': 'new',
            'context': {'dialog_size': 'extra-large'},
        }

    def action_view_social_posts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Social Posts: %s", self.display_name),
            'res_model': 'social.post',
            'views': [[self.env.ref('social_media_share.social_post_view_list_share').id, 'list'], [False, 'form']],
            'domain': [('share_model', '=', self._name), ('share_id', '=', self.id)],
            'context': {'create': False},
        }

    # ------------------------------------------------------------------
    # Scheduled posts follow the record
    # ------------------------------------------------------------------
    def _social_share_scheduled(self):
        return self.env['social.post'].sudo().search([
            ('share_model', '=', self._name), ('share_id', 'in', self.ids), ('state', '=', 'planned')])

    def write(self, vals):
        result = super().write(vals)
        if self._social_share_trigger_fields() & set(vals):
            self._social_share_scheduled()._share_follow_record()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_social_share_scheduled(self):
        self._social_share_scheduled()._share_cancel(_("What it was about has been deleted."))
