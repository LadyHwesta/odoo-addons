# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GigSettlementReceipt(models.Model):
    """Money for the organization that didn't come through a ticket sale:
    a check, a donation, a sponsor. Recorded, it's in the books as held."""
    _name = 'gig.settlement.receipt'
    _description = 'Money Received for an Organization'
    _order = 'date, id'

    settlement_id = fields.Many2one('gig.settlement', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='settlement_id.company_id')
    currency_id = fields.Many2one(related='settlement_id.currency_id')
    date = fields.Date(required=True, default=fields.Date.context_today)
    name = fields.Char(string="What For", required=True)
    amount = fields.Monetary(required=True)
    journal_id = fields.Many2one(
        'account.journal', string="Paid Into", required=True, check_company=True,
        domain="[('type', 'in', ('bank', 'cash'))]")
    move_id = fields.Many2one('account.move', string="Journal Entry", readonly=True, copy=False)
    state = fields.Selection([('draft', "To Record"), ('posted', "Recorded"), ('cancel', "Cancelled")],
                             default='draft', readonly=True, copy=False)

    _amount_positive = models.Constraint('CHECK(amount > 0)', "The amount must be more than zero.")

    def _debit_account(self):
        """Where the money sits: the cash journal's own account, or, for a
        bank, the outstanding receipts account, so the bank statement line
        is matched to it when the deposit shows up."""
        self.ensure_one()
        journal = self.journal_id
        if journal.type == 'cash':
            return journal.default_account_id
        return (journal.inbound_payment_method_line_ids.payment_account_id[:1]
                or self.company_id.root_id.transfer_account_id or journal.default_account_id)

    def action_record(self):
        self.env['gig.settlement']._check_can_book()
        for receipt in self.filtered(lambda r: r.state != 'posted'):
            settlement = receipt.settlement_id
            if settlement.state == 'settled':
                raise UserError(_("This gig is settled. Reopen it first."))
            held = settlement.company_id._gig_held_account()
            label = _("%(what)s, held for %(who)s", what=receipt.name, who=settlement.partner_id.name)
            move = self.env['account.move'].sudo().create({
                'move_type': 'entry', 'journal_id': receipt.journal_id.id, 'date': receipt.date,
                'company_id': settlement.company_id.id,
                'ref': f"{settlement.name}: {receipt.name}",
                'line_ids': [
                    (0, 0, {'account_id': receipt._debit_account().id, 'name': label,
                            'partner_id': settlement.partner_id.id, 'debit': receipt.amount}),
                    (0, 0, {'account_id': held.id, 'name': label, 'gig_settlement_id': settlement.id,
                            'partner_id': settlement.partner_id.id, 'credit': receipt.amount}),
                ]})
            move.action_post()
            receipt.write({'move_id': move.id, 'state': 'posted'})
        return True

    def action_cancel(self):
        self.env['gig.settlement']._check_can_book()
        for receipt in self:
            if receipt.settlement_id.state == 'settled':
                raise UserError(_("This gig is settled. Reopen it first."))
            if receipt.move_id.state == 'posted':
                receipt.move_id.sudo().button_draft()
                receipt.move_id.sudo().button_cancel()
            receipt.state = 'cancel'
        return True

    def write(self, vals):
        if {'amount', 'date', 'journal_id', 'settlement_id'} & vals.keys() and \
                any(r.state == 'posted' for r in self):
            raise UserError(_("Cancel the recorded money first, then add it again with the right details."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_posted(self):
        if any(r.state == 'posted' for r in self):
            raise UserError(_("Money in the books can't be deleted. Cancel it first."))
