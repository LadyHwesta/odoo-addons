# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, JsonRpcException, tagged


@tagged('post_install', '-at_install')
class TestPortalCompanyOrdering(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        portal = cls.env.ref('base.group_portal')
        cls.company = cls.env['res.partner'].create({'name': 'HB Studio', 'is_company': True})

        def portal_user(login, name, parent=None):
            return cls.env['res.users'].create({
                'name': name, 'login': login, 'password': login + '_pw_12345',
                'email': '%s@example.com' % login, 'group_ids': [(6, 0, [portal.id])],
                'parent_id': parent.id if parent else False})

        cls.hana = portal_user('hana_po', 'Hana Brooks', cls.company)
        cls.ben = portal_user('ben_po', 'Ben Ortiz', cls.company)
        cls.solo = portal_user('solo_po', 'Solo Person')
        cls.product = cls.env['product.product'].create({
            'name': 'Hosting', 'type': 'service', 'list_price': 30, 'sale_ok': True,
            'website_published': True})

    def _order(self, partner):
        return self.env['sale.order'].create({
            'partner_id': partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id})]})

    def test_nobody_locked_out_and_first_orderer_becomes_admin(self):
        self.assertTrue(self.hana._portal_can_order())
        self.assertTrue(self.ben._portal_can_order())
        self._order(self.hana.partner_id).action_confirm()
        self.assertTrue(self.hana.partner_id.portal_company_admin)
        self.assertTrue(self.hana.partner_id.portal_can_order)
        self.assertTrue(self.hana._portal_can_order())
        self.assertFalse(self.ben._portal_can_order(), 'new colleagues start without it')
        # A second order doesn't make Ben an admin.
        self._order(self.ben.partner_id).action_confirm()
        self.assertFalse(self.ben.partner_id.portal_company_admin)

    def test_individuals_and_staff_always_order(self):
        self.hana.partner_id.portal_company_admin = True
        self.assertTrue(self.solo._portal_can_order())
        self.assertTrue(self.env.ref('base.user_admin')._portal_can_order())

    def test_paying_refused_without_the_tick(self):
        self.hana.partner_id.portal_company_admin = True
        order = self._order(self.ben.partner_id)
        with self.assertRaises(ValidationError):
            order.with_user(self.ben)._check_portal_ordering_allowed()
        self.ben.partner_id.portal_can_order = True
        order.with_user(self.ben)._check_portal_ordering_allowed()

    def test_quote_accept_refused_without_the_tick(self):
        self.hana.partner_id.portal_company_admin = True
        order = self._order(self.company)
        order.require_signature = True
        order.action_quotation_sent()
        self.authenticate('ben_po', 'ben_po_pw_12345')
        res = self.make_jsonrpc_request('/my/orders/%s/accept' % order.id, {
            'access_token': order._portal_ensure_token(), 'name': 'Ben', 'signature': 'x'})
        self.assertIn('turned off for you', res['error'])
        self.assertFalse(order.signed_by)

    def _pay(self, order):
        """What the Pay button sends. Without the route's own type, Odoo answers 400."""
        method = self.env['payment.method'].create({'name': 'Pretend', 'code': 'pretend', 'active': False})
        provider = self.env['payment.provider'].create({
            'name': 'Pretend', 'code': 'none', 'state': 'test', 'is_published': True,
            'payment_method_ids': [(6, 0, method.ids)]})
        method.active = True
        return self.make_jsonrpc_request('/my/orders/%s/transaction' % order.id, {
            'access_token': order._portal_ensure_token(), 'provider_id': provider.id,
            'payment_method_id': method.id, 'token_id': None, 'amount': order.amount_total, 'flow': 'direct',
            'tokenization_requested': False, 'landing_route': '/my', 'is_validation': False})

    def test_paying_a_quote(self):
        self.hana.partner_id.portal_company_admin = True
        order = self._order(self.company)
        order.require_payment = True
        order.action_quotation_sent()
        self.authenticate('ben_po', 'ben_po_pw_12345')
        with self.assertRaises(JsonRpcException):
            self._pay(order)
        self.assertFalse(order.transaction_ids)
        self.authenticate('hana_po', 'hana_po_pw_12345')
        self.assertTrue(self._pay(order)['reference'])
        self.assertEqual(order.transaction_ids.amount, order.amount_total)

    def test_checkout_redirects_without_the_tick(self):
        self.hana.partner_id.portal_company_admin = True
        self.authenticate('ben_po', 'ben_po_pw_12345')
        self.make_jsonrpc_request('/shop/cart/add', {'product_template_id': self.product.product_tmpl_id.id, 'product_id': self.product.id, 'quantity': 1})
        res = self.url_open('/shop/checkout', allow_redirects=False)
        self.assertEqual(res.status_code, 303)
        self.assertIn('/shop/cart?ordering_blocked=1', res.headers['Location'])
        self.assertIn('Ordering is turned off for you', self.url_open('/shop/cart').text)

    def test_my_team_for_admins(self):
        self.hana.partner_id.portal_company_admin = True
        # Ben isn't an admin: no team page.
        self.authenticate('ben_po', 'ben_po_pw_12345')
        res = self.url_open('/my/team', allow_redirects=False)
        self.assertIn('/my', res.headers.get('Location', ''))
        self.authenticate('hana_po', 'hana_po_pw_12345')
        page = self.url_open('/my/team')
        self.assertIn('Ben Ortiz', page.text)
        self.assertNotIn('Solo Person', page.text)
        import re
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
        res = self.url_open('/my/team', data={
            'csrf_token': token, 'partner_id': self.ben.partner_id.id,
            'field': 'portal_can_order', 'value': '1'}, allow_redirects=False)
        self.assertEqual(res.status_code, 303)
        self.assertTrue(self.ben.partner_id.portal_can_order)
        # She can't remove her own administrator tick.
        page = self.url_open('/my/team', data={
            'csrf_token': token, 'partner_id': self.hana.partner_id.id,
            'field': 'portal_company_admin', 'value': '0'})
        self.assertIn('turn this off for yourself', page.text)
        self.assertTrue(self.hana.partner_id.portal_company_admin)
