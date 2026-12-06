# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestInvoiceContactsEmail(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Partner = cls.env['res.partner']
        cls.customer = Partner.create({'name': 'HB Studio', 'is_company': True})
        cls.hana = Partner.create({'name': 'Hana', 'parent_id': cls.customer.id,
                                   'email': 'hana@hb.example.com'})
        cls.ap = Partner.create({'name': 'Accounts Payable', 'parent_id': cls.customer.id,
                                 'type': 'invoice', 'email': 'ap@hb.example.com'})
        cls.owner = Partner.create({'name': 'Owner (billing)', 'parent_id': cls.customer.id,
                                    'type': 'invoice', 'email': 'owner@hb.example.com'})
        cls.env['ir.config_parameter'].sudo().set_param(
            'account_invoice_contacts_email.since',
            fields.Datetime.to_string(fields.Datetime.now() - timedelta(minutes=5)))

    def _invoice(self, partner, user=None):
        # By default as the system user, the way automated jobs make invoices.
        Move = self.env['account.move'].with_user(user or self.env.ref('base.user_root'))
        move = Move.create({
            'move_type': 'out_invoice', 'partner_id': partner.id,
            'invoice_line_ids': [(0, 0, {'name': 'Hosting', 'quantity': 1, 'price_unit': 30})],
        })
        move.action_post()
        return move.sudo()

    def _run_cron(self):
        # Scheduled actions run as the system user.
        self.env['account.move'].with_user(self.env.ref('base.user_root'))._cron_email_system_invoices()

    def _recipients(self, move):
        Send = self.env['account.move.send']
        template = Send._get_default_mail_template_id(move)
        return Send._get_default_mail_partner_ids(move, template, 'en_US')

    def test_every_invoicing_contact_is_a_recipient(self):
        move = self._invoice(self.hana)
        self.assertEqual(self._recipients(move), self.hana | self.ap | self.owner)

    def test_system_invoice_is_emailed_to_them(self):
        move = self._invoice(self.customer)  # created by the system user, as a cron would
        self._run_cron()
        self.assertTrue(move.is_move_sent)
        sent = move.message_ids.filtered(lambda m: m.message_type in ('comment', 'email'))
        self.assertTrue(sent.filtered(lambda m: self.ap in m.partner_ids and self.owner in m.partner_ids))

    def test_staff_invoices_are_left_to_staff(self):
        staff = self.env['res.users'].create({
            'name': 'Bookkeeper', 'login': 'bookkeeper_ice',
            'group_ids': [(6, 0, [self.env.ref('account.group_account_invoice').id,
                                  self.env.ref('base.group_user').id])]})
        move = self._invoice(self.customer, user=staff)
        self._run_cron()
        self.assertFalse(move.is_move_sent)

    def test_nothing_from_before_install(self):
        move = self._invoice(self.customer)
        self.env['ir.config_parameter'].sudo().set_param(
            'account_invoice_contacts_email.since',
            fields.Datetime.to_string(fields.Datetime.now() + timedelta(minutes=5)))
        self._run_cron()
        self.assertFalse(move.is_move_sent)

    def test_nobody_to_send_to_is_skipped_once(self):
        lonely = self.env['res.partner'].create({'name': 'No Email Co', 'is_company': True})
        move = self._invoice(lonely)
        self._run_cron()
        self.assertFalse(move.is_move_sent)
        self.assertTrue(move.auto_email_skipped)

    def test_switched_off(self):
        self.env['ir.config_parameter'].sudo().set_param('account_invoice_contacts_email.auto_send', '0')
        move = self._invoice(self.customer)
        self._run_cron()
        self.assertFalse(move.is_move_sent)
