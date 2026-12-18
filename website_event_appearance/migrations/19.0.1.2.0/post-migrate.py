# -*- coding: utf-8 -*-
"""Clear Odoo's sample event text ("Join us for this 24 hours Event...")
from events that still have it word for word and aren't published yet:
it was the default description, never anyone's own. Published events are
left alone; whoever published them may have wanted it."""
from odoo import SUPERUSER_ID, api
from odoo.tools import html2plaintext


def _words(html):
    return ' '.join(html2plaintext(html or '').split())


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    stock = _words(env['ir.ui.view'].with_context(rendering_bundle=True)
                   ._render_template('event.event_default_descripton'))
    if not stock:
        return
    events = env['event.event'].with_context(active_test=False).search([
        ('website_published', '=', False), ('description', 'ilike', '24 hours Event')])
    events.filtered(lambda e: _words(e.description) == stock).write({'description': ''})
