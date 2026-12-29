# Fediverse for the Share button

Adds the Fediverse to the Share button (`social_media_share`), posting from an
address on your own website, like `@events@example.com`, through our `activitypub`
add-on. There's no outside account and no key.

- **Connect:** Social Media > Configuration > Social Media > Fediverse. Choose an
  address or make one. Its username is fixed after the first post. Needs the
  Fediverse Manager permission, because the address speaks for the website.
- **No double posts.** When the website already federates a blog post or event by
  itself from the same address, the announcement is left out. Reminders still go.
- **Replies** go to the post's own chatter in Odoo. Likes and boosts are counted
  when the figures are refreshed.
- **Deleting** the post in Odoo asks every server that got it to delete it too.
- Someone opening the post's address in a browser gets the page it's about.

A new address has no followers, and posts reach only people who already follow it.
The website needs its domain filled in, on HTTPS, and has to be reachable from the
internet. Mentions (`@someone@server`) go out as plain text.
