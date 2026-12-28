# -*- coding: utf-8 -*-
from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import GigOnBehalfCommon


@tagged('post_install', '-at_install')
class TestGigSettlement(GigOnBehalfCommon):

    # ---- the event and the agreement ----

    def test_their_event_is_theirs(self):
        event = self.order.gig_event_id
        self.assertFalse(event.is_appearance)
        self.assertFalse(event.website_published)
        self.assertEqual(event.organizer_id, self.org)
        self.assertEqual(event.name, 'River Theater Club at The Barn')
        self.assertEqual(event._gig_settlement(), self.settlement)

    def test_the_agreement_starts_from_settings(self):
        self.company.write({'gig_percent_fee': 10, 'gig_fee_from_payout': False, 'gig_payout_days': 30})
        settlement = self._gig(100).gig_settlement_id
        self.assertEqual((settlement.percent_fee, settlement.fee_from_payout, settlement.payout_days), (10, False, 30))
        self.assertEqual(settlement.payout_date, self.day + timedelta(days=30))
        self.assertEqual(self.settlement.percent_fee, 0)  # existing gigs keep theirs

    def test_unticking_removes_an_empty_settlement_only(self):
        other = self._gig(100)
        other.gig_on_behalf = False
        self.assertFalse(other.gig_settlement_ids)
        self._tickets(1)
        with self.assertRaises(UserError):
            self.order.gig_on_behalf = False
        with self.assertRaises(UserError):
            self.order._action_cancel()
        with self.assertRaises(UserError):
            self.order.partner_id = self.buyer

    def test_an_event_already_sold_as_your_own_is_refused(self):
        event = self.env['event.event'].create({
            'name': 'My own night', 'date_begin': self.day + timedelta(days=9), 'date_end': self.day + timedelta(days=10),
            'event_ticket_ids': [(0, 0, {'name': 'General', 'product_id': self.ticket_product.id, 'price': 25})]})
        self._tickets(1, event=event)
        with self.assertRaises(ValidationError):
            self.settlement.event_id = event

    # ---- whose money it is ----

    def test_ticket_money_is_held_not_income(self):
        income = self._income()
        self._tickets(4)
        self._tickets(1, ticket=1)
        self.assertEqual(self._income(), income)
        self.assertEqual(self._held_balance(), 160)
        settlement = self._fresh()
        self.assertEqual((settlement.sales_online, settlement.collected, settlement.owed), (160, 160, -340))
        self.assertEqual(sorted(settlement._statement_tickets()), [('General', 4, 100), ('VIP', 1, 60)])

    def test_your_own_events_are_still_income(self):
        event = self.env['event.event'].create({
            'name': 'My own night', 'date_begin': self.day + timedelta(days=9), 'date_end': self.day + timedelta(days=10),
            'event_ticket_ids': [(0, 0, {'name': 'General', 'product_id': self.ticket_product.id, 'price': 25})]})
        income = self._income()
        self._tickets(2, event=event)
        self.assertEqual(self._income() - income, 50)

    def test_unpaid_tickets_dont_count_until_paid(self):
        order = self._tickets(4, pay=False)
        settlement = self._fresh()
        self.assertEqual((settlement.sales_online, settlement.sales_unpaid), (0, 100))
        self._pay(order.invoice_ids)
        settlement = self._fresh()
        self.assertEqual((settlement.sales_online, settlement.sales_unpaid), (100, 0))

    def test_paid_online_without_an_invoice_yet(self):
        event = self.order.gig_event_id
        order = self.env['sale.order'].create({
            'partner_id': self.buyer.id, 'order_line': [(0, 0, {
                'product_id': self.ticket_product.id, 'event_id': event.id,
                'event_ticket_id': event.event_ticket_ids[0].id, 'product_uom_qty': 40})]})
        order.action_confirm()
        self.assertEqual((self._fresh().sales_online, self._fresh().sales_unpaid), (0, 1000))
        provider = self.env['payment.provider'].create({'name': 'Test pay', 'code': 'none', 'company_id': self.company.id})
        self.env['payment.transaction'].create({
            'provider_id': provider.id, 'payment_method_id': self.env.ref('payment.payment_method_unknown').id,
            'reference': 'TICKETS-1', 'amount': 1000, 'currency_id': order.currency_id.id, 'state': 'done',
            'partner_id': self.buyer.id, 'sale_order_ids': [(6, 0, order.ids)]})
        self.settlement.write({'charge_card_fees': True, 'card_fee_percent': 3, 'card_fee_fixed': 1})
        settlement = self._fresh()
        self.assertEqual((settlement.sales_online, settlement.sales_unpaid, settlement.fee_total), (1000, 0, 531))
        self.assertEqual(self._held_balance(), 0)

    def test_a_refund_comes_off_their_money(self):
        order = self._tickets(4)
        wizard = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=order.invoice_ids.ids).create({
                'journal_id': order.invoice_ids.journal_id.id})
        wizard.reverse_moves()
        order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund').action_post()
        self.assertEqual(self._held_balance(), 0)
        self.assertEqual(self._fresh().sales_online, 0)

    def test_money_received_by_hand(self):
        receipt = self.env['gig.settlement.receipt'].create({
            'settlement_id': self.settlement.id, 'name': 'Donation', 'amount': 75, 'journal_id': self.bank.id})
        self.assertEqual(self._fresh().received, 0)  # not in the books yet
        receipt.action_record()
        self.assertEqual((self._fresh().received, self._held_balance()), (75, 75))
        with self.assertRaises(UserError):
            receipt.amount = 80
        receipt.action_cancel()
        self.assertEqual((self._fresh().received, self._held_balance()), (0, 0))

    def test_bills_for_them_come_out_of_their_money(self):
        expense = self.env['account.move.line'].search_count([
            ('account_id.account_type', '=like', 'expense%'), ('parent_state', '=', 'posted')])
        bill = self._bill(200)
        self.assertEqual(bill.gig_role, 'cost')
        self.assertEqual(bill.invoice_line_ids.account_id, self.held)
        self.assertEqual((self._fresh().costs, self._fresh().costs_draft), (0, 200))
        bill.action_post()
        self.assertEqual((self._fresh().costs, self._held_balance()), (200, -200))
        self.assertEqual(self.env['account.move.line'].search_count([
            ('account_id.account_type', '=like', 'expense%'), ('parent_state', '=', 'posted')]), expense)

    def test_clearing_the_gig_on_a_bill_makes_it_your_expense(self):
        bill = self._bill(200)
        bill.gig_settlement_id = False
        self.assertFalse(bill.gig_role)
        self.assertNotEqual(bill.invoice_line_ids.account_id, self.held)

    # ---- settling up ----

    def test_settle_with_a_flat_fee_from_the_payout(self):
        self._tickets(40)  # 1000
        self._bill(200).action_post()
        income = self._income()
        self.assertEqual(self._fresh().owed, 300)
        self.settlement.action_settle()
        settlement = self._fresh()
        invoice = self.order.invoice_ids
        self.assertEqual((invoice.amount_total, invoice.amount_residual), (500, 0))
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))
        self.assertEqual(self._income() - income, 500)  # only the fee is yours
        payout = settlement.move_ids.filtered(lambda m: m.gig_role == 'payout')
        self.assertEqual((payout.state, payout.move_type, payout.partner_id, payout.amount_total),
                         ('draft', 'in_invoice', self.org, 300))
        self.assertEqual((settlement.state, settlement.payout_state, settlement.owed, settlement.fee_from_held),
                         ('settled', 'draft', 0, 500))
        payout.action_post()
        self.assertEqual(self._held_balance(), 0)  # nothing of theirs left with you
        self._pay(payout)
        self.assertEqual(self._fresh().payout_state, 'paid')
        self.assertEqual(settlement._statement_rows()[-1][1], 0)

    def test_the_payout_can_be_due_later(self):
        with freeze_time(self.day + timedelta(days=2)):
            self._tickets(40)
            self.settlement.action_settle()
        payout = self.settlement.move_ids.filtered(lambda m: m.gig_role == 'payout')
        self.assertEqual(payout.invoice_date_due, self.day + timedelta(days=14))
        self.assertTrue(self.settlement.activity_ids.filtered(lambda a: a.date_deadline == self.day + timedelta(days=14)))

    def test_a_deposit_already_paid_isnt_taken_twice(self):
        wizard = self.env['sale.advance.payment.inv'].with_context(
            active_model='sale.order', active_ids=self.order.ids).create({
                'advance_payment_method': 'fixed', 'fixed_amount': 200})
        deposit = wizard._create_invoices(self.order)
        deposit.action_post()
        self._pay(deposit)
        self._tickets(40)
        settlement = self._fresh()
        self.assertEqual((settlement.fee_paid, settlement.fee_from_held, settlement.owed), (200, 300, 700))
        settlement.action_settle()
        payout = settlement.move_ids.filtered(lambda m: m.gig_role == 'payout')
        self.assertEqual(payout.amount_total, 700)

    def test_share_of_sales_and_a_separate_invoice(self):
        self.settlement.write({'percent_fee': 10, 'fee_from_payout': False})
        self._tickets(40)
        settlement = self._fresh()
        self.assertEqual((settlement.fee_total, settlement.owed), (600, 1000))
        settlement.action_settle()
        settlement = self._fresh()
        self.assertEqual(self.order.invoice_ids.amount_residual, 600)  # theirs to pay
        self.assertEqual(settlement.move_ids.filtered(lambda m: m.gig_role == 'payout').amount_total, 1000)

    def test_not_enough_held_for_the_fee(self):
        self._tickets(10)  # 250 against a 500 fee
        self.settlement.action_settle()
        self.assertEqual(self.order.invoice_ids.amount_residual, 250)
        self.assertFalse(self.settlement.move_ids.filtered(lambda m: m.gig_role in ('payout', 'topup')))
        self.assertEqual(self._held_balance(), 0)

    def test_costs_above_sales_are_invoiced_back(self):
        self._tickets(4)
        self._bill(300).action_post()
        self.settlement.action_settle()
        topup = self.settlement.move_ids.filtered(lambda m: m.gig_role == 'topup')
        self.assertEqual((topup.move_type, topup.amount_total), ('out_invoice', 200))
        topup.action_post()
        self.assertEqual(self._held_balance(), 0)
        self.assertEqual(self._fresh().fee_total, 500)  # it isn't part of the fee

    def test_an_advance_comes_off_the_payout(self):
        self._tickets(40)
        wizard = self.env['gig.settlement.payout'].create({'settlement_id': self.settlement.id, 'amount': 600})
        with self.assertRaises(UserError):
            wizard.action_create()  # only 500 is theirs after the fee
        wizard.amount = 200
        self.env['account.move'].browse(wizard.action_create()['res_id']).action_post()
        self.assertEqual(self._fresh().owed, 300)
        self.settlement.action_settle()
        payouts = self.settlement.move_ids.filtered(lambda m: m.gig_role == 'payout')
        self.assertEqual(sorted(payouts.mapped('amount_total')), [200, 300])

    def test_reopening_after_a_late_refund(self):
        self.settlement.percent_fee = 10
        order = self._tickets(4)
        self._tickets(36)
        self.settlement.action_settle()
        first = self.settlement.move_ids.filtered(lambda m: m.gig_role == 'payout')
        self.assertEqual(first.amount_total, 400)  # 1000 - 500 - 100
        self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=order.invoice_ids.ids).create({
                'journal_id': order.invoice_ids.journal_id.id}).reverse_moves()
        order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund').action_post()
        self.assertEqual(self._fresh().owed, -100)  # the screen warns about this
        self.settlement.action_reopen()
        self.assertEqual(first.state, 'cancel')
        self.settlement.action_settle()
        payout = self.settlement.move_ids.filtered(lambda m: m.gig_role == 'payout' and m.state == 'draft')
        self.assertEqual(payout.amount_total, 310)  # 900 - 500 - 90
        payout.action_post()
        self.assertEqual(self._held_balance(), 0)

    def test_drafts_stop_settling(self):
        self._tickets(40)
        bill = self._bill(200)
        with self.assertRaisesRegex(UserError, 'The Barn'):
            self.settlement.action_settle()
        bill.action_post()
        self.settlement.action_settle()
        with self.assertRaises(UserError):
            self.settlement.action_settle()
        with self.assertRaises(UserError):
            self._bill(50).action_post()  # settled: reopen first

    def test_a_tampered_entry_stops_the_payout(self):
        self._tickets(40)
        self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.company_data['default_journal_misc'].id,
            'line_ids': [(0, 0, {'account_id': self.held.id, 'debit': 90, 'gig_settlement_id': self.settlement.id}),
                         (0, 0, {'account_id': self.company_data['default_account_revenue'].id, 'credit': 90})],
        }).action_post()
        with self.assertRaisesRegex(UserError, 'books hold'):
            self.settlement.action_settle()

    def test_they_sell_the_tickets(self):
        order = self._gig(300)
        settlement = order.gig_settlement_id
        settlement.write({'sales_by': 'org', 'percent_fee': 10, 'reported_sales': 2000})
        income = self._income()
        self._tickets(2, event=order.gig_event_id)  # sold by you after all: an ordinary sale
        self.assertEqual(self._income() - income, 50)
        self.assertEqual(self._fresh(settlement).fee_total, 500)
        settlement.action_settle()
        self.assertEqual(order.invoice_ids.amount_residual, 500)
        self.assertFalse(settlement.move_ids)

    def test_card_fees_can_be_passed_on(self):
        self.settlement.write({'charge_card_fees': True, 'card_fee_percent': 3, 'card_fee_fixed': 0.5})
        charges = self.settlement._charges(0, {'card': 200.0, 'card_count': 4})
        self.assertEqual(charges['card'][0], 8)

    # ---- who can do what ----

    def test_only_invoicing_people_move_money(self):
        seller = new_test_user(self.env, 'gig_seller', groups='sales_team.group_sale_salesman_all_leads')
        mine = self.settlement.with_user(seller)
        self.assertEqual(mine.collected, 0)
        with self.assertRaises(AccessError):
            mine.action_settle()
        order = self.env['sale.order'].with_user(seller).create({'partner_id': self.org.id})
        order.gig_on_behalf = True
        self.assertTrue(order.gig_settlement_id)

    def test_an_accountant_can_settle(self):
        accountant = new_test_user(self.env, 'gig_accountant', groups='account.group_account_invoice')
        self._tickets(40)
        self.settlement.with_user(accountant).action_settle()
        self.assertEqual(self.settlement.state, 'settled')

    def test_reminder_once_after_the_event(self):
        with freeze_time(self.day + timedelta(days=2)):
            self.env['gig.settlement']._cron_settle_reminders()
            self.env['gig.settlement']._cron_settle_reminders()
        self.assertEqual(len(self.settlement.activity_ids), 1)
        self.assertFalse(self.order._gig_needs_balance_reminder())

    def test_a_branch_uses_the_main_companys_account(self):
        branch = self.env['res.company'].create({'name': 'Branch', 'parent_id': self.company.id})
        self.assertEqual(branch._gig_held_account(), self.held)


@tagged('post_install', '-at_install')
class TestGigStatement(HttpCase, GigOnBehalfCommon):

    def test_portal_shows_totals_and_no_buyers(self):
        self._tickets(4)
        url = self.order.get_portal_url()
        page = self.url_open(url).text
        self.assertIn('Your event&#39;s money' if 'event&#39;s money' in page else "Your event's money", page)
        self.assertIn('General', page)
        self.assertNotIn('Ticket Buyer', page)
        statement = self.url_open(self.order.get_portal_url(suffix='/statement'))
        self.assertEqual(statement.status_code, 200)
        denied = self.url_open(f'/my/orders/{self.order.id}/statement', allow_redirects=False)
        self.assertIn(denied.status_code, (302, 303))

    def test_statement_paper(self):
        self._tickets(4)
        self._bill(40).action_post()
        html = self.env['ir.actions.report']._render_qweb_html(
            'sale_gig_on_behalf.report_gig_settlement', self.settlement.ids)[0].decode()
        self.assertIn('River Theater Club', html)
        self.assertIn('Paid for you: The Barn', html)
        self.assertNotIn('Ticket Buyer', html)
