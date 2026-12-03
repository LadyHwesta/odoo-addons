# Payment Failed Notice

When an Apple Pay or Google Pay payment is declined at checkout, Odoo closes
the payment sheet and the page shows nothing, so the customer can't tell
whether they paid. This module tells them.

- **Right where they clicked.** After an express payment (Apple Pay, Google
  Pay) starts, the page checks for the result for a minute. If the payment
  fails, the reason appears above the payment buttons: "Your payment didn't go
  through", the provider's reason (for example "Your card was declined."), and
  what to do next (they haven't been charged; try another card or payment
  method, or contact you).
- **On the payment page.** Back on /shop/payment, the order's last payment is
  explained the same way when it failed in the last 24 hours. A newer attempt
  hides it.

Card payments typed into the payment form already show Odoo's own error
dialog, and payments that redirect to a bank page already show the reason on
the confirmation page; this covers the one path that showed nothing.

## Set it up

Nothing to set up. The payment provider must tell Odoo about failed payments:
for Stripe, that's the webhook (Odoo marks the payment failed from
`payment_intent.payment_failed`).

## Tests

6 tests: no payment, a declined payment explained, a newer attempt hides it,
old failures aren't news, no reason given, and the shop's scripts still load
in a browser with the patch.
