import functools
import http.server
import subprocess
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from mutagen.mp3 import MP3
from yt_dlp.extractor.twitter import TwitterIE
from yt_dlp.utils import DownloadError

import engine


POST = 'https://x.com/example/status/1234567890'


class XTest(unittest.TestCase):
    def test_attachment_links(self):
        self.assertEqual(engine.parse_link(POST + '/video/2?s=20').url, POST + '/video/2')
        for suffix in ('/video/0', '/video/foo', '/video/1/2', 'abc'):
            self.assertIsNone(engine.parse_link(POST + suffix))

    def test_errors(self):
        cases = [
            ('Connection to api.x.com timed out', 'connect to X'),
            ('You are not authorized to view this protected tweet', 'protected'),
            ('Requested tweet is unavailable', 'unavailable'),
            ('No video could be found in this tweet', 'No video'),
            ('Video #2 is unavailable', 'video number'),
            ('HTTP Error 429: Too Many Requests', 'limiting requests'),
            ('HTTP Error 403: Forbidden', 'denied access'),
        ]
        for raw, expected in cases:
            with self.subTest(error=raw):
                self.assertIn(expected, engine.x_error_message(DownloadError(raw), False))
        self.assertIsNone(engine.x_error_message(DownloadError('disk full'), False))

    def test_chrome_is_optional(self):
        # Don't access an actual browser profile or read cookies during testing.
        with TemporaryDirectory() as tmp, patch.object(engine.yt_dlp, 'YoutubeDL') as ydl, \
                patch.object(engine, 'chrome_profile_available', return_value=True):
            ydl.return_value.__enter__.return_value.extract_info.side_effect = DownloadError(
                'This post requires authentication')
            for enabled, text in [(False, 'Use Chrome cookies'), (True, 'signed-in Chrome')]:
                with self.assertRaisesRegex(ValueError, text):
                    engine.download(POST, Path(tmp), 192, enabled, Mock(), Mock())
                options = ydl.call_args.args[0]
                self.assertEqual(options.get('cookiesfrombrowser'), ('chrome',) if enabled else None)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_post_downloads(self):
        # Use the real X extractor with a local substitute for the status API.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp)
            with http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
                media = []
                for index, size in enumerate(['320x180', '640x360'], start=1):
                    (folder / size).mkdir()
                    subprocess.run([engine.converter(), '-nostdin', '-loglevel', 'error',
                                    '-f', 'lavfi', '-i', f'color=blue:s={size}:d=1',
                                    '-f', 'lavfi', '-i', 'sine=duration=1',
                                    '-c:v', 'libx264', '-c:a', 'aac', folder/size/'clip.mp4'],
                                   check=True)
                    url = f'http://127.0.0.1:{server.server_port}/{size}/clip.mp4'
                    media.append(dict(id=index, id_str=str(index), type='video',
                                      video_info={'variants': [{'url': url, 'bitrate': 450000}]}))

                def post(_):
                    return dict(full_text='Test post', user={'name': 'Example'},
                                extended_entities={'media': media})

                def download(suffix='', limit=None):
                    return engine.download(POST + suffix, folder, 192, False, Mock(), Mock(),
                                           video_limit=limit)

                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    with patch.object(TwitterIE, '_extract_status', side_effect=post):
                        self.assertEqual(engine.probe_video(download(limit=720)), (180, True))
                        self.assertEqual(engine.probe_video(download('/video/2', 720)), (360, True))
                        media.pop()
                        mp3 = download()
                        self.assertEqual(mp3.suffix, '.mp3')
                        self.assertGreater(MP3(mp3).info.length, 0.9)
                        self.assertFalse(list(folder.glob('.cadence-*')))
                finally:
                    server.shutdown()
