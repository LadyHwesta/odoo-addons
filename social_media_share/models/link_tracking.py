# -*- coding: utf-8 -*-
import re
from urllib.parse import urlsplit

from odoo import models
from odoo.http import request

# Servers that open a link to make its preview, and don't say they're a bot.
PREVIEWS = ('mastodon', 'http.rb', 'pleroma', 'akkoma', 'misskey', 'sharkey', 'friendica', 'gotosocial', 'lemmy',
            'activitypub', 'cardyb')


def site_name(url):
    return re.sub(r'^www\.', '', (urlsplit(url or '').netloc or '').lower())


class LinkTrackerClick(models.Model):
    _inherit = 'link.tracker.click'

    def add_click(self, code, **route_values):
        agent = request.httprequest.user_agent.string.lower() if request else ''
        if any(name in agent for name in PREVIEWS):
            return None
        return super().add_click(code, **route_values)


class SocialPostAccount(models.Model):
    _inherit = 'social.post.account'

    def _tracked_links(self):
        return self.env['link.tracker'].sudo().search([('social_post_account_id', 'in', self.ids)])

    def _shorten_message_links(self):
        """Tracked links carry the name of the website they lead to, not of
        whichever one Odoo runs under."""
        def tracked(line):
            return any('/r/%s' % link.code in (line.message or '') for link in line._tracked_links())

        # Tried before, and failed: its links are done already.
        lines = self.filtered(lambda line: line.campaign_id and not tracked(line))
        super(SocialPostAccount, lines)._shorten_message_links()
        for line in lines:
            message = line.message or ''
            for link in line._tracked_links():
                base = line._link_base(link.url)
                if base:
                    message = re.sub(r'https?://[^\s/]+/r/%s(?!\w)' % re.escape(link.code), base + '/r/' + link.code, message)
            if message != line.message:
                line.message = message

    def _link_base(self, url):
        """The website the link leads to if it's one of ours, or else the
        company's own."""
        sites = self.env['website'].sudo().search([('domain', '!=', False)])
        site = (sites.filtered(lambda site: site_name(site.domain) == site_name(url))
                or sites.filtered(lambda site: site.company_id == self.account_id.company_id))[:1]
        return site.get_base_url().rstrip('/') if site else ''
