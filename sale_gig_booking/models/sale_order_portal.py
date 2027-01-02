# -*- coding: utf-8 -*-
import re
from datetime import timedelta

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date, format_time

from .gig_booking_mixin import hours_to_time

INVITE_GAP = timedelta(minutes=10)


class SaleOrder(models.Model):
    """What the client sees of their gig in the portal: one heading and one
    set of tabs on every page. Other add-ons add their tab and their steps."""
    _inherit = 'sale.order'

    gig_portal_invited = fields.Datetime(copy=False, readonly=True, string="Portal Sign-in Link Sent")

    def _gig_clock(self, hours):
        """7:00 PM, or 19:00 where that's how the time is written."""
        text = format_time(self.env, hours_to_time(hours), time_format='short')
        return text[1:] if text[0] == '0' and text[-1].isalpha() else text

    def _gig_window_hours(self):
        """The event's start and end in hours from its first midnight (an end
        after midnight is above 24), or the whole day when no times are set."""
        self.ensure_one()
        start, end = self.gig_start_hour, self.gig_end_hour
        if not start and not end:
            return 0.0, 23.75
        if end == start:
            return start, start + 4  # no end given: the same 4 hours as gig_end
        return start, end if end > start else end + 24

    def _gig_time_choices(self):
        """The times of the event every 15 minutes, its start and end included."""
        start, end = (round(h * 60) for h in self._gig_window_hours())
        minutes = [start, *range(start // 15 * 15 + 15, end, 15), end]
        return [self._gig_clock(m % 1440 / 60) for m in minutes]

    def _gig_read_time(self, text):
        """A time as people type it (7:15 PM, 7pm, 19:15, noon) as (hour of
        the day, False), or (None, what's wrong). Without AM or PM it's the
        one during the event."""
        text = ' '.join((text or '').lower().split())
        named = {'noon': 12.0, 'midnight': 0.0}
        if text in named:
            return named[text], False
        match = re.fullmatch(r'(\d{1,2})(?:[:.]?(\d{2})(?::\d{2})?)? ?(?:([ap])\.?(?:m\.?)?)?', text)
        hour, minute = (int(match[1]), int(match[2] or 0)) if match else (99, 99)
        half = match and match[3]
        if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
            return None, _("We couldn't read that time. Try it like %s.", self._gig_clock(19.25))
        part = minute / 60
        if half:
            return hour % 12 + (12 if half == 'p' else 0) + part, False
        if hour == 0 or hour > 12 or not self._gig_clock(13)[-1].isalpha():
            return hour + part, False  # 24-hour: nothing to guess
        start, end = self._gig_window_hours()
        morning = hour % 12 + part
        during = [h for h in (morning, morning + 12)
                  if start - 1e-6 <= h <= end + 1e-6 or start - 1e-6 <= h + 24 <= end + 1e-6]
        if len(during) != 1:
            return None, _("Is that AM or PM? Add it to the time, like %s.", self._gig_clock(19.25))
        return during[0], False

    def _gig_portal_title(self):
        self.ensure_one()
        kind = dict(self._fields['gig_type']._description_selection(self.env)).get(self.gig_type)
        if not kind or self.gig_type == 'other':
            kind = _("Your event")
        return _("%(event)s at %(venue)s", event=kind, venue=self.venue_name) if self.venue_name else kind

    def _gig_portal_times(self):
        self.ensure_one()
        if not self.gig_start_hour and not self.gig_end_hour:
            return ''
        if self.gig_start_hour == self.gig_end_hour:
            return _("from %s", self._gig_clock(self.gig_start_hour))
        return _("%(start)s to %(end)s", start=self._gig_clock(self.gig_start_hour),
                 end=self._gig_clock(self.gig_end_hour))

    def _gig_portal_date(self):
        self.ensure_one()
        return format_date(self.env, self.gig_date, date_format='full') if self.gig_date else ''

    def _gig_is_past(self):
        self.ensure_one()
        return bool(self.gig_end and self.gig_end < fields.Datetime.now())

    def _gig_portal_status(self):
        """(words, Bootstrap colour) for the badge next to the title."""
        self.ensure_one()
        if self.state == 'cancel':
            return _("Cancelled"), 'secondary'
        if self._gig_is_past():
            return _("Past event"), 'secondary'
        if self.state == 'sale':
            return _("Booked"), 'success'
        if self.is_expired:
            return _("Quote expired"), 'secondary'
        if self._has_to_be_signed():
            return _("Waiting for your signature"), 'warning'
        if self._has_to_be_paid():
            return _("Waiting for your payment"), 'warning'
        return _("Not booked yet"), 'warning'

    def _gig_portal_tabs(self):
        """The pages of this gig: dicts with key, label, url, sequence and
        perhaps a count. Hook for other add-ons."""
        self.ensure_one()
        return [
            {'key': 'overview', 'label': _("Overview"), 'sequence': 0,
             'url': self.get_portal_url(suffix='/event')},
            {'key': 'timeline', 'label': _("Timeline"), 'sequence': 20,
             'url': self.get_portal_url(suffix='/timeline')},
            {'key': 'quote', 'label': _("Order & payments") if self.state == 'sale' else _("Quote"),
             'sequence': 50, 'url': self.get_portal_url()},
        ]

    def _gig_portal_steps(self):
        """What the client has done and still has to do: dicts with text, done,
        url, button and sequence. Hook for other add-ons."""
        self.ensure_one()
        if self.state == 'cancel':
            return []
        steps = []
        url = self.get_portal_url()
        booked = self.state == 'sale'
        if booked or not self.is_expired:
            if self._has_to_be_signed():
                steps.append({'text': _("Read and sign your quote"), 'done': False, 'url': url,
                              'button': _("Sign"), 'sequence': 10})
            elif self.signature:
                steps.append({'text': _("Quote signed"), 'done': True, 'sequence': 10})
            if not booked and self.require_payment and self.amount_total:
                text = _("Pay to book your date") if self.prepayment_percent == 1.0 else _(
                    "Pay the deposit to book your date")
                ready = self._has_to_be_paid() and not self._has_to_be_signed()
                steps.append({'text': text, 'done': False, 'url': ready and url, 'button': _("Pay"),
                              'sequence': 20})
            elif booked:
                steps.append({'text': _("Date booked"), 'done': True, 'sequence': 20})
        for invoice in self.invoice_ids:
            if invoice.state == 'posted' and invoice.move_type == 'out_invoice' and invoice.amount_residual > 0 \
                    and invoice.payment_state not in ('in_payment', 'paid', 'reversed'):
                amount = invoice.currency_id.format(invoice.amount_residual)
                due = invoice.invoice_date_due
                steps.append({
                    'text': _("Pay %(amount)s by %(date)s", amount=amount, date=format_date(self.env, due))
                    if due else _("Pay %s", amount),
                    'done': False, 'url': invoice.get_portal_url(), 'button': _("See the invoice"),
                    'sequence': 30})
        if self._gig_client_edit_open():
            count = len(self.gig_timeline_ids)
            steps.append({
                'text': _("Timeline: %s planned", count) if count else _(
                    "Plan your timeline: entrance, first dance, toasts, last song"),
                'done': bool(count), 'url': self.get_portal_url(suffix='/timeline'),
                'button': _("Change") if count else _("Plan it"), 'sequence': 60})
        return steps

    def _gig_portal_account(self):
        """The sign-in of the client this order belongs to, if they have one."""
        self.ensure_one()
        return self.sudo().partner_id.user_ids[:1]

    def _gig_invite_client(self):
        """Email the client a link to set a password, so they can see all their
        events. Only ever to the address on their own contact: whoever holds
        the order's link may not be the client. An error message, or False."""
        self.ensure_one()
        order = self.sudo().with_company(self.company_id)
        if order._gig_portal_account():
            return False if order.gig_portal_invited else _("You already have an account. Sign in to see your events.")
        if order.gig_portal_invited and order.gig_portal_invited > fields.Datetime.now() - INVITE_GAP:
            return False
        wizard = self.env['portal.wizard'].sudo().with_company(self.company_id).create({
            'partner_ids': [(6, 0, order.partner_id.ids)]})
        try:
            wizard.user_ids.filtered(lambda u: u.partner_id == order.partner_id).action_grant_access()
        except UserError:
            # No usable address, or another contact already signs in with it.
            return _("We couldn't set up your sign-in. Please contact us and we'll sort it out.")
        order.gig_portal_invited = fields.Datetime.now()
        return False
