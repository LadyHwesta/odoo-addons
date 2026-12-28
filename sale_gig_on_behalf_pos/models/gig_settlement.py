# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import _, fields, models
from odoo.exceptions import UserError


class GigSettlement(models.Model):
    _inherit = 'gig.settlement'

    pos_session_ids = fields.One2many('pos.session', 'gig_settlement_id', string="Register Sessions")
    pos_session_count = fields.Integer(compute='_compute_pos_session_count', compute_sudo=True)
    pos_config_ids = fields.One2many('pos.config', 'gig_settlement_id', string="Door Registers")

    def _compute_pos_session_count(self):
        for settlement in self:
            settlement.pos_session_count = len(settlement.pos_session_ids)

    def _pos_lines(self):
        return self.env['pos.order.line'].sudo().search([
            ('gig_settlement_id', '=', self.id), ('order_id.state', 'not in', ('draft', 'cancel'))])

    def _door_money(self):
        self.ensure_one()
        lines = self._pos_lines()
        sales = card = 0.0
        card_orders = 0
        rows = defaultdict(lambda: [0.0, 0.0])
        for order in lines.order_id:
            theirs = lines.filtered(lambda l, o=order: l.order_id == o)
            for line in theirs:
                sales += line._gig_amount()
                row = rows[line._gig_label()]
                row[0] += line.qty
                row[1] += line._gig_amount()
            paid_by_card = sum(order.payment_ids.filtered(
                lambda p: p.payment_method_id.type == 'bank' and p.amount > 0).mapped('amount'))
            if paid_by_card and order.amount_total:
                # Their part of an order that also has other things on it.
                card += paid_by_card * min(sum(line._gig_amount('price_subtotal_incl') for line in theirs) / order.amount_total, 1.0)
                card_orders += 1
        cash = self.env['pos.payment'].sudo().search([
            ('session_id.gig_settlement_id', '=', self.id), ('payment_method_id.gig_organizer_cash', '=', True),
            ('pos_order_id.state', 'not in', ('draft', 'cancel'))])
        return {
            'sales': self.currency_id.round(sales), 'cash': self.currency_id.round(sum(cash.mapped('amount'))),
            'card': card, 'card_count': card_orders,
            'rows': [(name, qty, amount) for name, (qty, amount) in rows.items()],
        }

    def _open_registers(self):
        sessions = self._pos_lines().order_id.session_id | self.sudo().pos_session_ids
        return sessions.filtered(lambda s: s.state != 'closed').mapped('config_id.name')

    def _is_door_invoice(self, move):
        return bool(move.sudo().pos_order_ids) or super()._is_door_invoice(move)

    def _sold_before(self):
        return super()._sold_before() or bool(self.env['pos.order.line'].search_count([
            ('event_ticket_id.event_id', '=', self.event_id.id), ('gig_settlement_id', '=', False),
            ('price_subtotal', '!=', 0), ('order_id.state', 'not in', ('draft', 'cancel'))], limit=1))

    def _has_money(self):
        return super()._has_money() or bool(self._pos_lines()) or bool(self.sudo().pos_session_ids)

    def action_set_up_door(self):
        """A register for this event: your card methods and the organizer's
        cash, never your own cash, so nobody taps the wrong one."""
        self.ensure_one()
        self.env['pos.config']._check_gig_can_set_up()
        config = self.sudo().pos_config_ids[:1]
        if not config:
            Method = self.env['pos.payment.method'].sudo()
            # A register only takes its own company's payment methods, so it
            # goes where the card method is: the gig's branch, or its main company.
            for company in (self.company_id, self.company_id.root_id):
                cards = Method.search([('company_id', '=', company.id), ('journal_id.type', '=', 'bank'),
                                       ('split_transactions', '=', False)])
                if cards:
                    break
            else:
                raise UserError(_("Set up a card payment method in Point of Sale first."))
            name = _("Door: %s", self.event_id.name or self.partner_id.name)
            config = self.env['pos.config'].sudo().with_company(company).create({
                'name': name, 'company_id': company.id, 'gig_settlement_id': self.id,
                'payment_method_ids': [(6, 0, (cards | Method._gig_get_organizer_cash(company)).ids)],
            })
        return {
            'type': 'ir.actions.act_window', 'name': config.name, 'res_model': 'pos.config',
            'view_mode': 'kanban', 'views': [(self.env.ref('point_of_sale.view_pos_config_kanban').id, 'kanban')],
            'domain': [('id', '=', config.id)], 'target': 'current',
        }

    def action_print_cash_reports(self):
        sessions = self.sudo().pos_session_ids
        if not sessions:
            raise UserError(_("No register has been opened for this event yet."))
        return self.env.ref('sale_gig_on_behalf_pos.action_report_cash_received').report_action(sessions)


class PosConfig(models.Model):
    _inherit = 'pos.config'

    def _check_gig_can_set_up(self):
        if not self.env.user.has_group('point_of_sale.group_pos_manager'):
            raise UserError(_("A Point of Sale administrator sets up registers."))
