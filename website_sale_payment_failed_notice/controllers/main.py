# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.http import request, route

from odoo.addons.website_sale.controllers.main import WebsiteSale

# A failure older than this is no longer news to the customer.
NOTICE_HOURS = 24


def failed_payment_message(order_sudo):
    """The reason the order's latest payment failed, or '' when its latest
    payment didn't fail (or failed too long ago to mention). A newer attempt
    in progress hides the notice."""
    if not order_sudo:
        return ''
    tx_sudo = order_sudo.transaction_ids.sorted('id')[-1:]
    if not tx_sudo or tx_sudo.state != 'error':
        return ''
    changed = tx_sudo.last_state_change or tx_sudo.create_date
    if changed and changed < fields.Datetime.now() - timedelta(hours=NOTICE_HOURS):
        return ''
    return tx_sudo.state_message or order_sudo.env._("The payment was declined.")


class WebsiteSalePaymentFailedNotice(WebsiteSale):

    def _get_shop_payment_values(self, order, **kwargs):
        values = super()._get_shop_payment_values(order, **kwargs)
        values['payment_failed_message'] = failed_payment_message(order)
        return values

    @route('/shop/payment/failed_notice', type='jsonrpc', auth='public', website=True)
    def shop_payment_failed_notice(self):
        """Polled by the express checkout buttons (Apple Pay, Google Pay) after
        a payment attempt: the payment sheet closes on a decline and the page
        would otherwise show nothing. The decline reaches Odoo by webhook, a
        few seconds later."""
        return {'message': failed_payment_message(request.cart)}
