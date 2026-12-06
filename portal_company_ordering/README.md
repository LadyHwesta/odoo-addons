# Portal: Who Can Order for a Company

Everyone at a customer company sees the company's orders, invoices and
services in the portal; only contacts ticked **Can Order and Change
Services** can order or change things.

- **Fields** (contact form › Sales & Purchase › Portal, on a company's contacts):
  `portal_can_order` and `portal_company_admin` (administrators can always
  order and manage the others).
- **My Team** (`/my/team`, portal card for administrators): ticks for each of
  the company's portal contacts. An administrator can't untick themselves,
  and can't take ordering away from another administrator without removing
  that tick first.
- **Nobody is locked out:** until anyone at a company is ticked, every contact
  can order. When an order for one of the company's contacts is confirmed
  (`sale.order.action_confirm`, also from a payment webhook), that contact
  becomes the administrator.
- **Enforced on the server:** `/shop/checkout` and `/shop/payment` redirect to
  the cart with a notice; paying a cart or a quote (`_check_cart_is_ready_to_be_paid`,
  `/my/orders/<id>/transaction`) and signing a quote (`/my/orders/<id>/accept`)
  are refused. Other modules call `res.users._portal_can_order()` before their
  own portal changes (meskis-reseller-addons does, for hosting, domains, phone
  numbers, support plans and texting registration).
- Individuals (no company), the company record itself, public visitors and
  staff are never limited. Paying an invoice is not limited.

No OCA module does this (checked 2026-12-05: the closest,
`portal_sale_personal_data_only`, narrows what each contact sees instead).

Built 2026-12-05 at her request, with company-level contracts in the
reseller repo.
