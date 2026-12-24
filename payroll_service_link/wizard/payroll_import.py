# -*- coding: utf-8 -*-
import base64
import hashlib

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

from . import payroll_file


class PayrollImport(models.TransientModel):
    _name = 'payroll.import'
    _description = 'Import a Payroll'
    _check_company_auto = True

    state = fields.Selection([('file', "File"), ('accounts', "Accounts")], default='file')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    service_id = fields.Many2one(
        'payroll.service', string="Payroll Service", required=True, check_company=True,
        default=lambda self: self.env['payroll.service'].search([('company_id', '=', self.env.company.id)], limit=1))
    layout = fields.Selection(related='service_id.layout')
    date = fields.Date("Pay Date", required=True, default=fields.Date.context_today)
    # Emptied as soon as it's read: it has people's names and pay in it.
    file = fields.Binary("File", attachment=False)
    filename = fields.Char()
    fingerprint = fields.Char()
    line_ids = fields.One2many('payroll.import.line', 'import_id')
    currency_id = fields.Many2one(related='company_id.currency_id')
    total_debit = fields.Monetary(compute='_compute_totals')
    total_credit = fields.Monetary(compute='_compute_totals')
    difference = fields.Monetary(compute='_compute_totals')

    @api.depends('line_ids.amount', 'line_ids.debit', 'line_ids.credit',
                 'line_ids.account_id', 'line_ids.credit_account_id', 'layout')
    def _compute_totals(self):
        for wizard in self:
            entries = [entry for line in wizard.line_ids for entry in line._entries()]
            wizard.total_debit = sum(debit for _account, debit, _credit in entries)
            wizard.total_credit = sum(credit for _account, _debit, credit in entries)
            wizard.difference = wizard.total_debit - wizard.total_credit

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window', 'name': _("Import a Payroll"), 'res_model': self._name,
            'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }

    def action_read(self):
        self.ensure_one()
        if not self.file:
            raise UserError(_("Choose the file from your payroll service first."))
        content = base64.b64decode(self.file)
        fingerprint = hashlib.sha256(content).hexdigest()
        self._check_not_imported(fingerprint)
        messages = {
            'format': _("This kind of file can't be read. Download the report as CSV or Excel (.xlsx) instead."),
            'unreadable': _("This Excel file can't be opened. Try downloading it again, or choose CSV."),
            'journal': _("No columns for the account, debit and credit were found. If the file has one row "
                         "per person, change the File Type on the payroll service."),
            'people': _("No row of column names followed by amounts was found. If the file has debits and "
                        "credits, change the File Type on the payroll service."),
        }
        try:
            rows = payroll_file.read_rows(content)
            if self.layout == 'journal':
                values = [{'label': label, 'debit': float(debit), 'credit': float(credit)}
                          for label, (debit, credit) in payroll_file.read_journal(rows).items()]
            else:
                values = [{'label': label, 'amount': float(amount)}
                          for label, amount in payroll_file.read_people(rows).items()]
        except payroll_file.PayrollFileError as error:
            raise UserError(messages[str(error)]) from error
        if not values:
            raise UserError(_("No amounts were found in this file."))
        known = {line.label: line for line in self.service_id.map_ids}
        for sequence, line in enumerate(values):
            match = known.get(line['label'])
            line.update(sequence=sequence, is_new=not match)
            if match:
                line.update(account_id=match.account_id.id, credit_account_id=match.credit_account_id.id)
        self.write({
            'state': 'accounts', 'file': False, 'fingerprint': fingerprint,
            'line_ids': [Command.clear()] + [Command.create(line) for line in values],
        })
        return self._reopen()

    def action_back(self):
        self.write({'state': 'file', 'line_ids': [Command.clear()], 'fingerprint': False})
        return self._reopen()

    def _check_not_imported(self, fingerprint):
        move = self.env['account.move'].search([
            ('company_id', '=', self.company_id.id), ('payroll_fingerprint', '=', fingerprint),
            ('state', '!=', 'cancel')], limit=1)
        if move:
            raise UserError(_("This file was already imported on %(date)s, as %(entry)s.",
                              date=move.create_date.date(), entry=move.display_name))

    def action_create_entry(self):
        self.ensure_one()
        self._check_not_imported(self.fingerprint)
        if self.layout == 'journal':
            missing = self.line_ids.filtered(lambda line: not line.account_id)
            if missing:
                raise UserError(_("Choose an account for: %s", ', '.join(missing.mapped('label'))))
        if not self.currency_id.is_zero(self.difference):
            raise UserError(_(
                "The debits and credits don't match yet: they're %(difference)s apart. Check that "
                "each amount is used once, and that totals of other columns are left empty.",
                difference=self.currency_id.format(abs(self.difference))))
        entries = [(line.label, *entry) for line in self.line_ids for entry in line._entries()]
        if not entries:
            raise UserError(_("Choose the accounts first."))
        self._remember_accounts()
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': self.service_id.journal_id.id,
            'date': self.date,
            'ref': _("Payroll from %(service)s, paid %(date)s", service=self.service_id.name, date=self.date),
            'payroll_service_id': self.service_id.id,
            'payroll_fingerprint': self.fingerprint,
            'line_ids': [Command.create({
                'name': label, 'account_id': account.id, 'debit': debit, 'credit': credit, 'tax_ids': [Command.clear()],
            }) for label, account, debit, credit in entries],
        })
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': move.id, 'view_mode': 'form',
        }

    def _remember_accounts(self):
        """For next time, including the columns left out on purpose."""
        known = {line.label: line for line in self.service_id.map_ids}
        for line in self.line_ids:
            values = {'account_id': line.account_id.id, 'credit_account_id': line.credit_account_id.id}
            if line.label in known:
                known[line.label].write(values)
            else:
                self.service_id.map_ids.create({'service_id': self.service_id.id, 'label': line.label, **values})


class PayrollImportLine(models.TransientModel):
    _name = 'payroll.import.line'
    _description = 'Payroll Import Line'
    _order = 'sequence, id'
    _check_company_auto = True

    import_id = fields.Many2one('payroll.import', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='import_id.company_id')
    layout = fields.Selection(related='import_id.layout')
    currency_id = fields.Many2one(related='import_id.currency_id')
    sequence = fields.Integer()
    label = fields.Char("In the File", readonly=True)
    is_new = fields.Boolean(help="Not seen in this service's files before.")
    debit = fields.Monetary(readonly=True)
    credit = fields.Monetary(readonly=True)
    amount = fields.Monetary(readonly=True)
    account_id = fields.Many2one('account.account', string="Debit Account", check_company=True)
    credit_account_id = fields.Many2one('account.account', string="Credit Account", check_company=True)

    def _entries(self):
        """(account, debit, credit) for each journal item this line makes."""
        self.ensure_one()
        if self.layout == 'journal':
            pairs = [(self.account_id, self.debit, 0.0), (self.account_id, 0.0, self.credit)]
        elif self.amount >= 0:
            pairs = [(self.account_id, self.amount, 0.0), (self.credit_account_id, 0.0, self.amount)]
        else:
            pairs = [(self.account_id, 0.0, -self.amount), (self.credit_account_id, -self.amount, 0.0)]
        # A journal file counts towards the totals before its accounts are chosen.
        return [(account, debit, credit) for account, debit, credit in pairs
                if (debit or credit) and (account or self.layout == 'journal')]
