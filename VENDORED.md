# Vendored OCA modules

Eighteen modules in this repo come from the **Odoo Community Association**, not from us:
`membership/`, `website_membership/`, `membership_prorate/`, `membership_withdrawal/`,
`contract/`, `contract_sale/`, `base_technical_features/`, `voip_oca/`, `auditlog/`,
`resource_booking/`, `web_calendar_slot_duration/`, `commission_oca/`,
`account_commission_oca/`, `l10n_us_form_1099/`, `helpdesk_mgmt_timesheet_sale/`,
`social_media_base/`, `social_media_facebook/`, `social_media_instagram/`.
The membership four are vendored because the club suite (`club_membership` and
friends) depends on them and Odoo 19 dropped the core Membership app while OCA's
proration / withdrawal add-ons aren't on a 19.0 channel yet. `contract` and
`contract_sale` are vendored because Odoo CE has no recurring-billing app at all
(`sale_subscription` is Enterprise-only) - they back the HestiaCP hosting-billing
build (`hestiacp_hosting`). `base_technical_features` is vendored because editing
things like email templates or automated actions otherwise requires turning on
developer mode every time - see its own section below. `voip_oca` is vendored
because Odoo CE has no in-browser softphone app at all (`voip` is Enterprise-only) -
it backs the SignalWire click-to-call build (`signalwire_voip_click2call`).
`auditlog` is vendored because no OCA module does generic per-model create/write/
read/unlink change-capture, and this author's own `security_auth_guard` /
`security_financial_monitor` need exactly that for a financial-record audit trail
rather than reinventing change-capture from scratch.

