import functools
import io
import http.server
import subprocess
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from mutagen.id3 import ID3
from yt_dlp.extractor.soundcloud import SoundcloudIE

import engine


class AudioTest(unittest.TestCase):
    def test_links(self):
        self.assertTrue(engine.valid_url('https://youtu.be/abcdefg'))
        self.assertFalse(engine.valid_url('https://youtube.com.example.org/watch'))
        self.assertFalse(engine.valid_url('file:///tmp/test'))

    def test_fallback_tags(self):
        self.assertEqual(engine.track_tags({
            'title': 'Band – Tune (Live) (Official Music Video) [HD]',
            'channel': 'Video Channel', 'upload_date': '20240101'}),
            {'TPE1': 'Band', 'TIT2': 'Tune (Live)'})
        self.assertEqual(engine.track_tags({'title': 'Song', 'channel': 'Label'}),
                         {'TIT2': 'Song'})
        self.assertEqual(engine.track_tags({'title': 'Song', 'channel': 'Band - Topic'}),
                         {'TIT2': 'Song', 'TPE1': 'Band'})

    def test_unavailable_cover(self):
        ydl = Mock()
        ydl.urlopen.side_effect = OSError('offline')
        self.assertIsNone(engine.cover_image(ydl, {'thumbnail': 'https://i.ytimg.com/a.jpg'}))

    def test_mp3_tags_and_cover(self):
        info = {'track': 'Song (Remix)', 'title': 'Unrelated video title',
                'artists': ['A', 'B'], 'album': 'First', 'album_artist': 'A',
                'release_date': '20200612', 'genre': 'Pop', 'track_number': 3,
                'disc_number': 1, 'lyrics': 'A line', 'thumbnail': 'https://i.ytimg.com/a.jpg'}
        image = subprocess.check_output([engine.converter(), '-loglevel', 'error',
            '-f', 'lavfi', '-i', 'color=blue:s=200x100', '-frames:v', '1',
            '-c:v', 'mjpeg', '-f', 'image2pipe', 'pipe:1'])
        ydl = Mock()
        ydl.urlopen.return_value = io.BytesIO(image)
        cover = engine.cover_image(ydl, info)
        self.assertTrue(cover)
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / 'tone.wav'
            target = source.with_suffix('.mp3')
            subprocess.run([engine.converter(), '-loglevel', 'error', '-f', 'lavfi',
                            '-i', 'sine=duration=1', source], check=True)
            engine.convert(source, target, 192, info['title'], lambda: None)
            original = target.read_bytes()
            with patch.object(engine.ID3, 'save', side_effect=OSError('disk full')):
                with self.assertLogs(level='WARNING'):
                    engine.embed_metadata(target, info, cover)
            self.assertEqual(target.read_bytes(), original)
            engine.embed_metadata(target, info, cover)
            tags = ID3(target)
            for field, expected in {'TIT2': 'Song (Remix)', 'TPE1': 'A, B',
                    'TALB': 'First', 'TPE2': 'A', 'TDRC': '2020', 'TCON': 'Pop',
                    'TRCK': '3', 'TPOS': '1'}.items():
                self.assertEqual(str(tags[field]), expected)
            self.assertEqual(tags.getall('APIC')[0].data, cover)
            self.assertEqual(tags.getall('USLT')[0].text, 'A line')

    def test_local_transfer(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'Música de prueba'
            subprocess.run([engine.converter(), '-loglevel', 'error', '-f', 'lavfi',
                            '-i', 'sine=duration=1', Path(tmp)/'tone.wav'], check=True)
            handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp)
            with http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    stream = f'http://127.0.0.1:{server.server_port}/tone.wav'
                    url = 'https://soundcloud.com/example/tone'
                    with patch.object(SoundcloudIE, 'extract', side_effect=lambda _: {
                            'id': '1234', 'title': 'Tone', 'uploader': 'Example',
                            'url': stream, 'vcodec': 'none', 'acodec': 'pcm_s16le'}):
                        def run():
                            return engine.download(url, folder, 192, False, Mock(), lambda: None)
                        first, second = run(), run()
                        self.assertEqual(str(ID3(first)['TPE1']), 'Example')
                        self.assertNotEqual(first, second)
                        self.assertGreater(first.stat().st_size, 20000)
                        self.assertEqual(first.read_bytes(), second.read_bytes())
                        self.assertEqual(first.read_bytes()[:3], b'ID3')
                        self.assertFalse(list(folder.glob('.cadence-*')))
                finally:
                    server.shutdown()


if __name__ == '__main__':
    unittest.main()
