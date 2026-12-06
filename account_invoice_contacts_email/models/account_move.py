# -*- coding: utf-8 -*-
import logging
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models

_logger = logging.getLogger(__name__)

AUTO_PARAM = 'account_invoice_contacts_email.auto_send'
SINCE_PARAM = 'account_invoice_contacts_email.since'
BATCH = 50


class AccountMove(models.Model):
    _inherit = 'account.move'

    auto_email_skipped = fields.Boolean(
        copy=False, help="Emailing this invoice automatically was skipped: it had nobody "
                         "with an email address to go to.")

    def _invoicing_contacts(self):
        """Every contact of type Invoice (with an email) of the customer's company."""
        self.ensure_one()
        company = self.commercial_partner_id
        if not company:
            return self.env['res.partner']
        return self.env['res.partner'].sudo().search([
            ('id', 'child_of', company.id), ('type', '=', 'invoice'),
            ('email', '!=', False)])

    def _customer_side_followers(self):
        """Followers from the customer's company (not our own staff)."""
        self.ensure_one()
        company = self.commercial_partner_id
        return self.sudo().message_partner_ids.filtered(
            lambda p: p.email and p.commercial_partner_id == company)

    @api.model
    def _system_invoices_to_email(self):
        """Posted customer invoices nobody has sent yet, made since this module
        was installed by an automated job or by a customer in the portal."""
        params = self.env['ir.config_parameter'].sudo()
        since = params.get_param(SINCE_PARAM)
        if not since:
            return self.browse()
        system_users = [SUPERUSER_ID, self.env.ref('base.user_root').id]
        public = self.env.ref('base.public_user', raise_if_not_found=False)
        if public:
            system_users.append(public.id)
        return self.sudo().search([
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('state', '=', 'posted'),
            ('is_move_sent', '=', False),
            ('auto_email_skipped', '=', False),
            ('create_date', '>=', since),
            '|', ('create_uid', 'in', system_users), ('create_uid.share', '=', True),
        ], order='id', limit=BATCH)

    @api.model
    def _cron_email_system_invoices(self):
        if self.env['ir.config_parameter'].sudo().get_param(AUTO_PARAM, '1') != '1':
            return
        for move in self._system_invoices_to_email():
            # Each in its own company (and branch), as staff sending it would.
            move = move.with_company(move.company_id)
            Send = self.env['account.move.send'].with_company(move.company_id)
            method = move.commercial_partner_id.invoice_sending_method
            if method and method != 'email':
                move.auto_email_skipped = True  # the customer gets invoices another way
                continue
            template = Send._get_default_mail_template_id(move)
            lang = Send._get_default_mail_lang(move, template)
            if not Send._get_default_mail_partner_ids(move, template, lang):
                move.auto_email_skipped = True
                move.message_post(body=self.env._(
                    "Not emailed automatically: the customer has no email address and no "
                    "Invoicing contact with one."))
                continue
            try:
                with self.env.cr.savepoint():
                    Send._generate_and_send_invoices(
                        move, allow_raising=False, sending_methods=["email"])
            except Exception:
                _logger.exception("Emailing invoice %s automatically failed", move.name)
                move.auto_email_skipped = True
