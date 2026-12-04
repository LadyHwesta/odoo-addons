# -*- coding: utf-8 -*-
import base64
import hashlib
import hmac
import re
import time

from odoo import api, _, fields, models
from odoo.exceptions import UserError

from odoo.addons.signalwire_voip.models.signalwire_api import SignalWireAPIError

HOSTNAME_RE = re.compile(r'^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$')


class SignalWireServer(models.Model):
    _inherit = 'signalwire.server'

    turn_host = fields.Char(
        string="TURN Server", groups="base.group_system",
        help="host:port of a TURN relay for call audio, e.g. "
             "\"turn.example.com:3478\". Without one, outgoing calls can "
             "fail with \"MEDIA_TIMEOUT\" on some networks. Leave blank "
             "to try without it.")
    turn_secret = fields.Char(
        string="TURN Shared Secret", groups="base.group_system",
        help="The shared secret configured on the TURN server itself "
             "(coturn's static-auth-secret / eturnal's secret) - used "
             "to derive short-lived, per-call TURN credentials here. "
             "Never sent to the browser directly - see "
             "_generate_turn_credentials().")

    def _generate_turn_credentials(self, ttl_seconds=300):
        """A short-lived TURN REST API credential (the scheme both
        coturn and eturnal implement): username is an expiry
        timestamp, password is HMAC-SHA1(secret, username). The
        browser only ever receives this derived, time-limited pair -
        turn_secret itself never leaves the server.
        """
        self.ensure_one()
        if not self.turn_host or not self.turn_secret:
            return False
        expiry = int(time.time()) + ttl_seconds
        username = f'{expiry}:odoo'
        digest = hmac.new(
            self.turn_secret.encode(), username.encode(), hashlib.sha1
        ).digest()
        return {
            'urls': [
                f'turn:{self.turn_host}?transport=udp',
                f'turn:{self.turn_host}?transport=tcp',
            ],
            'username': username,
            'credential': base64.b64encode(digest).decode(),
        }

    sip_domain = fields.Char(
        string="SIP Domain", groups="base.group_system",
        help="The hostname softphones and desk phones register with. "
             "Click Get SIP Domain to read it from your phone provider, "
             "or copy it exactly from the SIP settings in their dashboard "
             "(the part of the SIP URI after the @); it can't be worked "
             "out from the account domain.")

    company_id = fields.Many2one(
        'res.company', string="Company",
        help="Softphones and desk phones of this company's people are set up in this account. "
             "Empty: any company (the only account, usually).")
    caller_id_by_company = fields.Boolean(
        string="Choose Caller ID by Company",
        help="Outside calls from this account's phones ask Odoo which number to call as: the main "
             "number of the company of the record clicked, the contact called, or the company "
             "being worked in. Phones can't call out while Odoo is unreachable (a restart, for "
             "example).")

    @api.model
    def _for_company(self, company):
        """The phone account for `company` (or its parent), else one for
        any company, else any."""
        while company:
            server = self.search([('company_id', '=', company.id)], limit=1)
            if server:
                return server
            company = company.parent_id
        return self.search([('company_id', '=', False)], limit=1) or self.search([], limit=1)

    def write(self, vals):
        result = super().write(vals)
        if 'caller_id_by_company' in vals:
            users = self.env['res.users'].sudo().search([('signalwire_server_id', 'in', self.ids)])
            desk = self.env['signalwire.desk_phone'].sudo().search([('signalwire_server_id', 'in', self.ids)])
            (users | desk.user_id)._signalwire_sync_outbound()
        return result

    def _get_sip_domain(self):
        """The hostname SIP.js/JsSIP and desk phones actually register
        and dial against for this project - must be configured
        directly from the SIP Profile field above, never derived: an
        earlier version of this method guessed it from the Space
        domain (`{space}.sip.signalwire.com`), which looked plausible
        (it does accept a WebSocket upgrade and challenge a REGISTER
        with a real 401) but was silently wrong - SignalWire support
        confirmed the real domain carries a hidden per-space suffix
        the bare space name doesn't include, which is exactly why
        every real registration attempt against the guessed domain
        failed authentication despite cryptographically correct
        digest credentials.
        """
        self.ensure_one()
        if not self.sip_domain:
            raise UserError(_(
                "This phone account's SIP Domain isn't set yet. Copy it "
                "from the SIP settings in your phone provider's dashboard."))
        return self.sip_domain

    def action_setup_click2call(self):
        """Create (or update) the one voip_oca ``voip.pbx`` record this
        project needs - every user's softphone shares it, only the
        per-user SIP Endpoint credentials differ (see res.users).
        """
        self.ensure_one()
        if not self.sip_domain:
            self.sip_domain = self._fetch_sip_domain()
        sip_domain = self._get_sip_domain()
        vals = {
            'name': self.name,
            'domain': sip_domain,
            'ws_server': f'wss://{sip_domain}',
            'mode': 'prod',
        }
        pbx = self.env['voip.pbx'].search([('name', '=', self.name)], limit=1)
        if pbx:
            pbx.write(vals)
        else:
            pbx = self.env['voip.pbx'].create(vals)
        return pbx

    def _fetch_sip_domain(self):
        """The account's real SIP domain, as the provider reports it on its
        SIP profile (GET /api/relay/rest/sip_profile), hidden per-account
        suffix included. Read with this account's own credentials, so a
        customer's sub-account gets its own."""
        self.ensure_one()
        try:
            profile = self._get_client().relay_get('sip_profile')
        except SignalWireAPIError as exc:
            raise UserError(_("Couldn't read the SIP Domain from the phone service: %s", exc)) from exc
        for key in ('data', 'sip_profile'):
            if isinstance(profile.get(key), dict):
                profile = profile[key]
        domain = str(profile.get('domain') or '').strip().lower().rstrip('.')
        if not HOSTNAME_RE.match(domain):
            raise UserError(_(
                "The phone service didn't return a SIP Domain. Copy it from the SIP "
                "settings in their dashboard instead (the part of the SIP URI after the @)."))
        return domain

    def action_fetch_sip_domain(self):
        """Fill in or correct the SIP Domain from the provider. A change also
        updates the shared softphone setup, if there is one already."""
        self.ensure_one()
        old, new = self.sip_domain, self._fetch_sip_domain()
        if old == new:
            title, message, kind = _("SIP Domain checked"), _(
                "%s matches what the phone service reports.", new), 'success'
        else:
            self.sip_domain = new
            if self.env['voip.pbx'].search_count([('name', '=', self.name)]):
                self.action_setup_click2call()
            if old:
                title, kind = _("SIP Domain corrected"), 'warning'
                message = _(
                    "Changed from %(old)s to %(new)s. Softphones pick it up the next time "
                    "Odoo is reloaded, and desk phones at their next restart.", old=old, new=new)
            else:
                title, message, kind = _("SIP Domain filled in"), new, 'success'
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': title, 'message': message, 'type': kind, 'sticky': kind == 'warning'},
        }
