import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import yt_dlp
from mutagen import MutagenError
from mutagen.id3 import APIC, Frames, ID3, USLT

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


# Only remove promotional suffixes. Keep qualifiers like "Live" and "Remix".
PROMO = re.compile(
    r'\s*[\[(]\s*(?:official (?:music )?(?:video|audio|lyric video)|'
    r'lyrics?|lyric video|hd|4k)\s*[\])]\s*$', re.I)


def track_tags(info):
    def value(*keys):
        for key in keys:
            item = info.get(key)
            if isinstance(item, (list, tuple)):
                item = ', '.join(x.strip() for x in item if isinstance(x, str) and x.strip())
            if isinstance(item, (str, int)) and str(item).strip():
                return str(item).strip()
        return ''

    title = value('track')
    artist = value('artists', 'artist')
    if not title:
        original = value('title')
        title = original
        while PROMO.search(title):
            title = PROMO.sub('', title)
        title = title.strip() or original
        parts = re.split(r'\s+[-–—]\s+', title, maxsplit=1)
        if len(parts) == 2 and (not artist or parts[0].casefold() == artist.casefold()):
            artist = artist or parts[0]
            title = parts[1]
    if not artist:
        channel = value('channel', 'uploader')
        if channel.endswith(' - Topic'):
            artist = channel.removesuffix(' - Topic')
    tags = {'TIT2': title, 'TPE1': artist, 'TALB': value('album'),
            'TPE2': value('album_artist'), 'TCON': value('genres', 'genre')}
    year = value('release_year', 'release_date')[:4]
    if re.fullmatch(r'[1-9]\d{3}', year):
        tags['TDRC'] = year
    for key, field in [('TRCK', 'track_number'), ('TPOS', 'disc_number')]:
        number = value(field)
        if re.fullmatch(r'[1-9]\d*(?:/[1-9]\d*)?', number):
            tags[key] = number
    return {key: text for key, text in tags.items() if text}


def cover_image(ydl, info):
    url = info.get('thumbnail')
    if not url:
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or not (parsed.hostname or '').endswith(
                ('.ytimg.com', '.ggpht.com', '.googleusercontent.com')):
            return None
        limit = 5 * 1024 * 1024
        with ydl.urlopen(url) as response:
            data = response.read(limit + 1)
        if not data or len(data) > limit:
            return None
        result = subprocess.run(
            [converter(), '-loglevel', 'error', '-f', 'image2pipe', '-i', 'pipe:0',
             '-frames:v', '1', '-vf', 'scale=1000:1000:force_original_aspect_ratio=decrease',
             '-c:v', 'mjpeg', '-q:v', '3', '-f', 'image2pipe', 'pipe:1'],
            input=data, capture_output=True, timeout=8)
        if result.returncode == 0 and result.stdout.startswith(b'\xff\xd8'):
            return result.stdout
    except Exception:
        # Artwork is optional, including when the thumbnail request fails.
        return None


def embed_metadata(output, info, cover):
    # Keep the playable original until the tag write has completed.
    tagged = output.with_suffix('.tagged.mp3')
    try:
        shutil.copyfile(output, tagged)
        tags = ID3(tagged)
        for frame, text in track_tags(info).items():
            tags.add(Frames[frame](encoding=1, text=[text]))
        lyrics = info.get('lyrics')
        if isinstance(lyrics, str) and lyrics.strip():
            tags.add(USLT(encoding=1, lang='und', text=lyrics.strip()))
        if cover:
            tags.add(APIC(encoding=0, mime='image/jpeg', type=3, data=cover))
        tags.save(tagged, v2_version=3)
        tagged.replace(output)
    except (OSError, MutagenError, ValueError, TypeError) as exc:
        logging.warning('Could not write optional MP3 metadata: %s', exc)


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
            update(100, 'Fetching cover art…')
            cover = cover_image(ydl, info)
        check()
        src = Path(info['requested_downloads'][0]['filepath'])
        update(100, 'Converting to MP3…')
        output = Path(tmp) / 'converted.mp3'
        convert(src, output, rate, info['title'], check)
        check()
        update(100, 'Adding track information…')
        embed_metadata(output, info, cover)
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
