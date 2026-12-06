# -*- coding: utf-8 -*-
"""19.0.2.6.0: calendar passwords are encrypted.

`caldav_account.password` used to be a plain stored column. It is now a
form-only field, and the password lives encrypted in
`password_encrypted`. Odoo doesn't drop the old column for a field that
stopped being stored, so it's still here: encrypt each password into the
new column, then drop the old one so no plain copy is left behind.
"""
import logging

from odoo.addons.caldav_calendar.models import caldav_crypto

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute("""
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'caldav_account' AND column_name = 'password'
    """)
    if not cr.fetchone():
        return
    cr.execute("SELECT id, password FROM caldav_account WHERE password IS NOT NULL AND password <> ''")
    rows = cr.fetchall()
    for account_id, password in rows:
        cr.execute("UPDATE caldav_account SET password_encrypted = %s WHERE id = %s",
                   (caldav_crypto.encrypt(password), account_id))
    cr.execute("ALTER TABLE caldav_account DROP COLUMN password")
    _logger.info('CalDAV: encrypted %d saved calendar password(s)', len(rows))
