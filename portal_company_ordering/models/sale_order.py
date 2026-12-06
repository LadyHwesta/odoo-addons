# -*- coding: utf-8 -*-
from odoo import models
from odoo.exceptions import ValidationError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _portal_ordering_refused_message(self):
        return self.env._(
            "You can see your company's orders and services, but ordering and changing "
            "them is turned off for you. Ask your company's administrator to turn on "
            "\"Can order and change services\" for you in My Team.")

    def _check_portal_ordering_allowed(self):
        if not self.env.user._portal_can_order():
            raise ValidationError(self._portal_ordering_refused_message())

    def _check_cart_is_ready_to_be_paid(self):
        self._check_portal_ordering_allowed()
        return super()._check_cart_is_ready_to_be_paid()

    def action_confirm(self):
        # The first contact to order for a company becomes its administrator.
        # Website orders are often confirmed by the payment webhook, so this
        # goes by the order's customer, not by who is logged in.
        self.partner_id._portal_claim_first_order()
        return super().action_confirm()
