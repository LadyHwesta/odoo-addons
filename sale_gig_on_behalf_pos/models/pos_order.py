# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_is_zero


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _gig_organizer_cash_payments(self):
        return self.payment_ids.filtered(lambda p: p.payment_method_id.gig_organizer_cash)

    def _process_payment_lines(self, pos_order, order, pos_session, draft):
        """Change for cash they took comes out of their drawer, not yours."""
        change = pos_order['amount_return']
        cash = order._gig_organizer_cash_payments().payment_method_id[:1]
        if draft or not cash or float_is_zero(change, order.currency_id.decimal_places):
            return super()._process_payment_lines(pos_order, order, pos_session, draft)
        result = super()._process_payment_lines(dict(pos_order, amount_return=0.0), order, pos_session, draft)
        order.add_payment({
            'name': _('return'), 'pos_order_id': order.id, 'amount': change,
            'payment_date': fields.Datetime.now(), 'payment_method_id': cash.id, 'is_change': True})
        order._compute_prices()
        return result

    def action_pos_order_invoice(self):
        self._gig_check_can_invoice()
        return super().action_pos_order_invoice()

    def _generate_pos_order_invoice(self):
        self._gig_check_can_invoice()
        return super()._generate_pos_order_invoice()

    def _gig_check_can_invoice(self):
        if self.sudo()._gig_organizer_cash_payments():
            raise UserError(_("The organizer kept this cash, so there's no invoice from you. The receipt is "
                              "the customer's proof of payment."))

    @api.model
    def _get_invoice_lines_values(self, line_values, pos_line, move_type):
        values = super()._get_invoice_lines_values(line_values, pos_line, move_type)
        settlement = pos_line.sudo().gig_settlement_id
        if settlement and values.get('display_type', 'product') == 'product':
            values.update(account_id=settlement.company_id._gig_held_account().id,
                          gig_settlement_id=settlement.id)
        return values

    def _prepare_product_aml_dict(self, base_line_vals, update_base_line_vals, rate, sign):
        values = super()._prepare_product_aml_dict(base_line_vals, update_base_line_vals, rate, sign)
        settlement = base_line_vals['record'].sudo().gig_settlement_id
        if settlement:
            values['gig_settlement_id'] = settlement.id
        return values


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'

    gig_settlement_id = fields.Many2one(
        'gig.settlement', string="Sold For", compute='_compute_gig_settlement_id', store=True,
        compute_sudo=True, index='btree_not_null',
        help="The gig this money is held for: the ticket's event, or the register's.")

    @api.depends('event_ticket_id', 'refunded_orderline_id', 'order_id')
    def _compute_gig_settlement_id(self):
        for line in self:
            # A refund gives money back to where the sale put it, whichever
            # register does it.
            sale = line.refunded_orderline_id or line
            if sale.event_ticket_id:
                line.gig_settlement_id = sale.event_ticket_id.event_id._gig_settlement()
            else:
                line.gig_settlement_id = sale.order_id.session_id.gig_settlement_id

    def _prepare_base_line_for_taxes_computation(self):
        values = super()._prepare_base_line_for_taxes_computation()
        settlement = self.sudo().gig_settlement_id
        if settlement:
            values['account_id'] = settlement.company_id._gig_held_account()
        return values

    def _gig_amount(self, name='price_subtotal'):
        """The line's amount, below zero for a refund: Odoo stores refunds
        made in the back office without the sign."""
        self.ensure_one()
        sign = (1 if self.qty >= 0 else -1) * (1 if self.price_unit >= 0 else -1)
        return sign * abs(self[name])

    def _gig_label(self):
        self.ensure_one()
        ticket = self.sudo().event_ticket_id
        return ticket.name if ticket else self.full_product_name or self.product_id.name
