# Cadence

**[Code signing policy](CODE_SIGNING.md)** · [Privacy policy](PRIVACY.md) · [Downloads](https://github.com/felisanod/cadence-audio/releases)

Cadence saves individual media links as MP3 audio or MP4 video on Windows 10/11 x64 and Debian amd64. Paste a link and check the detected site above the field. Choose a mode and quality, then press Enter in the link field or click the download button.

**Desktop downloads** · [Signed Debian package](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.2) · [Unsigned Windows installer](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.1)

Windows v1.3.2 is for testing only. See the [desktop branch](https://github.com/felisanod/cadence-audio/tree/desktop) for current Windows and Debian build instructions.

**[Code signing policy](https://github.com/felisanod/cadence-audio/blob/desktop/CODE_SIGNING.md)** · [Privacy policy](https://github.com/felisanod/cadence-audio/blob/desktop/PRIVACY.md) · [All releases](https://github.com/felisanod/cadence-audio/releases)

| Site | Link to paste |
| --- | --- |
| YouTube | Video, Short or YouTube Music link |
| TikTok | Video or shared video link |
| Instagram | Reel or video post |
| Facebook | Watch video, Reel or video post |
| X (Twitter) · Experimental | Post containing a video or a link to a specific video in the post |
| Pinterest | Individual video Pin or `pin.it` share link |
| SoundCloud | Individual track, MP3 only |

Use a direct link if a share link fails to redirect. For multi-item posts, Cadence requests the first item by default. Availability depends on the site, network, sign-in requirements and the bundled yt-dlp version.

### Preview a link

Paste a link and click **Preview** beside **Paste**. The header shows the thumbnail, title, creator, duration, video resolutions and audio bitrates the site reports. Hover over long text to see it in full. Source bitrates can differ from the MP3 bitrate you choose. Some sites omit details, and Cadence may only detect a silent video during download.

Preview requests details and artwork without saving the media file. Click **Hide** to dismiss it. Changing the link or Chrome cookie setting clears the preview. You can skip Preview and download directly.

### Pinterest

Open a video Pin and choose **Share → Copy link**. Paste the `pin.it` link or the full `pinterest.com/pin/…` address into Cadence. Choose **Video · MP4** to save the video or **Audio · MP3** to save its sound. Silent Pins can only be saved as MP4. Still images, boards and profiles are unsupported.

### X (Twitter)

Paste a post URL from `x.com` or `twitter.com`. To select a specific video, copy its link including the attachment number, for example `/status/123456/video/2`. Text and photo posts without playable media cannot be converted to MP3 or MP4.

If X asks for sign-in, verify that you can play the post in Chrome before enabling **Use Chrome cookies**. Cookies are optional and cannot fix a connection timeout. If Cadence cannot reach X, check whether the post plays in a browser on the same network and try again later.

### Formats and quality

- **Audio · MP3** starts at 192 kbps and defaults to `~/Music/Cadence`. SoundCloud links automatically select this mode.
- **Video · MP4** starts at 1080p and defaults to `~/Videos/Cadence`. Choose 144p, 240p, 360p, 480p, 720p, 1080p, 1440p, 2160p (4K), or **Best available**.

Cadence uses the highest available resolution at or below your limit, without upscaling. If a site omits dimensions, Cadence checks the downloaded stream before saving it and rejects videos above the limit. Portrait videos use the shorter edge. Cadence combines separate streams when needed, copies the video without re-encoding and saves AAC audio. Silent posts have `[silent]` in the filename. Some high-resolution videos require a player that supports VP9 or AV1.

Cadence remembers separate quality and folder choices for audio and video. Previously selected folders stay in use. Chrome session access is optional and resets on launch or when you switch sites.

## Install Cadence

The [Debian v1.3.2 release](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.2) includes a signed Debian package. The [Windows v1.3.1 release](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.1) is unsigned. Windows v1.3.2 is for testing only. See the [Windows release checklist](windows/RELEASE.md).

Both installers bundle Python, PyQt5/Qt, yt-dlp, EJS, Deno and FFmpeg. No separate Python or media tools are needed.

### Windows 10 and 11 (x64)

Run `Cadence-1.3.1-Setup-x64.exe`. Setup installs Cadence for your account under `%LOCALAPPDATA%\Programs\Cadence` and adds Start menu and desktop shortcuts. Current test builds are unsigned. You can check the SHA-256 hash against the companion `.sha256` file using PowerShell.

```powershell
Get-FileHash .\Cadence-1.3.1-Setup-x64.exe -Algorithm SHA256
```

Your Windows Music and Videos folders each get a `Cadence` subfolder when you first save a file there. Close the app before updating or uninstalling. To remove the app, find Cadence under **Settings → Apps** and choose **Uninstall**. This keeps your downloads and preferences.

**Testing with Wine.** The Windows app looks for Chrome inside the current Wine prefix. Without a Windows Chrome profile, the checkbox shows **No Chrome profile** and public links can still be tried. To use a Linux Chrome session for a link that requires sign-in, run the Debian version.

### Debian (amd64)

From the folder containing the package, run the following command.

```sh
sudo apt install ./cadence-audio_1.3.2_amd64.deb
```

Launch Cadence from the application menu or run `cadence`. The Debian package uses the desktop's shared libraries and file manager.

## Develop

Clone the repository and switch to the shared desktop branch.

```sh
git clone https://github.com/felisanod/cadence-audio.git
cd cadence-audio
git switch desktop
```

### Build on Debian

```sh
sudo apt install python3-venv curl openssl unzip dpkg
./prepare.sh
./build-deb.sh
```

Preparation downloads the runtime dependencies, including Deno and FFmpeg. The package build then runs offline. For development, extract the package once and run the current source using its private Python environment.

```sh
dpkg-deb -x "dist/cadence-audio_$(cat VERSION)_amd64.deb" build/check
python_app=build/check/opt/cadence/runtime/bin/python3.12
"$python_app" -m unittest discover -v
"$python_app" dwn.py
```

### Build the Windows installer

Use Python 3.11 or later, uv and NSIS 3. On Windows, install NSIS to its default location or put `makensis.exe` on PATH. From the repository root, run the following commands.

```powershell
python -m pip install uv==0.14.0
python windows/build.py
```

The build downloads the Windows x64 runtime and writes the installer and its checksum to `dist/`. You can also build it from Linux using `python3 windows/build.py` with uv and makensis on PATH. Both packages read their version from `VERSION`.

If you change `cadence.svg`, regenerate the Windows icon using librsvg and ImageMagick on Linux. Rendering the SVG with librsvg preserves the waveform at small sizes.

```sh
mkdir -p build/icons
for size in 128 64 48 32 16; do
    rsvg-convert -w "$size" -h "$size" cadence.svg -o "build/icons/$size.png"
done
convert build/icons/{128,64,48,32,16}.png windows/cadence.ico
```

### Test and contribute

Edit `dwn.py` for the Qt interface and `engine.py` for downloading and conversion. Run the tests before opening a pull request. Work on a branch created with `git switch -c feature/your-change` and push it with `git push -u origin HEAD`. Keep generated dependencies and installers out of Git.

GitHub Actions builds each platform separately. The Windows job installs the app, tests the shortcut and bundled tools, runs the offline tests and checks removal. The Debian job extracts the package and tests the bundled app. Successful jobs save installers as workflow artifacts for seven days.

## Automatic MP3 tags

New downloads use the source's track, artist, album, album artist, release year, genre, track and disc numbers, and lyrics when supplied. Cadence embeds artwork from supported image hosts when available. It can infer artist and title from an “Artist – Song” title, a YouTube Topic channel or the SoundCloud uploader. It strips common promotional suffixes from fallback titles. Existing files stay unchanged.

## Debian in-app updates

Cadence can check GitHub Releases on launch and every 24 hours while running.
The **Check for updates** button also checks immediately. If a newer stable
release is available, Cadence displays release notes and the download size.
The user can choose **Update now** or **Later**. Installation is deferred while
a media download is running. Cadence verifies the package signature, asks for
system authorization, upgrades the existing Debian package and restarts. The
upgrade does not remove downloaded media or Qt preferences. Windows and
Android installers are not handled by this updater.

### Prepare a signed Debian release

1. On your trusted Debian build machine, install the prerequisites listed under
   **Build on Debian**. Set VERSION to the intended new version.
2. Run `./release-deb.sh` as your normal user. On first use, choose a passphrase
   for the encrypted RSA key. Enter it again when OpenSSL requests it. The script
   builds the package, tests its contents, signs it and verifies the signature.
   It does not install, push or publish anything.
3. Back up `~/.cadence-signing/update-private.pem` securely outside the repository.
   Keep the passphrase private. Reuse the same key for future releases. Commit
   only `update-public-key.pub` from the project root, so CI and other builders
   use the same verification key. A build without this public key cannot update.
   Existing installations without the updater need one manual installation.
4. In GitHub Releases create the tag `v$(cat VERSION)` (for example
   `v1.3.2`) from the tested desktop commit. Upload **both** the exact
   `cadence-audio_1.3.2_amd64.deb` and
   `cadence-audio_1.3.2_amd64.deb.sig` files, and enter the release notes.
   Publish as a stable release, marked latest. Keep the latest stable release
   in this shared repository supplied with the appropriate signed Debian
   asset; Android-only or Windows-only latest releases cannot update Debian.
   Do not publish the release before both files are attached.

If download, signature verification or system authorization fails, Cadence
does not install the update. No GitHub token is required. For testing, use
a disposable Debian VM with a working graphical polkit authentication agent:
install an updater-enabled older package, publish a signed newer release,
verify the **Later** and **Update now** flows, cancel authorization once,
then approve and confirm that the app restarts with the new version.
