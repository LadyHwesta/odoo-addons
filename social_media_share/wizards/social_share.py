# -*- coding: utf-8 -*-
import base64
import io
import re

from markupsafe import Markup
from PIL import Image, ImageOps, UnidentifiedImageError

from odoo import _, api, Command, fields, models, modules
from odoo.exceptions import UserError
from odoo.tools import format_datetime

MOMENTS = [('now', "Announcement"), ('week', "A week before"), ('day', "On the day")]
# Instagram refuses pictures taller than 4:5 or wider than 1.91:1.
INSTAGRAM_RATIOS = (0.8, 1.91)


def social_picture(datas, media_type):
    """A JPEG every platform takes: right way up, no see-through parts, not
    too big. For Instagram, padded to a shape it accepts, never cropped."""
    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(base64.b64decode(datas))))
        image = image.convert('RGBA')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise UserError(_("That picture can't be read. Try a JPEG or PNG.")) from error
    image.thumbnail((1440, 1440), Image.Resampling.LANCZOS)
    flat = Image.new('RGB', image.size, 'white')
    flat.paste(image, mask=image.getchannel('A'))
    if media_type == 'instagram':
        width, height = flat.size
        ratio = width / height
        size = (width, height)
        if ratio < INSTAGRAM_RATIOS[0]:
            size = (round(height * INSTAGRAM_RATIOS[0]) + 1, height)
        elif ratio > INSTAGRAM_RATIOS[1]:
            size = (width, round(width / INSTAGRAM_RATIOS[1]) + 1)
        if size != flat.size:
            flat = ImageOps.pad(flat, size, color='white')
    for quality in (90, 80, 70, 55):
        out = io.BytesIO()
        flat.save(out, 'JPEG', quality=quality, optimize=True)
        if out.tell() < 950000:
            break
    return out.getvalue()


