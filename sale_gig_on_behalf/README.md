# Gigs on Behalf of an Organization

For the gig where you run a whole event for someone else: their tickets,
their money, your fee. Built for DJ EmBass, 2026-12-27.

## The flow

1. **Quote** the gig as usual (`sale_gig_booking`). Your fee is the quote:
   an **Event Management** line for a flat fee. On the Gig tab, tick **Run on
   Their Behalf**. The gig gets a **Settlement** (button at the top).
2. **Confirm**, then **Create Their Event**: a draft event in their name. Add
   tickets and publish. Tickets sold from then on are held for them.
3. **Costs**: *Add a Bill Paid for Them* on the settlement, or pick **Paid for
   Gig** on any vendor bill. The bill comes out of their money.
4. **Other money** (a check, a donation, a sponsor): the Money Received tab,
   then Record.
5. **Pay an Advance** if they need some of it early.
6. **Settle Up** after the event: invoices your fee, takes it out of their
   money, and drafts the payout bill, due *Pay Out Within* days after the event.
   Check it, post it, pay it. If they owe you, it drafts an invoice instead.

A late refund or bill shows a warning on a settled gig: **Reopen** and settle
again. Draft payouts are cancelled, posted ones count as paid out, and only
the difference in fees is invoiced.

If **they sell the tickets**, choose that on the settlement: ticket sales stay
out of it, and Settle Up only invoices your fee (type in the sales they
report for a share of sales).

## In the books

One liability account, **Held for Organizations**, made the first time it's
needed (Settings > Sales). Every journal item on it carries its settlement.

| What | Debit | Credit |
|---|---|---|
| Ticket sold | receivable, then bank | Held |
| Money received by hand | outstanding receipts or cash | Held |
| Bill paid for them | Held | payable |
| Your fee (Settle Up) | Held | receivable (pays the gig's invoice) |
| Payout | Held | payable |

Once the payout is posted, their balance is zero. Settle Up compares the sales
with that account first and stops if they differ, so a changed entry is found
before money goes out. Sales tax on tickets stays yours to send in; it isn't
part of what they're owed.

An event already sold as your own can't be switched over.

## Who sees what

The organization sees live totals on its order in the customer portal and can
download the statement: tickets by type, costs, fee, what's owed. Never who
bought. Salespeople see settlements; only people with invoicing access can
record money or settle.

## Settings (Sales > Settings > Gigs on Behalf of an Organization)

Fee out of the payout or invoiced, share of sales, passing on card fees,
payout days, the held account. New gigs start with them; each can change them.

Door sales are in `sale_gig_on_behalf_pos`, performers and staff in
`sale_gig_on_behalf_payout`; both install themselves when they apply.
