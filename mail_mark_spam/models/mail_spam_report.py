# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class MailSpamReport(models.Model):
    """One Mark as Spam: what was done, so Not Spam can undo exactly that."""
    _name = 'mail.spam.report'
    _description = 'Spam Report'
    _order = 'id desc'
    _rec_name = 'record_name'

    res_model = fields.Char(string="Model", required=True, readonly=True, index=True)
    res_id = fields.Many2oneReference(string="Record ID", model_field='res_model', required=True,
                                      readonly=True, index=True)
    record_name = fields.Char(string="Record", readonly=True)
    user_id = fields.Many2one('res.users', string="Marked By", readonly=True,
                              default=lambda self: self.env.user)
    sender_email = fields.Char(string="Sender", readonly=True)
    message_id = fields.Many2one('mail.message', string="Email", readonly=True, ondelete='set null')
    server_id = fields.Many2one('fetchmail.server', string="Mailbox", readonly=True, ondelete='set null')
    folder = fields.Char(string="Moved To", readonly=True)
    moved = fields.Boolean(string="Moved to Spam", readonly=True,
                           help="The email was moved to the mailbox's Spam folder, so the mail "
                                "server's filter could learn from it.")
    sender_block_id = fields.Many2one('mail.spam.sender', string="Sender Blocked", readonly=True,
                                      ondelete='set null')
    outcome = fields.Text(readonly=True)
    state = fields.Selection([('spam', "Spam"), ('undone', "Not Spam")], default='spam',
                             required=True, readonly=True)

    def action_open_record(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self.res_model, 'res_id': self.res_id,
                'view_mode': 'form', 'target': 'current'}

    @api.model
    def _spam_models(self):
        actions = self.env['ir.actions.server'].sudo().with_context(active_test=False).search(
            [('mark_spam_action', '!=', False)])
        return actions.model_id

    @api.model
    def _set_spam_models(self, model_names):
        """Mark as Spam and Not Spam in the Action menu (list and form) of
        exactly these models."""
        Action = self.env['ir.actions.server'].sudo().with_context(active_test=False)
        wanted = {name for name in model_names
                  if name in self.env and hasattr(self.env[name], 'action_mark_spam')}
        existing = Action.search([('mark_spam_action', '!=', False)])
        existing.filtered(lambda a: a.model_id.model not in wanted).unlink()
        have = {(a.model_id.model, a.mark_spam_action) for a in existing.exists()}
        user_group = self.env.ref('base.group_user')
        for name in sorted(wanted):
            model = self.env['ir.model']._get(name)
            for kind, label, method in (('spam', _("Mark as Spam"), 'action_mark_spam'),
                                        ('ham', _("Not Spam"), 'action_not_spam')):
                if (name, kind) in have:
                    continue
                Action.create({
                    'name': label, 'model_id': model.id, 'binding_model_id': model.id,
                    'binding_view_types': 'list,form', 'state': 'code',
                    'code': f'action = records.{method}()', 'mark_spam_action': kind,
                    'group_ids': [(6, 0, user_group.ids)],
                })
