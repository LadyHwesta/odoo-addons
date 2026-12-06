# -*- coding: utf-8 -*-
{
    'name': 'Invoices to Every Invoicing Contact',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': "Every invoice email goes to all of the customer's Invoicing contacts, and "
               "invoices the system makes are emailed automatically",
    'description': """
Invoices to Every Invoicing Contact
===================================

* **Every Invoicing contact gets every invoice.** When an invoice is emailed,
  by hand or automatically, it goes to the customer and to every contact of
  the customer's company whose type is **Invoice** (with an email),
  e.g. an accounts payable mailbox and the owner.
* **Invoices the system makes are emailed automatically:** renewals from
  contracts, charges made from the portal, and anything else created by an
  automated job or by a customer in the portal is emailed once it's posted
  (checked every hour). Invoices your staff create are left for staff to
  send. Nothing posted before this module was installed is sent.
  Turn it off in Settings > Accounting > Customer Invoices.
* If an invoice has nobody to send to, its customer-side followers get it;
  if there's still nobody, it's skipped (and noted on the invoice) instead of
  being tried again every hour.

Checked OCA first: account_invoice_auto_send_by_email does the automatic part
for every invoice but needs the job queue (queue_job).
""",
    'author': 'Meskis Works',
    'website': 'https://github.com/LadyHwesta/odoo-addons',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'data/ir_cron.xml',
        'views/res_config_settings_views.xml',
    ],
    'post_init_hook': '_post_init_hook',
    'installable': True,
}
