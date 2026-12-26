import functools
import http.server
import os
import subprocess
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mutagen.mp4 import MP4

import engine


class VideoTest(unittest.TestCase):
    def test_missing_windows_chrome_profile(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        import dwn
        app = dwn.QApplication.instance() or dwn.QApplication(['cadence-test'])
        with TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            settings = dwn.QSettings(str(Path(tmp)/'test.ini'), dwn.QSettings.IniFormat)
            with patch.object(dwn.sys, 'platform', 'win32'), \
                    patch.object(dwn, 'QSettings', return_value=settings):
                win = dwn.Window()
                self.assertFalse(win.chrome.isEnabled())
                self.assertIn('Wine', win.chrome.toolTip())
                win.link.setText('https://youtu.be/sample')
                with patch.object(dwn.Worker, 'start'):
                    win.start()
                    self.assertFalse(win.worker.args[3])
                    win.done()
                self.assertFalse(win.chrome.isEnabled())
                (Path(tmp) / 'Google/Chrome/User Data').mkdir(parents=True)
                win.update_chrome_option()
                self.assertTrue(win.chrome.isEnabled())
                self.assertFalse(win.chrome.isChecked())
                win.close()
                app.processEvents()

    @unittest.skipUnless((engine.ROOT / 'cadence.ico').exists(), 'Windows package only')
    def test_packaged_icon(self):
        from PyQt5.QtGui import QImageReader
        reader = QImageReader(str(engine.ROOT / 'cadence.ico'))
        sizes = set()
        for index in range(reader.imageCount()):
            self.assertTrue(reader.jumpToImage(index))
            icon = reader.read()
            size = icon.width()
            sizes.add(size)
            # The five waveform bars must survive conversion to every ICO size.
            row = [icon.pixelColor(x, size // 2).green() > 140 for x in range(size)]
            bars = sum(lit and not prev for prev, lit in zip([False] + row, row))
            self.assertEqual(bars, 5, f'{size}px icon')
        self.assertTrue({16, 32, 48, 64, 128}.issubset(sizes))

    def test_windows_folders(self):
        import dwn
        with TemporaryDirectory() as tmp, patch.object(dwn.sys, 'platform', 'win32'):
            folders = {dwn.QStandardPaths.MusicLocation: str(Path(tmp) / 'My Music'),
                       dwn.QStandardPaths.MoviesLocation: str(Path(tmp) / 'My Videos')}
            with patch.object(dwn.QStandardPaths, 'writableLocation', side_effect=folders.get):
                self.assertEqual(dwn.default_folder(False), Path(tmp) / 'My Music' / 'Cadence')
                self.assertEqual(dwn.default_folder(True), Path(tmp) / 'My Videos' / 'Cadence')

    def test_mode_switch(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        import dwn
        app = dwn.QApplication.instance() or dwn.QApplication(['cadence-test'])
        with TemporaryDirectory() as tmp:
            settings = dwn.QSettings(str(Path(tmp)/'test.ini'), dwn.QSettings.IniFormat)
            settings.setValue('folder', tmp)
            settings.setValue('videoFolder', str(Path(tmp)/'movies'))
            with patch.object(dwn, 'QSettings', return_value=settings):
                win = dwn.Window()
                win.show()
                app.processEvents()
                self.assertEqual(win.rate.currentData(), 192)
                win.video.click()
                self.assertEqual(win.action.text(), 'Download MP4')
                self.assertEqual(win.folder, Path(tmp)/'movies')
                self.assertTrue(win.limit.isVisible())
                self.assertFalse(win.rate.isVisible())
                self.assertEqual(win.limit.currentData(), 1080)
                win.limit.setCurrentIndex(win.limit.findData(480))
                win.link.setText('https://youtu.be/sample')
                with patch.object(dwn.Worker, 'start'):
                    win.start()
                    self.assertEqual(win.worker.video_limit, 480)
                    self.assertFalse(win.audio.isEnabled())
                    win.done()
                win.audio.click()
                self.assertEqual(win.folder, Path(tmp))
                self.assertEqual(win.action.text(), 'Download MP3')
                win.close()
                reopened = dwn.Window()
                self.assertTrue(reopened.video.isChecked())
                self.assertEqual(reopened.limit.currentData(), 480)
                reopened.link.setText('https://x.com/someone/status/123456')
                self.assertIn('Experimental', reopened.source_label.text())
                reopened.chrome.setChecked(True)
                reopened.link.setText('https://soundcloud.com/artist/track')
                self.assertFalse(reopened.chrome.isChecked())
                self.assertTrue(reopened.audio.isChecked())
                self.assertFalse(reopened.video.isEnabled())
                with patch.object(dwn.Worker, 'start'):
                    reopened.start()
                    self.assertIsNone(reopened.worker.video_limit)
                    reopened.done()
                    self.assertFalse(reopened.video.isEnabled())
                reopened.link.setText('https://instagram.com/reel/Abc123/')
                self.assertTrue(reopened.video.isEnabled())
                self.assertTrue(reopened.video.isChecked())
                self.assertEqual(reopened.source_label.text(), 'Instagram')
                reopened.chrome.setChecked(True)
                reopened.link.setText('https://pin.it/ABC123')
                self.assertFalse(reopened.chrome.isChecked())
                self.assertEqual(reopened.source_label.text(), 'Pinterest')
                self.assertTrue(reopened.video.isEnabled())
                self.assertEqual(reopened.limit.currentData(), 480)
                reopened.audio.click()
                self.assertEqual(reopened.action.text(), 'Download MP3')
                reopened.link.setText('https://www.pinterest.com/user/board/')
                reopened.start()
                self.assertIsNone(reopened.worker)
                self.assertIn('single video Pin', reopened.status.text())
                reopened.close()

    def test_resolution_limits(self):
        sound = dict(vcodec='none', acodec='opus')
        small = dict(width=640, height=360, vcodec='avc1', acodec='mp4a')
        portrait = dict(width=720, height=1280, vcodec='avc1', acodec='none')
        large = dict(width=3840, height=2160, vcodec='vp9', acodec='none')
        choices = [sound, small, portrait, large]
        self.assertEqual(engine.video_formats(choices, 480), [small])
        self.assertEqual(engine.video_formats(choices, 720), [portrait, sound])
        self.assertEqual(engine.video_formats(choices, 0), [large, sound])
        self.assertEqual(engine.video_formats([small, large], 2160), [small])
        with self.assertRaisesRegex(ValueError, 'higher resolution'):
            engine.video_formats(choices, 240)
        with self.assertRaisesRegex(ValueError, 'sound'):
            engine.video_formats([large], 0)

    def test_mp4_transfer(self):
        # Serve real streams locally. Only replace the remote site extraction step.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ffmpeg = [engine.converter(), '-nostdin', '-loglevel', 'error']
            subprocess.run([*ffmpeg, '-f', 'lavfi', '-i', 'color=blue:s=640x360:d=1',
                            '-f', 'lavfi', '-i', 'sine=duration=1', '-c:v', 'libx264',
                            '-c:a', 'aac', folder/'combined.mp4'], check=True)
            subprocess.run([*ffmpeg, '-f', 'lavfi', '-i', 'color=red:s=1280x720:d=1',
                            '-c:v', 'libx264', folder/'picture.mp4'], check=True)
            subprocess.run([*ffmpeg, '-f', 'lavfi', '-i', 'sine=duration=1',
                            '-c:a', 'libopus', folder/'sound.webm'], check=True)
            handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp)
            with ExitStack() as stack:
                server = stack.enter_context(http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                stack.callback(server.shutdown)
                base = f'http://127.0.0.1:{server.server_port}/'

                def extract(ydl, url, download):
                    if 'facebook.com/' in url or 'instagram.com/' in url:
                        silent = 'instagram.com/' in url
                        stream = {'url': base + ('picture.mp4' if silent else 'combined.mp4'),
                                  'format_id': 'sd'}
                        if silent:
                            stream['acodec'] = 'none'
                        return ydl.process_ie_result({
                            'id': 'post', 'title': 'Shared clip', 'extractor': 'test',
                            'webpage_url': url, 'extractor_key': 'Test', 'formats': [stream],
                        }, download=download)
                    return ydl.process_ie_result({
                        'id': 'sample', 'title': 'Test Clip', 'extractor': 'test',
                        'webpage_url': url, 'extractor_key': 'Test',
                        'formats': [
                            dict(url=base+'combined.mp4', height=360, width=640,
                                 vcodec='avc1', acodec='mp4a.40.2', format_id='18'),
                            dict(url=base+'picture.mp4', height=720, width=1280,
                                 vcodec='avc1', acodec='none', format_id='136'),
                            dict(url=base+'sound.webm', vcodec='none', acodec='opus',
                                 format_id='251'),
                        ]}, download=download)

                def run(limit, url='https://youtu.be/sample'):
                    return engine.download(url, folder, 192, False,
                                           lambda *args: None, lambda: None, video_limit=limit)

                with patch.object(engine.yt_dlp.YoutubeDL, 'extract_info', extract):
                    for limit, expected in [(480, 360), (1080, 720), (0, 720)]:
                        result = run(limit)
                        self.assertIn(f'[{expected}p]', result.name)
                        self.assertEqual(result.suffix, '.mp4')
                        self.assertEqual(MP4(result).info.codec.split('.')[0], 'mp4a')
                        # Decode both streams and confirm the actual video dimensions.
                        probe = subprocess.run([*ffmpeg, '-loglevel', 'info', '-i', result,
                                                '-map', '0:v', '-map', '0:a', '-f', 'null', '-'],
                                               capture_output=True, text=True, check=True)
                        self.assertIn(f'x{expected}', probe.stderr)
                    self.assertTrue(result.name.endswith('(2).mp4'))
                    facebook = 'https://www.facebook.com/watch/?v=12345'
                    instagram = 'https://instagram.com/reel/ABC123/'
                    self.assertIn('[360p].mp4', run(1080, facebook).name)
                    with self.assertRaisesRegex(ValueError, 'above your 240p limit'):
                        run(240, facebook)
                    result = run(1080, instagram)
                    self.assertIn('[720p] [silent].mp4', result.name)
                    self.assertEqual(engine.probe_video(result), (720, False))
                    with self.assertRaisesRegex(ValueError, 'no audio'):
                        run(None, instagram)
                    self.assertFalse(list(folder.glob('.cadence-*')))


if __name__ == '__main__':
    unittest.main()
