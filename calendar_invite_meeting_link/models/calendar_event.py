# -*- coding: utf-8 -*-
import re

import vobject

from odoo import api, models


class CalendarEvent(models.Model):
    _inherit = 'calendar.event'

    @api.model_create_multi
    def create(self, vals_list):
        shown = set()
        for vals in vals_list:
            # The other days of a series are copies of the first: each gets
            # its own link, as Odoo makes them.
            if not vals.get('recurrence_id') and vals.get('videocall_location') not in shown:
                shown.add(vals.get('videocall_location'))
                self._keep_shown_video_link(vals)
        return super().create(vals_list)

    def write(self, vals):
        if len(self) == 1 and not self.recurrency and vals.get('videocall_location') != self.videocall_location:
            vals = dict(vals)
            self._keep_shown_video_link(vals)
        return super().write(vals)

    @api.model
    def _keep_shown_video_link(self, vals):
        """The form shows a video link before the meeting is saved, and saving
        made a different one: whoever copied the first got "not found" (found
        live 2026-12-26). Save the one that was shown, unless some other
        meeting has it already."""
        link = re.search(
            rf"/{self.DISCUSS_ROUTE}/([0-9a-f]{{32}})$", vals.get('videocall_location') or '')
        if link and not vals.get('access_token') and not self.env['calendar.event'].sudo().with_context(
                active_test=False).search_count([('access_token', '=', link.group(1))], limit=1):
            vals['access_token'] = link.group(1)

    def _get_ics_file(self):
        result = super()._get_ics_file()
        for meeting in self.filtered('videocall_location'):
            if meeting.id not in result:
                continue
            cal = vobject.readOne(result[meeting.id].decode('utf-8'))
            vevent = cal.vevent
            link = meeting.videocall_location
            if not hasattr(vevent, 'url'):
                vevent.add('url').value = link
            line = meeting.env._('Join the video meeting: %s', link)
            if hasattr(vevent, 'description'):
                if link not in (vevent.description.value or ''):
                    text = (vevent.description.value or '').rstrip()
                    vevent.description.value = f'{text}\n\n{line}' if text else line
            else:
                vevent.add('description').value = line
            result[meeting.id] = cal.serialize().encode('utf-8')
        return result
