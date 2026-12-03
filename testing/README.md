# Local test instance

A self-contained Odoo 19 + Postgres setup for trying the modules in this
repo against a real running instance. Everything it creates lives inside
this `testing/` folder (gitignored) or in your own Odoo source checkout -
nothing here touches a system-wide Postgres or Homebrew service.

## First-time setup

Requires PostgreSQL 16 or newer and a checkout of the Odoo 19 source
(this repo only holds our own modules, not Odoo core).

On macOS:

```
brew install postgresql@16
```

On Debian (the system's own PostgreSQL cluster on port 5432 is left alone;
the test cluster runs separately on 5433):

```
sudo apt install postgresql python3-venv python3-dev build-essential libpq-dev libldap2-dev libsasl2-dev libxml2-dev libxslt1-dev libjpeg-dev zlib1g-dev libffi-dev libcairo2-dev pkg-config
```

Then, on either:

```
git clone --branch 19.0 --single-branch --depth 1 https://github.com/odoo/odoo.git ~/dev/odoo-19
```

Then, from this `testing/` directory:

```
./setup.sh
```

Creates `.venv/` (Odoo's Python dependencies) and `.pgdata/` (a fresh,
isolated Postgres cluster on port 5433). Safe to re-run.

If your Odoo checkout isn't at `~/dev/odoo-19`, set `ODOO_SRC` first:
`ODOO_SRC=/path/to/odoo-19 ./setup.sh`.

## Everyday use

```
./start.sh
```

Starts Postgres, then Odoo in the foreground at http://localhost:8069 -
**Ctrl+C stops both**, guaranteed, even if Odoo crashes (the script traps
EXIT/INT/TERM and won't return control to your prompt until both are
confirmed down). Don't leave it running unattended when you're not
actively testing.

`addons_path` automatically includes every folder at the root of this
repo, plus a sibling clone of
[`LadyHwesta/nonprofit-addons`](https://github.com/LadyHwesta/nonprofit-addons)
(the club suite's `club_membership` depends on `event_volunteer`, which
lives there). Clone it at `../nonprofit-addons`, or set `NONPROFIT_ADDONS`
to wherever it is.

Meskis Works' own private reselling/billing modules
(`LadyHwesta/meskis-reseller-addons` - hosting/domain/VoIP storefronts,
10DLC, `reseller_subscriptions`, `managed_odoo_instances`) live in a
separate private repo and aren't needed to test anything in this repo
on their own. If you have access and want to test them together (they
depend on `signalwire_voip`/`signalwire_sms`/`namecheap_domains`,
which stay here), clone it at `../meskis-reseller-addons`, or set
`RESELLER_ADDONS` to wherever it is - picked up automatically if
present, same convention as `NONPROFIT_ADDONS`/`OCA_WEB`.

`web_pwa_icon` depends on OCA's `web_pwa_customize`. Clone
[`OCA/web`](https://github.com/OCA/web) (19.0 branch) at `~/dev/oca/web`,
or set `OCA_WEB` to wherever it is - `start.sh` picks it up automatically
if present, skips it (and `web_pwa_icon` won't install) if not:

```
git clone --branch 19.0 --single-branch --depth 1 https://github.com/OCA/web.git ~/dev/oca/web
```

`dms_onlyoffice` depends on OCA's `dms` and ONLYOFFICE's own
`onlyoffice_odoo`. Same convention - clone both, and install `pyjwt`
(`onlyoffice_odoo`'s own Python dependency) into this venv:

```
git clone --branch 19.0 --single-branch --depth 1 https://github.com/OCA/dms.git ~/dev/oca/dms
git clone --branch 19.0 --single-branch --depth 1 https://github.com/ONLYOFFICE/onlyoffice_odoo.git ~/dev/onlyoffice/onlyoffice_odoo_repo
source .venv/bin/activate && pip install pyjwt
```

`start.sh` picks both up automatically if present (override with
`OCA_DMS`/`ONLYOFFICE_ODOO`), skips `dms_onlyoffice` (won't install) if
not. Note `onlyoffice_odoo_repo` holds three addons
(`onlyoffice_odoo`/`onlyoffice_odoo_documents`/`onlyoffice_odoo_templates`)
- only the first is needed here; `onlyoffice_odoo_documents` requires
Odoo's Enterprise-only `documents` app and won't install on this stack.

`signalwire_voip_helpdesk_crm` depends on OCA's `helpdesk_mgmt`
(Odoo's own `helpdesk` app is Enterprise-only, same reasoning as
above). Same convention:

```
git clone --branch 19.0 --single-branch --depth 1 https://github.com/OCA/helpdesk.git ~/dev/oca/helpdesk
```

`start.sh` picks it up automatically if present (override with
`OCA_HELPDESK`), skips `signalwire_voip_helpdesk_crm` if not.

First run creates the `odoo_addons_test` database with no modules
installed yet. Install what you want to test:

```
source .venv/bin/activate
python3 ~/dev/odoo-19/odoo-bin --addons-path="$HOME/dev/odoo-19/addons,$HOME/dev/odoo-19/odoo/addons,$(cd .. && pwd),$(cd ../../nonprofit-addons && pwd)" \
    --db_host="$(pwd)/.sockets" --db_port=5433 -d odoo_addons_test \
    -i base,calendar,caldav_calendar --stop-after-init
```

(Swap `-i` for `-u` on later runs to upgrade an already-installed module
after editing its source.) Override `DB_NAME` or `HTTP_PORT` env vars if
you want a different database or port.

## Checking nothing's left running

```
ps aux | grep -E "odoo-bin|postgres" | grep -v grep
```

No output means fully stopped. If something's stuck: `./pg_stop.sh`, and
`pkill -f odoo-bin` for Odoo itself.

## Scripted testing without a browser

`odoo-bin shell` gives a Python shell with `env` bound to the database -
useful for exercising ORM logic directly (creating records, calling model
methods, checking results) without needing the web UI:

```
source .venv/bin/activate
python3 ~/dev/odoo-19/odoo-bin shell --addons-path="..." --db_host="$(pwd)/.sockets" --db_port=5433 \
    -d odoo_addons_test --shell-interface=python < your_script.py
```
