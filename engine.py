import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import yt_dlp

ROOT = Path(__file__).resolve().parent
DENO = ROOT / 'bin/deno'


def valid_url(url):
    try:
        u = urlsplit(url)
        host = u.hostname or ''
        return (u.scheme in ('http', 'https') and not u.username
                and host in ('youtube.com', 'www.youtube.com', 'music.youtube.com',
                             'm.youtube.com', 'youtu.be', 'www.youtu.be')
                and bool(u.path.strip('/')) and not any(c.isspace() for c in url))
    except ValueError:
        return False


def converter():
    if (ROOT / 'bin/media/ffmpeg').exists():
        return ROOT / 'bin/media/ffmpeg'
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def convert(source, target, rate, title, check):
    command = [converter(), '-nostdin', '-loglevel', 'error', '-i', source,
               '-map', '0:a:0', '-vn', '-c:a', 'libmp3lame', '-b:a', f'{rate}k',
               '-metadata', f'title={title}', target]
    with subprocess.Popen(command, stderr=subprocess.PIPE, text=True) as process:
        try:
            while True:
                try:
                    _, error = process.communicate(timeout=.2)
                    break
                except subprocess.TimeoutExpired:
                    check()
        finally:
            if process.poll() is None:
                process.kill()
        if process.returncode:
            raise RuntimeError(error or 'Audio conversion failed.')


def download(url, folder, rate, chrome, update, check):
    if not valid_url(url):
        raise ValueError('Enter a YouTube video link.')
    folder.mkdir(parents=True, exist_ok=True)

    def progress(data):
        check()
        if data['status'] == 'downloading':
            total = data.get('total_bytes') or data.get('total_bytes_estimate')
            percent = min(99, int(100 * data['downloaded_bytes'] / total)) if total else -1
            speed = data.get('speed')
            update(percent, 'Downloading' + (f'   ·   {speed / 1048576:.1f} MB/s' if speed else ''))

    with TemporaryDirectory(dir=folder, prefix='.cadence-') as tmp:
        opts = dict(format='bestaudio/best', paths={'home': tmp},
                    outtmpl='%(title).150B [%(id)s].%(ext)s', noplaylist=True,
                    playlistend=1, quiet=True, noprogress=True, no_color=True,
                    socket_timeout=15, retries=3, fixup='never', ffmpeg_location=str(converter()),
                    js_runtimes={'deno': {'path': str(DENO)}}, progress_hooks=[progress])
        if chrome:
            opts['cookiesfrombrowser'] = ('chrome',)
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
        check()
        if 'entries' in info:
            info = next(iter(info['entries']))
        src = Path(info['requested_downloads'][0]['filepath'])
        update(100, 'Converting to MP3…')
        output = Path(tmp) / 'converted.mp3'
        convert(src, output, rate, info['title'], check)
        check()
        for n in range(1, 10000):
            dest = folder / (src.stem + (f' ({n})' if n > 1 else '') + '.mp3')
            try:
                with dest.open("xb"):
                    pass
            except FileExistsError:
                continue
            try:
                os.replace(output, dest)
            except OSError:
                dest.unlink()
                raise
            return dest
        raise RuntimeError('Too many copies of this track.')
