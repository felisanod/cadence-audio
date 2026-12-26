import logging
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

import requests
import yt_dlp
from yt_dlp.cookies import CookieLoadError
from yt_dlp.extractor import get_info_extractor
from yt_dlp.utils import DownloadError
from mutagen import MutagenError
from mutagen.id3 import APIC, Frames, ID3, USLT

ROOT = Path(__file__).resolve().parent
EXE_SUFFIX = '.exe' if os.name == 'nt' else ''
DENO = ROOT / 'bin' / ('deno' + EXE_SUFFIX)
FFMPEG = ROOT / 'bin' / 'media' / ('ffmpeg' + EXE_SUFFIX)
PROCESS_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
VIDEO_RESOLUTIONS = (2160, 1440, 1080, 720, 480, 360, 240, 144)
PLATFORMS = {
    'YouTube': ('youtube.com', 'www.youtube.com', 'music.youtube.com', 'm.youtube.com',
                'youtu.be', 'www.youtu.be'),
    'TikTok': ('tiktok.com', 'www.tiktok.com', 'm.tiktok.com', 'vm.tiktok.com', 'vt.tiktok.com'),
    'Instagram': ('instagram.com', 'www.instagram.com'),
    'Facebook': ('facebook.com', 'www.facebook.com', 'm.facebook.com', 'web.facebook.com',
                 'fb.watch'),
    'X': ('x.com', 'www.x.com', 'm.x.com', 'mobile.x.com', 'twitter.com', 'www.twitter.com',
          'm.twitter.com', 'mobile.twitter.com'),
    'Pinterest': ('pinterest.com', 'www.pinterest.com', 'pin.it'),
    'SoundCloud': ('soundcloud.com', 'www.soundcloud.com', 'm.soundcloud.com',
                   'on.soundcloud.com'),
}
EXTRACTORS = {
    'TikTok': ('TikTok', 'TikTokVM'),
    'Instagram': ('Instagram',),
    'Facebook': ('Facebook', 'FacebookReel'),
    'X': ('Twitter',),
    'SoundCloud': ('Soundcloud',),
}
ARTWORK_DOMAINS = ('ytimg.com', 'ggpht.com', 'googleusercontent.com', 'sndcdn.com',
                   'twimg.com', 'fbcdn.net', 'cdninstagram.com', 'tiktokcdn.com',
                   'tiktokcdn-us.com', 'tiktokcdn-eu.com', 'pinimg.com')


class MediaLink(NamedTuple):
    platform: str
    url: str

    @property
    def audio_only(self):
        return self.platform == 'SoundCloud'


def platform_for_host(host):
    site = next((name for name, hosts in PLATFORMS.items() if host in hosts), None)
    if not site and host and re.fullmatch(r'(?:(?:www|m|[a-z]{2})\.)?pinterest\.[a-z.]+', host):
        # Recognize regional domains only when the bundled extractor supports them.
        if get_info_extractor('Pinterest').suitable(f'https://{host}/pin/1/'):
            return 'Pinterest'
    return site


def parse_pin(host, path):
    if host == 'pin.it':
        if re.fullmatch(r'/[A-Za-z0-9_-]+/?', path):
            return MediaLink('Pinterest', 'https://pin.it' + path.rstrip('/'))
        return None
    # A shared Pin may include a title slug, /sent/ and tracking parameters.
    # Keep only the numeric ID and reject extra paths instead of matching a prefix.
    pin = re.fullmatch(r'/pin/(?:(?:[\w-]|%[0-9a-fA-F]{2})+--)?([0-9]+)(?:/sent)?/?', path)
    if pin:
        return MediaLink('Pinterest', f'https://www.pinterest.com/pin/{pin[1]}/')
    return None


