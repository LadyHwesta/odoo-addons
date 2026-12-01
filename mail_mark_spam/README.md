# Mark as Spam

Odoo turns every email that reaches an alias into a lead or a ticket, spam
included, and has no way to say "this is spam". This module adds one.

**Mark as Spam** (Action menu of a lead, a Helpdesk ticket, or any record type
you choose; works on a selection in the list too):

1. **The email goes to Spam.** The email that created the record is moved
   from the Inbox of the mailbox Odoo fetched it from to that mailbox's Spam
   folder. Mail servers that learn from what people move (SpamAssassin or
   Rspamd with IMAP-move learning, Gmail, Outlook.com and most hosted mail)
   learn from it, just as if someone had dragged it to Spam in their mail app.
2. **The sender is blocked.** New mail from that exact address is dropped
   before it becomes anything in Odoo. Whole domains are never blocked
   (Gmail and the like are shared by millions).
3. **The record is put away.** A lead is marked Lost, reason Spam; anything
   else that can be archived is archived.

**Not Spam** undoes exactly that: the email goes back to the Inbox (so the
filter learns it wasn't spam), the sender is welcome again, and the record is
restored.

Each one is noted on the record, and listed in **Settings › Technical › Email ›
Spam Reports**.

## What it never does

Teaching a spam filter with your own words would put your own mail in your
customers' Spam folders. So the email is **left where it is** (only Odoo
changes) when:

- it came from **your own addresses**: any address at your alias domain, the
  companies' and incoming mail servers' own addresses, and internal users.
  These are never blocked either;
- it **replies to one of your own emails** (its In-Reply-To or References
  name an email Odoo sent), since it quotes your wording;
- there's **no email behind it** (a website form, for example).

An email that's no longer in the Inbox, a POP mailbox (POP deletes what it
fetches) or a mail server that can't be reached never stops the click; the
note says what happened.

## Set it up

- **Settings › General Settings › Emails › Mark as Spam**: the record types
  that get the buttons. Leads and Helpdesk tickets (OCA `helpdesk_mgmt`) get
  them when this module is installed, if those apps are there.
- Incoming mail must come in through an **IMAP** incoming mail server
  (Settings › Technical › Email › Incoming Mail Servers). Emails fetched
  before this module was installed are looked for in every IMAP mailbox.
- **Blocked Senders** (Settings › Technical › Email): add or remove addresses
  by hand.

### For mail server operators

If your mail server blocks sending IPs on spam reports, make sure your own
servers can never be blocked (an allow list): Mark as Spam only moves mail
that came in from outside, but a forward from one of your own servers would
carry your server's address.

## Tests

10 tests: the fetch remembers the mailbox; Mark as Spam moves the email,
blocks the sender and marks the lead Lost; a blocked sender's next email is
dropped; Not Spam puts it all back (and it can be marked again); a reply to
your own email isn't moved; your own mail is never moved or blocked; a
web-form lead changes only in Odoo; an unreachable mailbox never fails the
click; Settings add and remove the buttons; the Spam folder is found on
servers with and without folder flags, and on Gmail.
