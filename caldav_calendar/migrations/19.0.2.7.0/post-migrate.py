# -*- coding: utf-8 -*-
"""19.0.2.7.0: the video meeting link goes to the calendar too.

Events already on a CalDAV calendar were sent without it. Flag the ones
still to come that have a link, so the next sync sends them again with it.
"""
import logging

from odoo import api, fields, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    events = env['calendar.event'].search([
        ('videocall_location', '!=', False),
        ('caldav_href', '!=', False),
        ('stop', '>=', fields.Datetime.now()),
    ])
    events._caldav_flag_dirty()
    _logger.info('CalDAV: %d upcoming event(s) with a video link will be sent again', len(events))
