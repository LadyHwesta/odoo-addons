# -*- coding: utf-8 -*-
import re

from odoo import _, models, fields
from odoo.addons.phone_validation.tools import phone_validation
from odoo.exceptions import UserError

E164 = re.compile(r'\+[1-9]\d{6,14}')


class OptedOutError(UserError):
    """The contact replied STOP, so the text wasn't sent."""


class TextNumberError(UserError):
    """What we were asked to text isn't a phone number."""


DEFAULT_STOP_REPLY = (
    "You have been unsubscribed and will no longer receive messages "
    "from this number. Reply START to resubscribe.")
DEFAULT_START_REPLY = (
    "You're subscribed again to messages from this number. Reply HELP "
    "for help or STOP to unsubscribe.")
DEFAULT_HELP_REPLY = (
    "This number sends account/service messages. Reply STOP to "
    "unsubscribe, or contact us directly for help.")


class SignalWirePhoneNumber(models.Model):
    _inherit = 'signalwire.phone_number'

    sms_webhook_url = fields.Char(
        string="SMS Forwarding Webhook",
        help="If set, every inbound SMS to this number is also POSTed "
             "here as JSON ({from, to, body, sid, received_at}) - lets "
             "a resold customer plug this number into their own "
             "system instead of (or alongside) Odoo's own chatter "
             "logging/portal page. Self-service - a customer can set "
             "this themselves from their own portal page.")
    sms_ids = fields.One2many('signalwire.sms', 'phone_number_id', string="Messages")

    def _sms_default_user(self):
        """Who an incoming text to this number goes to: the number's user
        when it rings one person (the phone app's routing), else nobody."""
        self.ensure_one()
        if self.number_use == 'own' and 'route_type' in self._fields and self.route_type == 'user':
            return self.assigned_user_id
        return self.env['res.users']
    sms_count = fields.Integer(compute='_compute_sms_count')
    sms_stop_reply_text = fields.Text(
        string="STOP Reply", default=DEFAULT_STOP_REPLY,
        help="Sent back automatically when someone replies STOP, "
             "confirming they're unsubscribed.")
    sms_start_reply_text = fields.Text(
        string="START Reply", default=DEFAULT_START_REPLY,
        help="Sent back automatically when someone replies START or "
             "UNSTOP, confirming they're subscribed again. (Until "
             "2026-11-09 START wrongly got the STOP reply.)")
    sms_help_reply_text = fields.Text(
        string="HELP Reply", default=DEFAULT_HELP_REPLY,
        help="Sent back automatically when someone replies HELP to "
             "this number - name your own support contact here.")

    def _compute_sms_count(self):
        for number in self:
            number.sms_count = self.env['signalwire.sms'].search_count(
                [('phone_number_id', '=', number.id)])

    def _sms_blocked_partner(self, to):
        """The res.partner this `to` number resolves to, if any, using
        the exact same best-effort digits-only matching
        signalwire.sms._log_to_partner_chatter already uses for an
        *inbound* message's other party - reused here so send_sms can
        check the same match before an *outbound* send.
        """
        digits = ''.join(filter(str.isdigit, to or ''))[-10:]
        if not digits:
            return self.env['res.partner']
        last_four = digits[-4:]
        # sudo: a STOP counts even on a contact this user can't see, and on any
        # of several contacts that share the number.
        candidates = self.env['res.partner'].sudo().search([('phone', 'like', last_four)])
        return candidates.filtered(
            lambda p: ''.join(filter(str.isdigit, p.phone or ''))[-10:] == digits
        ).sorted('sms_blocked', reverse=True)[:1]

    def _sms_e164(self, to, partner=None):
        """``to`` the way the phone service needs it: "+17075550123".

        Contacts hold numbers the way people write them, "(707) 555-0123",
        which the phone service refuses with "To invalid format" (found live
        2026-12-26). A number without a country code is taken to be in the
        contact's country, else our own company's, else the US.
        """
        self.ensure_one()
        to = (to or '').strip()
        country = ((partner and partner.sudo().country_id) or self.company_id.country_id
                   or self.env.company.country_id or self.env.ref('base.us'))
        number = phone_validation.phone_format(
            to, country.code, country.phone_code, force_format='E164', raise_exception=False) or ''
        if not E164.fullmatch(number) and to.startswith('+'):
            number = '+' + ''.join(filter(str.isdigit, to))
        if not E164.fullmatch(number):
            raise TextNumberError(_("%(number)s isn't a phone number we can text.",
                                    number=to or _("(nothing)")))
        return number

    def send_sms(self, to, body, log_body=None, odoo_sms_uuid=None):
        """Send one SMS from this number - real money/usage the
        moment this succeeds, same caution as anything else in this
        project that spends real trial credit. Requires this number to
        actually have SMS capability enabled, which (as of December
        2025) needs SignalWire's own Campaign Registry (10DLC) brand +
        campaign registration first - see this module's own README.

        Refuses outright (raises, doesn't silently no-op) if `to`
        matches a partner who has replied STOP - SignalWire itself
        doesn't enforce this for us (confirmed against their own
        docs), so this is the one real enforcement point. A loud
        failure here is deliberate: swallowing a compliance block
        quietly is worse than a visible one a human notices.

        ``log_body``, when given, is what gets stored and logged in the
        contact's chatter in place of ``body``: for one-time codes, which
        staff must never be able to read back.

        ``odoo_sms_uuid`` marks one of Odoo's own texts (``sms.sms``): Odoo
        already shows those on the record they're about, so they aren't
        repeated on the contact, and delivery reports go back to them.
        """
        self.ensure_one()
        blocked = self._sms_blocked_partner(to)
        if blocked and blocked.sms_blocked:
            raise OptedOutError(_(
                "%(partner)s has opted out of SMS (replied STOP) - "
                "refusing to send.", partner=blocked.name))
        to = self._sms_e164(to, blocked)
        client = self.subproject_id.server_id._get_client()
        extra = {}
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        if base_url.startswith('https://'):
            # Without this SignalWire never reports delivery, and every
            # sent text stayed "queued" forever (found live 2026-11-12).
            extra['StatusCallback'] = f'{base_url}/signalwire/sms/status'
        result = client.compat_post(
            f'Accounts/{self.subproject_id.account_sid}/Messages.json',
            From=self.name, To=to, Body=body, **extra)
        message = self.env['signalwire.sms'].create({
            'phone_number_id': self.id,
            'direction': 'outbound',
            'from_number': self.name,
            'to_number': to,
            'body': body if log_body is None else log_body,
            'sid': result.get('sid'),
            'state': result.get('status'),
            'odoo_sms_uuid': odoo_sms_uuid,
        })
        message._log_to_partner_chatter(post=not odoo_sms_uuid)
        return message

    def action_configure_inbound_sms(self):
        """Points this number's incoming-message webhook at this
        database's /signalwire/sms/inbound, the messaging twin of
        signalwire_voip_click2call's action_configure_inbound_routing.

        Until 2026-11-09 nothing set this: the number had a Voice URL but
        no SMS URL, so SignalWire never passed inbound texts to Odoo and
        carrier-mandated HELP/STOP replies silently never happened.
        """
        self.ensure_one()
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        if not base_url.startswith('https://'):
            raise UserError(_(
                "The phone service can only reach a public HTTPS address, and this "
                "database's web.base.url is %(url)s.", url=base_url or _("not set")))
        client = self.subproject_id.server_id._get_client()
        client.compat_post(
            f'Accounts/{self.subproject_id.account_sid}/IncomingPhoneNumbers/{self.sid}.json',
            SmsUrl=f'{base_url}/signalwire/sms/inbound', SmsMethod='POST')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Incoming messages connected"),
                'message': _(
                    "Texts to %(number)s now come into Odoo at %(url)s.",
                    number=self.name, url=f'{base_url}/signalwire/sms/inbound'),
                'type': 'success',
                'sticky': False,
            },
        }
