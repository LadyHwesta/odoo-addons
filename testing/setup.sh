#!/bin/bash
# One-time setup: creates the Python venv and initializes a project-local
# Postgres cluster, both self-contained inside testing/ (gitignored, never
# committed). Safe to re-run - skips steps that are already done.
#
# Requires:
#   - PostgreSQL 16+ (see pg_env.sh): Homebrew's postgresql@16 on macOS,
#     the `postgresql` package on Debian, plus on Debian the headers Odoo's
#     Python packages build against:
#       sudo apt install postgresql python3-venv python3-dev build-essential \
#           libpq-dev libldap2-dev libsasl2-dev libxml2-dev libxslt1-dev \
#           libjpeg-dev zlib1g-dev libffi-dev libcairo2-dev pkg-config
#   - The Odoo 19 source checked out somewhere, referenced via $ODOO_SRC
#     (default: ~/dev/odoo-19). This repo only holds our own modules -
#     Odoo core is a separate, external clone of github.com/odoo/odoo.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ODOO_SRC="${ODOO_SRC:-$HOME/dev/odoo-19}"

if [ ! -f "$ODOO_SRC/odoo-bin" ]; then
    echo "Odoo 19 source not found at $ODOO_SRC/odoo-bin" >&2
    echo "Clone it first (git clone --branch 19.0 --single-branch --depth 1 https://github.com/odoo/odoo.git \"$ODOO_SRC\")" >&2
    echo "or point ODOO_SRC at an existing checkout." >&2
    exit 1
fi

source "$DIR/pg_env.sh"

if [ ! -d "$DIR/.venv" ]; then
    echo "Creating venv..."
    python3 -m venv "$DIR/.venv"
fi
source "$DIR/.venv/bin/activate"
pip install --upgrade pip wheel setuptools >/dev/null
echo "Installing Odoo's Python dependencies (this can take a few minutes)..."
pip install -r "$ODOO_SRC/requirements.txt"
# Beyond Odoo's own: barcodes/QR codes (rlPyCairo, needs libcairo2-dev on
# Debian) and the libraries some of this repo's modules declare.
pip install rlPyCairo pyjwt vobject xlsxwriter

if [ ! -d "$DIR/.pgdata" ]; then
    echo "Initializing Postgres data directory..."
    initdb --locale="$PG_LOCALE" -E UTF-8 -A trust -D "$DIR/.pgdata"
    mkdir -p "$DIR/.sockets"
    {
        echo "port = 5433"
        echo "unix_socket_directories = '$DIR/.sockets'"
        echo "listen_addresses = 'localhost'"
    } >> "$DIR/.pgdata/postgresql.conf"
fi

mkdir -p "$DIR/.logs"
echo ""
echo "Setup complete. Run ./start.sh to launch Odoo."
