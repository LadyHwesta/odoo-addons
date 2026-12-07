# -*- coding: utf-8 -*-
import vobject

from odoo import models


class CalendarEvent(models.Model):
    _inherit = 'calendar.event'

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
