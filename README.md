# Cadence

Cadence saves individual YouTube links as MP3 audio or MP4 video on amd64 Debian desktops. Paste a link, select a mode and quality, then press Enter in the link field or click the download button.

- **Audio · MP3** starts at 192 kbps and saves to `~/Music/YouTube Audio`.
- **Video · MP4** starts at 1080p and saves to `~/Videos/YouTube Videos`. Choose 144p, 240p, 360p, 480p, 720p, 1080p, 1440p, 2160p (4K), or **Best available**.

Cadence uses the highest available resolution at or below your limit, without upscaling. If none fits, choose a higher limit. Portrait videos use the shorter edge. The filename includes the selected resolution when known. Cadence combines separate streams when needed, copies the video without re-encoding, and saves AAC audio. Some high-resolution videos require a player that supports VP9 or AV1.

Cadence remembers the last download mode and separate quality and folder choices for audio and video. Chrome session access is optional and resets on launch.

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
dpkg-deb -x dist/cadence-audio_1.1.0_amd64.deb build/check
python_app=build/check/opt/cadence/runtime/bin/python3.12
"$python_app" -m unittest discover -v
"$python_app" dwn.py
```

Edit `dwn.py` for the Qt interface and `engine.py` for downloading and conversion. Run the tests before opening a pull request. Work on a branch created with `git switch -c feature/your-change` and push it with `git push -u origin HEAD`. Keep generated dependencies and installers out of Git.

## Install a local build

```sh
sudo apt install ./dist/cadence-audio_1.1.0_amd64.deb
```

Launch Cadence from the application menu or run `cadence`. The package includes Python, PyQt5/Qt, yt-dlp, EJS, Deno and FFmpeg with LAME. It uses the desktop's shared libraries and file manager. YouTube downloads require network access and may require sign-in.

## Automatic MP3 tags

New downloads use YouTube's track, artist, album, album artist, release year, genre, track and disc numbers, and lyrics when supplied. Cadence embeds the video thumbnail as cover art when available. Missing fields stay blank, except that Cadence can infer artist and title from an “Artist – Song” video title or artist from a “– Topic” channel. It strips common promotional suffixes from fallback titles. File names and existing downloads stay unchanged.
