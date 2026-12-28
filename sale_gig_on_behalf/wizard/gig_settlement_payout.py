# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GigSettlementPayout(models.TransientModel):
    """Part of their money before the final settlement."""
    _name = 'gig.settlement.payout'
    _description = 'Pay an Advance'

    settlement_id = fields.Many2one('gig.settlement', required=True)
    currency_id = fields.Many2one(related='settlement_id.currency_id')
    owed = fields.Monetary(related='settlement_id.owed')
    amount = fields.Monetary(required=True)

    def action_create(self):
        self.ensure_one()
        settlement = self.settlement_id
        settlement._check_can_book()
        if settlement.state == 'settled':
            raise UserError(_("This gig is already settled."))
        if self.amount <= 0:
            raise UserError(_("Enter an amount above zero."))
        if self.currency_id.compare_amounts(self.amount, settlement.owed) > 0:
            raise UserError(_("They're owed %s so far, after your fee. An advance can't be more than that.",
                              self.currency_id.format(settlement.owed)))
        move = settlement.sudo()._payout_move(self.amount)
        move.invoice_date_due = fields.Date.context_today(self)
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': move.id,
                'view_mode': 'form', 'name': _("Advance")}
