# -*- coding: utf-8 -*-
from uuid import uuid4

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, tagged

from odoo.addons.sale_gig_on_behalf.tests.common import GigOnBehalfCommon


class DoorCommon(GigOnBehalfCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('point_of_sale.group_pos_manager')
        cls.card = cls.env['pos.payment.method'].create({
            'name': 'Card', 'journal_id': cls.bank.id, 'company_id': cls.company.id})
        cls.shirt = cls.env['product.product'].create({
            'name': 'Club T-shirt', 'type': 'consu', 'list_price': 20, 'available_in_pos': True,
            'taxes_id': [(5, 0, 0)]})
        cls.ticket_product.available_in_pos = True
        cls.settlement.action_set_up_door()
        cls.door = cls.settlement.pos_config_ids
        cls.organizer_cash = cls.door.payment_method_ids.filtered('gig_organizer_cash')

    def _open(self, config=None):
        config = config or self.door
        config.open_ui()
        session = config.current_session_id
        session.set_opening_control(0, None)
        return session

    def _sell(self, session, lines, payments, change=0.0, **vals):
        """An order as the register sends it. lines: (product, quantity,
        price, ticket); payments: (method, amount)."""
        total = sum(quantity * price for _p, quantity, price, _t in lines)
        order = {
            'amount_paid': sum(amount for _m, amount in payments) + change, 'amount_return': change,
            'amount_tax': 0, 'amount_total': total, 'date_order': fields.Datetime.to_string(fields.Datetime.now()),
            'fiscal_position_id': False, 'pricelist_id': session.config_id.pricelist_id.id,
            'last_order_preparation_change': '{}', 'partner_id': False, 'session_id': session.id,
            'uuid': str(uuid4()), 'user_id': self.env.uid, 'to_invoice': False, 'state': 'paid',
            'lines': [(0, 0, {
                'qty': quantity, 'price_unit': price, 'product_id': product.id, 'tax_ids': [(6, 0, [])],
                'price_subtotal': quantity * price, 'price_subtotal_incl': quantity * price,
                'full_product_name': product.name, 'pack_lot_ids': [],
                **({'event_ticket_id': ticket.id} if ticket else {}),
            }) for product, quantity, price, ticket in lines],
            'payment_ids': [(0, 0, {'amount': amount, 'name': fields.Datetime.now(), 'payment_method_id': method.id})
                            for method, amount in payments],
            **vals}
        result = self.env['pos.order'].sync_from_ui([order])
        return self.env['pos.order'].browse(result['pos.order'][0]['id'])

    def _tickets_line(self, quantity, ticket=0):
        ticket = self.order.gig_event_id.event_ticket_ids[ticket]
        return self.ticket_product, quantity, ticket.price, ticket

    def _close(self, session):
        session.close_session_from_ui()
        self.assertEqual(session.state, 'closed')

    def _cash_and_bank(self, session):
        """What the session put on your own cash accounts."""
        moves = session._get_related_account_moves()
        return sum(moves.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_cash').mapped('balance'))


@tagged('post_install', '-at_install')
class TestDoorSales(DoorCommon):

    def test_the_door_register_has_no_cash_of_yours(self):
        self.assertEqual(self.door.payment_method_ids, self.card | self.organizer_cash)
        self.assertFalse(self.door.cash_control)
        self.settlement.action_set_up_door()
        self.assertEqual(len(self.settlement.pos_config_ids), 1)  # once

    def test_organizer_cash_stays_out_of_your_books(self):
        income = self._income()
        session = self._open()
        order = self._sell(session, [self._tickets_line(2)], [(self.organizer_cash, 60)], change=-10)
        self.assertEqual(sorted(order.payment_ids.mapped('amount')), [-10, 60])
        self.assertEqual(order.payment_ids.payment_method_id, self.organizer_cash)  # change from their drawer
        settlement = self._fresh()
        self.assertEqual((settlement.sales_door, settlement.organizer_cash, settlement.owed), (50, 50, -500))
        self._close(session)
        self.assertEqual(self._income(), income)
        self.assertEqual(self._cash_and_bank(session), 0)
        self.assertFalse(session.statement_line_ids)
        self.assertEqual(session.cash_register_difference, 0)
        self.assertEqual(session.move_id.line_ids.account_id, self.held)  # in and out of the same account
        self.assertEqual(self._held_balance(), 0)

    def test_card_sales_are_held_for_them(self):
        income = self._income()
        session = self._open()
        self._sell(session, [self._tickets_line(4), self._tickets_line(1, 1)], [(self.card, 160)])
        self._sell(session, [(self.shirt, 2, 20, None)], [(self.card, 40)])  # theirs too, on their register
        self._sell(session, [self._tickets_line(2)], [(self.organizer_cash, 50)])
        self._close(session)
        self.assertEqual(self._income(), income)
        self.assertEqual(self._held_balance(), 200)
        settlement = self._fresh()
        self.assertEqual((settlement.sales_door, settlement.organizer_cash), (250, 50))
        self.assertIn(('General', 6, 150), settlement._statement_tickets())

    def test_card_and_cash_together(self):
        session = self._open()
        self._sell(session, [self._tickets_line(4)], [(self.card, 60), (self.organizer_cash, 40)])
        self.assertEqual(session._gig_cash_report()['cash'], 40)
        self._close(session)
        self.assertEqual(self._held_balance(), 60)

    def test_a_cash_refund_comes_from_their_drawer(self):
        session = self._open()
        order = self._sell(session, [self._tickets_line(2)], [(self.organizer_cash, 50)])
        refund = self.env['pos.order'].browse(order.refund()['res_id'])
        refund.add_payment({'pos_order_id': refund.id, 'amount': refund.amount_total,
                            'payment_method_id': self.organizer_cash.id})
        refund.action_pos_order_paid()
        report = session._gig_cash_report()
        self.assertEqual((report['sales'], report['refunds'], report['cash']), (50, -50, 0))
        self._close(session)
        self.assertEqual(self._fresh().sales_door, 0)
        self.assertEqual(self._held_balance(), 0)

    def test_the_cash_report(self):
        session = self._open()
        self._sell(session, [self._tickets_line(2)], [(self.organizer_cash, 60)], change=-10)
        self._sell(session, [self._tickets_line(1, 1)], [(self.card, 60)])
        report = session._gig_cash_report()
        self.assertEqual((report['cash'], report['other'], report['count']), (50, 60, 1))
        html = self.env['ir.actions.report']._render_qweb_html(
            'sale_gig_on_behalf_pos.report_cash_received', session.ids)[0].decode()
        self.assertIn('River Theater Club', html)
        self.assertIn('Still open', html)
        self._close(session)

    def test_settling_waits_for_the_register_and_nets_the_cash(self):
        self._tickets(40)
        session = self._open()
        self._sell(session, [self._tickets_line(4)], [(self.card, 100)])
        self._sell(session, [self._tickets_line(8)], [(self.organizer_cash, 200)])
        with self.assertRaisesRegex(UserError, 'Close the register'):
            self.settlement.action_settle()
        self._close(session)
        self.settlement.percent_fee = 10
        self.settlement.action_settle()
        payout = self.settlement.move_ids.filtered(lambda m: m.gig_role == 'payout')
        # 1300 sold, 200 already in their drawer, 500 + 130 fee
        self.assertEqual(payout.amount_total, 470)
        payout.action_post()
        self.assertEqual(self._held_balance(), 0)
        with self.assertRaises(UserError):
            self._open()  # settled: nothing more to sell

    def test_mostly_cash_means_they_owe_you(self):
        session = self._open()
        self._sell(session, [self._tickets_line(20)], [(self.organizer_cash, 500)])
        self._close(session)
        self.settlement.action_settle()
        self.assertEqual(self.order.invoice_ids.amount_residual, 500)
        self.assertFalse(self.settlement.move_ids.filtered(lambda m: m.gig_role in ('payout', 'topup')))

    def test_their_ticket_on_your_own_register(self):
        yours = self.env['pos.config'].create({
            'name': 'My shop', 'payment_method_ids': [(6, 0, self.card.ids)]})
        income = self._income()
        session = self._open(yours)
        self._sell(session, [self._tickets_line(1), (self.shirt, 1, 20, None)], [(self.card, 45)])
        self._close(session)
        self.assertEqual(self._held_balance(), 25)
        self.assertEqual(self._income() - income, 20)

    def test_new_registers_dont_get_organizer_cash(self):
        config = self.env['pos.config'].create({'name': 'Another shop'})
        self.assertNotIn(self.organizer_cash, config.payment_method_ids)
        with self.assertRaises(ValidationError):
            config.payment_method_ids = self.card | self.organizer_cash

    def test_no_invoice_for_cash_you_never_had(self):
        session = self._open()
        order = self._sell(session, [self._tickets_line(1)], [(self.organizer_cash, 25)])
        order.partner_id = self.buyer
        with self.assertRaises(UserError):
            order.action_pos_order_invoice()
        self._close(session)

    def test_an_invoiced_card_sale_is_held_once(self):
        session = self._open()
        order = self._sell(session, [self._tickets_line(2)], [(self.card, 50)])
        order.partner_id = self.buyer
        order.action_pos_order_invoice()
        self._close(session)
        self.assertEqual(self._held_balance(), 50)
        self.assertEqual((self._fresh().sales_door, self._fresh().sales_online), (50, 0))
        later = self._open()
        order = self._sell(later, [self._tickets_line(2)], [(self.card, 50)])
        self._close(later)
        order.partner_id = self.buyer
        order.action_pos_order_invoice()  # after closing: Odoo reverses and invoices
        self.assertEqual(self._held_balance(), 100)
        self.assertEqual(self._fresh().sales_door, 100)

    def test_a_branch_gig_sells_on_the_main_companys_card_method(self):
        branch = self._create_company(name='Branch', parent_id=self.company.id)
        self.env.user.company_ids += branch
        gig = self.env['sale.order'].with_context(
            allowed_company_ids=[branch.id, self.company.id]).create({
                'partner_id': self.org.id, 'company_id': branch.id, 'gig_on_behalf': True,
                'gig_date': self.day, 'gig_start_hour': 18, 'gig_end_hour': 20,
                'order_line': [(0, 0, {'product_id': self.fee_product.id, 'price_unit': 100})]})
        gig.with_context(gig_conflict_ok=True).action_confirm()
        gig.action_promote_gig()
        ticket = self.env['event.event.ticket'].create({
            'name': 'General', 'event_id': gig.gig_event_id.id, 'product_id': self.ticket_product.id, 'price': 25})
        settlement = gig.gig_settlement_id
        settlement.action_set_up_door()
        config = settlement.pos_config_ids
        self.assertEqual(config.company_id, self.company)
        session = self._open(config)
        loaded = self.env['event.event.ticket'].search(ticket._load_pos_data_domain(
            {'product.product': [{'id': self.ticket_product.id}]}, config))
        self.assertEqual(loaded, ticket)
        self._sell(session, [(self.ticket_product, 8, 25, ticket)], [(self.card, 200)])
        self._close(session)
        settlement.action_settle()
        payout = settlement.move_ids.filtered(lambda m: m.gig_role == 'payout')
        self.assertEqual((payout.amount_total, payout.company_id), (100, branch))


@tagged('post_install', '-at_install')
class TestDoorScreen(HttpCase, DoorCommon):

    def test_cash_with_change_at_the_register(self):
        self.env.user.write({'login': 'door', 'password': 'door-password'})
        self.env.user.group_ids += self.env.ref('event.group_event_user')
        self.order.gig_event_id.question_ids = False
        self.env.flush_all()
        self.start_tour(f'/pos/ui/{self.door.id}', 'gig_door_cash', login='door')
        order = self.env['pos.order'].search([('config_id', '=', self.door.id)], limit=1)
        self.assertEqual(order.amount_total, 50)
        self.assertEqual(sorted(order.payment_ids.mapped('amount')), [-10, 60])
        self.assertEqual(order.payment_ids.payment_method_id, self.organizer_cash)
        self.assertEqual(self._fresh().organizer_cash, 50)
