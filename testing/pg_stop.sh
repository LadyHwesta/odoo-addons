#!/bin/bash
# Stops the project-local Postgres cluster used for local Odoo testing.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

source "$DIR/pg_env.sh"
pg_ctl -D "$DIR/.pgdata" stop -m fast
