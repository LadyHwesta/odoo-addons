# Gig Bookings

For DJs, bands and other performers who get booked for events. Built for
DJ EmBass (djembass.com), 2026-11-16.

## The flow

1. **Request**: the **Book a Date** page (`/book`) is an ordinary Odoo
   website form (so Turnstile/reCAPTCHA protect it like any other) that
   creates a lead, named after the gig
   ("Booking request: Wedding 2027-02-14 Robin"). Times are offered in
   half hours; an end time earlier than the start means after midnight.
2. **Quote**: New Quotation from the lead starts with its gig details
   (Gig tab). Packages and add-ons are ordinary products and quote
   templates.
3. **Book**: Odoo's own **Online Signature** and **Online Payment** with
   a prepayment (deposit) percentage, set in Sales settings or per quote
   template. Paying the deposit confirms the order: the date is booked.
4. **Balance**: a daily job adds a to-do "Invoice the balance" to each
   booked gig coming up within *Invoice Balance Before* days (default 14),
   once. Each quote starts with the setting and can change it for its own
   gig (**Terms for This Gig** on the Gig tab).
5. **Promote It** (on a booked gig): creates a draft Appearance
   (`website_event_appearance`) for public gigs, filled in: "Act at
   Venue" as its name, the venue as its location (the client when the
   client is the venue, else a contact of that name, made from the gig's
   venue address the first time), and, when `website_press_kit` is
   installed, the press kit's tagline, bio and first photo as subtitle,
   page text and cover. Then add the host's link and flyer and publish.

## Which sales team

Requests go to a team in the website's own company: the website's lead
team (set on a form in the website editor) if it belongs to that company,
otherwise its shop orders team (Website settings, eCommerce, Orders
Assignment), otherwise the company's first sales team. Found live on
djembass.com: the website belongs to the DJ Em Bass company while the
default lead team belonged to Meskis Works, and Odoo refused every
request.

## Never booked twice

Gig times are stored in UTC from the date, the start/end hours and the
company's **Gig Time Zone**. Anything closer than **Gap Between Gigs**
(default 2 hours: setup, travel, pack-down) to another booked gig or any
event (your own or an appearance) is listed on the lead and the quote.
A person confirming a clashing quote is stopped; **Confirm Anyway**
overrides. A deposit paid online still books it (the customer has paid),
with a chatter warning and a "Double booking" to-do. **Sales → Orders →
Booked Dates** shows every booked gig and event in one calendar.

Settings: Sales → Settings → Gig Bookings.

## Testing

`tests/test_gig_booking.py`: time zone and past-midnight times; clashes
with gigs, events and appearances; the confirm stop and Confirm Anyway;
deposit confirmation with a warning; quote defaults from the lead; the
website form creating a lead; the /book page; Promote It; the balance
to-do once; the Booked Dates calendar, the team for a website in another company. 13 tests. The form was also filled
and submitted in a real browser.

## License

LGPL-3.

## Timeline and Gig Sheet

The **Gig** tab holds the **load-in time**, the **on-site contact** and
**load-in notes** (parking, entrance, stairs, power, curfew). The
**Timeline** tab lists the moments of the event (18:00 Grand entrance,
18:15 First dance...); times up to the end of a gig that runs past midnight
sort after midnight. The client can add to the timeline from the **Timeline** tab
of their event in the customer portal until the gig starts: they pick a time
from the event's hours, every 15 minutes, or type any time (7:10 PM, 7pm, 19:10).

**Importing a planner's timeline:** on the same tab the client uploads an
Excel (.xlsx) or CSV file, or pastes it from any program. The columns can have
any order and the usual names (Time, Start, Activity, Event, Notes, Song...),
or no headings at all. They see what was read, fix or untick rows, and confirm
before anything is added. Ticking Replace swaps out what the client added
before; moments you added yourself stay. The file isn't kept.

## Your Events, for the client

The customer portal has **Your Events**: every gig the client has with you,
coming up and past. Each event has the same heading (what, where, when,
booked or not) and tabs on every page: **Overview** with what's done and what
still needs doing, **Timeline**, and the **Quote** (**Order & payments** once
booked). Gig Song Requests adds **Music**.

The link in your quote email opens the same pages without signing in. Someone
using it can press **Email me a sign-in link** on the Overview: the email goes
only to the address on the client's own contact, and they then find all their
events by signing in.

**Print > Gig Sheet** puts everything on paper: the booking (reference,
status, total, who booked it), times, venue, every contact, what was booked,
the timeline and the load-in notes. Gig Gear Checklist (`sale_gig_gear`)
adds the gear checklist, and Gig Song Requests (`sale_gig_song_requests`)
adds the song request card as the last page.

## Running the gig from its event

Once a gig is booked, it can have an event, and everything for the day is
there: the **Gig** (load-in, contact, notes), **Timeline**, **Gear** and
**Music** tabs, the Gig Sheet, and a **Booking** button back to the order.

- **Create Event** (on a booked gig) makes a **private** event, "Wedding: Maya
  & Jordan". It can't be published by accident. Cancelling the gig cancels it,
  so it doesn't block the date.
- **Promote It** makes a public appearance, or turns the private event into
  one: it gets a public name and the press kit's text, and keeps what you typed.

The gig keeps the information and the event shows it (related fields), so
the order, the client's portal and the event always agree. The order shows
those tabs until there's an event, then hides them, but only from people who
can edit events. Without sales access, the event shows no booking.

The date and times are part of what the client agreed to, so they're changed
on the order. The event follows, unless it has times of its own (a festival
you play one night of); times that don't fit the event are flagged.

## Hourly packages and booking to-dos

A product's **Gigs** tab:

- **Bill the Gig's Hours**: on a gig's quote, the quantity is the gig's
  length (start to end, to the quarter hour), and never below the
  gig's **Minimum Hours** (from Settings > Sales > Gig Bookings, changeable
  per quote under Terms for This Gig on the Gig tab). It follows the gig's
  times while the quote is a draft or sent; once booked, the hours stay as
  agreed. Quote templates use it too.
- **To-do When Booked**: when a gig with this product is booked, the
  salesperson gets this to-do (first line: title; the rest: notes). For
  example: get the venue's equipment list and research it.
