# -*- coding: utf-8 -*-
from odoo import _, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    gig_held_account_id = fields.Many2one(
        'account.account', string="Held for Organizations",
        help="Money you hold for the organizations you run events for: what you owe them, not income. "
             "Made for you the first time it's needed.")
    gig_fee_from_payout = fields.Boolean(
        string="Take My Fee Out of the Payout", default=True,
        help="On: Settle Up pays your invoice from the money you hold. Off: they pay your invoice themselves.")
    gig_percent_fee = fields.Float(
        string="Share of Sales (%)", help="On top of what the gig's quote charges. 0 for a flat fee only.")
    gig_charge_card_fees = fields.Boolean(
        string="Pass on Card Fees", help="Charge the organization what card payments cost you.")
    gig_card_fee_percent = fields.Float(string="Card Fee (%)", default=2.9)
    gig_card_fee_fixed = fields.Float(string="Card Fee per Payment", default=0.30)
    gig_payout_days = fields.Integer(
        string="Pay Out Within (days)", default=14, help="Days after the event the payout is due.")

    def _gig_held_account(self):
        """The account that holds other people's money. Branches share their
        main company's chart of accounts, so it's made there."""
        self.ensure_one()
        root = self.root_id
        account = self.gig_held_account_id or root.gig_held_account_id
        if not account:
            Account = self.env['account.account'].sudo().with_company(root)
            account = Account.create({
                'name': _("Held for Organizations"),
                'code': Account._search_new_account_code('219000'),
                'account_type': 'liability_current',
                'company_ids': [(6, 0, root.ids)],
            })
            root.sudo().gig_held_account_id = account
        return account
