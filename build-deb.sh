#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
version=$(cat VERSION)
# An unsigned development build cannot offer updates. Release builds must
# supply the same trusted public key as the previous release.
key=${CADENCE_UPDATE_PUBLIC_KEY:-update-public-key.pub}
if [[ ( -n ${CADENCE_UPDATE_PUBLIC_KEY:-} || ${CADENCE_REQUIRE_UPDATE_KEY:-0} == 1 ) && ! -f "$key" ]]; then
    echo "Update public key not found: $key" >&2
    exit 1
fi
mkdir -p build
runtime=$(dirname "$(dirname "$(venv/bin/uv python find --managed-python 3.12)")")
stage=$(mktemp -d "$PWD/build/cadence.XXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/opt/cadence"
mkdir -p "$app/bin/media" "$stage"/{DEBIAN,usr/bin,usr/share/applications,usr/share/icons/hicolor/scalable/apps} dist
cp -a "$(realpath "$runtime")" "$app/runtime"
site="$app/runtime/lib/python3.12/site-packages"
mkdir -p "$site"
cp -a .deps/. "$site/"
for wheel in wheels/PyQt5-5.15.11-*.whl wheels/pyqt5_qt5-*.whl; do unzip -oq "$wheel" -d "$site"; done
qt="$site/PyQt5/Qt5"
rm -rf "$qt"/{qml,translations} "$app/runtime"/{include,share/man}
find "$qt/lib" -name 'libQt5*.so*' ! -regex '.*libQt5\(Core\|Gui\|Widgets\|DBus\|XcbQpa\|Svg\|Network\|WaylandClient\).so.*' -delete
find "$qt/plugins" -mindepth 1 -maxdepth 1 -type d ! -name platforms ! -name imageformats ! -name iconengines ! -name 'wayland*' -exec rm -rf {} +
find "$site/PyQt5" -maxdepth 1 -name 'Qt*.so' ! -name 'QtCore.*' ! -name 'QtGui.*' ! -name 'QtWidgets.*' -delete
find "$app" -name __pycache__ -type d -prune -exec rm -rf {} +
cp dwn.py engine.py updater.py update_ui.py VERSION arrow.svg cadence.svg "$app/"
install -m 755 install-update "$app/install-update"
if [[ -f "$key" ]]; then
    openssl pkey -pubin -in "$key" -noout
    install -m 644 "$key" "$app/update-public-key.pub"
else
    echo "Building without update signing key; in-app updates will be unavailable." >&2
fi
cp bin/deno "$app/bin/"
cp bin/media/ffmpeg "$app/bin/media/"
cp cadence.svg "$stage/usr/share/icons/hicolor/scalable/apps/"
cp cadence.desktop "$stage/usr/share/applications/"
cat > "$app/run" <<'EOF'
#!/bin/sh
cd "$(dirname "$0")" || exit 1
export DENO_NO_UPDATE_CHECK=1
exec ./runtime/bin/python3.12 -IB -X faulthandler -c 'import runpy,sys; sys.path.insert(0, "."); runpy.run_module("dwn",run_name="__main__")' "$@"
EOF
printf '#!/bin/sh\nexec /opt/cadence/run "$@"\n' > "$stage/usr/bin/cadence"
chmod 755 "$stage/usr/bin/cadence" "$app/run" "$stage"
cat > "$stage/DEBIAN/control" <<EOF
Package: cadence-audio
Version: $version
Architecture: amd64
Section: sound
Priority: optional
Maintainer: Cadence Build <build@localhost>
Installed-Size: $(du -sk "$app"|cut -f1)
Depends: python3, openssl, ca-certificates, pkexec, util-linux, apt, libc6 (>= 2.34), libgcc-s1, libstdc++6, libgl1, libdbus-1-3, libfontconfig1, libfreetype6, libglib2.0-0t64 | libglib2.0-0, libx11-6, libx11-xcb1, libxext6, libxrender1, libxcb1, libxcb-render0, libxcb-shape0, libxcb-shm0, libxcb-xfixes0, libxcb-randr0, libxcb-image0, libxcb-keysyms1, libxcb-icccm4, libxcb-render-util0, libxcb-xinerama0, libxcb-xkb1, libxkbcommon0, libxkbcommon-x11-0, zlib1g
Recommends: xdg-utils
Description: Cadence media downloader
 Save media from YouTube, TikTok, Instagram, Facebook, X, Pinterest and
 SoundCloud as tagged MP3 audio or MP4 video with sound where available.
EOF
chmod -R go-w "$stage"
QT_QPA_PLATFORM=offscreen "$app/run" --smoke-test
dpkg-deb --root-owner-group -Zzstd -z4 --build "$stage" "dist/cadence-audio_${version}_amd64.deb"
