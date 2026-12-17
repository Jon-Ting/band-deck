#!/bin/sh
set -eu

# Require a password in the container unless the operator overrides this.
export BAND_DECK_REQUIRE_AUTH="${BAND_DECK_REQUIRE_AUTH:-1}"

DATA_DIR="${BAND_DECK_DATA_DIR:-/app/data}"
mkdir -p "$DATA_DIR/saved_slides" "$DATA_DIR/runs" "$DATA_DIR/exports"

# Railway mounts volumes as root. Fix ownership, then drop to the app user.
if [ "$(id -u)" = "0" ]; then
    chown -R banddeck:banddeck "$DATA_DIR"
    exec setpriv --reuid=10001 --regid=10001 --clear-groups "$@"
fi

exec "$@"
