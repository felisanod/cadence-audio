"""Qt interface for the Debian desktop update manager."""
import os
import subprocess
import time

from PyQt5.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtWidgets import (QDialog, QLabel, QMessageBox, QProgressBar,
                             QPushButton, QVBoxLayout)

import updater


class Task(QThread):
    progress = pyqtSignal(int, str)

    def __init__(self, operation, parent):
        super().__init__(parent)
        self.operation = operation
        self.result = None
        self.error = ''

    def run(self):
        try:
            self.result = self.operation(self.progress.emit)
        except Exception as exc:
            self.error = str(exc) or 'Update operation failed.'


class InstallProgress(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Updating Cadence')
        self.setWindowModality(Qt.ApplicationModal)
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        self.setMinimumWidth(400)
        layout = QVBoxLayout(self)
        self.label = QLabel('Preparing update')
        self.label.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        self.busy = True

    def reject(self):
        if not self.busy:
            super().reject()

    def update_progress(self, value, message):
        self.label.setText(message)
        self.bar.setRange(0, 0 if value < 0 else 100)
        self.bar.setValue(max(0, value))


class UpdateController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.settings = window.settings
        self.installed = updater.current_version()
        self.release = None
        self.task = None
        self.installing = False
        self.manual = False
        self.closing = False
        self.progress_dialog = None
        self.button = QPushButton('Check for updates', clicked=self.manual_check)
        self.button.setToolTip(f'Cadence {self.installed}')
        self.timer = QTimer(self)
        self.timer.setInterval(24 * 60 * 60 * 1000)
        self.timer.timeout.connect(self.automatic_check)
        self.timer.start()
        # Do not block window initialization or the package's short smoke test.
        QTimer.singleShot(1200, self.automatic_check)

    @property
    def available(self):
        return updater.PUBLIC_KEY.is_file() and os.path.isfile('/usr/bin/pkexec')

    def automatic_check(self):
        if self.available and not self.task and not self.closing:
            self.begin_check(False)

    def manual_check(self):
        if not self.available:
            QMessageBox.information(self.window, 'Updates unavailable',
                                    'This build has no trusted update signing key or system authorization tool.')
            return
        if self.task:
            return
        self.begin_check(True)

    def begin_check(self, manual):
        self.manual = manual
        self.button.setEnabled(False)
        self.button.setText('Checking for updates…')
        self.task = Task(lambda progress: updater.check(self.installed), self)
        self.task.finished.connect(self.check_finished)
        self.task.start()

    def check_finished(self):
        task, self.task = self.task, None
        task.deleteLater()
        self.button.setEnabled(True)
        if self.closing:
            self.window.close()
            return
        if task.error:
            self.button.setText('Check for updates')
            if self.manual:
                QMessageBox.warning(self.window, 'Could not check for updates', task.error)
            return
        self.release = task.result
        self.button.setText('Update available' if self.release else 'Check for updates')
        if not self.release:
            if self.manual:
                QMessageBox.information(self.window, 'Cadence is up to date',
                                        f'No newer stable release found. You have {self.installed}.')
            return
        # The user can check again when the current media request finishes.
        if self.window.worker:
            if self.manual:
                QMessageBox.information(self.window, 'Update available',
                                        f'Cadence {self.release.version} is available. '
                                        'Finish the preview or download first.')
            return
        # A postponed release stays quiet for a day unless the user checks manually.
        if not self.manual:
            skipped = self.settings.value('updatePostponedVersion', '')
            try:
                since = float(self.settings.value('updatePostponedAt', 0))
            except (TypeError, ValueError):
                since = 0
            if skipped == self.release.version and 0 <= time.time() - since < 86400:
                return
        self.prompt()

    def prompt(self):
        release = self.release
        message = QMessageBox(self.window)
        message.setWindowTitle('Cadence update available')
        message.setIcon(QMessageBox.Information)
        message.setTextFormat(Qt.PlainText)
        message.setText(f'Cadence {release.version} is available.')
        message.setInformativeText(f'Installed: {self.installed}\n'
                                   f'Download: {release.size / (1024 ** 2):.1f} MiB\n\n'
                                   'Installation requires system authorization. '
                                   'Your downloaded files and settings are kept.')
        if release.notes:
            message.setDetailedText(release.notes)
        update = message.addButton('Update now', QMessageBox.AcceptRole)
        later = message.addButton('Later', QMessageBox.RejectRole)
        message.setDefaultButton(later)
        message.exec_()
        if message.clickedButton() != update:
            self.settings.setValue('updatePostponedVersion', release.version)
            self.settings.setValue('updatePostponedAt', time.time())
            return
        if self.window.worker:
            return
        self.install(release)

    def install(self, release):
        self.installing = True
        self.button.setEnabled(False)
        self.button.setText('Updating Cadence…')
        self.progress_dialog = InstallProgress(self.window)
        self.progress_dialog.show()
        self.task = Task(lambda progress: updater.download_and_install(
            release, self.installed, progress), self)
        self.task.progress.connect(self.progress_dialog.update_progress)
        self.task.finished.connect(self.install_finished)
        self.task.start()

    def install_finished(self):
        task, self.task = self.task, None
        task.deleteLater()
        self.installing = False
        self.progress_dialog.busy = False
        self.progress_dialog.close()
        self.progress_dialog.deleteLater()
        self.progress_dialog = None
        self.button.setEnabled(True)
        if task.error:
            self.button.setText('Check for updates')
            QMessageBox.warning(self.window, 'Update not installed', task.error)
            return
        self.settings.sync()
        self.button.setEnabled(False)
        self.button.setText('Update installed')
        QMessageBox.information(self.window, 'Update installed',
                                f'Cadence {self.release.version} was installed. Cadence will restart now.')
        try:
            subprocess.Popen(['/usr/bin/cadence'], start_new_session=True)
        except OSError as exc:
            QMessageBox.warning(self.window, 'Restart Cadence',
                                f'Update installed. Reopen Cadence from the application menu.\n{exc}')
        self.window.close()

    def close_requested(self):
        if self.installing:
            return False
        if self.task:
            self.closing = True
            self.timer.stop()
            return False
        return True
