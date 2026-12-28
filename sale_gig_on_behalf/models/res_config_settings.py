# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    gig_held_account_id = fields.Many2one(related='company_id.gig_held_account_id', readonly=False)
    gig_fee_from_payout = fields.Boolean(related='company_id.gig_fee_from_payout', readonly=False)
    gig_percent_fee = fields.Float(related='company_id.gig_percent_fee', readonly=False)
    gig_charge_card_fees = fields.Boolean(related='company_id.gig_charge_card_fees', readonly=False)
    gig_card_fee_percent = fields.Float(related='company_id.gig_card_fee_percent', readonly=False)
    gig_card_fee_fixed = fields.Float(related='company_id.gig_card_fee_fixed', readonly=False)
    gig_payout_days = fields.Integer(related='company_id.gig_payout_days', readonly=False)
