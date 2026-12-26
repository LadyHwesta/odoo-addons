# -*- coding: utf-8 -*-
import logging

import requests

from odoo import _, api, models, fields
from odoo.exceptions import UserError

from odoo.addons.signalwire_voip.models.signalwire_api import SignalWireAPIError

_logger = logging.getLogger(__name__)

WEBHOOK_TIMEOUT = 10
# The error code for a text the phone carrier filtered as spam.
CARRIER_BLOCKED = '30007'

# The standard CTIA-recognized keyword families for carrier-mandated
# SMS compliance - matched case-insensitively against the whole
# (trimmed) message body, not a substring, so a customer's own
# unrelated reply that happens to contain "stop" somewhere never
# triggers this by accident.
STOP_KEYWORDS = {'stop', 'stopall', 'unsubscribe', 'cancel', 'end', 'quit'}
START_KEYWORDS = {'start', 'yes', 'unstop'}
HELP_KEYWORDS = {'help', 'info'}


class SignalWireSms(models.Model):
    """One SMS, sent or received, through a SignalWire number - the
    audit trail behind both use cases this module supports (team
    messages logged to a partner's chatter, and a resold customer's
    own message history on their portal page). Not itself a chatter-
    enabled record - the actual chatter message goes on whichever
    res.partner gets matched, via _log_to_partner_chatter().
    """
    _name = 'signalwire.sms'
    _description = 'SMS'
    _order = 'create_date desc'
    _rec_name = 'body'

    phone_number_id = fields.Many2one(
        'signalwire.phone_number', required=True, ondelete='cascade',
        help="Which of our phone numbers this message was sent "
             "from or received on.")
    direction = fields.Selection(
        [('outbound', 'Outbound'), ('inbound', 'Inbound')], required=True)
    from_number = fields.Char(required=True)
    to_number = fields.Char(required=True)
    other_number = fields.Char(
        compute='_compute_other_number',
        help="The other side's number: who sent it, or who it went to.")
    body = fields.Text(required=True)
    def action_check_status(self):
        """Asks SignalWire for the current status of the selected sent
        texts - for ones sent before delivery reports were requested,
        which otherwise stay "queued"."""
        for message in self.filtered(lambda m: m.direction == 'outbound' and m.sid):
            subproject = message.phone_number_id.subproject_id
            result = subproject.server_id._get_client().compat_get(
                f'Accounts/{subproject.account_sid}/Messages/{message.sid}.json')
            status, error = result.get('status'), result.get('error_code')
            if status:
                message._set_delivery_status(status, error)
        return True

    def _set_delivery_status(self, status, error=None):
        """Keep the phone service's report, and pass it on to the Odoo text
        this was sent for, so its icon in the chatter tells the truth."""
        self.ensure_one()
        self.state = f'{status} ({error})' if error else status
        if not self.odoo_sms_uuid:
            return
        tracker = self.env['sms.tracker'].sudo().search(
            [('sms_uuid', '=', self.odoo_sms_uuid)], limit=1)
        if not tracker:
            return
        if status == 'delivered':
            tracker._action_update_from_sms_state('sent')
        elif status in ('undelivered', 'failed'):
            if str(error or '') == CARRIER_BLOCKED:
                outcome, reason = 'rejected', _("The phone carrier blocked this text as possible spam.")
            else:
                outcome, reason = 'not_delivered', _("The phone carrier couldn't deliver this text.")
            if error:
                reason = f'{reason} ({error})'
            tracker.with_context(
                sms_known_failure_reason=reason)._action_update_from_provider_error(outcome)

    @api.depends('direction', 'from_number', 'to_number')
    def _compute_other_number(self):
        for message in self:
            message.other_number = (message.from_number if message.direction == 'inbound'
                                    else message.to_number)

    sid = fields.Char(string="SID", help="The phone provider's ID for this message.")
    state = fields.Char(
        help="The phone service's delivery status for an outbound message "
             "(queued/sent/delivered/failed/...), or \"received\" for "
             "an inbound one.")
    partner_id = fields.Many2one(
        'res.partner',
        help="Best-effort match against the other party's number - "
             "see _log_to_partner_chatter for how, and its limits.")
    odoo_sms_uuid = fields.Char(
        index='btree_not_null', readonly=True, copy=False,
        help="The Odoo text this was sent for, when it was one of Odoo's own "
             "(sms.sms), so delivery reports reach it.")
    webhook_status = fields.Char(
        readonly=True,
        help="Outcome of forwarding this message to the owning "
             "number's configured webhook, if any - blank if no "
             "webhook is configured, \"forwarded\" on success, or the "
             "error otherwise. For troubleshooting a customer's own "
             "integration, not something they need to act on from "
             "Odoo's side.")

    user_id = fields.Many2one(
        'res.users', string="Assigned To", index=True,
        help="Who answers this text. An incoming text to a number that rings "
             "one person goes to that person; others stay unassigned until "
             "someone takes them.")
    handled = fields.Boolean(
        index=True,
        help="Answered or dealt with. Sent texts, and STOP/START/HELP "
             "replies the system answers itself, count as handled.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('direction') == 'outbound':
                vals.setdefault('handled', True)
            elif vals.get('direction') == 'inbound' and 'user_id' not in vals and vals.get('phone_number_id'):
                vals['user_id'] = self.env['signalwire.phone_number'].browse(
                    vals['phone_number_id'])._sms_default_user().id
        return super().create(vals_list)

    def action_take(self):
        """Assign the texts to me."""
        self.write({'user_id': self.env.uid})
        return True

    def action_mark_handled(self):
        self.write({'handled': True})
        return True

    def action_reply(self):
        """Reply from the number the text came in on; replying handles it."""
        self.ensure_one()
        self.write({'handled': True, 'user_id': self.user_id.id or self.env.uid})
        return {
            'type': 'ir.actions.act_window', 'res_model': 'signalwire.sms.compose',
            'name': _("Reply by Text"), 'view_mode': 'form', 'target': 'new',
            'context': {'default_partner_id': self.partner_id.id, 'default_to': self.other_number,
                        'default_phone_number_id': self.phone_number_id.id},
        }

    def _log_to_partner_chatter(self, post=True):
        """Best-effort match this message to a res.partner by the
        *other* party's number, and log it as a chatter message there.
        Matching is deliberately loose (last 10 digits, comparing
        digits-only on both sides) rather than an exact string match -
        the same "best-effort, not bulletproof" approach this project
        already takes for phone formatting elsewhere
        (res.partner._namecheap_format_phone), since a partner's own
        ``phone`` field is free text and SignalWire's E.164 format
        won't match it exactly. (Odoo 19 dropped the separate
        ``mobile`` field on res.partner - ``phone`` is the only one
        left to match against.)

        SQL's ``like`` compares against the field's *stored* text
        as-is, punctuation and all - "5556102107" is not a substring
        of the literal string "+1 (555) 610-2107" even though the
        digits match, since ") " and "-" break up the run. So this
        narrows candidates via a ``like`` on just the last 4 digits
        (almost always still contiguous even in a formatted number),
        then does the real comparison in Python against each
        candidate's own digits-only number.
        """
        for message in self:
            other_number = (
                message.to_number if message.direction == 'outbound'
                else message.from_number)
            digits = ''.join(filter(str.isdigit, other_number))[-10:]
            if not digits:
                continue
            last_four = digits[-4:]
            candidates = self.env['res.partner'].search([('phone', 'like', last_four)])
            partner = candidates.filtered(
                lambda p: ''.join(filter(str.isdigit, p.phone or ''))[-10:] == digits
            )[:1]
            if not partner:
                continue
            message.partner_id = partner
            if not post:
                continue
            label = _("SMS to %(number)s", number=other_number) if \
                message.direction == 'outbound' else \
                _("SMS from %(number)s", number=other_number)
            partner.message_post(body=f"{label}: {message.body}")

    def _handle_inbound_keywords(self):
        """Carrier-mandated STOP/START/HELP keyword handling -
        SignalWire does not intercept these for us (confirmed against
        their own docs: "customers are responsible for handling
        inbound stop requests"), so this is this module's own
        enforcement point. Call *after* _log_to_partner_chatter, so
        `partner_id` is already resolved (same best-effort digits-only
        matching, not reattempted here).

        The confirmation/help reply is sent before updating
        `sms_blocked` for STOP, not after - send_sms itself refuses to
        send to an already-blocked partner, so sending the STOP
        confirmation *after* setting the flag would block its own
        reply. A failed reply (e.g. the 10DLC campaign not approved
        yet) never blocks the state change itself - a customer's STOP
        request is honored either way, same "best-effort, log on
        failure" shape as this model's own webhook forwarding.
        """
        for message in self:
            if message.direction != 'inbound':
                continue
            keyword = (message.body or '').strip().lower()
            number = message.phone_number_id
            if keyword in STOP_KEYWORDS | START_KEYWORDS | HELP_KEYWORDS:
                message.handled = True  # the system answers these itself
            if keyword in STOP_KEYWORDS:
                message._send_keyword_reply(number.sms_stop_reply_text)
                if message.partner_id:
                    message.partner_id.sms_blocked = True
            elif keyword in START_KEYWORDS:
                handled = False
                if message.partner_id:
                    message.partner_id.sms_blocked = False
                    # "YES" is both a carrier START word and the answer to a
                    # double opt-in question, so give that flow its turn
                    # first; it used to never see a "YES".
                    handled = message.partner_id._sms_handle_custom_keyword(keyword)
                if not handled:
                    message._send_keyword_reply(number.sms_start_reply_text)
            elif keyword in HELP_KEYWORDS:
                message._send_keyword_reply(number.sms_help_reply_text)
            elif message.partner_id and message.partner_id._sms_handle_custom_keyword(keyword):
                message.handled = True

    def _send_keyword_reply(self, body):
        self.ensure_one()
        if not body:
            return
        try:
            self.phone_number_id.send_sms(self.from_number, body)
        except (UserError, SignalWireAPIError) as exc:
            _logger.warning(
                "SignalWire: keyword reply to %s not sent: %s", self.from_number, exc)

    def _forward_to_customer_webhook(self):
        """Best-effort forward of an inbound message to whatever URL
        the owning number's customer configured (self-service, via
        their portal page) - fire-and-forget, logged on failure rather
        than raised, since a customer's own endpoint being down
        shouldn't break receiving the SMS in Odoo itself.
        """
        for message in self:
            url = message.phone_number_id.sms_webhook_url
            if not url:
                continue
            try:
                requests.post(url, json={
                    'from': message.from_number,
                    'to': message.to_number,
                    'body': message.body,
                    'sid': message.sid,
                    'received_at': fields.Datetime.to_string(message.create_date),
                }, timeout=WEBHOOK_TIMEOUT)
            except requests.RequestException as exc:
                _logger.warning(
                    "SignalWire: failed to forward inbound SMS %s to %s: %s",
                    message.id, url, exc)
                message.webhook_status = str(exc)
            else:
                message.webhook_status = 'forwarded'
