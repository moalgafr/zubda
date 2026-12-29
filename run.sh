#!/usr/bin/env sh
# Installs what is missing, then starts Zubda.   ./run.sh
# Anything after it goes to the command line:    ./run.sh run "<YouTube link>" --lang ar
set -eu
root=$(cd "$(dirname "$0")" && pwd)
venv=${ZUBDA_VENV:-"$root/.venv"}

if [ ! -x "$venv/bin/python" ]; then
  for candidate in python3.13 python3.12 python3.11 python3; do
    command -v "$candidate" >/dev/null || continue
    "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' && python=$candidate && break
  done
  [ -n "${python:-}" ] || { echo "Zubda needs Python 3.11 or newer: https://www.python.org/downloads/" >&2; exit 1; }
  "$python" -m venv "$venv"
fi

# Install again only when requirements.txt has changed.
if ! cmp -s "$root/requirements.txt" "$venv/installed.txt"; then
  echo "Installing packages (about 550 MB, once)..."
  "$venv/bin/python" -m pip install --quiet --disable-pip-version-check -r "$root/requirements.txt"
  cp "$root/requirements.txt" "$venv/installed.txt"
fi

cd "$root/backend"
[ $# -gt 0 ] || set -- serve
exec "$venv/bin/python" -X utf8 -m zubda "$@"
