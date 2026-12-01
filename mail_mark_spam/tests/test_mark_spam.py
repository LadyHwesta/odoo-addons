# -*- coding: utf-8 -*-
from email.parser import BytesHeaderParser
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger

from odoo.addons.mail_mark_spam.models.imap_spam import SpamMailbox

MAILBOX = 'odoo.addons.mail_mark_spam.models.fetchmail_server.FetchmailServer._spam_mailbox'
LIST = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Junk) "/" "Junk"',
        b'(\\HasNoChildren \\Junk) "/" "Spam"', b'(\\HasNoChildren \\Trash) "/" "Trash"']


class FakeImap:
    """Just enough of an IMAP server: folders of raw emails by UID."""
    capabilities = ('IMAP4REV1', 'MOVE')

    def __init__(self, listing=LIST):
        self.listing = listing
        self.folders = {'INBOX': {}, 'Spam': {}, 'Junk': {}, 'Trash': {}}
        self.next_uid = 1
        self.selected = None

    def deliver(self, raw, folder='INBOX'):
        self.folders[folder][str(self.next_uid).encode()] = raw
        self.next_uid += 1

    def where(self, message_id):
        return [name for name, box in self.folders.items()
                for raw in box.values() if BytesHeaderParser().parsebytes(raw)['Message-ID'] == message_id]

    def list(self):
        return 'OK', list(self.listing)

    def select(self, name):
        name = name.strip('"')
        if name not in self.folders:
            return 'NO', [b'no such folder']
        self.selected = name
        return 'OK', [str(len(self.folders[name])).encode()]

    def uid(self, command, *args):
        box = self.folders[self.selected]
        if command == 'SEARCH':
            wanted = args[2].strip('"')
            return 'OK', [b' '.join(uid for uid, raw in box.items()
                                    if BytesHeaderParser().parsebytes(raw)['Message-ID'] == wanted)]
        if command == 'FETCH':
            headers = BytesHeaderParser().parsebytes(box[args[0]])
            part = ''.join(f'{k}: {headers[k]}\r\n' for k in ('In-Reply-To', 'References') if headers[k])
            return 'OK', [(b'1 (UID 1 BODY[HEADER.FIELDS (IN-REPLY-TO REFERENCES)])', part.encode()), b')']
        if command == 'MOVE':
            destination = args[1].strip('"')
            for uid in args[0].split(','):
                self.folders[destination][str(self.next_uid).encode()] = box.pop(uid.encode())
                self.next_uid += 1
            return 'OK', [None]
        raise AssertionError(command)

    def logout(self):
        return 'BYE', []