Each keeps **its own upstream licence** (see the module's `__manifest__.py`) - they
are *not* covered by the repo's top-level LGPL-3.

They sit at the repo root next to our own modules (they were briefly under a
`vendor/oca/` subdir - that broke Bootstrap's `@import "vendor/rfs"` because Odoo's
SCSS importer resolves `file_path("vendor")` to any top-level `vendor` dir on the
addons path before Bootstrap's own `scss/vendor/`). Nothing extra to add to
`addons_path` - the repo root is enough.

## Contents

Source: <https://github.com/OCA/vertical-association>

| Module | Upstream | Status |
| --- | --- | --- |
| `membership` | `19.0` @ `8153173` (2026-08-11) | **verbatim.** Odoo removed the classic Membership app in 19.0; this is OCA's re-port. LGPL-3. |
| `website_membership` | `19.0` @ `8153173` | **verbatim.** Opt-in public member directory. LGPL-3. |
| `membership_prorate` | `18.0` @ `0f311b4` (2026-07-27) | **ported 18.0 → 19.0.** AGPL-3. Change: `membership.membership_line.account_invoice_line` → `account_invoice_line_id` (renamed in `membership` 19.0); tests rebased onto `membership`'s `AccountTestInvoicingCommon`. |
| `membership_withdrawal` | `18.0` @ `0f311b4` | **ported 18.0 → 19.0.** AGPL-3. Changes: `depends` `membership_extension` → `membership` (19.0 base absorbed it); `member_lines` → `member_line_ids`, `associate_member` → `associate_member_id`, `fields.first()` → `[:1]`; merged the two partner-form inherits into one. |

`membership_extension` (18.0) was **not** brought over - the `membership` 19.0 module
already includes everything it did (categories, editable membership lines, state
decoupled from the invoice, adhered/associate members, the expiry cron).

`readme/` fragment dirs, `pyproject.toml` packaging files, and `i18n/` translation
catalogues (~250 `.po` files; the club runs in English, pull a language from upstream
if needed) were stripped from the copies. Nothing else in the verbatim modules was
touched.

### `contract` / `contract_sale`

Source: <https://github.com/OCA/contract>

| Module | Upstream | Status |
| --- | --- | --- |
| `contract` | `19.0` @ `de43ca0` (2026-09-12) | **verbatim.** AGPL-3. Recurring contracts + invoice generation cron - the actual recurring-billing engine. |
| `contract_sale` | `19.0` @ `de43ca0` | **verbatim.** AGPL-3. Links a `sale.order` to a `contract.contract`. |

Both are on a real, actively-maintained 19.0 branch already, so - unlike the
membership proration/withdrawal ports above - no porting was needed, just a plain
copy (same `readme/`/`pyproject.toml`/`i18n/` stripping as the membership modules).
Their own OCA test suites pass in full (72/72) against this repo's local harness,
**but only when a chart of accounts already exists before installing them** - a
from-scratch single-shot `-i contract,contract_sale` fails most of `contract`'s own
tests with "Please define a sale journal," because the demo company's CoA is set up
by `account`'s `post_init_hook`, which runs *after* `at_install` tests for modules
loaded earlier in the graph - not a bug in the module. Install `sale` (or any
localization module) first, or run in two passes, when testing locally.

`contract_payment_mode` (auto-installed by nothing, needs OCA's separate
`account_payment_mode` plus the `openupgradelib` Python package) was **not** vendored
- the hosting-billing module handles charging a saved Stripe token directly rather
than going through OCA's payment-mode abstraction.

### `base_technical_features`

Source: <https://github.com/OCA/server-ux>

| Module | Upstream | Status |
| --- | --- | --- |
| `base_technical_features` | `19.0` @ `bc7bbaf` (2026-09-12) | **verbatim.** AGPL-3. Adds a "Technical feature" checkbox to user preferences - checking it gives that user permanent access to Settings > Technical menus (email templates, automated actions, etc.) without ever needing to turn on developer mode. Admin gets it automatically on install. |

Checked first whether this was even needed (per [[check-oca-before-building]]) rather
than building something from scratch: the *other* half of "editing automated messages
is hard" - not knowing Jinja placeholder syntax by hand - turned out to already be
solved natively in Odoo 19 core itself (`mail.template`'s Subject/Body fields use the
`web.DynamicPlaceholderPopover` widget, a proper searchable field picker), so nothing
needed building for that part at all. A related, older OCA module
(`email_template_configurator`, in `OCA/social`) that predated this native feature was
checked too and found abandoned - last existed on the `14.0` branch, dropped entirely
from `15.0` onward - too stale to consider porting for a problem Odoo core no longer
has.

Its own test suite passes in full (8/8) **but only when `web` is already installed
first** - a from-scratch single-shot `-i base_technical_features` (which only formally
depends on `base`) fails 4 of its own tests with `NotImplementedError: onchange() is
implemented in module 'web'`, because its tests use Odoo's `Form()` test helper, which
relies on an onchange implementation that actually lives in `web`. Not a bug in the
module - every real Odoo deployment always has `web` installed already - just a
same-pass test-harness ordering artifact, the same category as `contract`'s own CoA-
timing gotcha above. Install `web` first, or run in two passes, when testing locally.

### `voip_oca`

Source: <https://github.com/OCA/connector-telephony>

| Module | Upstream | Status |
| --- | --- | --- |
| `voip_oca` | `19.0` @ `83df0fb` (2026-06-12) | **verbatim.** AGPL-3. A free, provider-agnostic SIP.js/WebRTC browser softphone - explicitly built as a Community-Edition equivalent to Enterprise's `voip` app (`excludes: ["voip"]` in its own manifest). |

Checked OCA first per [[check-oca-before-building]] before building a simpler REST
call-bridging click-to-call from scratch for the SignalWire VoIP project - found this
instead, which needed no vendor-specific code at all: just a `voip.pbx` record
(`domain`, a `wss://` `ws_server`) and per-`res.users` SIP credentials
(`voip_username`/`voip_password`). SignalWire's own "SIP Endpoints" are real SIP/WSS-
registerable credentials that plug straight into it - see `signalwire_voip_click2call`
for the bridge. The older Asterisk-AMI stack this same OCA repo used to carry
(`asterisk_click2dial`, `base_phone`) has no `19.0` branch and wasn't considered - this
is a from-scratch rewrite, not a port of that one.

Its own test suite passes in full (9/9, one further JS test skipped for lacking the
optional `websocket-client` Python package, not a real failure) - no test-harness
ordering gotchas like the two modules above, `depends: ['mail']` only. Same
`readme`/`i18n`/`pyproject.toml` stripping as every other vendored module here (its
`i18n/` only had one translation, Italian).

### `auditlog`

Source: <https://github.com/OCA/server-tools>

| Module | Upstream | Status |
| --- | --- | --- |
| `auditlog` | `19.0` @ `feddb04` (2026-10-23) | **verbatim.** AGPL-3. Generic per-model create/write/read/unlink change-capture, configured via `auditlog.rule` records (`model_id`, `log_create`/`log_write`/`log_unlink`/`log_read`, `log_type` full/fast, `capture_record`) - each rule needs `state = 'confirmed'` before it actually logs anything, `'draft'` by default. |

Checked OCA first per [[check-oca-before-building]] - no module anywhere on OCA does
generic per-model audit logging besides this one, and nothing needed building from
scratch for the financial-record audit trail this backs (`security_financial_monitor`,
private repo). Own test suite (`test_auditlog`) not pulled over - exercised instead
through `security_financial_monitor`'s own tests, which configure real rules against
real financial models rather than `auditlog`'s own generic demo model.

**A real gotcha worth knowing before querying `auditlog.log` yourself**:
`model_name` holds the model's human-readable **description** (e.g. "Bank
Accounts"), not its technical name - `model_model` is the field that
actually holds `"res.partner.bank"`. A test asserting a log exists by
filtering on `model_name = "res.partner.bank"` fails even though the log
row is really there (confirmed by tracing a real `create()` call directly
in `odoo-bin shell` - the row existed with `model_name = "Bank Accounts"`
the whole time). Query `model_model` for the technical name instead.

## Updating / removing

When OCA publishes `membership_prorate` and `membership_withdrawal` on their own 19.0
branch, drop the ports here and depend on the upstream ones instead. The two ports are
worth submitting back upstream. `contract`/`contract_sale`/`base_technical_features`
need no porting - just pull a newer 19.0 commit if OCA ships fixes worth having.

## Third-party libraries inside our own modules

| File | Library | Licence |
| --- | --- | --- |
| `calendar_public_meeting/static/lib/video-sdk.js` | SignalWire JS SDK v3.30.0 (`dist/index.umd.js`), verbatim | MIT. Full text in `LICENSE-video-sdk.txt` beside it, as MIT requires. |

The same SDK sits in the private `telehealth_booking_signalwire` with its licence text.

### `resource_booking` / `web_calendar_slot_duration`

| Module | Upstream | Status |
| --- | --- | --- |
| `resource_booking` | OCA/calendar `19.0` @ `1d6bd36` (2026-11-11) | **verbatim.** AGPL-3. Booking types, resource combinations and availability; customers pick a slot from their portal. Backs online booking and video appointments (`resource_booking_online`). Needs the `cssselect` Python package. |
| `web_calendar_slot_duration` | OCA/web `19.0` @ `1f57640` (2026-11-12) | **verbatim.** LGPL-3. Calendar slot length setting, required by `resource_booking`. |

Odoo Community has no booking app (Appointments is Enterprise-only); this is
OCA's production-stable one, used instead of extending `practice_appointment` (then `paramedic_appointment`).

### `commission_oca` / `account_commission_oca`

Source: <https://github.com/OCA/commission>

| Module | Upstream | Status |
| --- | --- | --- |
| `commission_oca` | `19.0` @ `b2ff6a0` (2026-11-11) | **verbatim.** AGPL-3. Agents, commission types and settlements. |
| `account_commission_oca` | `19.0` @ `b2ff6a0` | **verbatim.** AGPL-3. Commission on paid customer invoices, settlements turned into vendor bills. |

Vendored for Meskis Works' sales and support contractors, who are paid a share of
what their customers pay (`meskis_agent_commission` in the private repo builds the
bonuses, statements and hours log on top). Same `readme/`/`pyproject.toml`/`i18n/`
stripping as the others.

### `l10n_us_form_1099`

Source: <https://github.com/OCA/l10n-usa>

| Module | Upstream | Status |
| --- | --- | --- |
| `l10n_us_form_1099` | `18.0` @ `2e629e9` (2026-11-13) | **ported 18.0 → 19.0.** AGPL-3. Changes: `self._cr` → `self.env.cr` in the report view; action `view_id` `eval="view_…"` → `ref="view_…"` (19.0 no longer resolves bare names in `eval`); the report's search-view Group By `<group expand string>` → `<group>` and `<separator orientation>` → `<separator/>`. |

No 19.0 branch upstream yet, so it's a port, pushed to no OCA fork or PR (see the
OCA contribution policy). Our `l10n_us_form_1099_nec_summary` builds the year-end
1099-NEC totals and recipient statements on top of it; OCA's own payment report here
counts every payment to a 1099 vendor, drafts and incoming ones included, so use the
summary for filing figures.

### `helpdesk_mgmt_timesheet_sale`

Source: <https://github.com/OCA/helpdesk>

| Module | Upstream | Status |
| --- | --- | --- |
| `helpdesk_mgmt_timesheet_sale` | `18.0` @ `eaa6b22` (2026-11-13) | **ported 18.0 → 19.0.** AGPL-3. Change: the ticket's sales-order-line domain built with `odoo.fields.Domain` instead of the deprecated `odoo.osv.expression.AND`. |

Links a Helpdesk ticket's timesheets to a sales order line so ticket time can be
invoiced; without it, time logged on tickets in 19.0 never reaches an invoice. No
19.0 branch upstream yet; not pushed to OCA (see the contribution policy). Meskis
Works' `meskis_support_billing` builds its support-time billing on top of it. Its
dependency `helpdesk_mgmt_timesheet` needs OCA/timesheet's
`hr_timesheet_time_control` on the addons path.

### `social_media_base` / `social_media_facebook` / `social_media_instagram`

Source: <https://github.com/OCA/social>

| Module | Upstream | Status |
| --- | --- | --- |
| `social_media_base` | `19.0` @ `6b83090` + [PR 1975](https://github.com/OCA/social/pull/1975) @ `21b00e7` | **verbatim, with an unmerged change.** AGPL-3. Accounts, scheduled posts, dashboard. |
| `social_media_facebook` | [PR 1976](https://github.com/OCA/social/pull/1976) @ `406d9b4` | **unmerged draft, one local change.** AGPL-3. When Facebook lists no page (it can leave out the pages of a business portfolio), `social.account._get_facebook_granted_pages()` asks the token which pages it was given and gets them one by one. Make the same change again after an update, unless upstream does it by then. |
| `social_media_instagram` | [PR 1977](https://github.com/OCA/social/pull/1977) @ `73430b0` | **unmerged draft, one local change.** AGPL-3. The address of Meta's API comes from a method, `social.account._instagram_graph_url()`, instead of a constant, so `social_media_instagram_unified` can answer another one. Make the same change again after an update, unless upstream supports Unified login by then. |

Taken 2026-12-28 because Odoo CE can't post to social media at all (`social` is
Enterprise-only). Replace them with the released versions once those pull requests
are merged. Our own `social_media_bluesky`, `social_media_mastodon` and
`social_media_share*` are built on top and changed nothing in them.
