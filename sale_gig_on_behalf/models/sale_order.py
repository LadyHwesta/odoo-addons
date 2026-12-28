# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    gig_on_behalf = fields.Boolean(
        string="Run on Their Behalf", copy=False,
        help="You run this event for the customer: their ticket money is held for them, not counted as yours.")
    gig_settlement_ids = fields.One2many('gig.settlement', 'order_id', string="Gig Settlements")
    gig_settlement_id = fields.Many2one('gig.settlement', compute='_compute_gig_settlement_id')

    @api.depends('gig_settlement_ids')
    def _compute_gig_settlement_id(self):
        for order in self:
            order.gig_settlement_id = order.gig_settlement_ids[:1]

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders.filtered('gig_on_behalf')._gig_sync_settlement()
        return orders

    def write(self, vals):
        if 'partner_id' in vals:
            for order in self.filtered('gig_settlement_id'):
                if order.partner_id.id != vals['partner_id'] and order.gig_settlement_id._has_money():
                    raise UserError(_("Money is already held for %s, so this gig's customer can't change.",
                                      order.partner_id.name))
        result = super().write(vals)
        if 'gig_on_behalf' in vals:
            self._gig_sync_settlement()
        return result

    def _gig_sync_settlement(self):
        Settlement = self.env['gig.settlement'].sudo()
        for order in self:
            settlement = order.sudo().gig_settlement_ids
            if order.gig_on_behalf and not settlement:
                Settlement.create({
                    'order_id': order.id, **Settlement._agreement_defaults(order.company_id)})
            elif not order.gig_on_behalf and settlement:
                settlement.unlink()

    def _action_cancel(self):
        for order in self:
            if order.gig_settlement_id and order.gig_settlement_id._has_money():
                raise UserError(_("%s holds money for its customer. Settle up or give it back before "
                                  "cancelling.", order.name))
        return super()._action_cancel()

    def action_view_gig_settlement(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Settlement"), 'res_model': 'gig.settlement',
            'view_mode': 'form', 'res_id': self.gig_settlement_id.id,
        }

    def _gig_event_vals(self):
        """An event you run for them is an event with tickets, in their
        name, not an appearance of yours at someone else's."""
        vals = super()._gig_event_vals()
        if not self.gig_on_behalf:
            return vals
        host = self.partner_id.commercial_partner_id
        for name in ('appearance_host_id', 'appearance_entry', 'website_cover_image', 'subtitle', 'description'):
            vals.pop(name, None)
        vals.update({
            'name': _("%(who)s at %(where)s", who=host.name, where=self.venue_name)
                    if self.venue_name else host.name,
            'is_appearance': False, 'organizer_id': host.id, 'company_id': self.company_id.id,
            'user_id': self.user_id.id or self.env.uid,
        })
        return vals

    def _gig_needs_balance_reminder(self):
        """A fee that comes out of the payout is invoiced at Settle Up."""
        settlement = self.gig_settlement_id
        if settlement and settlement.fee_from_payout:
            return False
        return super()._gig_needs_balance_reminder()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    gig_charge = fields.Selection(
        [('percent', "Share of sales"), ('card', "Card fees")], readonly=True, copy=False,
        help="Added by Settle Up.")

    def _prepare_invoice_line(self, **optional_values):
        """Tickets of an event run for someone else: their money, not income."""
        res = super()._prepare_invoice_line(**optional_values)
        if self.event_id and not self.display_type:
            settlement = self.event_id._gig_settlement()
            if settlement:
                res.update(account_id=settlement.company_id._gig_held_account().id,
                           gig_settlement_id=settlement.id)
        return res
