# Event Appearances

For performers, speakers and vendors who appear at events someone else
runs. Mark an event as an **Appearance** and it's listed on your website
alongside your own events, but nothing is sold or registered in Odoo.

## What an appearance shows

- **Hosted by**: the venue, promoter or organisation (a contact).
- **Getting in**: tickets sold by the host, registration with the host, a
  link for more information, or free entry. The event page's button
  ("Get tickets", "Register", "More info", or your own text) opens the
  host's page in a new tab; free entry just says so.
- **Marketing materials**: the host's flyers, posters and press images,
  shown under the description. Attaching them makes them public, so
  anyone viewing the page can open them. Use the event's cover image for
  the main flyer.
- **Badge**: shown on the event in the events list ("Performing" by
  default).

## Every event's page, from the event form

These apply to your own events too, not only appearances:

- A **Published on the website** switch under the event's name. Odoo's
  own Publish button hides itself whenever Visibility is Public, the
  default, which left only the website editor.
- A **Website Page** tab: subtitle, cover picture (stored as the page's
  cover, the same one the website editor sets) and the page's text.
- New events start with an empty page instead of Odoo's sample "Join us
  for this 24 hours Event" text. Upgrading to 19.0.1.2.0 clears that text
  from unpublished events that still have it word for word.
- The sidebar shows the host once: the Organizer block (titled "Hosted by"
  on an appearance), which the editor's Organizer switch hides. It's left
  out when the organizer and the location are the same contact (or the
  same company), since the Location block already shows them.

## What's switched off

For an appearance, `event_registrations_open` is always false, so Odoo's
own Register button, tickets and "Registrations Closed" notices don't
show, and the registration routes (`/registration/new`,
`/registration/confirm`) answer 404 even if posted directly. On the form,
only the Website Page, Appearance and Notes & Documents tabs show: Tickets,
Communication, Questions and any tab another module adds for running an
event (entertainment, logistics, volunteers, ...) are hidden, as are the
attendee and sales buttons (Go to Website stays), the registration limit and the badge and
ticket-instruction fields. Everything else about the event (dates, venue,
map, description, tags, website) works as usual.

## Built for

DJ EmBass (djembass.com), 2026-11-16: gigs she's hired for were going
through the normal event system, which wanted to sell tickets.

## Testing

`tests/test_appearance.py`: registrations closed only for appearances, the
event page links to the host with no "closed" notice, the flyer shows,
the events list shows the badge, direct registration posts are refused,
materials become public, the host becomes the organizer, link rules, no
sample text, the cover picture from the form, the host shown once and
following the Organizer switch, and left out when it's the location. 11
tests.

## License

LGPL-3.