class SocialShare(models.TransientModel):
    _name = 'social.share'
    _description = "Share on Social Media"

    res_model = fields.Char(required=True, readonly=True)
    res_id = fields.Many2oneReference(model_field='res_model', required=True, readonly=True)
    record_name = fields.Char(readonly=True)
    already = fields.Text(readonly=True)
    earliest = fields.Datetime(readonly=True)
    account_ids = fields.Many2many('social.account', string="Post To")
    image = fields.Image(string="Picture", max_width=2048, max_height=2048)
    image_alt = fields.Char(
        string="Picture Description",
        help="For people who can't see it. Bluesky, Mastodon and the Fediverse show it to screen readers.")
    campaign_id = fields.Many2one(
        'utm.campaign', string="Campaign",
        help="Counts who opens the links in these posts, for each account. See Social Media, Campaigns.")
    when = fields.Selection([('now', "Now"), ('later', "Later")], default='now', required=True)
    date = fields.Datetime(string="Post On")
    week_date = fields.Datetime(readonly=True)
    day_date = fields.Datetime(readonly=True)
    remind_week = fields.Boolean(string="Remind people a week before")
    remind_day = fields.Boolean(string="Remind people on the day")
    line_ids = fields.One2many('social.share.line', 'share_id', string="Posts")
    post_ids = fields.Many2many('social.post', string="Made Posts", readonly=True)
    needs_picture = fields.Boolean(compute='_compute_needs_picture')
    covered = fields.Char(compute='_compute_covered')

    @api.model
    def _start(self, record):
        """A share for this record, filled in and ready to look over."""
        company = record._social_share_company()
        accounts = self.env['social.account'].search([])
        if not accounts:
            raise UserError(_(
                "You don't have a social media account in Odoo yet. Add one under Social Media, "
                "Configuration, Social Media."))
        own = accounts.filtered(lambda account: account.company_id == company) if company else accounts
        earliest = record._social_share_earliest()
        reminders = record._social_share_reminders()
        share = self.create({
            'res_model': record._name, 'res_id': record.id, 'record_name': record.display_name,
            'account_ids': [Command.set(own.ids)], 'image': record._social_share_image(),
            'image_alt': record.display_name, 'earliest': earliest,
            'when': 'later' if earliest else 'now', 'date': earliest,
            'week_date': reminders.get('week'), 'day_date': reminders.get('day'),
            'already': self._already(record),
            # The same one as last time this was shared.
            'campaign_id': self.env['social.post'].search([
                ('share_model', '=', record._name), ('share_id', '=', record.id), ('campaign_id', '!=', False),
            ], order='id desc', limit=1).campaign_id.id,
        })
        share._sync_lines()
        return share

    @api.model
    def _already(self, record):
        posts = self.env['social.post'].search([
            ('share_model', '=', record._name), ('share_id', '=', record.id),
            ('state', 'in', ('planned', 'published', 'partially_published'))], order='id')
        return '\n'.join(
            _("%(account)s, scheduled for %(date)s", account=', '.join(post.account_ids.mapped('display_name')),
              date=format_datetime(self.env, post.send_post_date, dt_format='medium')) if post.state == 'planned'
            else _("%(account)s, posted %(date)s", account=', '.join(post.account_ids.mapped('display_name')),
                   date=format_datetime(self.env, post.published_date, dt_format='medium'))
            for post in posts)

    def _record(self):
        self.ensure_one()
        return self.env[self.res_model].browse(self.res_id)

    @api.depends('account_ids', 'image')
    def _compute_needs_picture(self):
        for share in self:
            share.needs_picture = not share.image and 'instagram' in share.account_ids.mapped('media_type')

    @api.depends('account_ids')
    def _compute_covered(self):
        for share in self:
            accounts = share._covered_accounts()
            share.covered = _(
                "The website already announces this by itself as %s, so only reminders are added for it.",
                ', '.join(accounts.mapped(lambda account: account.username or account.name))) if accounts else False

    def _covered_accounts(self):
        record = self._record()
        return self.account_ids._origin.filtered(lambda account: account._social_share_covered(record))

    def _moments(self):
        """{moment: when, or False for right away}"""
        moments = {'now': self.date if self.when == 'later' else False}
        if self.remind_week and self.week_date:
            moments['week'] = self.week_date
        if self.remind_day and self.day_date:
            moments['day'] = self.day_date
        return moments

    def _sync_lines(self):
        """One line per account and moment. Lines already there keep their
        wording, which may have been changed by hand."""
        record, moments = self._record(), self._moments()
        accounts, covered = self.account_ids._origin, self._covered_accounts()
        wanted = {(account.id, moment) for account in accounts for moment in moments
                  if moment != 'now' or account not in covered}
        commands, there = [], set()
        for line in self.line_ids:
            key = (line.account_id._origin.id, line.moment)
            if key not in wanted:
                commands.append(Command.delete(line.id))
                continue
            there.add(key)
            if line.moment == 'now' and line.date != moments['now']:
                commands.append(Command.update(line.id, {'date': moments['now']}))
        for position, moment in enumerate(moments):
            for account in accounts:
                if (account.id, moment) in wanted - there:
                    text = record._social_share_text(account.media_type, moment)
                    commands.append(Command.create({
                        'sequence': position, 'account_id': account.id, 'moment': moment,
                        'date': moments[moment], 'message': text, 'suggested': text,
                    }))
        if commands:
            self.line_ids = commands

    @api.onchange('account_ids', 'when', 'date', 'remind_week', 'remind_day')
    def _onchange_lines(self):
        if self.when == 'later' and not self.date:
            self.date = self.earliest or fields.Datetime.add(fields.Datetime.now().replace(second=0), hours=1)
        self._sync_lines()

    def _keep(self):
        """Save for good what's been done so far. Facebook and Instagram fetch
        the pictures themselves, and only see what's been saved. And a post
        that has gone out must stay on record whatever happens next."""
        if not modules.module.current_test:
            self.env.cr.commit()

    def action_share(self):
        self.ensure_one()
        # A second press is refused while the posts are being made, and finds
        # them afterwards.
        self.lock_for_update()
        if not self.post_ids:
            self.post_ids = self._make_posts()
            self._keep()
        for post in self.post_ids:
            # One that was already tried isn't sent again from here.
            if post.send_post == 'now' and not post.post_account_ids:
                post.action_create_post_account()
                self._keep()
        return self._outcome()

    def _make_posts(self):
        """The posts, checked. If one can't go out, none are made."""
        record = self._record()
        record.check_access('read')
        lines = self.line_ids
        if not lines:
            raise UserError(self.covered or _("Choose at least one account."))
        now = fields.Datetime.now()
        for line in lines:
            if not (line.message or '').strip():
                raise UserError(_("The post for %s is empty.", line.account_id.display_name))
            if line.date and line.date <= now:
                raise UserError(_("The time for %s has already passed.", line.account_id.display_name))
            problem = record._social_share_problem(line.date or now)
            if problem:
                raise UserError(problem)
        posts = self.env['social.post']
        for line in lines:
            posts |= posts.create(line._post_values())
        errors = [f"{post.account_ids.display_name}: {post.message_error}" for post in posts if post.message_error]
        if errors:
            # Nothing has gone out yet, and this undoes the lot.
            raise UserError('\n'.join(errors))
        return posts

    def _outcome(self):
        """Stay on the page if all went well, or show what didn't."""
        sent = self.post_ids.filtered(lambda post: post.send_post == 'now')
        if any(post.state != 'published' for post in sent):
            return dict(self._record().action_view_social_posts(), target='current')

        def names(posts):
            return ', '.join(dict.fromkeys(posts.account_ids.mapped('media_id.name')))

        planned = self.post_ids - sent
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': ' '.join(filter(None, (
                    sent and _("Posted to %s.", names(sent)),
                    planned and _("Scheduled for %s.", names(planned))))),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }


