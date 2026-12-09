# Mailing List Signup Page: CRM Leads

Installs itself when both CRM and Mailing List Signup Page are installed.

On a mailing list's form, under **Signup Page**, tick **Create a Lead**: from
then on everyone who signs up on that list's page or its kiosk is added to the
list **and** becomes a CRM lead, to follow up. Choose the **Lead Sales Team**,
a **Lead Salesperson** (empty: the team's own assignment decides; never
whoever is holding the kiosk) and **Lead Tags** (for example "Met at an
event").

The lead's notes say which list and whether it came from the page or the
kiosk. Someone who already has an open lead gets a note on it instead of a
second lead. A lead that can't be made never undoes the signup itself.

## Tests

5 tests: a signup becomes a lead with the list's team and tags and still joins
the list; the kiosk makes leads too without making its holder the
salesperson; a second signup notes the open lead; the chosen salesperson gets
the lead; no lead when the list doesn't ask for one.
