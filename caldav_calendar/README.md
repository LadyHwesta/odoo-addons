# CalDAV Calendar Sync

Two-way sync between Odoo's Calendar app and any RFC 4791 CalDAV server
(Nextcloud, Radicale, Baïkal, Fastmail, iCloud, ...), the same way core
`google_calendar` syncs with Google.

No extra pip packages: it only uses `requests`, `lxml`, `vobject` -
all already core Odoo dependencies.

## Install

1. Copy this folder into your addons path (or symlink it):
   `ln -s ~/Documents/odoo-addons/caldav_calendar /path/to/your/addons/caldav_calendar`
2. Restart Odoo with `--update caldav_calendar` (or install from Apps).

## Setup (per user)

Each user can add any number of CalDAV calendar accounts - each syncs
independently, with its own credentials and sync cursor. From the user's
avatar menu → **My Profile**, the "CalDAV Calendar Sync" section shows a
read-only summary of their accounts; **Manage CalDAV Calendars** opens the
real list/form to add or edit one:

1. **New**, give it a **Name** (just a label, e.g. "Personal" or "Work").
2. Fill in **CalDAV Server URL**, **Username**, and **Password** — use an
   app-specific password if your server supports one (Nextcloud, Fastmail,
   iCloud all do).
3. Save, then click **Discover Calendars** and pick the calendar to sync,
   *or* skip discovery and paste the full calendar collection URL directly
   into **Calendar URL**.
4. Click **Test Connection**, then **Sync Now** for an initial sync.
5. After that, the `CalDAV: Sync all active calendar accounts` scheduled
   action (Settings → Technical → Scheduled Actions, every 15 min by
   default) keeps every account in sync automatically in both directions.

