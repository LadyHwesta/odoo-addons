# -*- coding: utf-8 -*-
from odoo import fields, models


class GigSettlement(models.Model):
    _inherit = 'gig.settlement'

    charge_crew = fields.Boolean(
        string="Performers and Staff From Their Money", default=True,
        help="Bills for this event's performers and staff come out of the organization's money. "
             "Off: your fee covers them.")


class EventPayoutMixin(models.AbstractModel):
    _inherit = 'event.payout.mixin'

    def action_create_bills(self):
        action = super().action_create_bills()
        for record in self:
            bill = record.bill_id
            settlement = record.event_id._gig_settlement()
            if settlement.charge_crew and bill.state == 'draft' and not bill.gig_settlement_id:
                bill.sudo().gig_settlement_id = settlement
        return action
