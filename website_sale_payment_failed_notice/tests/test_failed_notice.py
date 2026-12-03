# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.payment.tests.common import PaymentCommon
from odoo.addons.website_sale_payment_failed_notice.controllers import main


@tagged('post_install', '-at_install')
class TestFailedNotice(PaymentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {'product_id': cls.env['product.product'].create(
                {'name': 'Banner', 'list_price': 50.0}).id})],
        })

    def _tx(self, state, message='', reference=None):
        tx = self._create_transaction('direct', reference=reference or f'SO-{state}-{fields.Datetime.now()}',
                                      sale_order_ids=[(6, 0, self.order.ids)])
        tx.write({'state': state, 'state_message': message, 'last_state_change': fields.Datetime.now()})
        return tx

    def _message(self):
        return main.failed_payment_message(self.order)

    def test_no_payment_no_notice(self):
        self.assertEqual(self._message(), '')

    def test_declined_payment_is_explained(self):
        self._tx('error', "Your card was declined.")
        self.assertEqual(self._message(), "Your card was declined.")

    def test_a_newer_attempt_hides_it(self):
        self._tx('error', "Your card was declined.", reference='SO-1')
        self._tx('draft', reference='SO-2')
        self.assertEqual(self._message(), '')

    def test_old_failures_are_not_news(self):
        tx = self._tx('error', "Your card was declined.")
        tx.last_state_change = fields.Datetime.now() - timedelta(days=2)
        self.assertEqual(self._message(), '')

    def test_no_reason_given(self):
        self._tx('error')
        self.assertEqual(self._message(), "The payment was declined.")


@tagged('post_install', '-at_install')
class TestFailedNoticeAssets(HttpCase):

    def test_shop_scripts_load(self):
        """The express checkout patch loads with the shop's scripts, without
        breaking them (a broken patch stops every interaction on the page)."""
        self.browser_js('/shop', "console.log('test successful')",
                        "odoo.loader.modules.get('@website_sale_payment_failed_notice/interactions/express_checkout') !== undefined")
