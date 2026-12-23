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
VIDEO_RESOLUTIONS = (2160, 1440, 1080, 720, 480, 360, 240, 144)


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
    run_ffmpeg(command, check)


def run_ffmpeg(command, check):
    check()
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
            raise RuntimeError(error or 'Media conversion failed.')


def resolution(fmt):
    # Use the short edge, so a 720 x 1280 Short counts as 720p.
    return min((n for n in (fmt.get('height'), fmt.get('width')) if n), default=0)


def video_formats(formats, limit):
    """Choose one combined stream or a video and its separate soundtrack."""
    # yt-dlp orders streams from worst to best. Keep its preference for language
    # and quality when multiple streams have the same resolution and codec.
    ranked = list(reversed(formats))
    audio = next((f for f in ranked if f.get('vcodec') == 'none'
                  and f.get('acodec') != 'none'), None)
    candidates = [f for f in ranked if f.get('vcodec') != 'none'
                  and (not limit or 0 < resolution(f) <= limit)
                  and (f.get('acodec') != 'none' or audio)]
    if not candidates:
        if limit:
            raise ValueError(f'No video with sound available up to {limit}p. '
                             'Try a higher resolution or Best available.')
        raise ValueError('No video with sound is available for this link.')

    def preference(fmt):
        return (resolution(fmt), fmt.get('fps') or 0,
                (fmt.get('vcodec') or '').startswith(('avc', 'h264')))

    video = max(candidates, key=preference)
    return [video, audio] if video.get('acodec') == 'none' else [video]


def save_video(streams, target, title, check):
    # Download each stream separately so cancellation also works during muxing.
    command = [converter(), '-nostdin', '-loglevel', 'error']
    for stream in streams:
        command.extend(['-i', stream['filepath']])
    audio_codec = streams[-1].get('acodec') or ''
    audio_args = (['-c:a', 'copy'] if audio_codec.startswith(('mp4a', 'aac'))
                  else ['-c:a', 'aac', '-b:a', '192k'])
    command.extend(['-map', '0:v:0', '-map', f'{len(streams)-1}:a:0',
                    '-c:v', 'copy', *audio_args, '-movflags', '+faststart',
                    '-metadata', f'title={title}', target])
    run_ffmpeg(command, check)


def download(url, folder, rate, chrome, update, check, *, video_limit=None):
    if not valid_url(url):
        raise ValueError('Enter a YouTube video link.')
    # None keeps the original MP3 mode. Zero means unrestricted video.
    video = video_limit is not None
    folder.mkdir(parents=True, exist_ok=True)
    selected = []

    def select_video(ctx):
        check()
        selected[:] = video_formats(ctx['formats'], video_limit)
        return selected

    def progress(data):
        check()
        if data['status'] == 'downloading':
            total = data.get('total_bytes') or data.get('total_bytes_estimate')
            percent = min(99, int(100 * data['downloaded_bytes'] / total)) if total else -1
            speed = data.get('speed')
            label = 'Downloading'
            if selected:
                size = resolution(selected[0])
                label = f'Downloading {size}p video' if size else 'Downloading video'
                if len(selected) == 2:
                    if data['info_dict'].get('vcodec') == 'none':
                        label = 'Downloading audio (2/2)'
                    else:
                        label += ' (1/2)'
            update(percent, label + (f'   ·   {speed / 1048576:.1f} MB/s' if speed else ''))

    with TemporaryDirectory(dir=folder, prefix='.cadence-') as tmp:
        name = '%(title).150B [%(id)s]'
        opts = dict(format=select_video if video else 'bestaudio/best', paths={'home': tmp},
                    outtmpl='stream-%(format_id)s.%(ext)s' if video else name + '.%(ext)s',
                    noplaylist=True,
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
            streams = info['requested_downloads']
            if video:
                stem = Path(ydl.prepare_filename(info, outtmpl=name + '.mp4')).stem
                size = resolution(selected[0])
                if size:
                    stem += f' [{size}p]'
            else:
                update(-1, 'Fetching cover art…')
                cover = cover_image(ydl, info)
        check()
        if video:
            update(-1, 'Preparing MP4 with audio…')
            output = Path(tmp) / 'converted.mp4'
            save_video(streams, output, info['title'], check)
        else:
            src = Path(streams[0]['filepath'])
            stem = src.stem
            update(-1, 'Converting to MP3…')
            output = Path(tmp) / 'converted.mp3'
            convert(src, output, rate, info['title'], check)
            check()
            update(-1, 'Adding track information…')
            embed_metadata(output, info, cover)
        check()
        for n in range(1, 10000):
            dest = folder / (stem + (f' ({n})' if n > 1 else '') + output.suffix)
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
        raise RuntimeError('Too many copies of this file.')
