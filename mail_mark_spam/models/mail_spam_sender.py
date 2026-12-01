# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import email_normalize


class MailSpamSender(models.Model):
    """An exact email address whose new mail Odoo drops (never a whole domain:
    Gmail and the like are shared by millions)."""
    _name = 'mail.spam.sender'
    _description = 'Blocked Sender'
    _order = 'id desc'
    _rec_name = 'email'

    email = fields.Char(required=True, index=True, help="Mail from this exact address is dropped.")
    reason = fields.Char()
    report_id = fields.Many2one('mail.spam.report', string="Marked Spam On", readonly=True,
                                ondelete='set null')

    _email_unique = models.Constraint('UNIQUE(email)', 'This address is blocked already.')

    def _normalized(self, vals):
        if 'email' in vals:
            email = email_normalize(vals['email'] or '')
            if not email:
                raise ValidationError(_("%s isn't an email address.", vals['email']))
            if self._is_ours(email):
                raise ValidationError(_("%s is one of your own addresses, so it can't be blocked.", email))
            vals = dict(vals, email=email)
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._normalized(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(self._normalized(vals))

    @api.model
    def _is_blocked(self, email):
        email = email_normalize(email or '')
        return bool(email) and bool(self.sudo().search_count([('email', '=', email)], limit=1))

    @api.model
    def _block(self, email, reason, report=None):
        """Blocks the address (if it isn't already, or ours). Returns the new block."""
        email = email_normalize(email or '')
        if not email or self._is_ours(email) or self._is_blocked(email):
            return self.browse()
        return self.sudo().create({'email': email, 'reason': reason, 'report_id': report.id if report else False})

    @api.model
    def _is_ours(self, email):
        """Mail from here is never moved to Spam or blocked: any address at one
        of this database's alias domains, the companies' and incoming mail
        servers' own addresses, and internal users."""
        email = email_normalize(email or '')
        if not email:
            return False
        env = self.env(su=True)
        if email.rpartition('@')[2] in set(env['mail.alias.domain'].search([]).mapped('name')):
            return True
        own = {email_normalize(c.email or '') for c in env['res.company'].search([])}
        own |= {email_normalize(s.user or '') for s in env['fetchmail.server'].with_context(
            active_test=False).search([])}
        if email in own:
            return True
        return bool(env['res.users'].search_count(
            [('share', '=', False), ('partner_id.email_normalized', '=', email)], limit=1))
