# Cadence

**[Code signing policy](https://github.com/felisanod/cadence-audio/blob/desktop/CODE_SIGNING.md)** · [Privacy policy](https://github.com/felisanod/cadence-audio/blob/desktop/PRIVACY.md) · [Downloads](https://github.com/felisanod/cadence-audio/releases)

Cadence saves individual media links as MP3 audio or MP4 video. The [desktop branch](https://github.com/felisanod/cadence-audio/tree/desktop) has the current source and build instructions for Windows and Debian.

- [Debian v1.3.2](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.2) includes the signed package and its detached signature for in-app updates.
- [Windows v1.3.1](https://github.com/felisanod/cadence-audio/releases/tag/v1.3.1) is the latest published Windows installer. It is unsigned. Windows v1.3.2 is for testing only.

## Using Cadence

Paste a link, check the detected site, and select a format and quality. Press Enter or click the download button.

| Site | Link to paste |
| --- | --- |
| YouTube | Video, Short or YouTube Music link |
| TikTok | Video or shared video link |
| Instagram | Reel or video post |
| Facebook | Watch video, Reel or video post |
| X (Twitter) · Experimental | Post containing a video or a link to a specific video in the post |
| SoundCloud | Individual track, MP3 only |

Use a direct link if a share link fails to redirect. For multi-item posts, Cadence requests the first item by default. Availability depends on the site, network, sign-in requirements and the bundled yt-dlp version.

### X (Twitter)

Paste a post URL from `x.com` or `twitter.com`. To select a specific video, copy its link including the attachment number, for example `/status/123456/video/2`. Text and photo posts without playable media cannot be converted to MP3 or MP4.

If X asks for sign-in, verify that you can play the post in Chrome before enabling **Use Chrome cookies**. Cookies are optional and cannot fix a connection timeout. If Cadence cannot reach X, check whether the post plays in a browser on the same network and try again later.

- **Audio · MP3** starts at 192 kbps and defaults to `~/Music/Cadence`. SoundCloud links automatically select this mode.
- **Video · MP4** starts at 1080p and defaults to `~/Videos/Cadence`. Choose 144p, 240p, 360p, 480p, 720p, 1080p, 1440p, 2160p (4K), or **Best available**.

Cadence uses the highest available resolution at or below your limit, without upscaling. If a site omits dimensions, Cadence checks the downloaded stream before saving it and rejects videos above the limit. Portrait videos use the shorter edge. Cadence combines separate streams when needed, copies the video without re-encoding and saves AAC audio. Silent posts have `[silent]` in the filename. Some high-resolution videos require a player that supports VP9 or AV1.

Cadence remembers separate quality and folder choices for audio and video. Previously selected folders stay in use. Chrome session access is optional and resets on launch or when you switch sites.

## Develop

Clone the repository and install the build prerequisites on Debian.

```sh
git clone https://github.com/felisanod/cadence-audio.git
cd cadence-audio
git switch desktop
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

Edit `dwn.py` for the Qt interface and `engine.py` for downloading and conversion. Run the tests before opening a pull request. Work on a branch created with `git switch -c feature/your-change` and push it with `git push -u origin HEAD`. Keep generated dependencies and installers out of Git.

## Install a local build

```sh
sudo apt install "./dist/cadence-audio_$(cat VERSION)_amd64.deb"
```

Launch Cadence from the application menu or run `cadence`. The package includes Python, PyQt5/Qt, yt-dlp, EJS, Deno and FFmpeg with LAME. It uses the desktop's shared libraries and file manager.

## Automatic MP3 tags

New downloads use the source's track, artist, album, album artist, release year, genre, track and disc numbers, and lyrics when supplied. Cadence embeds artwork from supported image hosts when available. It can infer artist and title from an “Artist – Song” title, a YouTube Topic channel or the SoundCloud uploader. It strips common promotional suffixes from fallback titles. Existing files stay unchanged.
