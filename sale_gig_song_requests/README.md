# Gig Song Requests

Song requests from guests, and must-play and do-not-play lists from the
client. Needs **Gig Bookings** (`sale_gig_booking`).

## Guests

- Every gig has a private link, `https://<your website>/gig/<code>/songs`.
  It uses the website of the gig's company, so a DJ brand on its own website
  gets its own address. The **Music** tab on the gig shows the link and
  **Print Song Card** prints a page with its QR code for the tables.
- Guests give a song, an artist and their name (optional). Requests are taken
  from the moment the gig is booked until it ends. Untick **Take Song
  Requests** to switch them off for one gig.
- Protection: Turnstile or reCAPTCHA if the website uses them, a hidden field
  only bots fill in, at most 5 requests per phone in 10 minutes, and 500 per
  gig.
- **Sales > Orders > Song Requests** shows today's requests not played yet,
  with Played, Skip and Undo. A request for a song on the do-not-play list is
  shown in red.

## The client

Your client's event in the customer portal has a **Music** tab:

- **Guest requests**: once the gig is booked, the link to send to guests, its
  QR code and a card to print for the tables. Below it, every request, with
  **Approve**, **No thanks** and **Undo** until the gig ends. They can also
  approve everything in advance; songs on their do-not-play list still wait
  for an answer. You see what they said under **Client Says**, and songs they
  turned down are left out of Songs to Get. No email is sent per request: a
  count shows on the tab.
- **Must play** (with the moment, e.g. First dance) and **Do not play** lists,
  which they can change until the gig starts. You can also edit both on the
  gig's Music tab.

## Getting the tracks

**Sales > Orders > Songs to Get** lists the must-play songs and guest
requests for upcoming gigs that you don't have yet, grouped by gig. Mark each
**Got it**, or **Can't get** with a note saying why (for example "only a live
version exists"). The client sees that note on their must-play list, so they
can choose another song. **Undo** puts a song back on the list.

**Find it** (on Songs to Get and the gig's Music tab) shows a button per music
store. Each opens that store's own search page with the artist and song
filled in, in your browser, so your account and cart are there. Fix a
misspelled title first and the links follow. Note where you got it, then Got
It. Edit the stores in **Sales > Configuration > Music Stores**: add one by
searching on its site, copying the address and putting `{song}` where the
search words are; **Try** opens it. (Stores don't offer their search to other
software, and most block it, so results can't be listed inside Odoo.)

Once the gig has an event, the **Music** tab is on the event instead (same
lists, so the client's portal page doesn't change).

## Gig Sheet

The song request card prints as the last page of the gig's **Gig Sheet**
(when song requests are on for that gig). The song lists themselves aren't
printed: work from them online.
