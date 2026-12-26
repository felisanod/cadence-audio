import functools
import http.server
import subprocess
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch

from mutagen.mp3 import MP3
from yt_dlp.extractor.pinterest import PinterestIE

import engine


PIN = 'https://www.pinterest.com/pin/123456789/'
SHARE = 'https://pin.it/aBC-123'
REDIRECT = 'https://api.pinterest.com/url_shortener/aBC-123/redirect/'


def redirect(target):
    response = MagicMock()
    response.__enter__.return_value = response
    response.is_redirect = True
    response.headers = {'Location': target}
    return response


class PinterestTest(unittest.TestCase):
    def test_individual_pins_only(self):
        with patch.object(engine.requests, 'get') as get:
            for url in (PIN, PIN + 'sent/?sender=123', 'http://pinterest.com/pin/123456789',
                        'https://in.pinterest.com/pin/some-title--123456789/?src=abc',
                        'https://www.pinterest.de/pin/123456789/#fragment'):
                with self.subTest(url=url):
                    self.assertEqual(engine.parse_link(url), engine.MediaLink('Pinterest', PIN))
            self.assertEqual(engine.parse_link(SHARE + '/?share=1').url, SHARE)
            for url in ('https://pinterest.com/user/board/', 'https://pinterest.com/user/',
                        'https://pinterest.com/pin/create/button/', PIN + 'extra/',
                        PIN.rstrip('/') + 'abc', 'https://pin.it/a/b', 'https://pin.it/',
                        'https://pinterest.com.example.org/pin/123456789/',
                        'https://pin.it.example.org/code', 'https://user@pin.it/code'):
                with self.subTest(url=url):
                    self.assertIsNone(engine.parse_link(url))
            get.assert_not_called()

    def test_short_link_is_restricted_to_one_pin(self):
        with TemporaryDirectory() as tmp, patch.object(engine.requests, 'get') as get, \
                patch.object(engine.yt_dlp, 'YoutubeDL') as ydl:
            for target in ('https://www.pinterest.com/user/board/', SHARE, 'https://youtu.be/abc',
                           'https://example.org/pin/123/', 'https://api.pinterest.com/other'):
                with self.subTest(target=target):
                    get.reset_mock()
                    get.return_value = redirect(target)
                    with self.assertRaisesRegex(ValueError, 'single Pin'):
                        engine.download(SHARE, Path(tmp), 192, True, Mock(), Mock())
                    get.assert_called_once_with(SHARE, allow_redirects=False, stream=True, timeout=15)
            get.side_effect = engine.requests.Timeout()
            with self.assertRaisesRegex(ValueError, 'full link'):
                engine.download(SHARE, Path(tmp), 192, False, Mock(), Mock())
            ydl.assert_not_called()

    def test_image_only_pin(self):
        photo = {'id': '123456789', 'title': 'Photo', 'images': {}}
        with TemporaryDirectory() as tmp, patch.object(PinterestIE, '_call_api',
                                                       return_value={'data': photo}):
            with self.assertRaisesRegex(ValueError, 'video Pin'):
                engine.download(PIN, Path(tmp), 192, False, Mock(), Mock(), video_limit=720)
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_cover_host(self):
        ydl = Mock()
        ydl.urlopen.side_effect = OSError('offline')
        engine.cover_image(ydl, {'thumbnail': 'https://i.pinimg.com/picture.jpg'})
        engine.cover_image(ydl, {'thumbnail': 'https://i.pinimg.com.example.org/picture.jpg'})
        ydl.urlopen.assert_called_once_with('https://i.pinimg.com/picture.jpg')

    def test_video_and_story_pin_downloads(self):
        # Exercise the real Pinterest extractor and FFmpeg using local portrait clips.
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            folder = Path(tmp)
            handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp)
            server = stack.enter_context(http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)

            def clip(width, sound=True):
                name = f'pin-{width}.mp4'
                source = f'color=blue:s={width}x{width * 2}:d=1'
                audio = ['-f', 'lavfi', '-i', 'sine=duration=1', '-c:a', 'aac'] if sound else []
                subprocess.run([engine.converter(), '-nostdin', '-loglevel', 'error',
                                '-f', 'lavfi', '-i', source, *audio, '-c:v', 'libx264',
                                folder/name], check=True)
                return dict(width=width, height=width * 2, duration=1000,
                            url=f'http://127.0.0.1:{server.server_port}/{name}')

            def save(limit=None, url=PIN):
                return engine.download(url, folder, 192, False, Mock(), Mock(), video_limit=limit)

            data = dict(id='123456789', title='Portrait',
                        videos={'video_list': {'SD': clip(240), 'HD': clip(480)}})
            stack.enter_context(patch.object(PinterestIE, '_call_api', return_value={'data': data}))
            with patch.object(engine.requests, 'get', side_effect=[
                    redirect(REDIRECT), redirect(PIN + 'sent/?sender=123')]) as get:
                self.assertEqual(engine.probe_video(save(360, SHARE)), (240, True))
                self.assertEqual([c.args[0] for c in get.call_args_list], [SHARE, REDIRECT])
            self.assertEqual(engine.probe_video(save(0)), (480, True))
            audio = MP3(save())
            self.assertGreater(audio.info.length, 0.9)
            self.assertEqual(str(audio.tags['TIT2']), 'Portrait')

            del data['videos']
            block = {'video': {'video_list': {'silent': clip(360, sound=False)}}}
            data['story_pin_data'] = {'pages': [{'blocks': [block]}]}
            result = save(480)
            self.assertIn('[360p] [silent]', result.name)
            self.assertEqual(engine.probe_video(result), (360, False))
            with self.assertRaisesRegex(ValueError, 'no audio track'):
                save()
            self.assertFalse(list(folder.glob('.cadence-*')))
