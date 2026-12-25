"""Offscreen Qt tests for the installed Debian update interface."""
import os
import sys
import time
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

if sys.platform != 'linux':
    raise unittest.SkipTest('Debian updater only')

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import QApplication, QWidget

import updater
import update_ui


class UpdateUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.window = QWidget()
        self.window.settings = QSettings(os.path.join(self.temp.name, 'settings.ini'), QSettings.IniFormat)
        self.window.worker = None
        with patch.object(update_ui.QTimer, 'singleShot'), patch.object(updater, 'current_version', return_value='1.3.1'):
            self.controller = update_ui.UpdateController(self.window)
        self.addCleanup(self.controller.timer.stop)

    def wait_for_check(self):
        for _ in range(200):
            if self.controller.task is None:
                return
            self.app.processEvents()
            time.sleep(0.01)
        self.fail('Update check did not finish')

    def test_auto_check_offers_release_without_blocking(self):
        release = updater.Release('1.3.2', 'Notes', 'a', 'b', 10, 1)
        with patch.object(updater, 'check', return_value=release), patch.object(self.controller, 'prompt') as prompt:
            self.controller.begin_check(False)
            self.wait_for_check()
            self.assertEqual(self.controller.button.text(), 'Update available')
            self.assertEqual(self.controller.release, release)
            prompt.assert_called_once()

    def test_active_media_download_defers_update(self):
        self.window.worker = object()
        release = updater.Release('1.3.2', '', 'a', 'b', 10, 1)
        with patch.object(updater, 'check', return_value=release), patch.object(self.controller, 'prompt') as prompt:
            self.controller.begin_check(False)
            self.wait_for_check()
            prompt.assert_not_called()
            self.assertEqual(self.controller.button.text(), 'Update available')

    def test_install_progress_and_close_guard(self):
        dialog = update_ui.InstallProgress(self.window)
        dialog.update_progress(50, 'Downloading update')
        self.assertEqual(dialog.bar.value(), 50)
        dialog.update_progress(-1, 'Installing')
        self.assertEqual(dialog.bar.maximum(), 0)
        self.controller.installing = True
        self.assertFalse(self.controller.close_requested())
        self.controller.installing = False
        self.assertTrue(self.controller.close_requested())


if __name__ == '__main__':
    unittest.main()
