# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    gig_settlement_id = fields.Many2one(
        'gig.settlement', string="Paid for Gig", index='btree_not_null',
        domain="[('state', '=', 'open')]",
        help="A bill you pay for an organization whose event you run: it comes out of their money.")
    gig_role = fields.Selection(
        [('cost', "Paid for them"), ('payout', "Payout"), ('topup', "Owed by them"), ('offset', "Fee taken out")],
        string="Gig Money", compute='_compute_gig_role', store=True, readonly=False)

    @api.depends('gig_settlement_id')
    def _compute_gig_role(self):
        for move in self:
            if not move.gig_settlement_id:
                move.gig_role = False
            elif not move.gig_role and move.is_purchase_document(include_receipts=True):
                move.gig_role = 'cost'

    def _post(self, soft=True):
        for move in self.filtered(lambda m: m.gig_settlement_id and m.gig_role):
            settlement = move.gig_settlement_id.sudo()
            if move.gig_role == 'cost':
                if settlement.state == 'settled':
                    raise UserError(_("%s is settled. Reopen it to add a bill to it.", settlement.name))
                if move.currency_id != settlement.currency_id:
                    raise UserError(_("Bills paid for a gig need to be in %s.", settlement.currency_id.name))
            held = settlement.company_id._gig_held_account()
            if move.gig_role == 'cost':
                move.invoice_line_ids.filtered(
                    lambda l: l.display_type == 'product' and l.account_id != held).account_id = held
            move.line_ids.filtered(lambda l: l.account_id == held).gig_settlement_id = settlement
        return super()._post(soft)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    gig_settlement_id = fields.Many2one(
        'gig.settlement', string="Held for Gig", index='btree_not_null', readonly=True)

    @api.depends('move_id.gig_settlement_id')
    def _compute_account_id(self):
        super()._compute_account_id()
        for line in self.filtered(
                lambda l: l.display_type == 'product' and l.account_id and not l.move_id.gig_settlement_id
                and l.move_id.is_purchase_document(include_receipts=True)
                and l.account_id == l.company_id.root_id.gig_held_account_id):
            # Taken off the gig again: your own expense.
            line.account_id = (line.product_id.with_company(line.company_id)._get_product_accounts()['expense']
                               if line.product_id else False) or line.move_id.journal_id.default_account_id
        for line in self.filtered(
                lambda l: l.display_type == 'product' and l.move_id.gig_role == 'cost'
                and l.move_id.gig_settlement_id):
            line.account_id = line.move_id.gig_settlement_id.sudo().company_id._gig_held_account()
