# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosConfig(models.Model):
    _inherit = 'pos.config'

    payment_method_ids = fields.Many2many(default=lambda self: self._default_payment_methods())
    gig_settlement_id = fields.Many2one(
        'gig.settlement', string="Selling For",
        help="The gig this register sells for. Everything sold on it is held for that organization, "
             "and they can keep the cash.")

    def _default_payment_methods(self):
        """Only registers that sell for an organizer take cash for one."""
        return super()._default_payment_methods().filtered(lambda m: not m.gig_organizer_cash)

    def _get_forbidden_change_fields(self):
        return super()._get_forbidden_change_fields() + ['gig_settlement_id']

    @api.constrains('gig_settlement_id', 'payment_method_ids', 'cash_rounding')
    def _check_gig_organizer_cash(self):
        for config in self.sudo():
            if not config.payment_method_ids.filtered('gig_organizer_cash'):
                continue
            if not config.gig_settlement_id:
                raise ValidationError(_(
                    "%s takes cash for an organizer, so choose who it sells for, or remove that payment method.",
                    config.name))
            if config.cash_rounding:
                raise ValidationError(_("Turn off cash rounding on %s: the organizer's cash is counted to the cent.",
                                        config.name))

    @api.constrains('gig_settlement_id')
    def _check_gig_settlement(self):
        for settlement in self.sudo().gig_settlement_id:
            if settlement.state == 'settled' or settlement.sales_by != 'us':
                raise ValidationError(_("%s isn't open for sales.", settlement.name))


class EventEventTicket(models.Model):
    _inherit = 'event.event.ticket'

    @api.model
    def _load_pos_data_domain(self, data, config):
        """A door register sells its own event only, even when the gig
        belongs to another branch than the register."""
        domain = super()._load_pos_data_domain(data, config)
        event = config.sudo().gig_settlement_id.event_id
        if not event:
            return domain
        return [('event_id', '=', event.id)] + [
            leaf for leaf in domain if not (isinstance(leaf, tuple) and leaf[0] == 'event_id.company_id')]
