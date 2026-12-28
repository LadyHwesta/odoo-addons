# -*- coding: utf-8 -*-
from urllib.parse import quote, urlsplit

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class GigMusicStore(models.Model):
    """A store or site to look for a track on. Stores don't offer their
    search to other software (and block it), so a song links to the store's
    own search page, opened in the performer's browser with their login."""
    _name = 'gig.music.store'
    _description = 'Music Store'
    _order = 'sequence, id'

    name = fields.Char(required=True)
    url = fields.Char(
        string="Search Address", required=True,
        help="The store's search page. Search for something there, copy the address, and put {song} "
             "where your search words are.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    @api.constrains('url')
    def _check_url(self):
        for store in self:
            parts = urlsplit(store.url or '')
            if parts.scheme not in ('http', 'https') or not parts.netloc or '{song}' in parts.netloc:
                raise ValidationError(_("The search address of %s needs to start with https://", store.name))
            if '{song}' not in store.url:
                raise ValidationError(_("Put {song} in the search address of %s, where the search words go.",
                                        store.name))

    def _search_url(self, words):
        self.ensure_one()
        return self.url.replace('{song}', quote(words, safe=''))

    def action_try(self):
        """Open the search with a song everyone has, to see that it works."""
        return {'type': 'ir.actions.act_url', 'target': 'new', 'url': self._search_url("Donna Summer I Feel Love")}