@tagged('post_install', '-at_install')
class TestMarkSpam(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'crm.lead' not in cls.env:
            cls.skipTest(cls, "needs CRM")
        cls.env.company.alias_domain_id = cls.env['mail.alias.domain'].create({'name': 'customer.example'})
        cls.server = cls.env['fetchmail.server'].create({
            'name': 'Catchall', 'server_type': 'imap', 'server': 'imap.customer.example', 'port': 993,
            'is_ssl': True, 'user': 'catchall@customer.example', 'password': 'x', 'state': 'done',
            'object_id': cls.env['ir.model']._get('crm.lead').id,
        })

    def setUp(self):
        super().setUp()
        self.imap = FakeImap()
        patcher = patch(MAILBOX, lambda server: SpamMailbox(self.imap))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _email(self, sender='Spammer <spammer@bad.example>', msgid='<spam-1@bad.example>', extra=''):
        raw = (f"From: {sender}\r\nTo: info@customer.example\r\nSubject: Cheap SEO {msgid}\r\n"
               f"Message-ID: {msgid}\r\n{extra}Content-Type: text/plain\r\n\r\nBuy now.\r\n").encode()
        self.imap.deliver(raw)
        self.env['mail.thread'].with_context(default_fetchmail_server_id=self.server.id).message_process(
            'crm.lead', raw)
        return self.env['crm.lead'].with_context(active_test=False).search(
            [('message_ids.message_id', '=', msgid)])

    def test_the_fetch_remembers_the_mailbox(self):
        lead = self._email()
        self.assertEqual(lead.message_ids.filtered(lambda m: m.message_type == 'email').fetchmail_server_id,
                         self.server)

    def test_mark_spam_moves_the_email_blocks_the_sender_and_loses_the_lead(self):
        lead = self._email()
        lead.action_mark_spam()
        self.assertEqual(self.imap.where('<spam-1@bad.example>'), ['Spam'])
        self.assertFalse(lead.active)
        self.assertEqual(lead.lost_reason_id.name, 'Spam')
        self.assertTrue(self.env['mail.spam.sender']._is_blocked('spammer@bad.example'))
        report = self.env['mail.spam.report'].search([('res_id', '=', lead.id), ('res_model', '=', 'crm.lead')])
        self.assertTrue(report.moved)
        self.assertEqual(report.folder, 'Spam')
        self.assertIn('Marked as spam', lead.message_ids[0].body)

    @mute_logger('odoo.addons.mail_mark_spam.models.mail_thread')
    def test_a_blocked_sender_s_new_mail_is_dropped(self):
        self._email().action_mark_spam()
        self.assertFalse(self._email(msgid='<spam-2@bad.example>'))
        self.assertTrue(self._email(sender='someone@good.example', msgid='<ok-1@good.example>'))

    def test_not_spam_puts_it_all_back(self):
        lead = self._email()
        lead.action_mark_spam()
        lead.action_not_spam()
        self.assertEqual(self.imap.where('<spam-1@bad.example>'), ['INBOX'])
        self.assertTrue(lead.active)
        self.assertFalse(lead.lost_reason_id)
        self.assertFalse(self.env['mail.spam.sender']._is_blocked('spammer@bad.example'))
        self.assertEqual(self.env['mail.spam.report'].search([('res_id', '=', lead.id)]).state, 'undone')
        lead.action_mark_spam()  # and it can be marked again
        self.assertEqual(self.imap.where('<spam-1@bad.example>'), ['Spam'])

    def test_a_reply_to_our_own_email_is_never_moved(self):
        lead = self._email(extra='In-Reply-To: <123.456-openerp-7@odoo.customer.example>\r\n'
                                 'References: <123.456-openerp-7@odoo.customer.example>\r\n')
        lead.action_mark_spam()
        self.assertEqual(self.imap.where('<spam-1@bad.example>'), ['INBOX'])
        self.assertFalse(lead.active)
        self.assertTrue(self.env['mail.spam.sender']._is_blocked('spammer@bad.example'))
        self.assertIn('your own wording', self.env['mail.spam.report'].search([('res_id', '=', lead.id)]).outcome)

    def test_our_own_mail_is_never_moved_or_blocked(self):
        lead = self._email(sender='Pat <pat@customer.example>', msgid='<own-1@customer.example>')
        lead.action_mark_spam()
        self.assertEqual(self.imap.where('<own-1@customer.example>'), ['INBOX'])
        self.assertFalse(self.env['mail.spam.sender'].search([]))
        self.assertFalse(lead.active)
        with self.assertRaises(ValidationError):
            self.env['mail.spam.sender'].create({'email': 'anyone@customer.example'})

    def test_a_web_form_lead_is_only_changed_in_odoo(self):
        lead = self.env['crm.lead'].create({'name': 'Form spam', 'email_from': 'bot@bad.example'})
        lead.action_mark_spam()
        self.assertFalse(lead.active)
        self.assertTrue(self.env['mail.spam.sender']._is_blocked('bot@bad.example'))
        self.assertFalse(self.env['mail.spam.report'].search([('res_id', '=', lead.id)]).moved)

    @mute_logger('odoo.addons.mail_mark_spam.models.mail_thread')
    def test_an_unreachable_mailbox_never_fails_the_click(self):
        lead = self._email()
        with patch(MAILBOX, side_effect=OSError('connection refused')):
            lead.action_mark_spam()
        self.assertFalse(lead.active)
        self.assertIn("Couldn't reach", self.env['mail.spam.report'].search([('res_id', '=', lead.id)]).outcome)

    def test_settings_add_and_remove_the_buttons(self):
        Report = self.env['mail.spam.report']
        Report._set_spam_models(['crm.lead'])
        actions = self.env['ir.actions.server'].search([('mark_spam_action', '!=', False)])
        self.assertEqual(sorted(actions.mapped('mark_spam_action')), ['ham', 'spam'])
        self.assertEqual(actions.binding_model_id.model, 'crm.lead')
        Report._set_spam_models([])
        self.assertFalse(self.env['ir.actions.server'].search([('mark_spam_action', '!=', False)]))

    def test_the_spam_folder_is_found_on_any_server(self):
        self.assertEqual(SpamMailbox(FakeImap()).spam_folder(), 'Spam')
        no_flags = [b'(\\HasNoChildren) "." "INBOX"', b'(\\HasNoChildren) "." "INBOX.Junk"']
        self.assertEqual(SpamMailbox(FakeImap(no_flags)).spam_folder(), 'INBOX.Junk')
        gmail = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Junk) "/" "[Gmail]/Spam"']
        self.assertEqual(SpamMailbox(FakeImap(gmail)).spam_folder(), '[Gmail]/Spam')
        self.assertIsNone(SpamMailbox(FakeImap([b'(\\HasNoChildren) "/" "INBOX"'])).spam_folder())