def parse_link(url):
    """Identify a single media link locally, without requesting the page."""
    if any(c.isspace() or ord(c) < 32 for c in url) or '\\' in url:
        return None
    try:
        u = urlsplit(url)
        host = u.hostname
        if (u.scheme not in ('https', 'http') or u.username is not None
                or u.port is not None or not u.path.strip('/')):
            return None
    except ValueError:
        return None
    site = platform_for_host(host)
    if not site:
        return None
    if site == 'Pinterest':
        return parse_pin(host, u.path)
    if host in ('tiktok.com', 'm.tiktok.com'):
        host = 'www.tiktok.com'
    if site == 'SoundCloud':
        u = u._replace(path=u.path.rstrip('/'), fragment='')
    if site == 'X':
        # yt-dlp accepts a matching URL prefix. Don't let a malformed media
        # number silently fall back to a different video in the same post.
        if not re.fullmatch(r'/(?:i/web/status|[^/]+/status|statuses)/[0-9]+'
                            r'(?:/(?:video|photo)/[1-9][0-9]*)?/?', u.path):
            return None
        u = u._replace(query='', fragment='')
    link = MediaLink(site, u._replace(netloc=host).geturl())
    if site == 'YouTube':
        # Keep watch links with playlist parameters in single-video mode.
        if host.endswith('youtu.be'):
            return link if re.fullmatch(r'/[\w-]+/?', u.path) else None
        if u.path.rstrip('/') == '/watch' and parse_qs(u.query).get('v'):
            return link
        return link if get_info_extractor('Youtube').suitable(link.url) else None
    # These share URLs redirect to the canonical post or track on the site.
    if host in ('fb.watch', 'on.soundcloud.com') or (
            site in ('Instagram', 'Facebook') and re.match(r'/share/(?:v|r|p|reel)/[^/]+', u.path)):
        return link
    if any(get_info_extractor(key).suitable(link.url) for key in EXTRACTORS[site]):
        return link
    return None


def valid_url(url):
    return parse_link(url) is not None


def resolve_pin_share(url, check):
    """Follow only Pinterest's shortener, never a board or an external redirect."""
    code = urlsplit(url).path.strip('/')
    api = f'https://api.pinterest.com/url_shortener/{code}/redirect/'
    for endpoint in (url, api):
        check()
        try:
            with requests.get(endpoint, allow_redirects=False, stream=True, timeout=15) as response:
                target = response.headers['Location'] if response.is_redirect else ''
        except requests.RequestException as exc:
            raise ValueError('Could not open the Pinterest share link. '
                             'Try the full link to the video Pin.') from exc
        if endpoint == url and target.rstrip('/') == api.rstrip('/'):
            continue
        link = parse_link(target)
        if link and link.platform == 'Pinterest' and urlsplit(link.url).hostname != 'pin.it':
            return link
        break
    raise ValueError('This Pinterest share link did not open a single Pin. '
                     'Copy the full link to a video Pin.')


def chrome_profile_available():
    """On Windows, check only the profile directory yt-dlp would use."""
    if sys.platform != 'win32':
        return True
    local = os.environ.get('LOCALAPPDATA')
    return bool(local and (Path(local) / 'Google/Chrome/User Data').is_dir())


def chrome_error_message(error):
    details = str(error).lower()
    if isinstance(error, CookieLoadError) or any(text in details for text in (
            'failed to load cookies', 'could not find chrome cookies database',
            'could not copy chrome cookie database')):
        return ('Cadence could not read the Chrome session. For a public link, '
                'turn off “Use Chrome cookies” and try again. For sign-in, '
                'check that Chrome has a profile on this system.')
    return None


