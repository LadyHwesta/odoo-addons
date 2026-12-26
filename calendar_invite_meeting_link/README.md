# Meeting Link in Calendar Invitations

`calendar.event._get_ics_file` (the .ics attached to invitation, update and
date-change emails) gets the meeting's `videocall_location` as `URL` and as a
"Join the video meeting: <link>" line at the end of `DESCRIPTION`. Core
leaves it out, so an attendee who adds the invitation to their own calendar
had no link there (the email body's Join button was the only place).

Only the .ics is changed, not `_get_customer_description`: Google and
Outlook sync use that too, already send the link their own way, and read the
description back, so the line would pile up on every sync.

`auto_install` on `calendar`. The CalDAV sync (`caldav_calendar`) adds the
link the same way to events it sends to calendar servers.

Built 2026-12-06 at her request, after a video meeting on Meskis Works showed
up in calendars without its link.

## The link shown is the link saved

The meeting form shows a video link before the meeting is saved. Odoo made a
new one on saving, so a link copied from an unsaved meeting answered "not
found" (found live 2026-12-26). `create` and `write` now keep the one shown,
unless another meeting already has it.
