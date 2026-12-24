# Debranding Bundle

One install for OCA's debranding (OCA/server-brand, 19.0), so customers never
mistake the provider of their Odoo for Odoo S.A.:

- `disable_odoo_online`: no Odoo online account and publisher links
- `remove_odoo_enterprise`: no Enterprise upsells in Settings
- `mail_debranding`: no "Powered by Odoo" in sent emails
- `portal_debranding`: none in the customer portal

Its own addition: the background account Odoo calls **OdooBot** (it signs
system messages in Discuss and the chatter) becomes **"<Company> Bot"**, with
the company's catch-all address (from its mail domain) as its email and a
plain initial instead of Odoo's bot picture. Only Odoo's own values are
replaced, so a name, email or picture set by hand stays. A name or email
this module set follows the company: renaming the company or adding its
mail domain later updates the bot too. To choose a different name, edit
the bot's contact (Contacts, filter Archived) - it's then left alone.

The **periodic digest email** (from core's `digest`) loses its "download the
Odoo app" banner (`views/digest_templates.xml`), and the default digest's
stock name "Your Odoo Periodic Digest", which is the email's title, becomes
"Your Periodic Digest" (on install and in the 19.0.1.2.0 migration; a name
someone chose is left alone). Its Odoo tips are replaced by
`digest_course_tips` (lessons from the company's own courses).

**Links to video calls and chats** show the company when they're texted:
"Video call with <Company>" and its logo, instead of the title "Odoo" and
Odoo's icon (`controllers/link_preview.py`). With several websites, it's the
company of the website whose address the link uses. The meeting's own name is
left out on purpose. Phones don't show SVG pictures, so the logo is placed on
a PNG card; if it's an SVG or none is chosen, the card has the company's name.
To pick the picture, use **Settings > Companies > Link Preview** (1200 x 630).
Phones keep previews, so a link that was already sent may show the old one.

Companion modules install themselves whenever their app is installed, now
or later:

- `debranding_bundle_sale`: brings `sale_portal_debranding` (quotes and orders in the portal)
- `debranding_bundle_website`: brings `website_debranding` (the website's "Powered by Odoo")
- `debranding_bundle_account`: with OCA's financial reports and bank statement
  import, plain labels instead of "OCA accounting reports" and "Import (OCA)"
  (now "Financial Reports" and "Import File")

Needs OCA/server-brand on the addons path. Managed Odoo installs it on every
instance.
