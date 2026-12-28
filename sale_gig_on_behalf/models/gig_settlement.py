# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

PAID_STATES = ('paid', 'in_payment', 'reversed')


class GigSettlement(models.Model):
    """The money side of a gig run for another organization: what came in
    for them, what was paid out for them, your fee, and what they're owed.

    Everything held for them sits on one liability account, each journal
    item tagged with its settlement. The figures shown come from the sales
    themselves, so they're live during the event; Settle Up compares them
    with the books before anything is paid out."""
    _name = 'gig.settlement'
    _description = 'Gig Settlement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'gig_date desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    order_id = fields.Many2one('sale.order', string="Gig", required=True, ondelete='cascade', readonly=True)
    partner_id = fields.Many2one(related='order_id.partner_id', store=True, string="Organization")
    company_id = fields.Many2one(related='order_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    user_id = fields.Many2one(related='order_id.user_id', store=True, string="Responsible")
    gig_date = fields.Date(related='order_id.gig_date', store=True)
    event_id = fields.Many2one(related='order_id.gig_event_id', string="Their Event", store=True, readonly=False, index=True,
                               help="The event whose tickets are sold for them.")
    state = fields.Selection([('open', "Open"), ('settled', "Settled")], default='open',
                             readonly=True, tracking=True, copy=False)

    # The agreement: starts from Settings, changed per gig.
    sales_by = fields.Selection(
        [('us', "You sell the tickets and pay them out"),
         ('org', "They sell the tickets, you invoice your fee")],
        string="Ticket Money", required=True, default='us', tracking=True)
    fee_from_payout = fields.Boolean(string="Take My Fee Out of the Payout", tracking=True)
    percent_fee = fields.Float(string="Share of Sales (%)", tracking=True,
                               help="Added to the gig's quote at Settle Up. 0 for a flat fee only.")
    charge_card_fees = fields.Boolean(string="Pass on Card Fees", tracking=True)
    card_fee_percent = fields.Float(string="Card Fee (%)")
    card_fee_fixed = fields.Float(string="Card Fee per Payment")
    payout_days = fields.Integer(string="Pay Out Within (days)")
    payout_date = fields.Date(string="Payout Due", compute='_compute_payout_date')
    reported_sales = fields.Monetary(
        string="Sales They Reported", help="Their own ticket sales, for your share of sales.")

    receipt_ids = fields.One2many('gig.settlement.receipt', 'settlement_id', string="Money Received")
    move_ids = fields.One2many('account.move', 'gig_settlement_id', string="Bills and Entries")

    # The figures. None are stored: they follow the sales as they happen.
    sales_online = fields.Monetary(string="Sold Online", compute='_compute_money', compute_sudo=True)
    sales_door = fields.Monetary(string="Sold at the Door", compute='_compute_money', compute_sudo=True)
    sales_unpaid = fields.Monetary(
        string="Not Paid Yet", compute='_compute_money', compute_sudo=True,
        help="Tickets ordered but not paid for. Not part of what they're owed until they're paid.")
    received = fields.Monetary(string="Other Money Received", compute='_compute_money', compute_sudo=True)
    collected = fields.Monetary(string="Total Taken In", compute='_compute_money', compute_sudo=True)
    organizer_cash = fields.Monetary(
        string="Cash They Kept", compute='_compute_money', compute_sudo=True,
        help="Cash taken at the door that went into their own cash drawer.")
    costs = fields.Monetary(string="Paid for Them", compute='_compute_money', compute_sudo=True)
    costs_draft = fields.Monetary(string="Bills Not Posted", compute='_compute_money', compute_sudo=True)
    fee_total = fields.Monetary(string="Your Fee", compute='_compute_money', compute_sudo=True,
                                help="The gig's quote, plus your share of sales and card fees if you charge them.")
    fee_paid = fields.Monetary(string="Fee Already Paid", compute='_compute_money', compute_sudo=True)
    fee_from_held = fields.Monetary(string="Fee Taken Out", compute='_compute_money', compute_sudo=True)
    paid_out = fields.Monetary(string="Paid Out", compute='_compute_money', compute_sudo=True,
                               help="Payout bills, including drafts.")
    topped_up = fields.Monetary(string="Invoiced Back", compute='_compute_money', compute_sudo=True)
    owed = fields.Monetary(string="Still Owed to Them", compute='_compute_money', compute_sudo=True)
    held_in_books = fields.Monetary(string="Held in the Books", compute='_compute_money', compute_sudo=True)
    payout_state = fields.Selection(
        [('none', "Nothing to pay"), ('draft', "To check"), ('to_pay', "To pay"), ('paid', "Paid")],
        string="Payout", compute='_compute_payout_state', compute_sudo=True)

    _order_uniq = models.Constraint('UNIQUE(order_id)', "This gig already has a settlement.")

    @api.depends('order_id.name', 'partner_id.name')
    def _compute_name(self):
        for settlement in self:
            settlement.name = f"{settlement.order_id.name} · {settlement.partner_id.name or ''}"

    @api.depends('gig_date', 'payout_days')
    def _compute_payout_date(self):
        for settlement in self:
            settlement.payout_date = settlement.gig_date and \
                settlement.gig_date + timedelta(days=settlement.payout_days)

    @api.model
    def _agreement_defaults(self, company):
        return {
            'fee_from_payout': company.gig_fee_from_payout,
            'percent_fee': company.gig_percent_fee,
            'charge_card_fees': company.gig_charge_card_fees,
            'card_fee_percent': company.gig_card_fee_percent,
            'card_fee_fixed': company.gig_card_fee_fixed,
            'payout_days': company.gig_payout_days,
        }

    # ---- guards ----

    @api.model
    def _check_can_book(self):
        if not self.env.su and not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(_("Only people who work with invoices and bills can record this money."))

    def _has_money(self):
        self.ensure_one()
        return bool(self.sudo().move_ids.filtered(lambda m: m.state != 'cancel')
                    or self.sudo().receipt_ids.filtered(lambda r: r.state == 'posted')
                    or self.env['account.move.line'].sudo().search_count(
                        [('gig_settlement_id', '=', self.id), ('parent_state', '!=', 'cancel')], limit=1))

    @api.constrains('percent_fee', 'card_fee_percent', 'card_fee_fixed', 'payout_days')
    def _check_agreement(self):
        for settlement in self:
            if not (0 <= settlement.percent_fee <= 100 and 0 <= settlement.card_fee_percent <= 100):
                raise ValidationError(_("Percentages go from 0 to 100."))
            if settlement.card_fee_fixed < 0 or settlement.payout_days < 0:
                raise ValidationError(_("The card fee and payout days can't be below zero."))

    @api.constrains('event_id', 'sales_by')
    def _check_event(self):
        for settlement in self.filtered(lambda s: s.event_id and s.sales_by == 'us'):
            if self.sudo().search_count([('event_id', '=', settlement.event_id.id),
                                         ('id', '!=', settlement.id)]):
                raise ValidationError(_("%s is already run for another organization on another gig.",
                                        settlement.event_id.name))
            if settlement.sudo()._sold_before():
                raise ValidationError(_(
                    "%s already has ticket sales in your own income. Start a new event for them, or ask your "
                    "accountant to move those sales first.", settlement.event_id.name))

    def _sold_before(self):
        """Tickets of this event already booked as your own income."""
        self.ensure_one()
        lines = self.env['sale.order.line'].search([('event_id', '=', self.event_id.id)])
        return bool(lines.invoice_lines.filtered(
            lambda l: l.parent_state == 'posted' and not l.gig_settlement_id
            and not l.currency_id.is_zero(l.price_subtotal)))

    def write(self, vals):
        locked = {'sales_by', 'event_id', 'fee_from_payout', 'percent_fee', 'charge_card_fees',
                  'card_fee_percent', 'card_fee_fixed', 'reported_sales'} & vals.keys()
        if locked:
            for settlement in self:
                changed = any(settlement[f] != (settlement[f].browse(vals[f]) if f == 'event_id' else vals[f])
                              for f in locked)
                if changed and settlement.state == 'settled':
                    raise UserError(_("This gig is settled. Reopen it to change the agreement."))
                if {'sales_by', 'event_id'} & locked and settlement._has_money() and any(
                        settlement[f] != (settlement[f].browse(vals[f]) if f == 'event_id' else vals[f])
                        for f in {'sales_by', 'event_id'} & locked):
                    raise UserError(_("Money is already recorded for this gig, so its event and who sells the "
                                      "tickets can't change."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_money(self):
        for settlement in self:
            if settlement._has_money():
                raise UserError(_("%s has money recorded, so it can't be removed.", settlement.name))

    # ---- the figures ----

    def _tagged_lines(self):
        self.ensure_one()
        return self.env['account.move.line'].sudo().search([
            ('gig_settlement_id', '=', self.id), ('parent_state', '!=', 'cancel')])

    def _online_order_lines(self):
        self.ensure_one()
        if self.sales_by != 'us' or not self.event_id:
            return self.env['sale.order.line']
        return self.env['sale.order.line'].sudo().search([
            ('event_id', '=', self.event_id.id), ('state', '=', 'sale'), ('display_type', '=', False)])

    def _sale_invoice_lines(self, tagged):
        """Ticket lines on customers' invoices. Point of sale invoices are
        already counted as door sales."""
        return tagged.filtered(
            lambda l: l.move_id.move_type in ('out_invoice', 'out_refund') and not l.move_id.gig_role
            and not self._is_door_invoice(l.move_id))

    def _is_door_invoice(self, move):
        return False

    def _online_sales(self, tagged):
        """(paid, not paid, not paid but in the books, rows): before tax. A
        posted invoice says whether it's paid; until there is one, the
        order's own payment does."""
        paid = unpaid = unpaid_booked = 0.0
        rows = defaultdict(lambda: [0.0, 0.0])

        def add(line, quantity, amount, is_paid):
            nonlocal paid, unpaid
            if is_paid:
                paid += amount
                row = rows[line.event_ticket_id.name or line.product_id.name or _("Tickets")]
                row[0] += quantity
                row[1] += amount
            else:
                unpaid += amount

        for line in self._sale_invoice_lines(tagged):
            order_line = line.sale_line_ids[:1]
            move = line.move_id
            if move.state == 'posted':
                is_paid = move.move_type == 'out_refund' or move.payment_state in PAID_STATES
            elif move.move_type == 'out_refund':
                continue  # a draft credit note hasn't given anything back yet
            else:
                is_paid = order_line.order_id._is_paid()
            sign = 1 if move.move_type == 'out_invoice' else -1
            add(order_line, sign * line.quantity, -line.balance, is_paid)
            if move.state == 'posted' and not is_paid:
                unpaid_booked += -line.balance
        for line in self._online_order_lines():
            quantity = self._never_invoiced(line)
            if quantity > 0:
                add(line, quantity, self.currency_id.round(quantity * line.price_reduce_taxexcl),
                    line.order_id._is_paid())
        return paid, unpaid, unpaid_booked, [(name, qty, amount) for name, (qty, amount) in rows.items()]

    def _never_invoiced(self, line):
        """Tickets on an order line not on any invoice yet. Not what Odoo
        calls "to invoice": that counts refunded tickets again."""
        return line.product_uom_qty - sum(line.invoice_lines.filtered(
            lambda l: l.move_id.move_type == 'out_invoice' and l.parent_state != 'cancel').mapped('quantity'))

    def _online_card_payments(self):
        """(amount, number) of online payments for their tickets."""
        orders = self._online_order_lines().order_id.filtered(
            lambda o: o._is_paid() and o.transaction_ids.filtered(
                lambda t: t.state in ('authorized', 'done') and t.provider_id.code != 'custom'))
        lines = self._online_order_lines().filtered(lambda l: l.order_id in orders and l.price_total)
        return sum(lines.mapped('price_total')), len(lines.order_id)

    # Door sales: filled in by the point of sale module.

    def _door_money(self):
        return {'sales': 0.0, 'cash': 0.0, 'card': 0.0, 'card_count': 0, 'rows': []}

    def _open_registers(self):
        return []

    def _charges(self, sales, door):
        """What your share of sales and the card fees come to:
        {kind: (amount, description)}."""
        self.ensure_one()
        currency = self.currency_id
        charges = {}
        if self.percent_fee:
            base = max(sales, 0.0)
            charges['percent'] = (currency.round(base * self.percent_fee / 100), _(
                "%(percent)s%% of %(sales)s in ticket sales",
                percent=f"{self.percent_fee:g}", sales=currency.format(base)))
        if self.charge_card_fees and self.sales_by == 'us':
            amount, count = self._online_card_payments()
            amount, count = amount + door['card'], count + door['card_count']
            charges['card'] = (
                currency.round(max(amount, 0.0) * self.card_fee_percent / 100 + count * self.card_fee_fixed), _(
                    "Card fees: %(percent)s%% of %(amount)s and %(fixed)s for each of %(count)s payments",
                    percent=f"{self.card_fee_percent:g}", amount=currency.format(amount),
                    fixed=currency.format(self.card_fee_fixed), count=count))
        return charges

    def _fee_invoices(self):
        return self.order_id.sudo().invoice_ids.filtered(lambda m: m.gig_role != 'topup')

    def _money(self):
        """Every figure, live."""
        self.ensure_one()
        self = self.sudo()
        tagged = self._tagged_lines()
        posted = tagged.filtered(lambda l: l.parent_state == 'posted')
        online, unpaid, unpaid_booked, rows = self._online_sales(tagged)
        door = self._door_money() if self.sales_by == 'us' else {
            'sales': 0.0, 'cash': 0.0, 'card': 0.0, 'card_count': 0, 'rows': []}
        sales = online + door['sales'] if self.sales_by == 'us' else self.reported_sales

        def role(name, lines=posted):
            return sum(lines.filtered(lambda l: l.move_id.gig_role == name).mapped('balance'))

        def bills(name):
            total = 0.0
            for move in self.move_ids.filtered(lambda m: m.gig_role == name and m.state == 'draft'):
                sign = 1 if move.move_type in ('in_invoice', 'in_receipt', 'out_refund') else -1
                total += sign * abs(move.amount_total_signed)
            return total

        received = sum(self.receipt_ids.filtered(lambda r: r.state == 'posted').mapped('amount'))
        costs = role('cost')
        offset = role('offset')
        paid_out = role('payout') + bills('payout')
        topped_up = -(role('topup') + bills('topup'))

        order = self.order_id
        invoices = self._fee_invoices().filtered(lambda m: m.state == 'posted')
        fee_paid = sum(
            (1 if m.move_type == 'out_invoice' else -1) * (m.amount_total - m.amount_residual) for m in invoices)
        fee_paid = max(fee_paid, 0.0 if order.state == 'cancel' else order.amount_paid)
        charges = self._charges(sales, door)
        listed = order.order_line.filtered('gig_charge')
        fee_total = order.amount_total + sum(
            amount - sum(listed.filtered(lambda l: l.gig_charge == kind).mapped('price_subtotal'))
            for kind, (amount, _label) in charges.items())
        fee_open = max(fee_total - fee_paid, 0.0) if self.state == 'open' and order.state != 'cancel' else 0.0
        fee_from_held = offset + (fee_open if self.fee_from_payout else 0.0)

        collected = online + door['sales'] + received
        return {
            'sales_online': online, 'sales_door': door['sales'], 'sales_unpaid': unpaid,
            'received': received, 'collected': collected, 'organizer_cash': door['cash'],
            'costs': costs, 'costs_draft': bills('cost'),
            'fee_total': fee_total, 'fee_paid': fee_paid - offset, 'fee_from_held': fee_from_held,
            'paid_out': paid_out, 'topped_up': topped_up,
            'owed': self.currency_id.round(
                collected - door['cash'] - costs - fee_from_held - paid_out + topped_up),
            'held_in_books': -sum(posted.mapped('balance')),
            # not fields
            'sales': sales, 'charges': charges, 'offset': offset, 'unpaid_booked': unpaid_booked,
            'ticket_rows': rows + door['rows'],
        }

    def _compute_money(self):
        names = [name for name, field in self._fields.items() if field.compute == '_compute_money']
        for settlement in self:
            money = settlement._money() if settlement.order_id else {}
            for name in names:
                settlement[name] = money.get(name, 0.0)

    @api.depends('move_ids.state', 'move_ids.payment_state')
    def _compute_payout_state(self):
        for settlement in self:
            bills = settlement.move_ids.filtered(
                lambda m: m.gig_role == 'payout' and m.move_type == 'in_invoice' and m.state != 'cancel')
            if not bills:
                settlement.payout_state = 'none'
            elif any(b.state == 'draft' for b in bills):
                settlement.payout_state = 'draft'
            elif all(b.payment_state in PAID_STATES for b in bills):
                settlement.payout_state = 'paid'
            else:
                settlement.payout_state = 'to_pay'

    # ---- settling up ----

    def _check_ready_to_settle(self):
        self.ensure_one()
        if self.state == 'settled':
            raise UserError(_("This gig is already settled. Reopen it if something changed."))
        if self.order_id.state != 'sale':
            raise UserError(_("Confirm the gig's quote first."))
        problems = []
        registers = self._open_registers()
        if registers:
            problems.append(_("Close the register: %s", ', '.join(registers)))
        drafts = self.move_ids.filtered(lambda m: m.state == 'draft')
        if drafts:
            problems.append(_("Post or delete the draft bills: %s", ', '.join(
                f"{m.partner_id.name or ''} {m.currency_id.format(m.amount_total)}" for m in drafts)))
        if self.receipt_ids.filtered(lambda r: r.state == 'draft'):
            problems.append(_("Record or delete the money received that's still a draft."))
        if self._fee_invoices().filtered(lambda m: m.state == 'draft'):
            problems.append(_("Post or delete the gig's draft invoice."))
        if problems:
            raise UserError(_("Before settling up:") + "\n- " + "\n- ".join(problems))

    def _invoice_online_orders(self):
        """Paid ticket orders without an invoice aren't in the books yet."""
        lines = self._online_order_lines()
        for order in lines.order_id.filtered(lambda o: o._is_paid()):
            drafts = order.invoice_ids.filtered(lambda m: m.state == 'draft' and m.move_type == 'out_invoice')
            if any(self._never_invoiced(l) > 0 for l in lines if l.order_id == order):
                drafts |= order._create_invoices(final=True)
            if drafts:
                drafts.action_post()

    def _add_charges(self, money):
        """Your share of sales and card fees become lines on the gig's
        order, so they're on its invoice. After a reopening, only the
        difference is added."""
        for kind, (amount, label) in money['charges'].items():
            listed = self.order_id.order_line.filtered(lambda l, k=kind: l.gig_charge == k)
            extra = self.currency_id.round(amount - sum(listed.mapped('price_subtotal')))
            if self.currency_id.is_zero(extra):
                continue
            product = self.env.ref('sale_gig_on_behalf.product_share_of_sales' if kind == 'percent'
                                   else 'sale_gig_on_behalf.product_card_fees')
            self.env['sale.order.line'].create({
                'order_id': self.order_id.id, 'product_id': product.product_variant_id.id,
                'name': label if not listed else _("Change to: %s", label),
                'product_uom_qty': 1, 'price_unit': extra, 'tax_ids': [(5, 0, 0)], 'gig_charge': kind})

    def _invoice_fee(self):
        """Invoice what's left on the gig's order (the deposit is deducted
        by Odoo). The gig is done, so everything on it counts as delivered."""
        order = self.order_id
        for line in order.order_line.filtered(
                lambda l: not l.display_type and l.product_id.invoice_policy == 'delivery'
                and l.qty_delivered_method == 'manual' and not l.qty_delivered):
            line.qty_delivered = line.product_uom_qty
        if any(l.qty_to_invoice for l in order.order_line if not l.display_type and not l.is_downpayment):
            order._create_invoices(final=True).action_post()

    def _pay_fee_from_held(self, available):
        """Pay the gig's invoices from the money held, as far as it goes.
        Returns what's left of it."""
        moves = self._fee_invoices().filtered(lambda m: m.state == 'posted' and m.amount_residual)
        held = self.company_id._gig_held_account()
        journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id),
            ('type', '=', 'general')], limit=1)
        for move in moves.sorted(lambda m: m.move_type == 'out_invoice'):  # credit notes first
            is_invoice = move.move_type == 'out_invoice'
            amount = self.currency_id.round(
                min(move.amount_residual, max(available, 0.0)) if is_invoice else move.amount_residual)
            if self.currency_id.is_zero(amount):
                continue
            term_line = move.line_ids.filtered(
                lambda l: l.account_id.account_type == 'asset_receivable' and not l.reconciled)[:1]
            label = _("%(invoice)s paid from %(gig)s", invoice=move.name, gig=self.name)
            held_side, term_side = ('debit', 'credit') if is_invoice else ('credit', 'debit')
            entry = self.env['account.move'].create({
                'move_type': 'entry', 'journal_id': journal.id, 'company_id': self.company_id.id,
                'date': fields.Date.context_today(self), 'ref': label,
                'gig_settlement_id': self.id, 'gig_role': 'offset',
                'line_ids': [
                    (0, 0, {'account_id': held.id, 'partner_id': self.partner_id.id, 'name': label,
                            held_side: amount}),
                    (0, 0, {'account_id': term_line.account_id.id, 'partner_id': term_line.partner_id.id,
                            'name': label, term_side: amount}),
                ]})
            entry.action_post()
            (entry.line_ids.filtered(lambda l: l.account_id == term_line.account_id) | term_line).reconcile()
            available += -amount if is_invoice else amount
        return self.currency_id.round(available)

    def _payout_move(self, amount, role='payout'):
        """A draft for a person to check: a bill for what they're owed, or
        an invoice for what they owe you."""
        payout = role == 'payout'
        what = self.event_id.name or self.order_id.name
        return self.env['account.move'].create({
            'move_type': 'in_invoice' if payout else 'out_invoice',
            'partner_id': self.partner_id.id, 'company_id': self.company_id.id,
            'invoice_date': fields.Date.context_today(self),
            'invoice_date_due': max(self.payout_date or fields.Date.context_today(self),
                                    fields.Date.context_today(self)),
            'invoice_payment_term_id': False,
            'invoice_origin': self.order_id.name,
            'gig_settlement_id': self.id, 'gig_role': role,
            'invoice_line_ids': [(0, 0, {
                'name': (_("Payout: %s", what) if payout
                         else _("Cash kept and costs paid, more than the sales held: %s", what)),
                'quantity': 1, 'price_unit': amount, 'tax_ids': [(5, 0, 0)],
                'account_id': self.company_id._gig_held_account().id})],
        })

    def action_settle(self):
        """Book everything, take the fee, draft the payout."""
        self._check_can_book()
        self.ensure_one()
        settlement = self.sudo().with_company(self.company_id)
        settlement._check_ready_to_settle()
        settlement._invoice_online_orders()
        settlement._add_charges(settlement._money())
        settlement._invoice_fee()
        self.env.flush_all()
        self.env.invalidate_all()

        money = settlement._money()
        currency = self.currency_id
        expected = (money['collected'] - money['organizer_cash'] - money['costs'] - money['offset']
                    - money['paid_out'] + money['topped_up'])
        available = currency.round(money['held_in_books'] - money['unpaid_booked'])
        # Tax rounding can move a cent per order; anything more is a mistake to find before paying.
        if abs(available - expected) > 0.01 * (1 + sum(row[1] for row in money['ticket_rows'])):
            raise UserError(_(
                "The sales come to %(expected)s but the books hold %(books)s for this gig. Someone may have "
                "changed an entry by hand. Check the journal items (the In the Books button) before paying out.",
                expected=currency.format(expected), books=currency.format(available)))
        if settlement.fee_from_payout:
            available = settlement._pay_fee_from_held(available)
        move = self.env['account.move']
        if currency.compare_amounts(available, 0.0) > 0:
            move = settlement._payout_move(available)
        elif currency.compare_amounts(available, 0.0) < 0:
            move = settlement._payout_move(-available, role='topup')
        settlement.state = 'settled'
        reminder = _("Settle up")
        settlement.activity_ids.filtered(lambda a: a.summary == reminder).action_done()
        if move:
            payout = move.move_type == 'in_invoice'
            settlement.activity_schedule(
                'mail.mail_activity_data_todo', user_id=self.env.uid,
                date_deadline=move.invoice_date_due if payout else fields.Date.context_today(self),
                summary=(_("Pay %(who)s %(amount)s", who=self.partner_id.name, amount=currency.format(available))
                         if payout else
                         _("Collect %(amount)s from %(who)s", who=self.partner_id.name,
                           amount=currency.format(-available))),
                note=_("The draft is ready to check and post."))
        settlement.message_post(body=_("Settled up."))
        self.env.invalidate_all()
        return True

    def action_reopen(self):
        """A refund or a late bill after settling: put it back to open. Draft
        payouts are cancelled; posted ones stay and count as paid out."""
        self._check_can_book()
        for settlement in self.sudo():
            settlement.move_ids.filtered(
                lambda m: m.gig_role in ('payout', 'topup') and m.state == 'draft').button_cancel()
            settlement.activity_ids.unlink()
            settlement.state = 'open'
        return True

    # ---- buttons ----

    def _action_moves(self, name, role, move_type):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': name, 'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('gig_settlement_id', '=', self.id), ('gig_role', 'in', role)],
            'context': {'default_move_type': move_type, 'default_gig_settlement_id': self.id,
                        'default_company_id': self.company_id.id},
        }

    def action_view_costs(self):
        return self._action_moves(_("Paid for Them"), ['cost'], 'in_invoice')

    def action_add_cost(self):
        return dict(self._action_moves(_("New Bill"), ['cost'], 'in_invoice'),
                    view_mode='form', views=[(False, 'form')], domain=[])

    def action_view_payouts(self):
        moves = self.move_ids.filtered(lambda m: m.gig_role in ('payout', 'topup') and m.state != 'cancel')
        action = self._action_moves(_("Payouts"), ['payout', 'topup'], 'in_invoice')
        if len(moves) == 1:
            action.update(view_mode='form', views=[(False, 'form')], res_id=moves.id)
        return action

    def action_view_books(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("In the Books"), 'res_model': 'account.move.line',
            'view_mode': 'list,form', 'domain': [('gig_settlement_id', '=', self.id)],
            'context': {'create': False},
        }

    def action_print_statement(self):
        return self.env.ref('sale_gig_on_behalf.action_report_gig_settlement').report_action(self)

    # ---- the statement (paper and portal) ----

    def _statement_rows(self):
        """[(label, amount, kind)] in the organization's own words."""
        self.ensure_one()
        money = self._money()
        rows = []

        def row(label, amount, kind='line', always=False):
            if always or not self.currency_id.is_zero(amount):
                rows.append((label, self.currency_id.round(amount), kind))

        if self.sales_by == 'us':
            row(_("Tickets sold online"), money['sales_online'], always=True)
            row(_("Sold at the door"), money['sales_door'], always=True)
        for receipt in self.sudo().receipt_ids.filtered(lambda r: r.state == 'posted'):
            row(receipt.name, receipt.amount)
        row(_("Taken in for you"), money['collected'], 'total', always=True)
        row(_("Cash you kept at the door"), -money['organizer_cash'])
        for move in self.sudo().move_ids.filtered(lambda m: m.gig_role == 'cost' and m.state == 'posted'):
            held = move.line_ids.filtered(lambda l: l.gig_settlement_id == self)
            row(_("Paid for you: %s", move.partner_id.name or move.ref or ''), -sum(held.mapped('balance')))
        if self.fee_from_payout:
            row(_("Our fee"), -money['fee_from_held'])
        row(_("Paid to you"), -self._posted_payouts())
        row(_("Paid by you"), self._posted_topups())
        owed = self.currency_id.round(sum(amount for label, amount, kind in rows if kind == 'line'))
        row(_("Owed to you") if owed >= 0 else _("You owe"), abs(owed), 'total', always=True)
        return rows

    def _posted_payouts(self):
        """Paid, not only billed: they've had it once it's paid."""
        total = 0.0
        for move in self.sudo().move_ids.filtered(lambda m: m.gig_role == 'payout' and m.state == 'posted'):
            sign = 1 if move.move_type == 'in_invoice' else -1
            total += sign * (move.amount_total - move.amount_residual)
        return total

    def _posted_topups(self):
        return sum(self.sudo().move_ids.filtered(lambda m: m.gig_role == 'topup' and m.state == 'posted')
                   .mapped(lambda m: m.amount_total - m.amount_residual))

    def _statement_tickets(self):
        self.ensure_one()
        merged = defaultdict(lambda: [0.0, 0.0])
        for name, quantity, amount in self._money()['ticket_rows']:
            merged[name][0] += quantity
            merged[name][1] += amount
        return [(name, quantity, amount) for name, (quantity, amount) in merged.items()]

    # ---- reminders ----

    @api.model
    def _cron_settle_reminders(self):
        """Daily: a to-do for each gig that's over and not settled, once."""
        today = fields.Date.context_today(self)
        reminder = _("Settle up")
        for settlement in self.search([('state', '=', 'open'), ('gig_date', '<', today),
                                       ('order_id.state', '=', 'sale')]):
            if settlement.activity_ids.filtered(lambda a: a.summary == reminder):
                continue
            settlement.activity_schedule(
                'mail.mail_activity_data_todo', user_id=settlement.user_id.id or self.env.uid,
                date_deadline=max(settlement.payout_date, today), summary=reminder,
                note=_("The event is over. Check the figures and settle up with %s.", settlement.partner_id.name))
