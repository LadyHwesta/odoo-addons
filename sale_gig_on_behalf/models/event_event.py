# -*- coding: utf-8 -*-
from odoo import models


class EventEvent(models.Model):
    _inherit = 'event.event'

    def _gig_settlement(self):
        """The settlement this event's ticket money belongs to: empty for
        your own events, and when the organization sells the tickets."""
        self.ensure_one()
        return self.env['gig.settlement'].sudo().search([
            ('event_id', '=', self.id), ('sales_by', '=', 'us')], limit=1)
