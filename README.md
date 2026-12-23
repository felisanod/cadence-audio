# Cadence Audio

Cadence saves individual YouTube videos as MP3 files on amd64 Debian desktops. Choose a bitrate and destination, then paste a video link and press Enter. The default is 192 kbps in `~/Music/YouTube Audio`. Chrome session access is optional and resets on launch.

## Develop

Clone the repository and install the build prerequisites on Debian.

```sh
git clone https://github.com/felisanod/cadence-audio.git
cd cadence-audio
sudo apt install python3-venv curl openssl unzip dpkg
./prepare.sh
./build-deb.sh
```

Preparation downloads the runtime dependencies, including Deno and FFmpeg. The package build then runs offline. For development, extract the package once and run the current source using its private Python environment.

```sh
dpkg-deb -x dist/cadence-audio_1.0.0_amd64.deb build/check
python_app=build/check/opt/cadence/runtime/bin/python3.12
"$python_app" test_audio.py
"$python_app" dwn.py
```

Edit `dwn.py` for the Qt interface and `engine.py` for downloading and conversion. Run the tests before opening a pull request. Work on a branch created with `git switch -c feature/your-change` and push it with `git push -u origin HEAD`. Keep generated dependencies and installers out of Git.

## Install a local build

```sh
sudo apt install ./dist/cadence-audio_1.0.0_amd64.deb
```

Launch Cadence from the application menu or run `cadence`. The package includes Python, PyQt5/Qt, yt-dlp, EJS, Deno and FFmpeg with LAME. It uses the desktop's shared libraries and file manager. YouTube downloads require network access and may require sign-in.

## Automatic MP3 tags

New downloads use YouTube's track, artist, album, album artist, release year, genre, track and disc numbers, and lyrics when supplied. Cadence embeds the video thumbnail as cover art when available. Missing fields stay blank, except that Cadence can infer artist and title from an “Artist – Song” video title or artist from a “– Topic” channel. It strips common promotional suffixes from fallback titles. File names and existing downloads stay unchanged.
