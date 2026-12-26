import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from yt_dlp.extractor import get_info_extractor

import engine


class PlatformTest(unittest.TestCase):
    def test_chrome_errors_on_all_sites(self):
        with TemporaryDirectory() as tmp, patch.object(engine.yt_dlp, 'YoutubeDL') as ydl:
            extract = ydl.return_value.__enter__.return_value.extract_info
            for error in (engine.CookieLoadError('failed to load cookies'),
                          engine.DownloadError('ERROR: could not find chrome cookies database '
                                               'in "C:\\Users\\Example\\AppData"')):
                extract.side_effect = error
                for url in ('https://youtu.be/abcdefg', 'https://x.com/example/status/123'):
                    with self.subTest(url=url, error=error):
                        with self.assertRaisesRegex(ValueError, 'Use Chrome cookies') as raised:
                            engine.download(url, Path(tmp), 192, True, Mock(), Mock())
                        self.assertNotIn('AppData', str(raised.exception))
            extract.side_effect = engine.DownloadError('Connection refused')
            with self.assertRaisesRegex(engine.DownloadError, 'Connection refused'):
                engine.download('https://youtu.be/abcdefg', Path(tmp), 192, True, Mock(), Mock())

    def test_direct_links_match_bundled_extractors(self):
        cases = [
            ('YouTube', 'Youtube', 'https://music.youtube.com/watch?v=BaW_jenozKc'),
            ('YouTube', 'Youtube', 'https://youtube.com/shorts/BaW_jenozKc'),
            ('TikTok', 'TikTok', 'https://tiktok.com/@example/video/1234567890123456789'),
            ('TikTok', 'TikTokVM', 'https://vt.tiktok.com/ZSLkC123/'),
            ('Instagram', 'Instagram', 'https://www.instagram.com/reel/ABC123/?igsh=a'),
            ('Instagram', 'Instagram', 'https://instagram.com/p/ABC123/'),
            ('Facebook', 'Facebook', 'https://m.facebook.com/watch/?v=123456'),
            ('Facebook', 'FacebookReel', 'https://www.facebook.com/reel/12345'),
            ('X', 'Twitter', 'https://x.com/example/status/1234567890?s=20'),
            ('X', 'Twitter', 'https://twitter.com/example/status/12345/video/1'),
            ('Pinterest', 'Pinterest', 'https://www.pinterest.com/pin/1234567890/'),
            ('Pinterest', 'Pinterest', 'https://pinterest.co.uk/pin/summer-trip--123456/'),
            ('SoundCloud', 'Soundcloud', 'https://soundcloud.com/artist/track/?si=x'),
        ]
        for platform, extractor, url in cases:
            with self.subTest(url=url):
                link = engine.parse_link(url)
                self.assertEqual(link.platform, platform)
                self.assertTrue(get_info_extractor(extractor).suitable(link.url))
                self.assertEqual(link.audio_only, platform == 'SoundCloud')

    def test_share_links(self):
        for url, platform in [
                ('https://fb.watch/abc/', 'Facebook'),
                ('https://www.facebook.com/share/r/ABC/', 'Facebook'),
                ('https://instagram.com/share/reel/ABC/', 'Instagram'),
                ('https://pin.it/AbCd123', 'Pinterest'),
                ('https://on.soundcloud.com/ABC', 'SoundCloud'),
                ('https://youtu.be/BaW_jenozKc?list=ABC', 'YouTube')]:
            self.assertEqual(engine.parse_link(url).platform, platform)

    def test_reject_unsupported_links(self):
        for url in ['https://x.com/', 'https://x.com/profile', 'https://instagram.com/me/',
                    'https://soundcloud.com/artist/sets/collection',
                    'https://www.tiktok.com/@example', 'https://youtube.com/playlist?list=abc',
                    'https://x.com.fake.example/user/status/123',
                    'https://user@facebook.com/reel/1234', 'https://fb.watch:123/abc',
                    'https://soundcloud.com/artist/song with spaces', 'file:///etc/hosts']:
            with self.subTest(url=url):
                self.assertFalse(engine.valid_url(url))

    def test_soundcloud_metadata(self):
        info = dict(title='Track', extractor_key='Soundcloud', uploader='Artist',
                    genres=['Ambient'], album_artists=['A', 'B'])
        self.assertEqual(engine.track_tags(info), {
            'TIT2': 'Track', 'TPE1': 'Artist', 'TCON': 'Ambient', 'TPE2': 'A, B'})
        info['artists'] = ['Original Artist']
        self.assertEqual(engine.track_tags(info)['TPE1'], 'Original Artist')
        ydl = Mock()
        ydl.urlopen.side_effect = OSError('offline')
        engine.cover_image(ydl, {'thumbnail': 'https://i1.sndcdn.com/cover.jpg'})
        ydl.urlopen.assert_called_once()
        engine.cover_image(ydl, {'thumbnail': 'https://i1.sndcdn.com.example.net/cover.jpg'})
        ydl.urlopen.assert_called_once()

    def test_audio_only_and_empty_posts(self):
        with TemporaryDirectory() as tmp, patch.object(engine.yt_dlp, 'YoutubeDL') as ydl:
            args = (Path(tmp), 192, False, Mock(), Mock())
            with self.assertRaisesRegex(ValueError, 'MP3 only'):
                engine.download('https://soundcloud.com/user/track', *args, video_limit=720)
            ydl.assert_not_called()
            ydl.return_value.__enter__.return_value.extract_info.return_value = {'entries': []}
            with self.assertRaisesRegex(ValueError, 'direct Instagram link'):
                engine.download('https://instagram.com/p/ABC/', *args)
            self.assertFalse(list(Path(tmp).iterdir()))
