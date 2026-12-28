# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

SALES = 'sales_team.group_sale_salesman'


def gig_field(field_type, name, readonly=False, **kwargs):
    """A field of the event's gig, shown (and edited) on the event. The gig
    keeps it, so the order, the client's portal page and the event always
    agree. For salespeople, with their own access to the order."""
    return field_type(related=f'gig_order_id.{name}', readonly=readonly, related_sudo=False,
                      groups=SALES, **kwargs)


class EventEvent(models.Model):
    _inherit = 'event.event'

    gig_order_ids = fields.One2many('sale.order', 'gig_event_id', string="Gig Bookings")
    gig_order_id = fields.Many2one(
        'sale.order', string="Booking", compute='_compute_gig_order_id', search='_search_gig_order_id',
        compute_sudo=False, groups=SALES)
    gig_private = fields.Boolean(
        string="Private Gig", readonly=True, copy=False,
        help="Only for running the gig: it can't be published until you use Promote It.")
    gig_outside_event = fields.Boolean(compute='_compute_gig_outside_event', compute_sudo=False, groups=SALES)

    # Part of what the client agreed to: changed on the order.
    gig_client_id = gig_field(fields.Many2one, 'partner_id', readonly=True, string="Client")
    gig_date = gig_field(fields.Date, 'gig_date', readonly=True)
    gig_start_hour = gig_field(fields.Float, 'gig_start_hour', readonly=True)
    gig_end_hour = gig_field(fields.Float, 'gig_end_hour', readonly=True)
    gig_load_in_hour = gig_field(fields.Float, 'gig_load_in_hour', readonly=True)
    gig_type = gig_field(fields.Selection, 'gig_type', readonly=True)
    gig_setting = gig_field(fields.Selection, 'gig_setting', readonly=True)
    gig_guest_count = gig_field(fields.Integer, 'guest_count')
    gig_contact_name = gig_field(fields.Char, 'gig_contact_name')
    gig_contact_phone = gig_field(fields.Char, 'gig_contact_phone')
    gig_load_in_notes = gig_field(fields.Text, 'gig_load_in_notes')
    gig_timeline_ids = gig_field(fields.One2many, 'gig_timeline_ids')

    @api.depends('gig_order_ids.state')
    @api.depends_context('uid', 'allowed_company_ids')
    def _compute_gig_order_id(self):
        """The booking behind this event: the booked one if there are
        several. Empty for people who can't open it."""
        Order = self.env['sale.order']
        orders = Order.search([('gig_event_id', 'in', self._origin.ids)], order='id desc') \
            if self._origin and Order.has_access('read') else Order
        orders = orders.sorted(lambda o: (o.state != 'sale', o.state == 'cancel'))
        for event in self:
            event.gig_order_id = orders.filtered(lambda o: o.gig_event_id == event._origin)[:1]

    @api.model
    def _search_gig_order_id(self, operator, value):
        return [('gig_order_ids', operator, value)]

    @api.depends('gig_order_ids.gig_start', 'gig_order_ids.gig_end', 'date_begin', 'date_end')
    @api.depends_context('uid', 'allowed_company_ids')
    def _compute_gig_outside_event(self):
        for event in self:
            order = event.gig_order_id
            event.gig_outside_event = bool(
                order.gig_start and event.date_begin and event.date_end
                and (order.gig_start < event.date_begin or order.gig_end > event.date_end))

    @api.constrains('is_published', 'gig_private')
    def _check_gig_private(self):
        for event in self:
            if event.gig_private and event.is_published:
                raise ValidationError(_(
                    "%s is a private gig, named after the client. Use Promote It first: it fills in a "
                    "public name and page.", event.name))

    @api.model
    def _appearance_form_pages(self):
        return super()._appearance_form_pages() | {'gig', 'gig_timeline'}

    @api.model
    def _appearance_form_buttons(self):
        return super()._appearance_form_buttons() | {'action_view_gig_order'}

    def action_view_gig_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'sale.order',
            'res_id': self.gig_order_id.id, 'view_mode': 'form', 'target': 'current',
        }

    def action_promote_gig(self):
        self.ensure_one()
        return self.gig_order_id.action_promote_gig()

    def action_print_gig_sheet(self):
        self.ensure_one()
        return self.gig_order_id.action_print_gig_sheet()
