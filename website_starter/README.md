# Website Starter

A new website in one screen: **Website › Configuration › Website Setup**.

- **Your Business:** name, phone, email and address are the company's own
  fields (edit them here or on the company); **Opening Hours** is a working
  schedule shown as the site's hours (lunch breaks left out, days with the
  same hours grouped); **Tagline** is one line under the name.
- **Look:** logo, favicon, a palette (Sage, Lavender, Clay, Ocean, Ink, or
  your own two colours) and a font pair (from the fonts the editor offers).
  Written with `website.assets.make_scss_customization`, the same files the
  website editor writes, so the editor can fine-tune everything afterwards.
- **Set Up My Website** applies the look, builds the pages and rebuilds the
  menu. Each step also has its own button.

## Live company facts

The footer (`website_starter.footer_starter`), Contact Us, the header phone
and email, the brand name (shown while there's no logo), the copyright line
and the header button are rendered from the company record every time, so
backend changes show on the website at once. Odoo's own versions of these
ship with placeholder text ("+1 555-555-5556", "info@yourcompany.example.com",
"My Website", "Company name").

Editable areas are separate `oe_structure` blocks with ids: the website editor
saves each into its own extension view, so editing them never freezes the
live parts.

## Pages are never overwritten once edited

Build Pages writes this website's own copy of each page with `arch_updated`
set (so Odoo module updates never reset it) and keeps a hash of what it wrote
(`ir.ui.view.starter_arch_hash`). A page whose arch no longer matches the
hash was changed in the editor and is left alone; the notification lists it.

## Menu

Rebuild Menu manages the top menu items it made (`website.menu.starter_key`)
plus Odoo's install-time defaults (`/`, `/contactus`, `/blog`, `/slides`,
`/event`, `/shop`). Blog, Courses and Events only appear when there's
something public to show. Items anyone else added are never touched.

## For suites

Override on `website`: `_starter_cta()` (header and home button),
`_starter_pages()`, `_starter_menu_entries()`, `_starter_hidden_blogs()`; add
home page sections by inheriting `website_starter.home_sections`. See
`practice_website` in practitioner-addons.

## Configurator off

Odoo's website configurator fetches text, images and themes from odoo.com.
It's marked done on every website (at install and on create), and "New
website" opens Website Setup instead.

Built 2026-12-05 at her request: one shared starter for every suite, company
facts live, Practitioner Suite first.
