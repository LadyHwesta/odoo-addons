# -*- coding: utf-8 -*-
import logging

from markupsafe import Markup

from odoo import _, models
from odoo.exceptions import UserError

from .imap_spam import INBOX, ImapError

_logger = logging.getLogger(__name__)


class _Mailboxes:
    """Opens each incoming mail server once per click, and logs out after."""

    def __init__(self):
        self.open = {}

    def __enter__(self):
        return self

    def get(self, server):
        if server.id not in self.open:
            try:
                self.open[server.id] = server._spam_mailbox()
            except Exception as error:  # noqa: BLE001 - reported to the user, never raised
                _logger.warning("Mark as Spam: couldn't log in to %s: %s", server.name, error)
                self.open[server.id] = error
        return self.open[server.id]

    def __exit__(self, *exc):
        for box in self.open.values():
            if box is not None and not isinstance(box, Exception):
                box.close()


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    # ---- the mail gateway: which mailbox, blocked senders ----

    def message_parse(self, message, save_original=False):
        """Odoo's mail fetch runs with default_fetchmail_server_id; keep it on
        the incoming message, so Mark as Spam knows which mailbox it's in."""
        msg_dict = super().message_parse(message, save_original=save_original)
        server_id = self.env.context.get('default_fetchmail_server_id')
        if isinstance(server_id, int) and server_id:
            msg_dict['fetchmail_server_id'] = server_id
        return msg_dict

    def _get_message_create_valid_field_names(self):
        return super()._get_message_create_valid_field_names() | {'fetchmail_server_id'}


    def _detect_loop_sender(self, message, message_dict, routes):
        email_from = message_dict.get('email_from')
        Sender = self.env['mail.spam.sender']
        if email_from and Sender._is_blocked(email_from) and not Sender._is_ours(email_from):
            _logger.info("Ignored mail from %s with Message-Id %s: the sender was marked as spam",
                         email_from, message_dict.get('message_id'))
            return True
        return super()._detect_loop_sender(message, message_dict, routes)

    # ---- buttons ----

    def action_mark_spam(self):
        """Mark as Spam: the email that created the record goes to its
        mailbox's Spam folder (the mail server's filter learns from that), the
        sender is blocked, and the record is archived (a lead is Lost, reason
        Spam)."""
        self.check_access('write')
        done = self.browse()
        with _Mailboxes() as mailboxes:
            for record in self:
                if record._spam_report():
                    continue
                record._mark_spam(mailboxes)
                done |= record
        if not done:
            raise UserError(_("That's marked as spam already."))
        return self._spam_notify(_("Marked as spam: %s", ', '.join(done.mapped('display_name'))))

    def action_not_spam(self):
        """Not Spam: puts back exactly what Mark as Spam did."""
        self.check_access('write')
        done = self.browse()
        with _Mailboxes() as mailboxes:
            for record in self:
                report = record._spam_report()
                if report:
                    record._not_spam(report, mailboxes)
                    done |= record
        if not done:
            raise UserError(_("That wasn't marked as spam."))
        return self._spam_notify(_("Not spam: %s", ', '.join(done.mapped('display_name'))))

    def _spam_notify(self, message):
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': message, 'type': 'success',
                           'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    # ---- marking ----

    def _spam_report(self):
        self.ensure_one()
        return self.env['mail.spam.report'].sudo().search(
            [('res_model', '=', self._name), ('res_id', '=', self.id), ('state', '=', 'spam')], limit=1)

    def _spam_source_message(self):
        """The incoming email that created the record: its first email."""
        self.ensure_one()
        return self.env['mail.message'].sudo().search(
            [('model', '=', self._name), ('res_id', '=', self.id), ('message_type', '=', 'email')],
            order='id asc', limit=1)

    def _spam_record_email(self):
        field = getattr(self, '_primary_email', None)
        return (self[field] or '') if field and field in self._fields else ''

    def _mark_spam(self, mailboxes):
        self.ensure_one()
        Sender = self.env['mail.spam.sender']
        message = self._spam_source_message()
        sender = (message.email_from if message else '') or self._spam_record_email()
        ours = Sender._is_ours(sender)
        moved, server, folder = False, False, False
        if not message:
            note = _("No email behind it (a website form, for example), so only Odoo was changed.")
        elif ours:
            note = _("It came from one of your own addresses, so the email was left where it is.")
        else:
            moved, server, folder, note = self._spam_move_source(message, mailboxes)
        report = self.env['mail.spam.report'].sudo().create({
            'res_model': self._name, 'res_id': self.id, 'record_name': self.display_name,
            'sender_email': sender, 'message_id': message.id, 'server_id': server and server.id,
            'folder': folder, 'moved': moved,
        })
        block = Sender._block(sender, _("Marked as spam on %s", self.display_name), report) \
            if sender and not ours else Sender
        if block:
            note += ' ' + _("New mail from %s will be dropped.", block.email)
        report.write({'sender_block_id': block.id, 'outcome': note})
        self._spam_archive()
        self.sudo().message_post(
            body=Markup('<p>%s</p><p>%s</p>') % (_("Marked as spam by %s.", self.env.user.name), note),
            subtype_xmlid='mail.mt_note')
        return report

    def _spam_is_reply_to_us(self, references):
        if any('-openerp-' in ref for ref in references):
            return True
        return bool(references) and bool(self.env['mail.message'].sudo().search_count(
            [('message_id', 'in', list(references)), ('message_type', '!=', 'email')], limit=1))

    def _spam_move_source(self, message, mailboxes):
        """Finds the email in its mailbox's Inbox and moves it to Spam.
        Returns (moved, server, folder, what happened)."""
        servers = message.fetchmail_server_id or self.env['fetchmail.server'].sudo().search(
            [('state', '=', 'done')])
        msgid = message.message_id
        trouble = []
        for server in servers:
            box = mailboxes.get(server)
            if box is None:
                continue
            if isinstance(box, Exception):
                trouble.append(server.name)
                continue
            try:
                uids = box.find(INBOX, msgid)
                if not uids:
                    spam = box.spam_folder()
                    if spam and box.find(spam, msgid):
                        return False, server, spam, _("The email was in %(folder)s in %(mailbox)s already.",
                                                      folder=spam, mailbox=server.name)
                    continue
                if self._spam_is_reply_to_us(box.references(uids[0])):
                    return False, server, False, _(
                        "It replies to one of your own emails, so the email was left where it is: "
                        "teaching the spam filter with it would teach it your own wording.")
                spam = box.spam_folder()
                if not spam:
                    return False, server, False, _("%s has no Spam folder, so the email was left in "
                                                   "the Inbox.", server.name)
                box.move(uids, spam)
                return True, server, spam, _(
                    "The email was moved to %(folder)s in %(mailbox)s, so the mail server's spam "
                    "filter can learn from it.", folder=spam, mailbox=server.name)
            except (ImapError, OSError, Exception) as error:  # noqa: BLE001 - never fails the click
                _logger.warning("Mark as Spam: %s on %s: %s", msgid, server.name, error)
                trouble.append(server.name)
        if trouble:
            return False, False, False, _("Couldn't reach %s, so the email was left where it is.",
                                          ', '.join(trouble))
        return False, False, False, _("The email is no longer in the Inbox (moved or deleted), so "
                                      "only Odoo was changed.")

    def _spam_archive(self):
        if 'lost_reason_id' in self._fields and hasattr(self, 'action_set_lost'):
            Reason = self.env[self._fields['lost_reason_id'].comodel_name].sudo()
            reason = Reason.search([('name', '=ilike', 'spam')], limit=1) or Reason.create({'name': 'Spam'})
            self.action_set_lost(lost_reason_id=reason.id)
        elif 'active' in self._fields:
            self.action_archive()

    # ---- undoing ----

    def _not_spam(self, report, mailboxes):
        self.ensure_one()
        notes = []
        if report.moved and report.server_id and report.message_id.message_id:
            box = mailboxes.get(report.server_id)
            try:
                if box is None or isinstance(box, Exception):
                    raise ImapError(str(box or ''))
                uids = box.find(report.folder, report.message_id.message_id)
                if uids:
                    box.move(uids, INBOX)
                    notes.append(_("The email was moved back to the Inbox of %s, so the spam filter "
                                   "learns it wasn't spam.", report.server_id.name))
                else:
                    notes.append(_("The email is no longer in %s, so it couldn't be moved back.",
                                   report.folder))
            except Exception as error:  # noqa: BLE001
                _logger.warning("Not Spam: %s on %s: %s", report.message_id.message_id,
                                report.server_id.name, error)
                notes.append(_("Couldn't reach %s, so the email is still in its Spam folder.",
                               report.server_id.name))
        if report.sender_block_id:
            notes.append(_("Mail from %s is welcome again.", report.sender_block_id.email))
            report.sender_block_id.sudo().unlink()
        self._spam_restore()
        report.write({'state': 'undone'})
        self.sudo().message_post(
            body=Markup('<p>%s</p>%s') % (
                _("Marked as not spam by %s.", self.env.user.name),
                Markup('<p>%s</p>') % ' '.join(notes) if notes else ''),
            subtype_xmlid='mail.mt_note')

    def _spam_restore(self):
        if 'lost_reason_id' in self._fields and hasattr(self, 'action_restore'):
            self.action_restore()
        elif 'active' in self._fields:
            self.action_unarchive()
