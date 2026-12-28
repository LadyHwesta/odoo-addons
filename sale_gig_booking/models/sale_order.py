# -*- coding: utf-8 -*-
import re
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import is_html_empty

from .gig_booking_mixin import hours_to_time

BALANCE_SUMMARY = "Invoice the balance"


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'gig.booking.mixin']

    is_gig = fields.Boolean(compute='_compute_is_gig', store=True)
    gig_event_id = fields.Many2one('event.event', string="Promoted As", copy=False)
    # The load-in sheet: what the crew needs on the day.
    gig_load_in_hour = fields.Float(string="Load-in", help="Time of day you can start setting up.")
    gig_contact_name = fields.Char(string="On-site Contact",
                                   help="Who to ask for on the day: venue manager, planner...")
    gig_contact_phone = fields.Char(string="On-site Phone")
    gig_load_in_notes = fields.Text(
        string="Load-in Notes", help="Parking, entrance, stairs or lift, power, curfew...")
    gig_timeline_ids = fields.One2many('gig.timeline.line', 'order_id', string="Timeline", copy=True)
    gig_event_private = fields.Boolean(related='gig_event_id.gig_private', string="Private Event")
    gig_on_event = fields.Boolean(
        compute='_compute_gig_on_event',
        help="The timeline, gear and music are on the event, so the order doesn't show them.")
    # This gig's own terms: they start from the company's settings and can be
    # changed on the quote for this gig only.
    gig_min_hours = fields.Float(
        string="Minimum Hours", compute='_compute_gig_terms', store=True, readonly=False,
        help="Hourly gig products never bill fewer hours than this. Starts from Settings.")
    gig_balance_days = fields.Integer(
        string="Invoice Balance Before (days)", compute='_compute_gig_terms', store=True, readonly=False,
        help="A to-do to invoice what's left is created this many days before the gig. Starts from Settings.")

    @api.depends('gig_date')
    def _compute_is_gig(self):
        for order in self:
            order.is_gig = bool(order.gig_date)

    @api.depends('gig_event_id.gig_order_ids.state')
    @api.depends_context('uid')
    def _compute_gig_on_event(self):
        """Only for people who can open the event, and only for the order
        the event shows: nobody loses sight of a gig's timeline."""
        can_open = self.env['event.event'].has_access('write')
        for order in self:
            order.gig_on_event = bool(
                can_open and order.gig_event_id and order.gig_event_id.gig_order_id == order._origin)

    @api.depends('company_id')
    def _compute_gig_terms(self):
        for order in self:
            company = order.company_id or self.env.company
            order.gig_min_hours = company.gig_min_hours
            order.gig_balance_days = company.gig_balance_days

    def _gig_own_ids(self):
        return self.ids, self.gig_event_id.ids

    def action_confirm(self):
        """Never book a date twice by accident: a person confirming is
        stopped and shown what's in the way (Confirm Anyway overrides).
        Confirmation by a paid deposit (the system, not a person) goes
        through, with a warning and a to-do, since the customer has paid."""
        clashing = self.filtered('gig_has_conflict')
        if clashing and not self.env.context.get('gig_conflict_ok'):
            if not self.env.su:
                raise UserError(_(
                    "%(order)s clashes with:\n%(what)s\n\nMove the date, or use Confirm Anyway.",
                    order=clashing[0].name, what=clashing[0].gig_conflict_summary))
            for order in clashing:
                order.message_post(body=_("Booked by the deposit, but it clashes with: %(what)s",
                                          what=order.gig_conflict_summary))
                order.activity_schedule(
                    'mail.mail_activity_data_warning', user_id=order.user_id.id or self.env.uid,
                    summary=_("Double booking"), note=order.gig_conflict_summary)
        result = super().action_confirm()
        # Booked again after a cancellation: its private event is back on.
        self._gig_private_events().filtered(
            lambda e: e.kanban_state == 'cancel').write({'kanban_state': 'normal'})
        self._gig_booked_todos()
        return result

    def write(self, vals):
        """The event follows the gig when its date or times change, unless
        the event has times of its own (a festival you play one night of)."""
        follow = self.browse()
        if {'gig_date', 'gig_start_hour', 'gig_end_hour'} & set(vals):
            follow = self.filtered(lambda o: o.gig_event_id and o.gig_start and (
                o.gig_event_id.date_begin, o.gig_event_id.date_end) == (o.gig_start, o.gig_end))
        result = super().write(vals)
        for order in follow.filtered(lambda o: o.gig_start and o.gig_end):
            event = order.gig_event_id.sudo()
            if (event.date_begin, event.date_end) != (order.gig_start, order.gig_end):
                event.write({'date_begin': order.gig_start, 'date_end': order.gig_end})
        return result

    def _action_cancel(self):
        """A private event is only there to run the gig: it's off too, and no
        longer blocks the date."""
        result = super()._action_cancel()
        self._gig_private_events().filtered(
            lambda e: e.kanban_state != 'cancel').write({'kanban_state': 'cancel'})
        return result

    def _gig_private_events(self):
        return self.gig_event_id.sudo().filtered('gig_private')

    def action_confirm_gig_anyway(self):
        return self.with_context(gig_conflict_ok=True).action_confirm()

    def action_promote_gig(self):
        """A confirmed public gig: a draft Appearance on the website, filled
        in from the gig (venue, times) and the press kit (bio, photo), to
        add the host's link and flyer and publish."""
        self.ensure_one()
        if not self.gig_event_id:
            self.gig_event_id = self.env['event.event'].create(self._gig_event_vals())
        elif self.gig_event_id.gig_private:
            self._gig_open_up_event()
        return self.action_view_gig_event()

    def action_create_gig_event(self):
        """An event only you see, to run the gig from: its timeline, gear and
        music. Promote It can turn it into a public one later."""
        self.ensure_one()
        if self.state != 'sale' or not self.is_gig:
            raise UserError(_("Book the gig first, then create its event."))
        if not self.gig_event_id:
            self.gig_event_id = self.env['event.event'].create(self._gig_private_event_vals())
        return self.action_view_gig_event()

    def action_view_gig_event(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'event.event',
            'res_id': self.gig_event_id.id, 'view_mode': 'form', 'target': 'current',
        }

    def action_print_gig_sheet(self):
        return self.env.ref('sale_gig_booking.action_report_gig_load_in').report_action(self)

    def _gig_private_name(self):
        """"Wedding: Maya & Jordan". Names the client, so it's replaced when
        the event is promoted."""
        kind = dict(self._fields['gig_type']._description_selection(self.env)).get(self.gig_type) or _("Gig")
        return _("%(kind)s: %(client)s", kind=kind, client=self.partner_id.name)

    def _gig_private_event_vals(self):
        self.ensure_one()
        venue = self._gig_venue_partner()
        return {
            'name': self._gig_private_name(), 'gig_private': True,
            'is_appearance': True, 'appearance_entry': 'free',
            'appearance_host_id': self.partner_id.commercial_partner_id.id,
            'address_id': venue.id, 'date_begin': self.gig_start, 'date_end': self.gig_end,
            'date_tz': self.company_id._gig_tz(), 'company_id': self.company_id.id,
            'user_id': self.user_id.id or self.env.uid, 'website_published': False,
        }

    def _gig_open_up_event(self):
        """Promote a private event: filled in like a new one, still not
        published, keeping what was typed on it."""
        self.ensure_one()
        event, vals = self.gig_event_id, self._gig_event_vals()
        for name in ('date_begin', 'date_end', 'website_published'):
            vals.pop(name, None)
        for name in ('address_id', 'subtitle', 'website_cover_image'):
            if event[name]:
                vals.pop(name, None)
        if not is_html_empty(event.description):
            vals.pop('description', None)
        if event.name != self._gig_private_name():
            vals.pop('name', None)
        event.write(dict(vals, gig_private=False))

    def _gig_press_kit(self):
        """The press kit of this gig's website (or the company's only
        website), when website_press_kit is installed: not a dependency."""
        if 'website.press.kit' not in self.env:
            return None
        Kit = self.env['website.press.kit'].sudo()
        website = self.website_id if 'website_id' in self._fields else self.env['website']
        if not website:
            website = self.env['website'].sudo().search([('company_id', '=', self.company_id.id)])
        kit = Kit.search([('website_id', 'in', website.ids)], limit=1) if website else Kit
        return kit or None

    def _gig_act_name(self, kit):
        if kit:
            return kit.name
        website = self.website_id if 'website_id' in self._fields else False
        return (website and website.name) or self.company_id.name

    def _gig_event_vals(self):
        self.ensure_one()
        kit = self._gig_press_kit()
        act = self._gig_act_name(kit)
        venue = self._gig_venue_partner()
        where = venue.name if venue else (self.venue_name or self.partner_id.commercial_partner_id.name)
        description = Markup('<p>%s</p>') % _("%(act)s, live at %(where)s.", act=act, where=where)
        if kit and not is_html_empty(kit.bio):
            description += kit.bio
        vals = {
            'name': _("%(act)s at %(where)s", act=act, where=where),
            'subtitle': kit.tagline if kit and kit.tagline else False,
            'description': description,
            'is_appearance': True,
            'appearance_host_id': self.partner_id.commercial_partner_id.id,
            'appearance_entry': 'free',
            'address_id': venue.id if venue else False,
            'date_begin': self.gig_start,
            'date_end': self.gig_end,
            'website_published': False,
            'website_id': self.website_id.id if 'website_id' in self._fields else False,
        }
        photo = kit and kit.photo_ids[:1]
        if photo:
            vals['website_cover_image'] = photo.image_display
        return vals

    def _gig_venue_partner(self):
        """The venue as a contact, for the event's Location: the client
        when they are the venue (a bar or club booking you), else a contact
        with the venue's name, made from the address on the gig if there's
        none yet. Empty when the gig names no venue and the client has no
        address."""
        self.ensure_one()
        client = self.partner_id.commercial_partner_id
        name = (self.venue_name or '').strip()
        if not name:
            return client if client.street else self.env['res.partner']
        if name.lower() == (client.name or '').strip().lower():
            return client
        Partner = self.env['res.partner']
        found = Partner.search([('name', '=ilike', name), ('is_company', '=', True)], limit=1) \
            or Partner.search([('name', '=ilike', name)], limit=1)
        if found:
            return found
        return Partner.create(dict(self._gig_parse_address(self.venue_address),
                                   name=name, is_company=True))

    def _gig_parse_address(self, text):
        """Address fields from the free-text venue address, as well as it
        reads: first line or comma part is the street, the next the city,
        and a US "CA 95401" ending the state and ZIP. What doesn't fit stays
        in the second street line, so nothing typed is lost."""
        parts = [p.strip() for p in re.split(r'[\n,]+', text or '') if p.strip()]
        vals = {}
        if not parts:
            return vals
        tail = re.fullmatch(r'(.*?)\s*\b([A-Za-z]{2})\s+(\d{5}(?:-\d{4})?)', parts[-1])
        if tail and len(parts) > 1:
            parts.pop()
            if tail.group(1):
                parts.append(tail.group(1))  # "Santa Rosa CA 95401": the city
            us = self.env.ref('base.us', raise_if_not_found=False)
            state = us and self.env['res.country.state'].search(
                [('country_id', '=', us.id), ('code', '=ilike', tail.group(2))], limit=1)
            vals.update(zip=tail.group(3), country_id=us.id if us else False,
                        state_id=state.id if state else False)
        vals['street'] = parts.pop(0)
        if parts:
            vals['city'] = parts.pop()
        if parts:
            vals['street2'] = ', '.join(parts)
        return vals

    @api.onchange('sale_order_template_id')
    def _onchange_sale_order_template_id(self):
        result = super()._onchange_sale_order_template_id()
        self.order_line._gig_set_hours()
        return result

    def _gig_billable_hours(self):
        """The gig's length in hours (to the quarter hour), at least the
        gig's minimum; 0 when the gig has no times yet."""
        self.ensure_one()
        if not (self.gig_start and self.gig_end):
            return 0.0
        hours = round((self.gig_end - self.gig_start).total_seconds() / 900) / 4
        return max(hours, self.gig_min_hours)

    def _gig_booked_todos(self):
        """The products' 'To-do When Booked', once per product."""
        for order in self.filtered('is_gig'):
            for product in order.order_line.product_id.product_tmpl_id:
                text = (product.gig_booked_todo or '').strip()
                if not text:
                    continue
                title, _sep, note = text.partition('\n')
                order.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=order.user_id.id or self.env.uid,
                    summary=title.strip()[:120], note=note.strip() or False)

    def _gig_client_edit_open(self):
        """The client can change their timeline (and music lists) from the
        portal until the gig starts."""
        self.ensure_one()
        return bool(self.is_gig and self.state in ('draft', 'sent', 'sale')
                    and (not self.gig_start or fields.Datetime.now() < self.gig_start))

    @staticmethod
    def _gig_hhmm(hours):
        if hours is False or hours is None:
            return ''
        t = hours_to_time(hours)
        return f"{t.hour:02d}:{t.minute:02d}"

    def _gig_sheet_times(self):
        """Load-in, start and end as the crew reads them (HH:MM, local)."""
        self.ensure_one()
        return {
            'load_in': self._gig_hhmm(self.gig_load_in_hour) if self.gig_load_in_hour else '',
            # A gig ending at 00:00 ends at midnight; 0 isn't "not set" here.
            'start': self._gig_hhmm(self.gig_start_hour) if self.gig_date else '',
            'end': self._gig_hhmm(self.gig_end_hour) if self.gig_date else '',
        }

    def _gig_needs_balance_reminder(self):
        """Whether this booked gig gets the "invoice the balance" to-do.
        Hook for gigs paid another way (after the event, for example)."""
        self.ensure_one()
        return True

    @api.model
    def _cron_gig_balance_reminders(self):
        """Daily: a to-do to invoice what's left on each gig coming up within
        its Invoice Balance Before days, once."""
        today = fields.Date.context_today(self)
        orders = self.search([
            ('state', '=', 'sale'), ('is_gig', '=', True), ('gig_date', '>=', today),
            ('invoice_status', '=', 'to invoice')])
        for order in orders:
            if order.gig_date > today + timedelta(days=order.gig_balance_days):
                continue
            if not order._gig_needs_balance_reminder():
                continue
            if order.activity_ids.filtered(lambda a: a.summary == BALANCE_SUMMARY):
                continue
            order.activity_schedule(
                'mail.mail_activity_data_todo', date_deadline=today,
                user_id=order.user_id.id or self.env.uid, summary=BALANCE_SUMMARY,
                note=_("Gig on %(date)s: invoice what's left after the deposit.", date=order.gig_date))
