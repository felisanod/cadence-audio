import os
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from yt_dlp.extractor.pinterest import PinterestIE

import engine


PIN = 'https://www.pinterest.com/pin/123456789/'


class PreviewTests(unittest.TestCase):
    def test_preview_is_metadata_only(self):
        # Use the bundled extractor. Only the Pin API and thumbnail are fixtures.
        clip = dict(width=720, height=1280, duration=65000,
                    url='https://v.pinimg.com/sample.mp4')
        pin = dict(id='123456789', title='Fold a paper crane',
                   closeup_attribution={'full_name': 'Paper Studio'},
                   videos={'video_list': {'V_720P': clip}})
        with patch.object(PinterestIE, '_call_api', return_value={'data': pin}), \
                patch.object(engine.yt_dlp.YoutubeDL, 'urlopen', side_effect=AssertionError), \
                patch.object(engine.yt_dlp.YoutubeDL, 'process_info') as transfer, \
                patch.object(engine, 'cover_image', return_value=b'cover'):
            info = engine.preview(PIN, False, Mock(), Mock())
        transfer.assert_not_called()
        self.assertEqual(info, engine.MediaPreview('Fold a paper crane', 'Paper Studio',
                                                  '1:05', '720p', 'Bitrate unknown', b'cover'))

    def test_shared_link_and_first_item(self):
        with patch.object(engine, 'resolve_pin_share', return_value=engine.parse_link(PIN)), \
                patch.object(engine.yt_dlp, 'YoutubeDL') as factory:
            ydl = factory.return_value.__enter__.return_value
            ydl.extract_info.return_value = {'entries': [{'title': 'First'}, {'title': 'Second'}]}
            for chrome in (False, True):
                info = engine.preview('https://pin.it/abc', chrome, Mock(), Mock())
                self.assertEqual(info.title, 'First')
                ydl.extract_info.assert_called_with(PIN, download=False)
                opts = factory.call_args.args[0]
                self.assertTrue(opts['skip_download'])
                self.assertEqual(opts['playlist_items'], '1')
                self.assertEqual(opts.get('cookiesfrombrowser'), ('chrome',) if chrome else None)
            ydl.extract_info.return_value = {'entries': []}
            with self.assertRaisesRegex(ValueError, 'direct Pinterest link'):
                engine.preview(PIN, False, Mock(), Mock())

    def test_quality_uses_source_streams(self):
        formats = [
            dict(width=720, height=1280, tbr=5000),
            dict(width=1280, height=720, acodec='none'),
            dict(width=1920, height=1080, acodec='none'),
            dict(width=480, height=270, ext='mhtml', vcodec='images'),
            dict(width=3840, height=2160, has_drm=True),
            dict(vcodec='none', abr=128.1),
            dict(vcodec='none', tbr=96),
        ]
        info = engine.preview_details(dict(formats=formats, duration=3723), False, None)
        self.assertEqual(info.duration, '1:02:03')
        self.assertEqual(info.video, '1080p  ·  720p')
        self.assertEqual(info.audio, '128 kbps  ·  96 kbps')
        silent = engine.preview_details(dict(formats=[formats[1]]), False, None)
        self.assertEqual(silent.audio, 'No audio track')
        self.assertEqual(silent.duration, 'Duration unknown')
        live = engine.preview_details(dict(is_live=True, track='Live set', artist='Guest',
                                           abr=160, vcodec='none'), True, None)
        self.assertEqual(live, engine.MediaPreview('Live set', 'Guest', 'Live', '', '160 kbps', None))


class PreviewWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        import dwn
        cls.app = dwn.QApplication.instance() or dwn.QApplication(['cadence-preview'])

    def setUp(self):
        import dwn
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = dwn.QSettings(str(Path(tmp.name)/'prefs.ini'), dwn.QSettings.IniFormat)
        with patch.object(dwn, 'QSettings', return_value=settings):
            self.win = dwn.Window()
        self.win.show()
        self.addCleanup(self.win.close)
        self.app.processEvents()
        self.result = engine.MediaPreview('<b>A long title</b>' * 15, 'Studio', '1:25',
                                          '1080p', '128 kbps', None)

    def wait_for_worker(self):
        for _ in range(300):
            self.app.processEvents()
            if self.win.worker is None:
                return
            time.sleep(0.01)
        self.fail('Preview did not finish')

    def test_preview_is_optional_and_clears_when_input_changes(self):
        w = self.win
        with patch.object(engine, 'preview', return_value=self.result) as preview, \
                patch.object(engine, 'download', return_value=Path('example.mp4')) as download:
            self.assertFalse(w.preview.isEnabled())
            w.link.setText(PIN)
            preview.assert_not_called()
            w.preview.click()
            self.wait_for_worker()
            download.assert_not_called()
            self.assertTrue(w.details.isVisible())
            self.assertFalse(w.cover.isVisible())
            self.assertIn('&lt;b&gt;', w.details.title.toolTip())
            self.assertIn('\n', w.details.title.text())
            self.assertLess(len(w.details.title.text()), len(self.result.title))
            self.assertEqual(w.details.duration.text(), '1:25')
            w.video.click()
            self.assertTrue(w.details.isVisible())
            self.assertEqual(w.action.text(), 'Download MP4')
            w.chrome.setChecked(True)
            self.assertTrue(w.cover.isVisible())
            self.assertEqual(w.details.title.full_text, '')
            w.chrome.setChecked(False)
            w.preview.click()
            self.wait_for_worker()
            w.preview.click()
            self.assertFalse(w.details.isVisible())
            self.assertEqual(preview.call_count, 2)
            w.link.returnPressed.emit()
            self.wait_for_worker()
            download.assert_called_once()

    def test_late_result_and_failure(self):
        w = self.win
        w.link.setText(PIN)
        ready = threading.Event()
        resume = threading.Event()

        def delayed(*args):
            ready.set()
            resume.wait(2)
            return self.result

        with patch.object(engine, 'preview', side_effect=delayed):
            w.preview.click()
            self.assertTrue(ready.wait(2))
            self.assertFalse(w.action.isEnabled())
            w.link.setText('https://soundcloud.com/artist/song')
            resume.set()
            self.wait_for_worker()
        self.assertFalse(w.details.isVisible())
        self.assertTrue(w.cover.isVisible())
        self.assertFalse(w.video.isEnabled())
        with patch.object(engine, 'preview', side_effect=ValueError('Unavailable')):
            w.preview.click()
            self.wait_for_worker()
        self.assertIn('Preview unavailable', w.status.text())
        self.assertTrue(w.action.isEnabled())
        self.assertTrue(w.preview.isEnabled())
