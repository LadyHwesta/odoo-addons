# My Day: Signup Pages

Installs itself when both My Day and Mailing List Signup Page are installed.

Adds **Signup pages** to My Day (last in the left column): every public
mailing list with a signup page, with two buttons:

- **Kiosk** opens the list's event kiosk in the same window, so in the
  installed app it fills the screen. People sign up one after another, and
  leaving the kiosk asks for your kiosk PIN. Without a PIN set, the button
  says where to set one (My Preferences › Signup Kiosk PIN), and the section
  reminds you.
- **QR** opens the page's QR code, to show someone or save.

Tapping a list opens it. The section shows for people who can see mailing
lists (Email Marketing), and like every My Day section it can be hidden,
moved or reordered in Preferences › My Day.

## Tests

3 tests: the section lists only lists with a page, with both buttons, and the
PIN reminder until a PIN is set; it's last in the left column; it's hidden
without Email Marketing.
