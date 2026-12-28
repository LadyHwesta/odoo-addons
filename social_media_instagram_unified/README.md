# Social Media Instagram: Unified Login

New Meta apps no longer offer "Instagram API with Instagram Login", which
`social_media_instagram` was written for. They offer Unified login instead: people
sign in with Instagram or Facebook and pick a business portfolio, and everything goes
through `graph.facebook.com`. This adds that sign-in. Accounts already connected the
old way keep working.

## The Meta app

1. **Use cases > Manage messaging & content on Instagram > Customize > API setup with
   Unified login > Configure your app**: create a configuration with
   `instagram_basic`, `instagram_manage_messages`, `instagram_content_publish` and
   `instagram_manage_comments` (and `instagram_manage_insights` for statistics).
2. Choose a token that **never** expires. Meta only renews one that does with an extra
   permission, so the account would have to be connected again every 60 days.
3. Redirect URL: `https://<your Odoo>/social_instagram/callback`.
4. The Instagram account must be a Business or Creator one, in a business portfolio.

In Odoo, Social Media > Configuration > Social Medias > Instagram > Associate account:
the App ID and App Secret from **App settings > Basic** (not the Instagram ones), and
the Configuration ID from the Login URL.
