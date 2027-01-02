# Shared Meta App, Views and Comments

**Shared Meta app.** Whoever runs your Odoo can share one Meta app with it. They give you an address and a key for
**Settings, Social Media**. Connecting Facebook or Instagram is then only a matter of signing in, and the guide gets
shorter too. Without them nothing changes: you use a Meta app of your own. You can also do both, with
**Use My Own Meta App** in the connect window. The address has to speak the small protocol of `meskis_meta_connect`.

**Views.** Every night, along with the likes and comments, Odoo asks how often each recent Facebook and Instagram post
was seen, and adds that to Statistics. Facebook only tells an app with the `read_insights` permission. With your own
app, add it there and tick **Count Views Too** when you connect. If Meta refuses, everything else goes on as before.

**Comments.** Facebook and Instagram posts have a **Comments** button, on the dashboard and on the post itself. It shows
the comments, with answers under them, and lets you answer, comment or delete. They're fetched from Meta each time and
never saved in Odoo. Someone who wrote the post but isn't responsible for the account can read them, not answer.
