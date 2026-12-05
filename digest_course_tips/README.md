# Digest Tips from Your Courses

Odoo's periodic digest email ends with a tip. The stock tips are about
features a company may not use and link to odoo.com. With this module the
tip comes from the company's own system:

1. **Tips the company writes** (Settings › Technical › Digest Tips, any tip
   without an XML id) come first, each once per person as in core.
2. **Then a lesson from the reader's own training**: a published article
   lesson from a published eLearning course they're a member of. The email
   shows "From your training: <course>", the lesson title, its opening
   lines (about 280 characters) and a **Read the lesson** button. Lessons
   go in course order, each once per person (`res.users.digest_tip_slide_ids`);
   after the last one it starts again.
3. **Odoo's stock tips** (the ones modules ship, which have an XML id) are
   left out.

A preview (`consumed=False`) doesn't use up a lesson. A person in no course
gets no tip.

The "download the Odoo app" banner and the "Your Odoo Periodic Digest" name
are handled by `debranding_bundle`.

Built 2026-12-05 at her request: tips from the customer's own system are
more relevant. Every Managed Odoo database installs it (catalog app
"Digest Tips from Your Courses", always installed).
