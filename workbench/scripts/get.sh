#!/usr/bin/env bash
# Put the workbench (the boss's web app) in workbench/dist, where `dealora start` serves it from.
#
#   workbench/scripts/get.sh            # the right bundle for this checkout
#   workbench/scripts/get.sh --build    # build it from source (see build.sh)
#
# When this checkout's workbench is a release's (nothing under workbench/ changed since the
# release tag), that release's prebuilt bundle is downloaded; otherwise it is built from source,
# which needs Node.js 26 and pnpm. A bundle already in place is kept when it is the same release's,
# or was built here from the same source (the pinned upstream ref, src/, patches/ and build.sh),
# or was supplied with DEALORA_WORKBENCH_TARBALL.
#
# Environment: DEALORA_VERSION (the release this checkout is, for a shallow clone where git cannot
# tell), DEALORA_WORKBENCH_TARBALL (a bundle to use instead: a path or a URL).
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
REPO="$(dirname "$HERE")"
OUT="$HERE/dist"
NEW="$HERE/.dist-new"
STAMP="$HERE/.dist-version"         # where the bundle in dist came from: a release tag, "source <fingerprint>"
                                    # when built here, "bundle <path or URL>" when supplied
GITHUB_REPO="Leonxu6/dealora"

say() { printf '\033[36m→\033[0m %s\n' "$*"; }

build=0
case "${1:-}" in
  --build) build=1 ;;
  -h|--help) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;   # the header
  "") ;;
  *) echo "unknown option: $1" >&2; exit 2 ;;
esac

# The release whose bundle is this checkout's workbench, if there is one.
release="${DEALORA_VERSION:-}"
if [ -z "$release" ]; then
  tag="$(git -C "$REPO" describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null || true)"
  if [ -n "$tag" ] && git -C "$REPO" diff --quiet "$tag" -- workbench 2>/dev/null; then release="$tag"; fi
fi
[ "$release" != main ] || release=""
have="$(cat "$STAMP" 2>/dev/null || true)"

# What a bundle built here is made from. A checkout that moved on (a pull on main, another branch)
# builds again.
source_print() {
  (cd "$HERE" && find HERMES_REF patches src scripts/build.sh -type f ! -name .DS_Store -exec cksum {} + \
    | LC_ALL=C sort -k 3 | cksum | cut -d " " -f 1)
}

tarball="${DEALORA_WORKBENCH_TARBALL:-}"
if [ "$build" = 0 ] && [ -z "$tarball" ]; then
  if [ -f "$OUT/index.html" ]; then
    if [ -n "$release" ] && [ "$have" = "$release" ]; then
      say "workbench: in place ($have)"; exit 0
    elif [ -z "$release" ] && [ "$have" = "source $(source_print)" ]; then
      say "workbench: in place (built here from this source)"; exit 0
    elif [ -z "$release" ] && [ "${have#bundle }" != "$have" ]; then
      say "workbench: in place (${have#bundle })"; exit 0
    fi
  fi
  [ -z "$release" ] || tarball="https://github.com/$GITHUB_REPO/releases/download/$release/dealora-workbench-$release.tar.gz"
fi

if [ "$build" = 0 ] && [ -n "$tarball" ]; then
  say "downloading the workbench${release:+ of $release}"
  rm -rf "$NEW" && mkdir -p "$NEW"
  if [ -f "$tarball" ]; then
    tar -xzf "$tarball" -C "$NEW" || true
  else
    # GitHub now and then turns a download away (429: too many requests from a shared address) or drops
    # it: five tries, 5, 10, 20 and 40 seconds apart.
    delay=5
    until curl -fsSL --connect-timeout 20 "$tarball" -o "$NEW/bundle.tar.gz"; do
      if [ "$delay" -gt 40 ]; then break; fi
      say "the download did not go through: trying again in $delay seconds"
      sleep "$delay"
      delay=$((delay * 2))
    done
    if [ -f "$NEW/bundle.tar.gz" ]; then
      tar -xzf "$NEW/bundle.tar.gz" -C "$NEW" || true
      rm -f "$NEW/bundle.tar.gz"
    fi
  fi
  if [ -f "$NEW/index.html" ]; then
    rm -rf "$OUT" && mv "$NEW" "$OUT"
    if [ -n "$release" ]; then echo "$release" > "$STAMP"; else echo "bundle $tarball" > "$STAMP"; fi
    say "workbench: $OUT"
    exit 0
  fi
  rm -rf "$NEW"
  say "no workbench bundle at $tarball: building it from source instead"
fi

bash "$HERE/scripts/build.sh"
echo "source $(source_print)" > "$STAMP"
