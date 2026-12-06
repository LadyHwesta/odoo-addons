# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    caldav_signin_off = fields.Boolean(
        string="Don't set up my calendar from my sign-in",
        help='Tick to manage your calendar accounts yourself. Unticked, your calendar is '
             'set up (again) the next time you sign in.')
    caldav_signin_available = fields.Boolean(compute='_compute_caldav_signin_available')

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['caldav_signin_off', 'caldav_signin_available']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ['caldav_signin_off']

    @api.depends('company_id')
    def _compute_caldav_signin_available(self):
        Imap = self.env['res.company.imap'].sudo()
        companies = set(Imap.search([('caldav_server_url', '!=', False)]).company.ids)
        for user in self:
            user.caldav_signin_available = user.company_id.id in companies

    def _auth_imap_after_login(self, conf, password):
        super()._auth_imap_after_login(conf, password)
        user = self.env.user.sudo()
        if not isinstance(conf, dict) or user.caldav_signin_off or not user._is_internal():
            return
        server_url = self.env['res.company.imap'].sudo().browse(conf['id']).caldav_server_url
        if server_url:
            self.env['caldav.account']._caldav_signin_update(user, server_url, password)
