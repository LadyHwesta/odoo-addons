# -*- coding: utf-8 -*-
"""Calendar passwords are kept encrypted in the database.

The key never lives in the database itself, so a copy of the database on
its own (a leaked dump, a backup someone shouldn't have) gives away no
passwords. It comes from, in order:

1. ``caldav_password_key`` in the Odoo config file (a Fernet key: make one
   with ``python3 -c "from cryptography.fernet import Fernet;
   print(Fernet.generate_key().decode())"``), or
2. a key file Odoo makes for itself on first use, ``caldav_calendar.key``
   in the data directory (beside the filestore, not in it; readable only
   by the Odoo user).

If the key is lost or changed, saved passwords can no longer be read:
calendar sync then says so, and the person enters their password again.
"""
import logging
import os
import threading

from cryptography.fernet import Fernet, InvalidToken

from odoo.tools import config

_logger = logging.getLogger(__name__)

KEY_OPTION = 'caldav_password_key'
KEY_FILE = 'caldav_calendar.key'
PREFIX = 'fernet:'

_lock = threading.Lock()
_fernet_cache = {}


def _key_file_path():
    return os.path.join(config['data_dir'], KEY_FILE)


def _read_or_make_key_file():
    path = _key_file_path()
    try:
        with open(path, 'rb') as handle:
            return handle.read().strip()
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Written to a temporary name and linked into place, so another worker
    # making the key at the same moment never reads a half-written file:
    # whichever link lands first wins, and the other reads that one.
    tmp = '%s.%d.tmp' % (path, os.getpid())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(Fernet.generate_key())
    try:
        os.link(tmp, path)
        _logger.info('CalDAV: made a new password encryption key at %s', path)
    except FileExistsError:
        pass
    finally:
        os.unlink(tmp)
    with open(path, 'rb') as handle:
        return handle.read().strip()


def _fernet():
    key = (config.get(KEY_OPTION) or '').strip().encode()
    with _lock:
        cache_key = key or b'file:' + _key_file_path().encode()
        if cache_key not in _fernet_cache:
            _fernet_cache[cache_key] = Fernet(key or _read_or_make_key_file())
        return _fernet_cache[cache_key]


def encrypt(plaintext):
    """:return: the stored form of `plaintext` (False stays False)."""
    if not plaintext:
        return False
    return PREFIX + _fernet().encrypt(plaintext.encode()).decode()


class UnreadablePassword(Exception):
    """The saved password was encrypted with a key this server doesn't have."""


def decrypt(stored):
    """:return: the password, or False when none is saved.
    :raises UnreadablePassword: when it can't be decrypted with this key."""
    if not stored:
        return False
    if not stored.startswith(PREFIX):
        return stored  # saved before encryption, not yet migrated
    try:
        return _fernet().decrypt(stored[len(PREFIX):].encode()).decode()
    except InvalidToken:
        raise UnreadablePassword()
