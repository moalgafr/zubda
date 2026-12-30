#!/usr/bin/env sh
# Installs what is missing, then starts Zubda.   ./run.sh
# Anything after it goes to the command line:    ./run.sh run "<YouTube link>" --lang ar
# Nothing has to be installed first: without a suitable Python, it fetches one into this folder.
set -eu
root=$(cd "$(dirname "$0")" && pwd)
venv=${ZUBDA_VENV:-"$root/.venv"}

# A Python that every package in requirements.txt exists for, and that can make environments.
find_python() {
  for candidate in python3.13 python3.14 python3.12 python3.11 python3; do
    path=$(command -v "$candidate") || continue
    # Apple's own is too old, and where it is missing, asking for it opens an install dialog.
    [ "$(uname -s) $path" != "Darwin /usr/bin/python3" ] || continue
    "$path" -c 'import sys, ensurepip; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 14))' \
      2>/dev/null && echo "$path" && return
  done
  return 1
}

# A ready-made build (https://github.com/astral-sh/python-build-standalone), unpacked next to
# the environment. Deleting it undoes it.
get_python() {
  version=3.13.18 release=20261215
  target=$(dirname "$venv")/.zubda-python
  if [ ! -x "$target/python/bin/python3" ]; then
    case "$(uname -s) $(uname -m)" in
      "Linux x86_64") build=x86_64-unknown-linux-gnu ;;
      "Linux aarch64") build=aarch64-unknown-linux-gnu ;;
      "Darwin arm64") build=aarch64-apple-darwin ;;
      *) echo "Zubda runs on 64-bit Linux and on Macs with an Apple chip, not on $(uname -sm)." >&2; return 1 ;;
    esac
    echo "No suitable Python here, so fetching a private copy of Python $version (about 30 MB)..." >&2
    url=https://github.com/astral-sh/python-build-standalone/releases/download/$release
    url=$url/cpython-$version+$release-$build-install_only_stripped.tar.gz
    if command -v curl >/dev/null; then fetch="curl -fsSL"
    elif command -v wget >/dev/null; then fetch="wget -qO-"
    else echo "Please install curl first, for example with: sudo apt install curl" >&2; return 1; fi
    rm -rf "$target" && mkdir -p "$target" && $fetch "$url" | tar -xz -C "$target" || {
      echo "Could not fetch Python from github.com. Check the internet connection." >&2; return 1; }
  fi
  echo "$target/python/bin/python3"
}

# An environment breaks when its folder is moved or its Python is removed, so try it first.
if ! "$venv/bin/python" -c 'import pip' 2>/dev/null; then
  python=$(find_python) || python=$(get_python) || exit 1
  "$python" -m venv --clear "$venv"
fi

# Install again only when requirements.txt has changed.
if ! cmp -s "$root/requirements.txt" "$venv/installed.txt"; then
  echo "Installing packages (about 550 MB, once). This takes a few quiet minutes..."
  "$venv/bin/python" -m pip install --quiet --disable-pip-version-check -r "$root/requirements.txt"
  cp "$root/requirements.txt" "$venv/installed.txt"
fi

cd "$root/backend"
[ $# -gt 0 ] || set -- serve
exec "$venv/bin/python" -X utf8 -m zubda "$@"
