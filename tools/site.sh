#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
readings=$(mktemp -d)
git fetch --quiet --depth 1 origin data
for name in world.json countries.json status.json; do
  git show "FETCH_HEAD:$name" > "$readings/$name"
done
rm -rf site/live
node tools/publish.mjs "$readings" site/live site
rm -r "$readings"
