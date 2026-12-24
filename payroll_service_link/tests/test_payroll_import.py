# -*- coding: utf-8 -*-
import base64
import io
from decimal import Decimal

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.payroll_service_link.wizard import payroll_file

JOURNAL = """Payroll Journal,,,
Bear Valley Bakery,,,
Date,Account,Debit,Credit
12/24/2026,Wages,"$5,000.00",
12/24/2026,Employer Taxes,382.50,
12/24/2026,Taxes Payable,,"1,282.50"
12/24/2026,Checking,,"2,000.00"
12/24/2026,Checking,,"2,100.00"
,Total,"5,382.50","5,382.50"
"""
PEOPLE = """Employee,Employee ID,Regular Hours,Gross Pay,Employee Taxes,Employer Taxes,Net Pay
Ada Bear,101,40,"3,000.00",(540.00),229.50,"2,460.00"
Lou Bear,102,30,"2,000.00",(360.00),153.00,"1,640.00"
Total,,70,"5,000.00",(900.00),382.50,"4,100.00"
"""


@tagged('post_install', '-at_install')
class TestPayrollImport(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        account = cls.env['account.account']
        cls.wages, cls.taxes, cls.payable, cls.bank = account.create([
            {'name': 'Wages', 'code': 'PSL1', 'account_type': 'expense'},
            {'name': 'Payroll taxes', 'code': 'PSL2', 'account_type': 'expense'},
            {'name': 'Taxes owed', 'code': 'PSL3', 'account_type': 'liability_current'},
            {'name': 'Payroll clearing', 'code': 'PSL4', 'account_type': 'asset_current'},
        ])
        cls.service = cls.env['payroll.service'].create({'name': 'Test Payroll'})

    def _open(self, content, layout='journal', date='2026-12-24'):
        self.service.layout = layout
        content = content.encode() if isinstance(content, str) else content
        return self.env['payroll.import'].create({
            'service_id': self.service.id, 'date': date, 'file': base64.b64encode(content)})

    def _choose(self, wizard, accounts):
        for line in wizard.line_ids:
            debit, credit = accounts.get(line.label, (False, False))
            line.write({'account_id': debit and debit.id, 'credit_account_id': credit and credit.id})

    def _balances(self, move):
        return {account: sum(move.line_ids.filtered(lambda l, a=account: l.account_id == a).mapped('balance'))
                for account in move.line_ids.account_id}

    def test_journal_file(self):
        wizard = self._open(JOURNAL)
        wizard.action_read()
        self.assertEqual(wizard.line_ids.mapped('label'), ['Wages', 'Employer Taxes', 'Taxes Payable', 'Checking'])
        self.assertEqual(wizard.difference, 0)
        with self.assertRaisesRegex(UserError, 'Choose an account for'):
            wizard.action_create_entry()
        self._choose(wizard, {'Wages': (self.wages, False), 'Employer Taxes': (self.taxes, False),
                              'Taxes Payable': (self.payable, False), 'Checking': (self.bank, False)})
        move = self.env['account.move'].browse(wizard.action_create_entry()['res_id'])
        self.assertEqual(move.state, 'draft')
        self.assertEqual(str(move.date), '2026-12-24')
        self.assertEqual(self._balances(move), {
            self.wages: 5000, self.taxes: 382.5, self.payable: -1282.5, self.bank: -4100})
        move.action_post()

    def test_people_file_keeps_only_totals(self):
        wizard = self._open(PEOPLE, 'people')
        wizard.action_read()
        self.assertEqual(dict(zip(wizard.line_ids.mapped('label'), wizard.line_ids.mapped('amount'))), {
            'Gross Pay': 5000, 'Employee Taxes': 900, 'Employer Taxes': 382.5, 'Net Pay': 4100})
        self.assertFalse(wizard.file)
        self._choose(wizard, {'Gross Pay': (self.wages, False), 'Employee Taxes': (False, self.payable),
                              'Employer Taxes': (self.taxes, self.payable)})
        with self.assertRaisesRegex(UserError, "don't match"):
            wizard.action_create_entry()
        wizard.line_ids.filtered(lambda l: l.label == 'Net Pay').credit_account_id = self.bank
        move = self.env['account.move'].browse(wizard.action_create_entry()['res_id'])
        self.assertEqual(self._balances(move), {
            self.wages: 5000, self.taxes: 382.5, self.payable: -1282.5, self.bank: -4100})
        self.assertNotIn('Ada', ' '.join(move.line_ids.mapped('name')) + move.ref)

    def test_accounts_are_remembered_and_new_names_marked(self):
        self.test_journal_file()
        wizard = self._open(JOURNAL.replace('Checking', 'Savings', 1).replace('5,000', '5,000 '.strip()) + '\n')
        wizard.action_read()
        self.assertEqual(wizard.line_ids.filtered('is_new').mapped('label'), ['Savings'])
        self.assertEqual(wizard.line_ids.filtered(lambda l: l.label == 'Wages').account_id, self.wages)

    def test_same_file_twice(self):
        self.test_journal_file()
        with self.assertRaisesRegex(UserError, 'already imported'):
            self._open(JOURNAL).action_read()

    def test_a_reversed_payroll(self):
        content = PEOPLE.replace('(540.00)', '540').replace('(360.00)', '360')
        rows = payroll_file.read_rows(content.encode())
        for row in rows[1:3]:
            row[3:] = ['-' + cell for cell in row[3:]]
        self.assertEqual(payroll_file.read_people(rows)['Gross Pay'], -5000)
        self.assertEqual(payroll_file.read_people(rows)['Employee Taxes'], -900)

    def test_excel(self):
        book = openpyxl.Workbook()
        for row in payroll_file.read_rows(JOURNAL.encode()):
            book.active.append([payroll_file.to_amount(c) if payroll_file.to_amount(c) is not None else c for c in row])
        output = io.BytesIO()
        book.save(output)
        wizard = self._open(output.getvalue())
        wizard.action_read()
        self.assertEqual(wizard.total_debit, 5382.5)

    def test_wrong_files(self):
        for content, layout, message in (
                (b'%PDF-1.7', 'journal', 'CSV or Excel'), (PEOPLE, 'journal', 'one row per person'),
                (b'PK broken', 'journal', "can't be opened"), ('hello', 'people', 'No row of column names')):
            with self.subTest(message=message), self.assertRaisesRegex(UserError, message):
                self._open(content, layout).action_read()

    def test_amounts(self):
        for text, amount in (('$1,234.50', '1234.50'), ('(12.00)', '-12'), ('-$5', '-5'), ('5-', '-5'), ('0', '0')):
            self.assertEqual(payroll_file.to_amount(text), Decimal(amount), text)
        for text in ('12/24/2026', 'Ada', '', '123-45-6789', None):
            self.assertIsNone(payroll_file.to_amount(text), text)

    def test_billing_staff_cannot_see_payroll(self):
        user = self.env['res.users'].create({
            'name': 'Billing', 'login': 'psl_billing', 'group_ids': [(6, 0, [self.env.ref('account.group_account_invoice').id])]})
        with self.assertRaises(AccessError):
            self.env['payroll.service'].with_user(user).search([]).mapped('name')
            self.service.with_user(user).read(['name'])
