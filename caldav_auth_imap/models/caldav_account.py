# -*- coding: utf-8 -*-
import logging
from urllib.parse import urlparse

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.caldav_calendar.models.caldav_service import CalDAVAuthError, CalDAVError

_logger = logging.getLogger(__name__)


def _host(url):
    return urlparse(url or '').netloc.lower()


class CalDAVAccount(models.Model):
    _inherit = 'caldav.account'

    signin_managed = fields.Boolean(
        string='Uses Your Sign-In', readonly=True, copy=False,
        help='Set up from your Odoo sign-in: the password is updated each time you sign in.')

    # ------------------------------------------------------------------
    # From the sign-in
    # ------------------------------------------------------------------
    @api.model
    def _caldav_signin_update(self, user, server_url, password):
        """Make or update `user`'s sign-in calendar on `server_url` with the
        mailbox password they just signed in with. Never talks to the
        calendar server here (sign-in must stay quick): finding the
        calendar and syncing run straight after, in the background.

        An account the person already added by hand for this server and
        login is taken over rather than duplicated."""
        Account = self.sudo().with_context(active_test=False)
        account = Account.search([('user_id', '=', user.id), ('signin_managed', '=', True)], limit=1)
        if not account:
            host, login = _host(server_url), (user.login or '').lower()
            account = Account.search([('user_id', '=', user.id)]).filtered(
                lambda a: (a.username or '').lower() == login
                and host in (_host(a.discovery_url), _host(a.url)))[:1]
        if not account:
            account = Account.create({
                'name': self.env._('Calendar'), 'user_id': user.id, 'discovery_url': server_url,
                'username': user.login, 'password': password, 'signin_managed': True,
            })
            self._caldav_signin_trigger_setup()
            return account
        if not account.active:
            return account  # they paused it themselves
        vals = {}
        if not account.signin_managed:
            vals['signin_managed'] = True
        try:
            unchanged = account._caldav_password() == password
        except CalDAVAuthError:
            unchanged = False
        if not unchanged:
            vals['password'] = password
        if account.sync_status == 'error':
            # The password was just proven: worth one more try.
            vals.update(sync_status='active' if account.url else 'not_configured',
                        last_sync_error=False)
        if vals:
            account.write(vals)
        if not account.url:
            self._caldav_signin_trigger_setup()
        elif 'sync_status' in vals:
            self.env.ref('caldav_calendar.ir_cron_caldav_sync_all').sudo()._trigger()
        return account

    @api.model
    def _caldav_signin_trigger_setup(self):
        self.env.ref('caldav_auth_imap.ir_cron_caldav_signin_setup').sudo()._trigger()

    # ------------------------------------------------------------------
    # Finding the calendar, in the background
    # ------------------------------------------------------------------
    @api.model
    def _cron_caldav_signin_setup(self):
        accounts = self.sudo().search([
            ('signin_managed', '=', True), ('url', '=', False), ('sync_status', '!=', 'error')])
        for account in accounts:
            account._caldav_signin_setup()

    def _caldav_signin_setup(self):
        """Find the person's calendar on the server and start syncing it.
        A refused password stops here (status Error, shown in Preferences)
        rather than being retried every hour against the server; anything
        else (server unreachable, say) is tried again next hour."""
        self.ensure_one()
        try:
            calendars = self._caldav_get_client(url=self.discovery_url).discover_calendars()
        except (CalDAVAuthError, UserError) as exc:
            self.write({'sync_status': 'error', 'last_sync_error': str(exc)})
            return
        except CalDAVError as exc:
            _logger.warning('CalDAV: finding the calendar for %s failed: %s', self.user_id.login, exc)
            self.last_sync_error = str(exc)
            return
        if not calendars:
            self.last_sync_error = self.env._('No calendar was found on the server for this login yet.')
            return
        calendar = calendars[0]
        vals = {'url': calendar['url'], 'sync_status': 'active', 'last_sync_error': False}
        if not self.name or self.name == self.env._('Calendar'):
            vals['name'] = calendar['display_name'] or self.env._('Calendar')
        self.write(vals)
        try:
            self._caldav_sync()
        except CalDAVError:
            pass  # _caldav_sync has recorded it; the regular sync tries again

    def unlink(self):
        # Someone removing their sign-in calendar doesn't want it back at
        # their next sign-in.
        self.filtered('signin_managed').mapped('user_id').sudo().write({'caldav_signin_off': True})
        return super().unlink()
