# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PosSession(models.Model):
    _inherit = 'pos.session'

    # Kept on the session: the register can sell for someone else next week.
    gig_settlement_id = fields.Many2one('gig.settlement', string="Selling For", readonly=True, index='btree_not_null')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            config = self.env['pos.config'].browse(
                vals.get('config_id') or self.env.context.get('default_config_id')).sudo()
            settlement = config.gig_settlement_id
            if settlement.state == 'settled':
                raise UserError(_("%(gig)s is settled, so %(register)s can't sell for it any more. Reopen the "
                                  "settlement, or clear Selling For on the register.",
                                  gig=settlement.name, register=config.name))
            vals['gig_settlement_id'] = settlement.id
        return super().create(vals_list)

    # ---- closing: what's theirs goes to the held account, tagged ----

    def _get_sale_key(self, base_line):
        key = super()._get_sale_key(base_line)
        record = base_line['record']
        if record and record._name == 'pos.order.line' and record.sudo().gig_settlement_id:
            key['gig_settlement_id'] = record.sudo().gig_settlement_id.id
        return key

    def _get_sale_vals(self, key, sale_vals):
        vals = super()._get_sale_vals(key, sale_vals)
        if key.get('gig_settlement_id'):
            settlement = self.env['gig.settlement'].sudo().browse(key['gig_settlement_id'])
            vals.update(gig_settlement_id=settlement.id, partner_id=settlement.partner_id.commercial_partner_id.id)
        return vals

    def _get_combine_receivable_vals(self, payment_method, amount, amount_converted):
        """The cash they kept comes off what you hold for them. With a cash
        ticket sale that's both sides of the same account: nothing of it is
        in your cash, bank or income."""
        vals = super()._get_combine_receivable_vals(payment_method, amount, amount_converted)
        if payment_method.gig_organizer_cash:
            settlement = self.sudo().gig_settlement_id
            if not settlement:
                raise UserError(_("%s took cash for an organizer without a gig to sell for.", self.config_id.name))
            vals.update(
                account_id=settlement.company_id._gig_held_account().id, display_type='product',
                partner_id=settlement.partner_id.commercial_partner_id.id, gig_settlement_id=settlement.id,
                name=_("%s - cash kept by the organizer", self.name))
        return vals

    # ---- the cash report ----

    def _gig_cash_report(self):
        """What the organizer needs to balance the drawer."""
        self.ensure_one()
        session = self.sudo()
        payments = self.env['pos.payment'].sudo().search([
            ('session_id', '=', session.id), ('payment_method_id.gig_organizer_cash', '=', True),
            ('pos_order_id.state', 'not in', ('draft', 'cancel'))])
        rows, items = [], {}
        sales = refunds = 0.0
        for order in payments.pos_order_id.sorted(lambda o: (o.date_order, o.id)):
            amount = sum(payments.filtered(lambda p, o=order: p.pos_order_id == o).mapped('amount'))
            if session.currency_id.is_zero(amount):
                continue
            if amount > 0:
                sales += amount
            else:
                refunds += amount
            rows.append({
                'time': order.date_order, 'receipt': order.pos_reference or order.name,
                'cashier': self._gig_cashier(order),
                'what': ', '.join(f"{line.qty:g} × {line._gig_label()}" for line in order.lines if line.qty),
                'total': order.amount_total, 'cash': amount,
            })
            for line in order.lines:
                item = items.setdefault(line._gig_label(), [0.0, 0.0])
                item[0] += line.qty
                item[1] += line._gig_amount('price_subtotal_incl')
        orders = session._get_closed_orders()
        other = sum(orders.payment_ids.filtered(lambda p: not p.payment_method_id.gig_organizer_cash).mapped('amount'))
        return {
            'rows': rows, 'items': [(name, qty, amount) for name, (qty, amount) in items.items()],
            'sales': sales, 'refunds': refunds, 'cash': sales + refunds, 'other': other,
            'count': len(rows),
        }

    def _gig_cashier(self, order):
        employee = order.employee_id if 'employee_id' in order._fields else False
        return (employee or order.user_id).name

    def action_gig_cash_report(self):
        return self.env.ref('sale_gig_on_behalf_pos.action_report_cash_received').report_action(self)
