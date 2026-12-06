# -*- coding: utf-8 -*-
from urllib.parse import urlparse

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompanyImap(models.Model):
    _inherit = 'res.company.imap'

    caldav_server_url = fields.Char(
        string='Calendar Server (CalDAV)',
        help="A CalDAV server that signs people in with this same mailbox login, e.g. "
             "https://dav.example.com/. When set, each person's calendar is set up and "
             "kept signed in from their Odoo sign-in: nothing for them to type. Leave "
             "empty if the calendar server has its own passwords.")

    @api.constrains('caldav_server_url')
    def _check_caldav_server_url(self):
        for server in self.filtered('caldav_server_url'):
            parsed = urlparse(server.caldav_server_url)
            if parsed.scheme != 'https' or not parsed.netloc:
                raise ValidationError(_(
                    'The calendar server address must start with https:// '
                    '(the mailbox password is sent to it).'))
