# Share on Social Media

A **Share** button on blog posts (`social_media_share_blog`) and events
(`social_media_share_event`), on top of OCA's `social_media_base`. It's on their
form, and in the website's top bar next to the Published slider.

- Suggests a post for each account: title, date and place, summary, link and
  picture, cut to fit each platform. Every post can be reworded first.
- Posts now or later. Events can also have reminders a week before (10 AM) and
  on the day (9 AM, or two hours before an early start), in the event's time zone.
- Suggests the accounts of the record's own company. Set an account's company
  under Social Media > Configuration > Accounts.
- Nothing is posted by itself: only what someone looked over and pressed Share on.

**Scheduled posts follow the record.** If the date, name or place changes, they
move and are reworded. One that was worded by hand goes on hold instead, with a
note to its author. If the event is cancelled, unpublished, made non-public or
deleted, they are cancelled. It's checked once more as each post goes out.

**Counting what it brings.** Choose or type a campaign in the Share window, and the
links in those posts are tracked, one per account, under the address of the website
they lead to. The clicks are on the campaign (Social Media > Campaigns). Instagram
captions have no links to count. Previews made by other servers don't count.

**Statistics** charts what each account gained per day: likes, comments, shares,
clicks and new followers. The networks only give running totals, so the nightly job
files the difference since its last count. The first count puts what a post already
had on the day it was published. Views are only there if the network's add-on reads them.

Administrators have the app; give others *User: Own Accounts* in Settings > Users.

Private gigs can't be shared: they can't be published.

## Connecting real accounts

The steps are in the app, for whoever connects the accounts: **Social Media >
Configuration > Setup Guide**, or `/social-media/guide`. Each connect window links to
its own page and shows the redirect address to give Meta. The pages are in
`views/guide.xml`; networks that aren't installed are left out.

An account connected through Facebook or Instagram is saved under the company chosen in
that window, not the person's default one.

Facebook and Instagram fetch pictures from this Odoo, so it has to be reachable from the
internet, and `web.base.url` has to be the address people sign in at.

## Adding a kind of record

Inherit `social.share.mixin` next to the model and answer its `_social_share_*`
hooks; see `social_media_share_event`.
