# -*- coding: utf-8 -*-
import re

from markupsafe import Markup, escape

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.activitypub.models.activitypub_object import federation_enabled
from odoo.addons.activitypub.models.activitypub_service import to_ap_datetime

LINK_OR_TAG = re.compile(r'(?P<link>https?://[^\s<>"]+)|(?<![\w/&#])#(?P<tag>\w*[^\W\d]\w*)')


def fediverse_html(text):
    """The post as HTML, which is what the Fediverse uses, and its hashtags."""
    tags = []

    def paragraph(part):
        out, position = Markup(), 0
        for found in LINK_OR_TAG.finditer(part):
            out += escape(part[position:found.start()])
            position = found.end()
            if found['tag']:
                tags.append(found['tag'])
                out += Markup('#<span>%s</span>') % found['tag']
                continue
            link = found['link'].rstrip('.,;:!?\'')
            if link.endswith(')') and '(' not in link:
                link = link.rstrip(').')
            position = found.start() + len(link)
            out += Markup('<a href="%s" rel="nofollow noopener noreferrer" target="_blank">%s</a>') % (link, link)
        return (out + escape(part[position:])).replace('\n', Markup('<br>'))

    text = (text or '').replace('\r\n', '\n').strip()
    html = Markup().join(Markup('<p>%s</p>') % paragraph(part) for part in re.split(r'\n{2,}', text) if part)
    return str(html), list(dict.fromkeys(tags))


class SocialAccount(models.Model):
    _inherit = 'social.account'

    fediverse_actor_id = fields.Many2one(
        'activitypub.actor', string="Fediverse Address", readonly=True, copy=False, ondelete='set null',
        groups='activitypub.group_activitypub_manager')

    def _fediverse_problem(self):
        """Why nothing can be posted from this address right now, or False."""
        self.ensure_one()
        actor = self.sudo().fediverse_actor_id
        if not actor.active:
            return _("The Fediverse address for %s is gone or archived.", self.name)
        if not federation_enabled(self.env):
            return _("The Fediverse is switched off in Odoo's settings.")
        return False

    def _fediverse_connect(self, actor):
        """Make one of our own addresses available for sharing. It speaks for
        the website, so only someone who manages those can."""
        if not self.env.user.has_group('activitypub.group_activitypub_manager'):
            raise AccessError(_("Only a Fediverse Manager can add a Fediverse address."))
        if not actor.active or not actor.domain:
            raise UserError(_("That address isn't ready: it needs a website with its own domain."))
        if not federation_enabled(self.env):
            raise UserError(_("Switch the Fediverse on in Odoo's settings first."))
        values = {
            'media_id': self.env.ref('social_media_fediverse.social_media_fediverse').id,
            'remote_ref': str(actor.id), 'fediverse_actor_id': actor.id, **self._fediverse_profile_values(actor),
        }
        company = actor.website_id.company_id
        icon = actor.icon or self.env.ref('social_media_fediverse.social_media_fediverse').image
        return self.with_company(company)._associate_account(
            'fediverse', str(actor.id), values, create_values={'image_1920': icon, 'company_id': company.id})

    def _fediverse_profile_values(self, actor):
        return {'name': actor.name, 'username': (actor.handle or '').lstrip('@'),
                'follower_count': actor.follower_count}

    def _fields_account_url(self):
        urls = super()._fields_account_url()
        if self.media_type == 'fediverse' and self.sudo().fediverse_actor_id:
            urls['fediverse'] = self.sudo().fediverse_actor_id.actor_url
        return urls

    def _get_removal_values(self):
        return dict(super()._get_removal_values(), fediverse_actor_id=False)

    def validate_access_token(self):
        res = super().validate_access_token()
        if self.media_type == 'fediverse' and self.env.context.get('check_remote_token'):
            problem = self._fediverse_problem()
            if problem:
                raise UserError(problem)
        return res

    def _update_account_data(self):
        if self.media_type != 'fediverse':
            return super()._update_account_data()
        actor = self.sudo().fediverse_actor_id
        if actor:
            self.sudo().write(self._fediverse_profile_values(actor))

    def _social_share_covered(self, record):
        """The website posts this by itself, from this same address."""
        if self.media_type != 'fediverse':
            return super()._social_share_covered(record)
        actor = self.sudo().fediverse_actor_id
        return bool(actor) and hasattr(record, '_ap_actor') and record.sudo()._ap_actor() == actor

    def _post_fediverse(self, post_account):
        actor = self.sudo().fediverse_actor_id
        content, tags = fediverse_html(post_account.message)
        note = {
            'content': content, 'mediaType': 'text/html', 'published': to_ap_datetime(fields.Datetime.now()),
        }
        if tags:
            note['tag'] = [{'type': 'Hashtag', 'name': '#' + tag} for tag in tags]
        images = post_account.post_id._medias_for_publication()[0]
        if images:
            note['attachment'] = [{
                'type': 'Image', 'mediaType': image.mimetype, 'name': image.description or '',
                'url': f'{actor._base_url()}/social_fediverse/{post_account.id}/{image.id}',
            } for image in images]
        activity = actor._ap_publish('social.post.account', post_account.id, 'Note', note)
        return activity.object_id.uri

    def _refresh_post_statistics(self, post_accounts):
        lines = post_accounts.filtered(lambda line: line.account_id.media_type == 'fediverse')
        refreshed = super()._refresh_post_statistics(post_accounts - lines)
        for line in lines:
            note = self.env['activitypub.object'].sudo().search([('uri', '=', line.remote_ref)], limit=1)
            if note:
                line.sudo().write({
                    'like_count': note.like_count, 'comment_count': note.reply_count,
                    'share_count': note.announce_count, 'statistics_date': fields.Datetime.now(),
                })
                refreshed |= line
        return refreshed
