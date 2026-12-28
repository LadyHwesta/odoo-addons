# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosPaymentMethod(models.Model):
    """Cash the organization keeps in its own drawer. On the server it has
    no journal, so nothing about it reaches your cash or your cash count;
    on the register it behaves as cash (change, drawer, receipt)."""
    _inherit = 'pos.payment.method'

    gig_organizer_cash = fields.Boolean(
        string="Cash Kept by the Organizer",
        help="Cash that goes into the drawer of the organization you run the event for, not yours.")

    @api.constrains('gig_organizer_cash', 'journal_id', 'split_transactions')
    def _check_gig_organizer_cash(self):
        for method in self.filtered('gig_organizer_cash'):
            if method.journal_id or method.split_transactions:
                raise ValidationError(_(
                    "Cash kept by the organizer has no journal and no Identify Customer: it isn't your money."))

    @api.model
    def _gig_get_organizer_cash(self, company):
        """The company's organizer cash method, made the first time."""
        method = self.sudo().search([('gig_organizer_cash', '=', True), ('company_id', '=', company.id)], limit=1)
        return method or self.sudo().create({
            'name': _("Cash (kept by organizer)"), 'gig_organizer_cash': True,
            'journal_id': False, 'company_id': company.id, 'sequence': 1})

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + ['gig_organizer_cash']

    @api.model
    def _load_pos_data_read(self, records, config):
        result = super()._load_pos_data_read(records, config)
        for values in result:
            if values['gig_organizer_cash']:
                values.update(type='cash', is_cash_count=True)
        return result
