# -*- coding: utf-8 -*-
from odoo import models

from .imap_spam import SpamMailbox


class FetchmailServer(models.Model):
    _inherit = 'fetchmail.server'

    def _spam_mailbox(self):
        """A logged-in SpamMailbox, or None for servers that aren't IMAP (POP
        deletes what it fetches, so there's nothing left to move)."""
        self.ensure_one()
        if self._get_connection_type() != 'imap':
            return None
        return SpamMailbox(self._connect__(allow_archived=True))
