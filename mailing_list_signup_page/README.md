# Mailing List Signup Page

A simple, phone-friendly signup page for a mailing list, for example
`yoursite.com/join/news`, with a QR code and a printable table sign.
Made for meeting people in person: hand someone your business card with the
QR code on it, put the sign on your table at a mixer, or let people type
their address straight into your own phone in kiosk mode.

## Set it up

1. **Email Marketing → Mailing Lists**, open the list.
2. Tick **Show In Preferences** (the list must be public).
3. Under **Signup Page**, fill in:
   - **Signup Page Address**: the last part of the address, such as `news`
     (lowercase letters, digits and hyphens). The page is then at `/join/news`.
   - **Signup Page Title**: defaults to "Nice to meet you!".
   - **Signup Page Introduction**: a sentence or two about what people will get.
4. The form then shows the page's full address and a **Download the QR code**
   link (a PNG to put on business cards or flyers).

If the list has a **Welcome Email** (Mailing List Welcome), everyone who signs
up on the page gets it, once per address.

## At an event

- **A table sign:** on the mailing list, the ⚙ menu next to its name has **Signup Sign** under Print. It gives a PDF
  with the title, a large QR code and the address to type.
- **Kiosk mode:** press **Open the Kiosk** on the mailing list (or **Kiosk**
  on My Day, with My Day: Signup Pages), on your own phone or tablet. It's at
  `/odoo/signup-kiosk/<address>`, for example `/odoo/signup-kiosk/news`:
  inside the installed Odoo app's own pages, so the app keeps it full screen
  instead of opening a browser view with its own close and share buttons. Each person enters
  their name and email and gets a "Thank you!", and after a few seconds the
  page is ready for the next person. In kiosk mode:
  - each signup is forgotten as soon as it's done, so the next person sees an
    empty form, not "already subscribed";
  - the browser isn't asked to remember or suggest earlier addresses;
  - the site's header and footer are hidden, and so is the "back to your Odoo
    apps" button signed-in people get, so nobody wanders off;
  - the back button or gesture stays on the kiosk page.
- **Leaving the kiosk:** the small lock in the bottom corner asks for **your
  kiosk PIN** (4 to 8 digits, set in My Preferences › Signup Kiosk PIN; only
  its hash is kept). It's checked on the server; after 5 wrong tries it
  pauses for 5 minutes. The right PIN takes you back to Odoo. Someone who
  isn't signed in has nothing to leave to, so they get no lock.
- **Locking the phone itself:** a web page can't stop someone from swiping
  home or switching apps. For that, use the phone's own lock to one app:
  **Guided Access** on iPhone and iPad (Settings › Accessibility › Guided
  Access; then triple-click the side button in the kiosk, with its own
  passcode), or **App pinning** on Android (Settings › Security › App
  pinning).
- The old kiosk addresses, `/join/news?kiosk=1` and `/join/news/kiosk`, still
  work: they move to the new one.

## How it behaves

- **Bot protection:** the form uses whichever protection your site has for
  Odoo's forms (Cloudflare Turnstile or Google reCAPTCHA), plus a hidden field
  that only bots fill in.
- **Signing up twice** is harmless: one subscription, one welcome email.
- **Someone who had unsubscribed** and signs up again is put back on the list
  (their own choice, made on the page).
- The page isn't listed in the sitemap.

## Tests

17 tests: the address rules, the page and its QR code, a signup with its one
welcome email, kiosk mode forgetting each person, the old kiosk address, a
mistyped address, the bot trap, the printed sign, and leaving the kiosk: PIN
rules and hashing, people setting their own PIN, no way out for visitors, the
right and wrong PIN, the pause after too many tries, and the kiosk button
needing a PIN.
