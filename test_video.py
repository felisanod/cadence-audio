import functools
import http.server
import os
import subprocess
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mutagen.mp4 import MP4

import engine


class VideoTest(unittest.TestCase):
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
            with http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                self.addCleanup(server.shutdown)
                base = f'http://127.0.0.1:{server.server_port}/'

                def extract(ydl, url, download):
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

                def run(limit):
                    return engine.download('https://youtu.be/sample', folder, 192, False,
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
                    self.assertFalse(list(folder.glob('.cadence-*')))


if __name__ == '__main__':
    unittest.main()