def x_error_message(error, chrome):
    """Explain known X failures and preserve unrecognized downloader errors."""
    message = str(error).lower()
    if isinstance(error, TimeoutError) or any(term in message for term in (
            'timed out', 'timeout', 'connection refused', 'network is unreachable',
            'name resolution', 'failed to resolve', 'connection reset')):
        return ('Cadence couldn’t connect to X or its media servers. '
                'Check whether the post plays in your browser and try again later.')
    if 'http error 429' in message or 'rate limit' in message or 'rate-limit' in message:
        return 'X is limiting requests. Wait a while before trying again.'
    if 'protected tweet' in message or 'private account' in message:
        return ('This X post is protected. Only an account that can already view the post '
                'can access it. Check the post in Chrome before using Chrome cookies.')
    if any(term in message for term in ('sign in', 'log in', 'requires authentication',
                                        'not authorized', 'login required', 'http error 401')):
        if chrome:
            return 'X requires sign-in. Check that the post opens in your signed-in Chrome profile.'
        if not chrome_profile_available():
            return 'X requires sign-in. Cadence could not find a Windows Chrome profile.'
        return ('X requires sign-in. If you can view the post in Chrome, '
                'enable “Use Chrome cookies” and try again.')
    if 'no video could be found' in message or 'is not a video' in message:
        return 'No video was found at this X link. Select a post or attachment containing video.'
    if re.search(r'video #\d+ is unavailable', message):
        return 'That video number is unavailable. Copy the link to an existing video in the post.'
    if any(term in message for term in ('tweet is unavailable', 'tweet was deleted',
                                        'tweet not found', 'http error 404')):
        return 'This X post or its media is unavailable. Check the original link in your browser.'
    if 'http error 403' in message:
        return 'X denied access to the media. Check that you can play the post in your browser.'
    return None


def converter():
    if FFMPEG.is_file():
        return FFMPEG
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
        elif info.get('extractor_key') == 'Soundcloud':
            artist = value('uploader')
    tags = {'TIT2': title, 'TPE1': artist, 'TALB': value('album'),
            'TPE2': value('album_artists', 'album_artist'), 'TCON': value('genres', 'genre')}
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
        host = parsed.hostname or ''
        if (parsed.scheme != 'https' or parsed.username is not None or parsed.port is not None
                or not any(host == domain or host.endswith('.' + domain) for domain in ARTWORK_DOMAINS)):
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
            input=data, capture_output=True, timeout=8, creationflags=PROCESS_FLAGS)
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
    with subprocess.Popen(command, stderr=subprocess.PIPE, encoding='utf-8',
                          errors='replace', creationflags=PROCESS_FLAGS) as process:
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


def video_formats(formats, limit, *, allow_silent=False):
    """Choose one combined stream or a video and its separate soundtrack."""
    # yt-dlp orders streams from worst to best. Keep its preference for language
    # and quality when multiple streams have the same resolution and codec.
    ranked = list(reversed(formats))
    audio = next((f for f in ranked if f.get('vcodec') == 'none'
                  and f.get('acodec') != 'none'), None)
    silent = allow_silent and all(f.get('acodec') == 'none' for f in ranked)
    candidates = [f for f in ranked if f.get('vcodec') != 'none'
                  and (not limit or resolution(f) <= limit)
                  and (f.get('acodec') != 'none' or audio or silent)]
    if not candidates:
        if limit:
            raise ValueError(f'No video with sound available up to {limit}p. '
                             'Try a higher resolution or Best available.')
        raise ValueError('No video with sound is available for this link.')

    def preference(fmt):
        return (resolution(fmt), fmt.get('fps') or 0,
                (fmt.get('vcodec') or '').startswith(('avc', 'h264')))

    video = max(candidates, key=preference)
    return [video, audio] if audio and video.get('acodec') == 'none' else [video]


def probe_video(path):
    """Read stream headers with bundled FFmpeg when a post omits media details."""
    result = subprocess.run(
        [converter(), '-nostdin', '-v', 'error', '-i', path, '-map', '0:v:0',
         '-map', '0:a:0?', '-frames:v', '1', '-frames:a', '1', '-c', 'copy',
         '-f', 'framecrc', '-'], capture_output=True, encoding='utf-8', errors='replace',
        timeout=15, creationflags=PROCESS_FLAGS)
    dimensions = re.search(r'#dimensions 0: (\d+)x(\d+)', result.stdout)
    if result.returncode or not dimensions:
        raise ValueError('Could not read the video. Try a direct link to a video post.')
    return min(map(int, dimensions.groups())), '#media_type 1: audio' in result.stdout


