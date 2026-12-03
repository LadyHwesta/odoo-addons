#!/bin/bash
# Sourced by setup.sh, pg_start.sh and pg_stop.sh: puts a PostgreSQL 16+
# server's tools (initdb, pg_ctl) on PATH and picks a UTF-8 locale.
#
#   macOS:  Homebrew's postgresql@16 (brew install postgresql@16)
#   Debian: the distribution's server package (sudo apt install postgresql),
#           whose tools live in /usr/lib/postgresql/<version>/bin. The
#           system's own cluster (port 5432) is left alone; ours runs on
#           5433 from testing/.pgdata. Set PG_BIN to use another install.

if [ -z "${PG_BIN:-}" ]; then
    if command -v brew >/dev/null 2>&1 && PG_PREFIX="$(brew --prefix postgresql@16 2>/dev/null)" \
            && [ -x "$PG_PREFIX/bin/pg_ctl" ]; then
        PG_BIN="$PG_PREFIX/bin"
    else
        PG_BIN="$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1)"
    fi
fi
if [ -z "$PG_BIN" ] || [ ! -x "$PG_BIN/pg_ctl" ]; then
    echo "PostgreSQL not found. macOS: brew install postgresql@16. Debian: sudo apt install postgresql." >&2
    echo "(Or set PG_BIN to the folder holding pg_ctl.)" >&2
    exit 1
fi
export PATH="$PG_BIN:$PATH"

# en_US.UTF-8 when the system has it (always on macOS; Debian only if
# generated), else C.UTF-8, which every Debian has.
if locale -a 2>/dev/null | grep -qiE '^en_US\.utf-?8$'; then
    PG_LOCALE="en_US.UTF-8"
else
    PG_LOCALE="C.UTF-8"
fi
export LC_ALL="$PG_LOCALE"