**Which calendar does a new event sync to?** If you have exactly one
writable account, new events sync to it automatically - the same "just
works" behavior as when this module only supported one calendar. With two
or more accounts there's no way to guess which one a new event belongs to,
so it's created unsynced; pick one from the **Sync to CalDAV Calendar**
field on the event itself (only shows writable calendars belonging to that
event's organizer).

**Read-only subscriptions.** Tick **Read-Only Subscription** on an account
for calendars you can only view, not change - subscribed holiday feeds,
team calendars you lack write access to, ICS subscriptions. Odoo still
pulls remote changes for these on every sync, but never pushes: local
edits to those events stay local, deletes aren't propagated, and the
account is skipped by both new-event auto-assignment and the **Sync to
CalDAV Calendar** picker. This keeps a view-only calendar from
accumulating `need_caldav_sync` flags and delete tombstones for writes the
server would just reject (and from flipping the account to `error` when it
does). Untick it later and normal two-way push resumes.

**Username** and **Password** are optional while **Read-Only Subscription**
is ticked - leave them blank for a public calendar and no auth header is
sent; a username with no password is also accepted (some servers take a
token there). They stay required for a normal two-way account.

### Saved passwords are encrypted

Passwords are kept encrypted in the database, never as typed, and the
form only ever shows `********` for a saved one (the password itself
isn't sent back to the browser). The key is never in the database:

- set `caldav_password_key` in the Odoo config file to a Fernet key
  (`python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`), or
- leave it out, and Odoo makes its own key the first time it's needed:
  `caldav_calendar.key` in the data directory (beside the filestore,
  readable only by the Odoo user).

A database copy on its own then gives away no passwords. If the key is
lost (a database restored onto a new server without it, say), sync stops
with "The saved password can't be read on this server any more" and
the person enters their password again. Upgrading to 19.0.2.6.0 encrypts
passwords saved earlier and drops the old plain column.

With **IMAP Authentication** installed too, `caldav_auth_imap` can set up
and keep each person's calendar from their sign-in, with no password to
type at all (see that module).

## How it works

- **Pull**: uses RFC 6578 `sync-collection` when the server supports it
  (incremental, cheap); falls back to a full `getctag` + listing compare
  otherwise.
- **Push**: `calendar.event` writes set a `need_caldav_sync` flag; the sync
  job `PUT`s dirty events with `If-Match`/`If-None-Match` ETag
  preconditions, and drains a small delete queue (`caldav.pending.delete`)
  for events removed in Odoo. Accounts flagged **Read-Only Subscription**
  skip this phase entirely - they only ever pull.
- **Conflicts**: last-write-wins, remote takes priority when both sides
  changed the same event between syncs (logged, not silently discarded -
  check `caldav_last_sync_error` / server logs if this matters to you).
- **Timeouts / flaky networks**: each HTTP call uses a `(10s connect, 90s
  read)` timeout and is retried twice with exponential backoff on a
  timeout or dropped connection before the account is flagged `error`.
  Every request is safe to replay - reads are read-only, and writes carry
  ETag preconditions, so a retried write that actually landed the first
  time comes back as a `412`/`404` the sync already handles. The read
  timeout is the common thing to tune for a slow server: set the
  `caldav_calendar.request_timeout` system parameter (Settings → Technical
  → System Parameters) to a number of seconds to override the 90s default.
  A network failure now records a one-line reason in **Last CalDAV Sync
  Error**, not a Python traceback.

## Recurring events and per-occurrence exceptions

Recurring events sync their `RRULE` in both directions and are properly
expanded into the full series of `calendar.event` occurrences (pulling a
remote RRULE calls the same `_apply_recurrence()`/`_apply_recurrence_values()`
primitives Odoo's own recurrence engine uses - just writing the `rrule`
field is not enough, it only updates the structured fields, not the
occurrence rows). Deleting the master resource remotely cascades to the
whole local series via `_caldav_unlink_events()`, not just the base event.

**Per-occurrence exceptions are supported**, matching RFC 5545 §3.8.5.3: a
recurring series is one CalDAV resource holding a master VEVENT (RRULE +
EXDATE) plus one extra VEVENT per modified occurrence, each carrying a
`RECURRENCE-ID`.

- A moved/retitled/rescheduled single occurrence pulled from the server
  becomes a `calendar.event` row with `follow_recurrence=False`, matched
  across syncs by `caldav_recurrence_id_date` - a stable anchor (the
  occurrence's *original* per-RRULE slot time) stamped once when the row is
  first created and never touched again, so re-matching still works even
  after the occurrence has been moved more than once.
- A single occurrence deleted on the server (`EXDATE`) deletes just that one
  local row, not the series.
- Editing one occurrence in Odoo (any of name/description/location/start/
  stop/attendees, not just start/stop the way core Odoo's own UI heuristic
  does) marks it `follow_recurrence=False` and flags the series' master for
  push; the next push serializes it as its own `RECURRENCE-ID` VEVENT.
- Deleting one occurrence in Odoo (a plain row delete - Odoo has no EXDATE
  concept internally) flags the master for push; the next push computes a
  fresh `EXDATE` by diffing the RRULE's expected slots against the rows that
  still exist.

**Recurrence edge cases, by design, not oversights:**
- If a whole series' RRULE genuinely changes (not just re-applied
  unchanged), Odoo's own reconciliation may detach exceptions whose moved
  time no longer fits the new pattern - into standalone non-recurring
  events, not deleted. This is native Odoo behavior for a full-pattern edit,
  not something this module works around.
- `calendar.recurrence.dtstart` is `min()` of all occurrence starts, so an
  exception moved to *before* the series' original start can, in principle,
  skew Odoo's own occurrence-range math. The EXDATE builder sidesteps this
  by anchoring on the master event's own `start` rather than
  `recurrence.dtstart`, but it's a pre-existing characteristic of Odoo's
  recurrence engine worth knowing about if dates look off in that scenario.

## Known limitations

- Alarms/reminders are not synced.
- Attendees are matched/created by e-mail only; no invite e-mails are sent
  by this module (Odoo's own calendar notifications still apply locally).
- Each `calendar.event` syncs through at most one `caldav.account`. There's
  no way to mirror the same event into two different calendars.

## Upgrading from a v1 install (one calendar per user)

19.0.2.0.0 replaced the flat `caldav_*` fields on `res.users` with a
`caldav.account` model (one2many from the user), so a user can have
several calendars instead of exactly one. `migrations/19.0.2.0.0/
post-migrate.py` handles this automatically on `-u caldav_calendar`: for
any user with the old fields configured, it creates one `caldav.account`
carrying over their URL/credentials/sync state, and repoints their
already-synced `calendar.event` rows at it. Verified against a real
upgrade (seeded old-schema data, ran the upgrade, confirmed the new
account and the event's new `caldav_account_id` both came out right, and
that Odoo dropped the old columns cleanly afterward) - not just read
against the migration script.

## Testing status

- Field names, view anchors, and the recurrence engine's call graph
  (`_apply_recurrence`, `_apply_recurrence_values`, `_get_occurrences`,
  `_inverse_rrule`, `SELF_READABLE_FIELDS`/`SELF_WRITEABLE_FIELDS` as
  overridable `@property`s, the `other_preferences` view slot, ...) were
  checked against the real Odoo 19.0 source (`~/dev/odoo-19`, `odoo/odoo`
  branch `19.0`), not recalled from memory.
- The ics build/parse logic (single events, RRULE, and the master+override+
  EXDATE multi-VEVENT shape, both timed and all-day) is covered by
  standalone round-trip tests against the real `vobject`/`lxml`/`requests`
  packages, independent of Odoo.
- Verified end-to-end against a real Odoo 19 + Postgres instance talking to
  a real CalDAV server (OwnCloud/SabreDAV): connect, discover calendars,
  push a plain event, push a recurring series, move+retitle one occurrence,
  delete one occurrence, delete a whole series, and the reverse - an
  external client creating/editing/deleting events that Odoo then pulls in.
  Each push was independently re-fetched with a raw client and re-parsed to
  confirm the server's own stored copy (not just what was sent) round-trips
  correctly. This caught one real bug: `_caldav_pull` was skipping straight
  to the inefficient full-listing fallback whenever there was no stored
  sync-token yet, instead of first trying `sync_collection(None)` - a valid
  RFC 6578 bootstrap request that returns the full listing *and* a fresh
  token in one round-trip. Fixed; confirmed the incremental path now
  actually engages on a compliant server.
- **Read-only subscriptions (19.0.2.1.0) are not yet verified end-to-end.**
  The change is small and mechanical - every code path that would set
  `need_caldav_sync`, enqueue a `caldav.pending.delete`, or auto-assign a
  new event now also checks `caldav_account_id.read_only`, and
  `_caldav_sync` skips `_caldav_push` for such accounts - but it hasn't
  been exercised against a real read-only calendar yet.
- **Timeout handling + retry (19.0.2.2.0)**: the retry loop (succeeds after
  a transient failure, gives up as `CalDAVConnectionError` once retries are
  exhausted, wraps non-retryable `requests` errors immediately, honours the
  `(connect, read)` tuple) is covered by a standalone test against the real
  `requests` exception classes with a fake session. The end-to-end effect -
  a real slow server no longer dumping a traceback into **Last CalDAV Sync
  Error**, and `caldav_calendar.request_timeout` taking effect - has not
  been re-checked against a live instance.
- **Three correctness fixes (19.0.2.4.0)**, each covered by a dedicated
  ORM-level test (`tests/test_caldav_correctness_fixes.py`), not yet
  re-verified end-to-end against a live server:
  - A sync-collection REPORT's 403 is only treated as an invalid/expired
    sync token when the response body actually carries the RFC 6578 Sec 3.2
    `DAV:valid-sync-token` precondition; any other 403 (a genuine auth
    failure) now correctly raises `CalDAVAuthError` instead of silently
    triggering a full resync.
  - A read-only account's events now still set `need_caldav_sync` on a
    local edit (harmless - `_caldav_push` is still gated at the account
    level, so nothing is ever queued to push for them), which is what lets
    `_caldav_apply_remote_event` log a conflict warning before the next
    pull overwrites that edit - previously silent for read-only accounts
    specifically.
  - `_caldav_apply_rrule` now applies the new `rrule` and expands it inside
    one savepoint; if expansion fails partway, the whole attempt rolls back
    together instead of leaving the stored rule and the actual occurrence
    rows describing two different patterns.
- Multi-account support (a previous version) verified via `odoo-bin shell`: a
  user with one account still auto-syncs new events to it (unchanged
  behavior); adding a second stops the auto-assignment and each account's
  push query only ever picks up its own events, never the other's; the
  `ir.rule` genuinely hides one user's accounts from another. Also
  screenshotted the real rendered UI (Playwright + headless Chromium) for
  both the Preferences summary list and the full account list/form, not
  just reasoned about the view XML.

## Files

- `models/caldav_service.py` - plain-Python WebDAV/CalDAV client (no ORM,
  no Odoo import - unit-testable standalone).
- `models/caldav_account.py` - one CalDAV calendar subscription: its own
  credentials, sync cursor, and all sync orchestration (push/pull/conflict/
  recurrence-override handling) + the cron entry point. A user can have
  several.
- `models/res_users.py` - just the `caldav_account_ids` one2many for the
  self-service Preferences summary.
- `models/calendar_event.py` - `calendar.event` ↔ iCalendar field mapping
  (including RECURRENCE-ID overrides and EXDATE), dirty-tracking on
  write/unlink, the RECURRENCE-ID anchor (`caldav_recurrence_id_date`), and
  auto-assigning a new event to its organizer's one account when they only
  have one.
- `models/calendar_recurrence.py` - flags a series' master for push when
  the recurrence pattern itself changes (interval/count/until/weekdays),
  not just when the base event's own fields change.
- `models/caldav_pending_delete.py` - tombstone queue so deletes propagate
  even though the `calendar.event` row is already gone.
- `migrations/19.0.2.0.0/post-migrate.py` - carries old single-account
  data forward into the new model on upgrade.
- `wizard/` - "Discover Calendars" picker.

## Syncing over and over (2026-12-26)

- The repeat rule is read from the event, never from the file as a whole:
  phones put the time zone's clock-change rules first, and reading those made
  a yearly series of every event, again on each sync. The 19.0.2.8.0 upgrade
  removes the copies.
- When the server forgets our sync token we get a new one. Until then every
  sync was a full one.
- A full sync only fetches events whose ETag changed.
- Addresses are compared in one spelling (`canonical_href`): "@" and "%40"
  looked like two events, so a meeting just made in Odoo was deleted and made
  again without its video link.
- Guests without an email address can't be sent to the server, so a pull
  leaves them on the meeting. A guest already on it is kept over another
  contact with the same address.
