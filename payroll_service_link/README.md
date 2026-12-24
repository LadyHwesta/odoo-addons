# Payroll Service Link

Brings each payroll from an outside payroll service into the books.
**Invoicing/Accounting > Payroll > Import a Payroll**: choose the service, the pay
date and its CSV or Excel file, choose accounts the first time, and get one draft
journal entry. It doesn't calculate pay or taxes, and doesn't file anything.

- **File types**: a journal entry report (account, debit, credit), or a report with
  one row per person and a column per amount. Set on the payroll service.
- **Per-person reports**: each column can have a debit account, a credit account or
  both (employer taxes are an expense and a debt). Net pay is best credited to a
  payroll clearing account, which the bank withdrawal then empties.
- **Privacy**: only column or account totals are kept. The file is emptied once read.
- A file can't be imported twice, unless its entry was cancelled.
- Accountants and accounting administrators only, not people who only do invoicing.

`payroll_service_link_hours` installs itself with Timesheets: a CSV of everyone's
hours for a pay period, from timesheets or clock-ins (**Timesheets > Reporting**).
Overtime is left to the payroll service.

The readers are tested on made-up files. Try a real export from each service first.
