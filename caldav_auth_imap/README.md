# Calendar Sync from Your Sign-In

For systems where the calendar server signs people in with the same mailbox
login that **IMAP Authentication** checks when they sign in to Odoo (for
example Radicale with `[auth] type = imap`). Nobody types a calendar
password.

Installs itself when **CalDAV Calendar Sync** and **IMAP Authentication**
are both installed. Nothing happens until a calendar server is set.

## Setup (staff, once)

Settings > Users > IMAP Authentication, open the mail server, and fill in
**Calendar Server (CalDAV)**, e.g. `https://dav.meskis.net/`. It must be
https: the mailbox password is sent to it.

## What people see

- **First sign-in** with their mailbox password: a calendar account is made
  for them (username = their login), their calendar is found in the
  background, and syncing starts. Sign-in itself never waits on the
  calendar server, and a calendar problem never stops anyone signing in.
- **A calendar they'd already added by hand** for the same server and login
  is taken over rather than doubled up.
- **New mail password:** the next Odoo sign-in (which needs the new one)
  updates the calendar's password too, and clears an Error status so sync
  tries again. Until then sync shows the error.
- In the calendar's form the username and password are locked, with a
  note saying they come from the sign-in.
- **Preferences > "Don't set up my calendar from my sign-in"** turns it off
  for that person. Removing the sign-in calendar ticks it too, so it
  doesn't come back at the next sign-in.

Only internal users get one (calendar accounts are for internal users). If
the server has several calendars for the person, the first one is synced;
others can be added by hand.

## Security

The password is only available while someone signs in, so it's saved (for
background syncing) encrypted by CalDAV Calendar Sync, with the key
outside the database. A refused password marks the calendar Error and is
not retried until the next sign-in, so a misconfigured server can't get
the office IP banned for repeated failed logins.
