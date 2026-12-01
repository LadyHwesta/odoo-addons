# -*- coding: utf-8 -*-
from odoo import fields, models


class MailMessage(models.Model):
    _inherit = 'mail.message'

    # Which mailbox an incoming email was fetched from (see
    # mail.thread.message_parse), so Mark as Spam knows where to find it.
    fetchmail_server_id = fields.Many2one(
        'fetchmail.server', string="Fetched From", readonly=True, copy=False,
        index='btree_not_null', ondelete='set null')
