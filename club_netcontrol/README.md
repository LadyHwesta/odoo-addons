# NetControl for Clubs

Members sign in to [NetControl Online](https://github.com/LadyHwesta/netcontrol-online)
with the account they already have in the club's Odoo. A portal account is enough.

## Set it up

1. **Settings > Amateur Radio Club > NetControl Online**: enter the address of
   your NetControl site and save. A connection key appears.
2. In NetControl, as an admin of your organization: **Admin > Organization >
   Club Sign-In (Odoo)**. Enter this Odoo's address and the key.

The NetControl sign-in page now offers the club sign-in, and **My Club** in the
member portal gets an **Open NetControl** button.

Members need a **call sign** on their contact, since NetControl goes by call sign.

## What happens to people

- **Current members** (paid, free or invoiced) get in right away, unless the
  club chose to approve everyone by hand in NetControl.
- **Anyone else** with an account here waits for a NetControl admin.
- **Someone who already has a NetControl account** enters its password once.
- **NetControl system admins** always use their NetControl password.
- A lapsed membership doesn't remove anyone from NetControl; its admins do that.

## What is shared

Name, sign-in email, call sign, and whether they're a current member. Never
the password. The browser only carries a one-time code that lasts a minute;
the rest goes directly between the two servers, using the connection key.