def save_video(streams, target, title, check, *, silent=False):
    # Download each stream separately so cancellation also works during muxing.
    command = [converter(), '-nostdin', '-loglevel', 'error']
    for stream in streams:
        command.extend(['-i', stream['filepath']])
    audio_codec = streams[-1].get('acodec') or ''
    audio_args = (['-c:a', 'copy'] if audio_codec.startswith(('mp4a', 'aac'))
                  else ['-c:a', 'aac', '-b:a', '192k'])
    command.extend(['-map', '0:v:0', '-c:v', 'copy'])
    if not silent:
        command.extend(['-map', f'{len(streams)-1}:a:0', *audio_args])
    command.extend(['-movflags', '+faststart',
                    '-metadata', f'title={title}', target])
    run_ffmpeg(command, check)


def resolve_media(url, update, check):
    check()
    link = parse_link(url)
    if not link:
        raise ValueError('Paste a supported link to a video, post or track.')
    if urlsplit(link.url).hostname == 'pin.it':
        update(-1, 'Opening Pinterest share link…')
        link = resolve_pin_share(link.url, check)
        check()
    return link


def media_options(chrome, **options):
    opts = dict(noplaylist=True, playlist_items='1', quiet=True, noprogress=True,
                no_color=True, socket_timeout=15, retries=3, fixup='never',
                ffmpeg_location=str(converter()), js_runtimes={'deno': {'path': str(DENO)}},
                **options)
    if chrome:
        opts['cookiesfrombrowser'] = ('chrome',)
    return opts


def extract_media(ydl, link, chrome, check, *, download):
    """Use the same first item and site-specific errors for previews and downloads."""
    check()
    try:
        info = ydl.extract_info(link.url, download=download)
    except (DownloadError, CookieLoadError, TimeoutError) as exc:
        message = chrome_error_message(exc) if chrome else None
        if not message and link.platform == 'X':
            message = x_error_message(exc, chrome)
        if (not message and link.platform == 'Pinterest'
                and 'no video formats' in str(exc).lower()):
            message = ('No playable video found in this Pin. '
                       'Choose a Pinterest video Pin instead of a still image.')
        if message:
            raise ValueError(message) from exc
        raise
    check()
    while info and 'entries' in info:
        info = next(iter(info['entries'] or []), None)
    if not info or (download and not info.get('requested_downloads')):
        raise ValueError(f'No downloadable media found. Try a direct {link.platform} link.')
    return info


class MediaPreview(NamedTuple):
    title: str
    creator: str
    duration: str
    video: str
    audio: str
    thumbnail: bytes | None


def preview_details(info, audio_only, thumbnail):
    """Keep display data only. Stream URLs and request headers stay out of the UI."""
    def field(*names, default):
        for name in names:
            value = info.get(name)
            if isinstance(value, str) and value.strip():
                return ' '.join(value.split())
        return default

    def positive(value):
        return isinstance(value, (int, float)) and value > 0 and math.isfinite(value)

    seconds = info.get('duration')
    duration = 'Duration unknown'
    if info.get('is_live'):
        duration = 'Live'
    elif positive(seconds):
        hours, rest = divmod(round(seconds), 3600)
        minutes, seconds = divmod(rest, 60)
        duration = (f'{hours}:{minutes:02}' if hours else str(minutes)) + f':{seconds:02}'

    formats = [f for f in info.get('formats') or [info]
               if not f.get('has_drm') and f.get('vcodec') != 'images'
               and f.get('ext') != 'mhtml']
    videos = [f for f in formats if not audio_only and f.get('vcodec') != 'none']
    audio = [f for f in formats if f.get('acodec') != 'none']
    sizes = {size for size in map(resolution, videos) if positive(size)}
    rates = set()
    for f in audio:
        # Combined-stream tbr includes the video bitrate.
        rate = f.get('abr') or (f.get('tbr') if f.get('vcodec') == 'none' else None)
        if positive(rate):
            rates.add(round(rate))
    video_text = '  ·  '.join(f'{n}p' for n in sorted(sizes, reverse=True))
    audio_text = '  ·  '.join(f'{n} kbps' for n in sorted(rates, reverse=True))
    return MediaPreview(
        field('title', 'track', default='Untitled'),
        field('channel', 'uploader', 'creator', 'artist', 'uploader_id', default='Unknown creator'),
        duration, video_text or ('Resolution unknown' if videos else ''),
        audio_text or ('Bitrate unknown' if audio else 'No audio track'), thumbnail)


