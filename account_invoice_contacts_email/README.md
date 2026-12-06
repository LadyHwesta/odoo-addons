# Invoices to Every Invoicing Contact

- **Recipients:** `account.move.send._get_default_mail_partner_ids` adds every
  contact of the customer's company whose type is **Invoice** and who has an
  email, so the Send wizard and automatic sending both include them. If
  nobody on the list has an email, the invoice's followers from the customer's
  company are used.
- **Automatic emailing** (`ir_cron_email_system_invoices`, hourly, 50 a run):
  posted customer invoices and credit notes that haven't been sent, created
  after install (`account_invoice_contacts_email.since`, set by the install
  hook) by the system user, OdooBot, the public user or a portal user, so
  contract renewals, portal purchases and changes, and invoices made by
  automated jobs. Invoices staff create stay with staff. A customer whose
  Invoice Sending method isn't email is skipped, and so is an invoice with
  nobody to send to (`auto_email_skipped`, noted on the invoice), so the
  cron doesn't retry it every hour. Each invoice is sent in its own company.
- **Setting:** Settings › Accounting › Customer Invoices › Email System
  Invoices Automatically (`account_invoice_contacts_email.auto_send`, on by
  default).

OCA's `account_invoice_auto_send_by_email` sends every unsent invoice through
`queue_job`, which our servers don't run, and doesn't add Invoicing contacts.

Built 2026-12-05 at her request: anyone listed as an Invoicing contact gets
every invoice the system generates (first case: the texting registration fee
invoice, now addressed to the customer company).
