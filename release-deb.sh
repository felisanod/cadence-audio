#!/usr/bin/env bash
# Run from a trusted checkout as the maintainer, never with sudo.
set -euo pipefail
cd "$(dirname "$0")"
version=$(cat VERSION)
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
keys="$HOME/.cadence-signing"
private="$keys/update-private.pem"
public=update-public-key.pub
package="dist/cadence-audio_${version}_amd64.deb"
mkdir -p -m 700 "$keys"
chmod 700 "$keys"
scratch=$(mktemp -d "$keys/release.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
if [[ ! -e $private ]]; then
    if [[ -e $public || -e $keys/update-public-key.pub || -L $private ]]; then
        echo 'Missing signing key. Restore your original private key from backup.' >&2
        exit 1
    fi
    echo 'First release setup. Choose a private passphrase and keep a backup of the key.'
    (umask 077
     openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 \
       -aes-256-cbc -out "$scratch/private.pem"
     ln "$scratch/private.pem" "$private")
fi
openssl pkey -in "$private" -pubout -out "$scratch/public"
for file in "$keys/update-public-key.pub" "$public"; do
    if [[ -e $file ]]; then
        cmp -s "$scratch/public" "$file" || { echo "Signing key mismatch: $file" >&2; exit 1; }
    else
        (set -C; cat "$scratch/public" > "$file")
    fi
done
./prepare.sh
CADENCE_UPDATE_PUBLIC_KEY="$public" CADENCE_REQUIRE_UPDATE_KEY=1 ./build-deb.sh
dpkg-deb -x "$package" "$scratch/check"
app="$scratch/check/opt/cadence"
cmp "$scratch/public" "$app/update-public-key.pub"
cp test_*.py "$app/"
(cd "$app" && QT_QPA_PLATFORM=offscreen ./runtime/bin/python3.12 -B -m unittest discover -v)
openssl dgst -sha256 -sign "$private" -out "$scratch/signature" "$package"
openssl dgst -sha256 -verify "$scratch/public" -signature "$scratch/signature" "$package"
install -m 644 "$scratch/signature" "$package.sig"
printf 'Verified release files:\n%s\n%s\n' "$package" "$package.sig"
echo 'Keep your private key backed up. Only update-public-key.pub belongs in Git.'
