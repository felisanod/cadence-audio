import functools
import http.server
import subprocess
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import engine


class AudioTest(unittest.TestCase):
    def test_links(self):
        self.assertTrue(engine.valid_url('https://youtu.be/abcdefg'))
        self.assertFalse(engine.valid_url('https://youtube.com.example.org/watch'))
        self.assertFalse(engine.valid_url('file:///tmp/test'))

    def test_local_transfer(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            subprocess.run([engine.converter(), '-loglevel', 'error', '-f', 'lavfi',
                            '-i', 'sine=duration=1', folder/'tone.wav'], check=True)
            handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=tmp)
            with http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    url = f'http://127.0.0.1:{server.server_port}/tone.wav'
                    with patch.object(engine, 'valid_url', return_value=True):
                        def run():
                            return engine.download(url, folder, 192, False, print, lambda: None)
                        first, second = run(), run()
                        self.assertNotEqual(first, second)
                        self.assertGreater(first.stat().st_size, 20000)
                        self.assertEqual(first.read_bytes(), second.read_bytes())
                        self.assertEqual(first.read_bytes()[:3], b'ID3')
                        self.assertFalse(list(folder.glob('.cadence-*')))
                finally:
                    server.shutdown()


if __name__ == '__main__':
    unittest.main()
