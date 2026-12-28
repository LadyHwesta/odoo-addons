# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

import pytz

from odoo import _, fields, models
from odoo.tools import format_datetime
from odoo.tools.mail import html_to_inner_content

REMINDER_HOURS = {'week': 10, 'day': 9}


class EventEvent(models.Model):
    _name = 'event.event'
    _inherit = ['event.event', 'social.share.mixin']

    def _social_share_trigger_fields(self):
        return super()._social_share_trigger_fields() | {
            'subtitle', 'description', 'date_begin', 'date_end', 'date_tz', 'address_id', 'tag_ids',
            'kanban_state', 'stage_id', 'website_visibility', 'website_id'}

    def _social_share_problem(self, when=None):
        problem = super()._social_share_problem(when)
        if problem:
            return problem
        if self.kanban_state == 'cancel':
            return _("“%s” is cancelled.", self.display_name)
        if self.website_visibility != 'public':
            return _("“%s” isn't open to everyone: its Visibility isn't Public.", self.display_name)
        if self.date_end and self.date_end <= (when or fields.Datetime.now()):
            return _("“%s” is over by then.", self.display_name)
        return False

    def _social_share_company(self):
        return self.website_id.company_id or self.company_id

    def _social_share_title(self, moment):
        if moment == 'week':
            return _("One week to go: %s", self.name)
        if moment == 'day':
            return _("Today: %s", self.name)
        return super()._social_share_title(moment)

    def _social_share_details(self):
        zone = self.date_tz or 'UTC'
        when = _("%(day)s at %(time)s", day=format_datetime(self.env, self.date_begin, tz=zone, dt_format='EEEE, MMMM d'),
                 time=format_datetime(self.env, self.date_begin, tz=zone, dt_format='h:mm a')) if self.date_begin else ''
        place = self.sudo().address_id
        return [when, ', '.join(filter(None, (place.name, place.city)))]

    def _social_share_summary(self):
        return self.subtitle or html_to_inner_content(self.description or '')

    def _social_share_tags(self):
        # Tags without a color are for sorting events, not shown to visitors.
        return self.tag_ids.filtered('color').mapped('name')

    def _social_share_reminders(self):
        """A week before at 10 AM and on the day at 9 AM where the event is,
        but at least two hours before it starts. Only the ones to come."""
        if not self.date_begin:
            return {}
        zone = pytz.timezone(self.date_tz or 'UTC')
        start = pytz.utc.localize(self.date_begin).astimezone(zone)
        reminders = {}
        for moment, days in (('week', 7), ('day', 0)):
            at = zone.localize(datetime.combine(start.date() - timedelta(days=days), time(REMINDER_HOURS[moment])))
            at = min(at.astimezone(pytz.utc).replace(tzinfo=None), self.date_begin - timedelta(hours=2))
            if at > fields.Datetime.now():
                reminders[moment] = at
        return reminders