def preview(url, chrome, update, check):
    link = resolve_media(url, update, check)
    opts = media_options(chrome, skip_download=True, check_formats=False, format='best*')
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = extract_media(ydl, link, chrome, check, download=False)
        update(-1, 'Loading thumbnail…')
        thumbnail = cover_image(ydl, info)
        check()
        return preview_details(info, link.audio_only, thumbnail)


def download(url, folder, rate, chrome, update, check, *, video_limit=None):
    link = resolve_media(url, update, check)
    # None keeps the original MP3 mode. Zero means unrestricted video.
    video = video_limit is not None
    if video and link.audio_only:
        raise ValueError('SoundCloud tracks are available as MP3 only.')
    folder.mkdir(parents=True, exist_ok=True)
    selected = []

    def select_video(ctx):
        check()
        selected[:] = video_formats(ctx['formats'], video_limit,
                                    allow_silent=link.platform != 'YouTube')
        return selected

    def select_audio(ctx):
        check()
        choices = [f for f in reversed(ctx['formats']) if f.get('acodec') != 'none']
        if not choices:
            raise ValueError('This post has no audio track. Choose Video · MP4 instead.')
        return [next((f for f in choices if f.get('vcodec') == 'none'), choices[0])]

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
        # Leave space for temporary files and duplicate suffixes on Windows.
        name = ('%(title).100B [%(id).32B]' if os.name == 'nt'
                else '%(title).150B [%(id).64B]')
        opts = media_options(chrome, format=select_video if video else select_audio,
                             paths={'home': tmp}, progress_hooks=[progress],
                             outtmpl='stream-%(format_id)s.%(ext)s' if video else name + '.%(ext)s')
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = extract_media(ydl, link, chrome, check, download=True)
            streams = info['requested_downloads']
            if video:
                stem = Path(ydl.prepare_filename(info, outtmpl=name + '.mp4')).stem
                size = resolution(selected[0])
            else:
                src = Path(streams[0]['filepath'])
                # Direct Pinterest MP4s can omit codec details even for silent Pins.
                if link.platform == 'Pinterest' and streams[0].get('acodec') is None:
                    if not probe_video(src)[1]:
                        raise ValueError('This Pin has no audio track. Choose Video · MP4 instead.')
                update(-1, 'Fetching cover art…')
                cover = cover_image(ydl, info)
        check()
        if video:
            silent = False
            if not size or (len(streams) == 1 and selected[0].get('acodec') in (None, 'none')):
                update(-1, 'Checking video details…')
                size, has_audio = probe_video(streams[0]['filepath'])
                silent = len(streams) == 1 and not has_audio
                if video_limit and size > video_limit:
                    raise ValueError(f'This video is {size}p, above your {video_limit}p limit. '
                                     'Choose a higher limit or Best available.')
            stem += f' [{size}p]' + (' [silent]' if silent else '')
            update(-1, 'Saving silent MP4…' if silent else 'Preparing MP4 with audio…')
            output = Path(tmp) / 'converted.mp4'
            save_video(streams, output, info['title'], check, silent=silent)
        else:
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
