# -*- coding: utf-8 -*-
"""The IMAP side of Mark as Spam: find an email by its Message-ID and move it
between the Inbox and the mailbox's Spam folder. Plain IMAP (RFC 3501, with
MOVE when the server has it), so it works with any mail server."""
import re
from email.parser import BytesHeaderParser

INBOX = 'INBOX'
# Tried in this order: first among folders the server marks \Junk (RFC 6154),
# then by name for servers that don't mark them.
SPAM_NAMES = ('Spam', 'Junk', 'INBOX.Spam', 'INBOX.Junk', 'INBOX/Spam', 'INBOX/Junk',
              'Junk Email', '[Gmail]/Spam', 'Bulk Mail')
_LIST_LINE = re.compile(rb'^\((?P<flags>[^)]*)\)\s+(?:"(?:[^"\\]|\\.)*"|NIL)\s*(?P<name>.*)$')
_MSGID = re.compile(r'<[^<>\s]+>')


class ImapError(Exception):
    pass


def quote(name):
    return '"%s"' % name.replace('\\', '\\\\').replace('"', '\\"')


def _unquote(raw):
    name = raw.decode('utf-8', 'replace').strip()
    if len(name) >= 2 and name[0] == name[-1] == '"':
        name = name[1:-1].replace('\\"', '"').replace('\\\\', '\\')
    return name


def _ok(result, what):
    typ, data = result
    if typ != 'OK':
        detail = b' '.join(d for d in data or [] if isinstance(d, bytes)).decode('utf-8', 'replace')
        raise ImapError(f"{what}: {detail or typ}")
    return data


class SpamMailbox:
    """One logged-in IMAP connection (Odoo's own, from fetchmail.server)."""

    def __init__(self, connection):
        self.conn = connection
        self._spam = False  # not looked up yet

    def close(self):
        try:
            self.conn.logout()
        except Exception:  # noqa: BLE001 - closing is best effort
            pass

    def folders(self):
        """[(name, flags)] for every folder."""
        found = []
        for line in _ok(self.conn.list(), "listing folders") or []:
            if isinstance(line, tuple):  # a name sent as a literal
                head, literal = line[0], line[1]
                match = _LIST_LINE.match(head)
                name = literal.decode('utf-8', 'replace')
            elif isinstance(line, bytes):
                match = _LIST_LINE.match(line)
                name = _unquote(match.group('name')) if match else ''
            else:
                continue
            if match and name:
                flags = match.group('flags').decode('ascii', 'replace').lower().split()
                found.append((name, flags))
        return found

    def spam_folder(self):
        """The mailbox's Spam folder, or None if it has none."""
        if self._spam is False:
            folders = self.folders()
            junk = [name for name, flags in folders if '\\junk' in flags]
            by_name = {name.lower(): name for name, _flags in folders}
            self._spam = None
            for preferred in SPAM_NAMES:
                if preferred in junk:
                    self._spam = preferred
                    break
            else:
                if junk:
                    self._spam = junk[0]
                else:
                    self._spam = next((by_name[n.lower()] for n in SPAM_NAMES if n.lower() in by_name), None)
        return self._spam

    def find(self, folder, message_id):
        """UIDs in `folder` of the email with this Message-ID."""
        typ, _data = self.conn.select(quote(folder))
        if typ != 'OK':
            return []
        data = _ok(self.conn.uid('SEARCH', 'HEADER', 'Message-ID', quote(message_id)), "searching")
        return data[0].split() if data and data[0] else []

    def references(self, uid):
        """The Message-IDs this email replies to (In-Reply-To and References)."""
        data = _ok(self.conn.uid('FETCH', uid, '(BODY.PEEK[HEADER.FIELDS (IN-REPLY-TO REFERENCES)])'),
                   "reading headers")
        raw = b''.join(part[1] for part in data or [] if isinstance(part, tuple))
        headers = BytesHeaderParser().parsebytes(raw)
        text = ' '.join(str(v) for k in ('In-Reply-To', 'References') for v in headers.get_all(k) or [])
        return set(_MSGID.findall(text))

    def move(self, uids, destination):
        """Moves the emails (in the selected folder) to `destination`."""
        uid_set = b','.join(uids).decode()
        if 'MOVE' in getattr(self.conn, 'capabilities', ()):
            _ok(self.conn.uid('MOVE', uid_set, quote(destination)), "moving")
            return
        _ok(self.conn.uid('COPY', uid_set, quote(destination)), "copying")
        _ok(self.conn.uid('STORE', uid_set, '+FLAGS', '(\\Deleted)'), "removing the original")
        if 'UIDPLUS' in getattr(self.conn, 'capabilities', ()):
            _ok(self.conn.uid('EXPUNGE', uid_set), "removing the original")
        else:
            _ok(self.conn.expunge(), "removing the original")
