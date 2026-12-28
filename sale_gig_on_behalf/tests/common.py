# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class GigOnBehalfCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += (cls.env.ref('sales_team.group_sale_manager')
                                   | cls.env.ref('event.group_event_manager'))
        cls.company = cls.env.company
        cls.day = date.today() + timedelta(days=60)  # the event
        cls.company.write({'gig_tz': 'America/Los_Angeles', 'gig_fee_from_payout': True, 'gig_percent_fee': 0,
                           'gig_charge_card_fees': False, 'gig_payout_days': 14})
        cls.org = cls.env['res.partner'].create({'name': 'River Theater Club', 'email': 'club@example.com',
                                                 'is_company': True})
        cls.buyer = cls.env['res.partner'].create({'name': 'Ticket Buyer', 'email': 'buyer@example.com'})
        cls.venue = cls.env['res.partner'].create({'name': 'The Barn', 'is_company': True})
        cls.fee_product = cls.env.ref('sale_gig_on_behalf.product_event_management').product_variant_id
        cls.ticket_product = cls.env['product.product'].create({
            'name': 'Event Ticket', 'type': 'service', 'service_tracking': 'event', 'list_price': 25,
            'invoice_policy': 'order', 'taxes_id': [(5, 0, 0)]})
        cls.bank = cls.company_data['default_journal_bank']
        cls.cash = cls.company_data['default_journal_cash']
        cls.order = cls._gig(500)
        cls.settlement = cls.order.gig_settlement_id
        cls.held = cls.company._gig_held_account()

    @classmethod
    def _gig(cls, fee, **vals):
        order = cls.env['sale.order'].create({
            'partner_id': cls.org.id, 'gig_date': cls.day, 'gig_start_hour': 18, 'gig_end_hour': 22,
            'venue_name': 'The Barn', 'gig_on_behalf': True,
            'order_line': [(0, 0, {'product_id': cls.fee_product.id, 'price_unit': fee, 'tax_ids': [(5, 0, 0)]})],
            **vals})
        order.with_context(gig_conflict_ok=True).action_confirm()
        order.action_promote_gig()
        cls.env['event.event.ticket'].create([
            {'name': 'General', 'event_id': order.gig_event_id.id, 'product_id': cls.ticket_product.id, 'price': 25},
            {'name': 'VIP', 'event_id': order.gig_event_id.id, 'product_id': cls.ticket_product.id, 'price': 60}])
        return order

    def _tickets(self, quantity, ticket=0, pay=True, event=None):
        """A customer's own order for tickets, invoiced and paid."""
        event = event or self.order.gig_event_id
        order = self.env['sale.order'].create({
            'partner_id': self.buyer.id,
            'order_line': [(0, 0, {
                'product_id': self.ticket_product.id, 'event_id': event.id,
                'event_ticket_id': event.event_ticket_ids[ticket].id, 'product_uom_qty': quantity})]})
        order.action_confirm()
        invoice = order._create_invoices()
        invoice.action_post()
        if pay:
            self._pay(invoice)
        return order

    def _pay(self, move, amount=None):
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create({'journal_id': self.bank.id})
        if amount:
            wizard.amount = amount
        wizard.action_create_payments()

    def _bill(self, amount, partner=None, **vals):
        return self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.venue).id, 'invoice_date': date.today(),
            'gig_settlement_id': self.settlement.id,
            'invoice_line_ids': [(0, 0, {'name': 'Hall rental', 'price_unit': amount, 'tax_ids': [(5, 0, 0)]})],
            **vals})

    def _fresh(self, settlement=None):
        settlement = settlement or self.settlement
        self.env.flush_all()
        settlement.invalidate_recordset()
        return settlement

    def _held_balance(self, settlement=None):
        lines = self.env['account.move.line'].search([
            ('gig_settlement_id', '=', (settlement or self.settlement).id), ('parent_state', '=', 'posted')])
        self.assertTrue(all(line.account_id == self.held for line in lines))
        return -sum(lines.mapped('balance'))

    def _income(self):
        return -sum(self.env['account.move.line'].search([
            ('account_id.account_type', '=like', 'income%'), ('parent_state', '=', 'posted'),
            ('company_id', '=', self.company.id)]).mapped('balance'))
