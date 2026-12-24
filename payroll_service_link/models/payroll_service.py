# -*- coding: utf-8 -*-
from odoo import fields, models


class PayrollService(models.Model):
    _name = 'payroll.service'
    _description = 'Payroll Service'
    _order = 'name'
    _check_company_auto = True

    name = fields.Char(required=True, help="For example Gusto, QuickBooks Payroll or ADP.")
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    journal_id = fields.Many2one(
        'account.journal', string="Journal", required=True, check_company=True,
        domain="[('type', '=', 'general')]",
        default=lambda self: self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.env.company),
            ('type', '=', 'general')], limit=1))
    layout = fields.Selection([
        ('journal', "Journal entry: one row per account, with debits and credits"),
        ('people', "Payroll report: one row per person, with a column for each amount"),
    ], string="File Type", required=True, default='journal',
        help="Use the journal entry (or general ledger) report if your service has one.")
    map_ids = fields.One2many('payroll.service.map', 'service_id', string="Accounts")


class PayrollServiceMap(models.Model):
    _name = 'payroll.service.map'
    _description = 'Payroll Service Account'
    _order = 'label'
    _check_company_auto = True

    service_id = fields.Many2one('payroll.service', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='service_id.company_id')
    layout = fields.Selection(related='service_id.layout')
    label = fields.Char("In the File", required=True)
    account_id = fields.Many2one('account.account', string="Debit Account", check_company=True)
    credit_account_id = fields.Many2one('account.account', string="Credit Account", check_company=True)

    _label_unique = models.Constraint('unique(service_id, label)', "Each name in the file can only be listed once.")


class AccountMove(models.Model):
    _inherit = 'account.move'

    payroll_service_id = fields.Many2one('payroll.service', string="Payroll Service", readonly=True, copy=False,
                                         index='btree_not_null')
    payroll_fingerprint = fields.Char(readonly=True, copy=False, index='btree_not_null',
                                      help="Recognizes a payroll file that was already imported.")