class SocialShareLine(models.TransientModel):
    _name = 'social.share.line'
    _description = "Post to Share on Social Media"
    _order = 'sequence, id'

    share_id = fields.Many2one('social.share', required=True, ondelete='cascade')
    sequence = fields.Integer()
    account_id = fields.Many2one('social.account', string="Account", required=True, ondelete='cascade')
    media_type = fields.Selection(related='account_id.media_type')
    moment = fields.Selection(MOMENTS, string="Kind", required=True, default='now')
    date = fields.Datetime(string="When", help="Empty: right away.")
    message = fields.Text(string="What It Says")
    suggested = fields.Text()
    room = fields.Html(string="Length", compute='_compute_room', sanitize=False)

    @api.depends('message', 'account_id')
    def _compute_room(self):
        """How much of the platform's limit is used. The add-on for each
        platform has the last word when it's shared."""
        for line in self:
            text, limit = line.message or '', 0
            if line.media_type == 'bluesky':
                limit = 300
            elif line.media_type == 'mastodon':
                limit = line.account_id.mastodon_characters or 500
                text = re.sub(r'https?://\S+', 'x' * 23, text)
            elif line.media_type == 'instagram':
                limit = 2200
            used = len(text)
            line.room = Markup('<span class="%s">%s</span>') % (
                'text-danger fw-bold' if limit and used > limit else 'text-muted',
                _("%(used)s of %(limit)s", used=used, limit=limit) if limit else used)

    def _post_values(self):
        self.ensure_one()
        share = self.share_id
        values = {
            'account_ids': [Command.set(self.account_id.ids)], 'message': self.message.strip(),
            'share_model': share.res_model, 'share_id': share.res_id, 'share_moment': self.moment,
            'campaign_id': share.campaign_id.id, 'share_suggested': self.suggested, 'send_post': 'schedule' if self.date else 'now',
        }
        if self.date:
            values['send_post_date'] = self.date
        if share.image:
            picture = self.env['ir.attachment'].create({
                'name': 'picture.jpg', 'raw': social_picture(share.image, self.media_type),
                'mimetype': 'image/jpeg', 'description': share.image_alt or False})
            values['image_ids'] = [Command.set(picture.ids)]
        return values
