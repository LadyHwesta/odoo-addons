# Club Management

The umbrella module for the club suite, for any kind of club (hobby,
sports, social, community). Install this and it pulls in everything else;
it also adds the bits that only make sense once the whole suite is present.

Add-ons for a particular kind of club build on it. The **Amateur Radio Club
Pack** ([`club_amateur_radio`](../club_amateur_radio/)) adds call signs and
FCC licences with autofill, ARRL, and evacuation zones, and its own columns
on the Member Roster and card on the My Club portal page.

## What it pulls in

| Module | For |
| --- | --- |
| `membership` (OCA, vendored) | the member register |
| `membership_prorate` (OCA, vendored) | calendar-year dues, prorated for mid-year joiners |
| `membership_withdrawal` (OCA, vendored) | resignation reason + date |
| `website_membership` (OCA, vendored) | opt-in public member directory |
| `event_volunteer` (in [nonprofit-addons](https://github.com/LadyHwesta/nonprofit-addons)) | volunteer roles + website sign-up |
| [`club_equipment_loan`](../club_equipment_loan/) | loaner equipment library |

## What it adds

- **A single Club app menu** gathering Members, Events, Volunteers,
  Equipment Loans and the configuration screens, so the day-to-day club
  work is in one place instead of spread across the Membership, Events and
  Maintenance apps. Those apps stay installed and reachable - this is an
  extra front door, not a replacement.
- **An "Annual Club Dues" product** - membership, prorate on, priced 25.00
  (change it), dated to the current calendar year. A daily cron
  (`_cron_roll_membership_year`) moves any prorated, expired membership
  product into the new year on/after 1 January, so proration keeps
  charging new members the right fraction without anyone editing dates
  every January. Plain (non-prorate) membership products are left alone.
- **`/my/club`** - a member portal home with dues status, equipment
  currently out, and upcoming volunteer commitments; plus a card for it on
  the portal home whose counter is "things needing attention" (overdue
  loans). Add-ons add their own cards and counts through
  `_club_portal_values()` / `_club_attention_count()` and the
  `club_cards` / `club_card_membership` / `club_membership_details`
  template hooks.
- **Reporting** (Club > Reporting):
  - **Member Roster** - a list of members with membership status +
    renewal date and contact details; filter and group by any of those.
    **Print > Member Roster** gives a PDF of whatever's filtered/selected.
    Add-ons add columns (named `th_*` / `td_*` cells in the PDF).
  - **Event Statistics** - `report.club.event`, a per-event analysis
    (attendees, volunteers signed up vs slots needed, unfilled slots,
    understaffed roles) as graph / pivot / list, e.g. attendance by month.
  - **Volunteer Participation** - confirmed volunteer assignments across
    all events as a pivot (by member to see who turns out, by role to see
    what's hard to fill).
  - **Members Analysis** - OCA `membership`'s own membership/revenue report.

## Requirements

Odoo 19 Community. Everything is core or vendored at the repo root (the
four OCA `membership*` modules - see [`VENDORED.md`](../VENDORED.md)); no
extra Python packages, nothing extra on the addons path.

## Testing status

`tests/test_club_membership.py`:

- **TransactionCase**: the Annual Dues product is installed with prorate on
  and this-year dates; the Club menu tree exists; the New Year cron rolls
  an expired prorated product forward and leaves a plain membership product
  untouched; the Member Roster PDF renders with a member's name and email;
  `report.club.event` returns the right attendee / volunteer / shortfall /
  understaffed counts for an event; the reporting actions and menu exist.
- **HttpCase**: a portal member with an out loan and a confirmed future
  volunteer slot loads `/my/club` (200) and sees the equipment and the
  event;
  the "My Club" card shows on `/my`; and the compiled `web.assets_web.css`
  carries no SCSS error (guards the repo layout).

Green on a fresh install of the whole suite, and on its own without the
radio pack. Views / menus / the roster PDF aren't clicked through a browser
beyond the checks above.
