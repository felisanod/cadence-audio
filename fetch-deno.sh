#!/bin/bash
set -euo pipefail
mkdir -p bin
archive=bin/deno-2.9.9.tgz
curl --fail --location --retry 3 https://registry.npmjs.org/@deno/linux-x64-glibc/-/linux-x64-glibc-2.9.9.tgz -o "$archive"
digest=$(openssl dgst -sha512 -binary "$archive" | openssl base64 -A)
test "$digest" = '4nHu+o07n/pof1W6x1gdZXkZ2r+5P1XOaNWxDS5hzUppR2CBA5pLby8qm7d8e/+XsJrwNJwJRhINia6OFeKHXg==' || { echo 'Deno checksum mismatch' >&2; exit 1; }
tar -xOzf "$archive" package/deno > bin/deno.new
chmod 755 bin/deno.new
mv bin/deno.new bin/deno
