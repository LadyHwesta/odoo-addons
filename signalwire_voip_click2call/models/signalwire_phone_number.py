# -*- coding: utf-8 -*-
import logging
from datetime import timedelta

import pytz

from odoo import _, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SignalWirePhoneNumber(models.Model):
    _inherit = 'signalwire.phone_number'
    _check_company_auto = True

    assigned_user_id = fields.Many2one(
        'res.users', string="User", check_company=True,
        help="Which user's softphone an inbound call to "
             "this number bridges to when Rings is set to \"A User\". "
             "That user needs a provisioned softphone "
             "first (their own user form's Preferences tab). Only "
             "users belonging to this number's own company can be "
             "picked - a single phone account can serve every "
             "company in a multi-company database, but each number "
             "still only ever rings its own company's people.")
    route_type = fields.Selection(
        [('user', "A User"), ('group', "A Call Group"), ('ivr', "An IVR Menu")],
        string="Rings", default='user', required=True,
        help="A single user's softphone (and desk phones), every "
             "member of a shared Call Group at once, or a caller-"
             "facing \"Press 1 for...\" menu.")
    call_group_id = fields.Many2one(
        'signalwire.call.group', string="Call Group", check_company=True,
        help="Every member's softphone (and desk phones) rings at "
             "once. Used when Rings is set to \"A Call Group\".")
    ivr_menu_id = fields.Many2one(
        'signalwire.ivr.menu', string="IVR Menu", check_company=True,
        help="Used when Rings is set to \"An IVR Menu\".")

    calendar_id = fields.Many2one(
        'resource.calendar', string="Business Hours",
        help="Optional. If set, a call arriving outside these hours "
             "uses the After-Hours routing below instead of the "
             "regular one above. Leave blank for a number that "
             "should always route the same way regardless of time.")
    after_hours_route_type = fields.Selection(
        [('user', "A User"), ('group', "A Call Group"), ('ivr', "An IVR Menu"),
         ('user_voicemail', "Straight to a User's Voicemail"),
         ('group_voicemail', "Straight to a Call Group's Voicemail")],
        string="After-Hours Rings", default='user',
        help="The two \"Straight to...\" options skip ringing "
             "entirely and record a message right away - the usual "
             "choice for after-hours, when nobody's actually expected "
             "to pick up. Reuses the same After-Hours User/Call Group "
             "field below as the target either way.")
    after_hours_user_id = fields.Many2one(
        'res.users', string="After-Hours User", check_company=True)
    after_hours_call_group_id = fields.Many2one(
        'signalwire.call.group', string="After-Hours Call Group", check_company=True)
    after_hours_ivr_menu_id = fields.Many2one(
        'signalwire.ivr.menu', string="After-Hours IVR Menu", check_company=True)

    robot_check = fields.Boolean(
        string="Robot Check for Unknown Callers",
        help="Callers whose number isn't on one of your contacts hear "
             "\"press 1 to continue\" before the call goes anywhere. "
             "Robocalls (like fake Google listing calls) can't press 1 "
             "and are hung up on; contacts go straight through.")

    hold_music = fields.Binary(
        string="Hold Music", attachment=True, copy=False,
        help="Looped for a caller parked by the receptionist panel "
             "(action_park) while checking whether a colleague can "
             "take the call. Leave unset to use silence between "
             "repeats of the hold message instead.")
    hold_music_filename = fields.Char(copy=False)
    hold_message_text = fields.Text(
        string="Hold Message (spoken)",
        # Not _()-wrapped: a field default is computed inside
        # _auto_init's own column-backfill pass, which runs for every
        # model on every registry load, in a dependency order this
        # module doesn't control. _() calls through to
        # env.user.read(...), which prefetches a batch of res.partner
        # columns - if another module's own new res.partner column
        # (added in the same multi-module upgrade batch) hasn't been
        # created yet at that exact point in the sequence, the whole
        # registry load dies. Confirmed live in production 2026-10-09.
        default="Please hold while we connect you.",
        help="Read aloud (text-to-speech) periodically while a caller "
             "is parked, alternating with the hold music above.")

    inbound_connected = fields.Boolean(
        string="Connected", readonly=True, copy=False,
        help="Whether this number's incoming calls have been pointed at this "
             "Odoo (Connect, once per number). After that, routing changes "
             "take effect as soon as they're saved: Odoo decides where each "
             "call goes at the moment it rings.")
    call_flow_summary = fields.Text(
        string="Where Calls Go", compute='_compute_call_flow_summary')
    company_closed_early = fields.Boolean(compute='_compute_call_flow_summary')

    def _route_phrase(self, route_type, target):
        if not target:
            return _("go nowhere yet (choose where below)")
        return {
            'user': _("ring %(name)s", name=target.name),
            'group': _("ring the %(name)s group", name=target.name),
            'ivr': _("play the %(name)s menu", name=target.name),
            'user_voicemail': _("go straight to %(name)s's voicemail", name=target.name),
            'group_voicemail': _("go straight to the %(name)s group's voicemail", name=target.name),
        }[route_type]

    def _compute_call_flow_summary(self):
        for number in self:
            closed_until = (number.company_id or self.env.company)._signalwire_closed_until()
            number.company_closed_early = bool(closed_until)
            day = number._route_phrase(*number._day_route())
            if not number.calendar_id:
                number.call_flow_summary = _("Calls %(day)s, at any time.", day=day)
                continue
            night = number._route_phrase(*number._after_hours_route())
            summary = _(
                "During %(hours)s, calls %(day)s. Outside those hours, calls %(night)s.",
                hours=number.calendar_id.name, day=day, night=night)
            if closed_until:
                summary = _(
                    "Closed early until %(until)s, so calls %(night)s. Otherwise: %(normal)s",
                    until=number._format_local(closed_until), night=night, normal=summary)
            number.call_flow_summary = summary

    def _format_local(self, dt):
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        return pytz.UTC.localize(dt).astimezone(tz).strftime('%a %I:%M %p').replace(' 0', ' ')

    def _is_within_business_hours(self):
        """True if "now" falls inside this number's own Business
        Hours calendar - always True if none is set (a number with
        no calendar is always "open"). Uses resource.calendar's own
        attendance-interval API (the same mechanism core itself uses
        for working-hours checks) rather than a hand-rolled day/time
        comparison, so holiday/leave records already attached to the
        calendar are respected automatically.
        """
        self.ensure_one()
        if not self.calendar_id:
            return True
        if (self.company_id or self.env.company)._signalwire_closed_until():
            return False
        now = fields.Datetime.now().replace(tzinfo=pytz.UTC)
        intervals = self.calendar_id._attendance_intervals_batch(
            now, now + timedelta(minutes=1))
        return bool(intervals.get(False))

    def _signalwire_next_opening(self):
        """When this number's phones next open (naive UTC): now if they're
        open, else the start of the next business-hours period (respecting
        the calendar's time off and a "closed early" until), looking up to
        two weeks ahead. Now if no business hours are set."""
        self.ensure_one()
        now = fields.Datetime.now()
        if not self.calendar_id:
            return now
        start = max(now, (self.company_id or self.env.company)._signalwire_closed_until() or now)
        start_utc = start.replace(tzinfo=pytz.UTC)
        intervals = self.calendar_id._work_intervals_batch(
            start_utc, start_utc + timedelta(days=14)).get(False)
        for interval_start, interval_stop, _meta in intervals or []:
            if interval_stop > start_utc:
                return max(interval_start, start_utc).astimezone(pytz.UTC).replace(tzinfo=None)
        return start

    def _effective_route(self):
        """(route_type, target) actually in effect right now for this
        number - the day-mode routing fields above, or the after-
        hours ones instead if a Business Hours calendar is set and
        "now" falls outside it (or the company closed early). `target`
        is a res.users, signalwire.call.group, or signalwire.ivr.menu
        record (possibly empty, if that side was never configured).
        """
        self.ensure_one()
        if self.calendar_id and not self._is_within_business_hours():
            return self._after_hours_route()
        return self._day_route()

    def _day_route(self):
        self.ensure_one()
        if self.route_type == 'group':
            return 'group', self.call_group_id
        if self.route_type == 'ivr':
            return 'ivr', self.ivr_menu_id
        return 'user', self.assigned_user_id

    def _after_hours_route(self):
        self.ensure_one()
        if self.after_hours_route_type == 'group':
            return 'group', self.after_hours_call_group_id
        if self.after_hours_route_type == 'ivr':
            return 'ivr', self.after_hours_ivr_menu_id
        if self.after_hours_route_type == 'user_voicemail':
            return 'user_voicemail', self.after_hours_user_id
        if self.after_hours_route_type == 'group_voicemail':
            return 'group_voicemail', self.after_hours_call_group_id
        return 'user', self.after_hours_user_id

    def _signalwire_set_status_callback(self):
        """Points each connected number's call status callback at this
        Odoo (also set by Connect). Numbers connected before 19.0.4.14.0
        get it on upgrade. A failure is logged, never raised: the cleanup
        job still ends calls, just a few minutes later."""
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for number in self.filtered('inbound_connected'):
            try:
                number.subproject_id.server_id._get_client().compat_post(
                    f'Accounts/{number.subproject_id.account_sid}/'
                    f'IncomingPhoneNumbers/{number.sid}.json',
                    StatusCallback=f'{base_url}/signalwire/voice/status',
                    StatusCallbackMethod='POST')
            except Exception as exc:  # noqa: BLE001 - see docstring
                _logger.warning(
                    "SignalWire: couldn't set the status callback on %s: %s",
                    number.name, exc)

    ROUTING_FIELDS = (
        'route_type', 'assigned_user_id', 'call_group_id', 'ivr_menu_id', 'calendar_id',
        'after_hours_route_type', 'after_hours_user_id', 'after_hours_call_group_id',
        'after_hours_ivr_menu_id',
    )

    def write(self, vals):
        if any(field in vals for field in self.ROUTING_FIELDS):
            self._check_not_customer()
        return super().write(vals)

    def action_configure_inbound_routing(self):
        """Points this number's Voice URL at this database's own
        /signalwire/voice/inbound webhook - a standard Twilio-
        compatible mechanism (SignalWire POSTs call details there on
        every inbound call, expecting cXML back; well-documented,
        unlike several other things in this project, so not something
        that needed live-verification the way the SIP/WSS hostname
        did). Requires web.base.url to actually be a public, reachable
        HTTPS address - a local dev instance can save this, but
        SignalWire obviously can't reach it until this Odoo is
        actually public.
        """
        # From here it would point a customer's calls at this Odoo.
        self._check_not_customer()
        self.ensure_one()
        route_type, target = self._day_route()
        if not target:
            raise UserError(_(
                "Set who, which Call Group, or which IVR Menu %(number)s should ring.",
                number=self.name))
        if route_type == 'user' and not target.voip_username:
            raise UserError(_(
                "%(user)s doesn't have a softphone provisioned yet - "
                "use \"Set Up Softphone\" on their user form first.",
                user=target.name))
        if route_type == 'group' and not target.member_ids.filtered('voip_username'):
            raise UserError(_(
                "%(group)s has no members with a softphone provisioned yet.",
                group=target.name))
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        client = self.subproject_id.server_id._get_client()
        client.compat_post(
            f'Accounts/{self.subproject_id.account_sid}/'
            f'IncomingPhoneNumbers/{self.sid}.json',
            VoiceUrl=f'{base_url}/signalwire/voice/inbound',
            # Tells us the moment a call ends, however it ended.
            StatusCallback=f'{base_url}/signalwire/voice/status',
            StatusCallbackMethod='POST')
        self.inbound_connected = True
        # A real, pre-existing gap: this call previously returned nothing
        # at all on success - no error, no confirmation, nothing visibly
        # different on screen, so from the user's own point of view
        # clicking the button "did nothing" even when it worked
        # perfectly. A plain toast closes that gap.
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Connected"),
                'message': _(
                    "Calls to %(number)s now come to this Odoo. From here on, "
                    "changes to where they go take effect as soon as you save.",
                    number=self.name),
                'type': 'success',
                'sticky': False,
            },
        }
