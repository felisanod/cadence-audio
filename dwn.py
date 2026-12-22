import math
import sys
from pathlib import Path

from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSettings, QUrl, QPointF, QTimer
from PyQt5.QtGui import QPainter, QColor, QPen, QIcon, QDesktopServices
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox, QFileDialog,
    QProgressBar, QMessageBox, QSizePolicy)

import engine


class Cancelled(Exception):
    pass


class Worker(QThread):
    progress = pyqtSignal(int, str)

    def __init__(self, *args):
        super().__init__()
        self.args = args
        self.error = ''
        self.result = None

    def check(self):
        if self.isInterruptionRequested():
            raise Cancelled()

    def run(self):
        try:
            self.result = engine.download(*self.args, self.progress.emit, self.check)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.error = str(exc) or 'Unable to save this track.'


class Cover(QWidget):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#103b38'))
        p.translate(self.width()-108, 83)
        for i in range(-40, 21):
            h = (10 + 40 * math.cos(i*.19)**2) * (.3 + .7*math.sin(i*1.77)**2)
            p.setPen(QPen(QColor('#40917a'), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(i*7, -h), QPointF(i*7, h))
        p.setBrush(QColor('#102224'))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(), 94, 94)
        p.setBrush(Qt.NoBrush)
        for r in range(38, 94, 4):
            p.setPen(QColor('#284441' if r % 12 else '#40605a'))
            p.drawEllipse(QPointF(), r, r)
        for r, color in [(34,'#ffaf79'), (6,'#103b38')]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(), r, r)


STYLE = """
QWidget { color:#183733; font: 14px "DejaVu Sans"; }
#window { background:#f7f8f4; }
#title { font-size:35px; font-weight:bold; color:white; }
#subtitle { color:#a6e8ce; font-size:15px; }
#heading { font-weight:bold; }
QPushButton, QComboBox, QLineEdit { background:white; border:1px solid #cddad4;
 border-radius:8px; padding:0 14px; min-height:42px; }
QPushButton { font-weight:bold; }
QComboBox::drop-down { border:none; width:30px; }
QComboBox::down-arrow { image:url(arrow.svg); width:14px; height:14px; }
QPushButton:hover { background:#e1f2e9; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus { border:2px solid #228668; }
#main { background:#14674f; color:white; border:none; min-height:48px; font-size:16px; }
#main:hover { background:#105440; }
QWidget:disabled { color:#899993; }
QProgressBar { background:#dfe7e1; border:none; border-radius:4px; }
QProgressBar::chunk { background:#228668; border-radius:4px; }
#muted { color:#516861; font-size:13px; }
"""


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('window')
        self.setWindowTitle('Cadence — YouTube Audio Downloader')
        self.resize(682, 555)
        self.setMinimumWidth(610)
        self.settings = QSettings('Cadence', 'Audio')
        self.folder = Path(self.settings.value('folder', str(Path.home()/'Music'/'YouTube Audio')))
        self.worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        cover = Cover()
        cover.setFixedHeight(136)
        header = QVBoxLayout(cover)
        header.setContentsMargins(32, 24, 0, 28)
        header.addWidget(QLabel('Cadence', objectName='title'))
        header.addWidget(QLabel('YouTube audio downloader', objectName='subtitle'))
        layout.addWidget(cover)
        body = QVBoxLayout()
        body.setContentsMargins(32, 20, 32, 24)
        body.setSpacing(10)
        layout.addLayout(body)

        def row(*widgets):
            line = QHBoxLayout()
            for widget in widgets:
                line.addWidget(widget)
            body.addLayout(line)

        body.addWidget(QLabel('Video link', objectName='heading'))
        self.link = QLineEdit(placeholderText='Paste a YouTube URL')
        self.link.setClearButtonEnabled(True)
        self.link.returnPressed.connect(self.start)
        self.paste = QPushButton('Paste', clicked=self.clipboard)
        row(self.link, self.paste)
        body.addSpacing(6)
        self.rate = QComboBox()
        self.rate.addItems([f'{n} kbps' for n in (128, 192, 256, 320)])
        self.rate.setCurrentIndex(int(self.settings.value('rate', 1)))
        self.chrome = QCheckBox('Use Chrome cookies')
        self.chrome.setToolTip('Use your local Chrome session for videos requiring sign-in.')
        row(QLabel('MP3 quality', objectName='heading'), self.rate, self.chrome)
        body.addSpacing(6)
        body.addWidget(QLabel('Save to', objectName='heading'))
        self.path = QLineEdit(readOnly=True)
        self.show_folder()
        self.change = QPushButton('Change…', clicked=self.choose)
        row(self.path, self.change, QPushButton('Open folder', clicked=self.open_folder))
        body.addStretch()
        self.status = QLabel('Ready', objectName='muted')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        body.addWidget(self.status)
        self.bar = QProgressBar(textVisible=False)
        self.bar.setFixedHeight(8)
        body.addWidget(self.bar)
        body.addSpacing(5)
        self.action = QPushButton('Download MP3', objectName='main', clicked=self.toggle)
        body.addWidget(self.action)
        self.controls = [self.link, self.paste, self.change, self.chrome, self.rate]
        self.link.setFocus()

    def clipboard(self):
        self.link.setText(QApplication.clipboard().text().strip())
        self.link.setFocus()

    def show_folder(self):
        self.path.setText(str(self.folder))
        self.path.setToolTip(str(self.folder))

    def choose(self):
        name = QFileDialog.getExistingDirectory(self, 'Save audio to', str(self.folder))
        if name:
            self.folder = Path(name)
            self.settings.setValue('folder', name)
            self.show_folder()

    def open_folder(self):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder))):
                raise OSError('No file manager available.')
        except OSError as exc:
            QMessageBox.warning(self, 'Cannot open folder', str(exc))

    def toggle(self):
        if self.worker:
            self.worker.requestInterruption()
            self.action.setText('Cancelling…')
            self.action.setEnabled(False)
        else:
            self.start()

    def start(self):
        if self.worker:
            return
        url = self.link.text().strip()
        if not engine.valid_url(url):
            self.update_status(0, 'Enter a valid YouTube video link.')
            self.link.setFocus()
            return
        for control in self.controls:
            control.setEnabled(False)
        self.settings.setValue('rate', self.rate.currentIndex())
        self.action.setText('Cancel download')
        self.update_status(-1, 'Reading video details…')
        self.worker = Worker(url, self.folder, int(self.rate.currentText().split()[0]),
                             self.chrome.isChecked())
        self.worker.progress.connect(self.update_status)
        self.worker.finished.connect(self.done)
        self.worker.start()

    def update_status(self, value, text):
        self.bar.setRange(0, 0 if value < 0 else 100)
        self.bar.setValue(max(value, 0))
        if 0 < value < 100:
            text = f'{value}%   ·   {text}'
        self.status.setToolTip(text)
        self.status.setText(self.status.fontMetrics().elidedText(text, Qt.ElideRight, self.width()-66))

    def done(self):
        worker, self.worker = self.worker, None
        worker.deleteLater()
        for control in self.controls + [self.action]:
            control.setEnabled(True)
        self.action.setText('Download MP3')
        if worker.error:
            self.update_status(0, 'Download failed')
            QMessageBox.warning(self, 'Download failed', worker.error)
        elif worker.result:
            self.update_status(100, 'Saved   ·   ' + worker.result.name)
            self.link.selectAll()
        else:
            self.update_status(0, 'Download cancelled')

    def closeEvent(self, event):
        if self.worker:
            event.ignore()
            self.toggle()
            self.worker.finished.connect(self.close)


if __name__ == '__main__':
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    sys.argv[0] = "cadence"
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setPalette(app.style().standardPalette())
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(engine.ROOT/'cadence.svg')))
    window = Window()
    window.show()
    if '--smoke-test' in sys.argv:
        QTimer.singleShot(300, app.quit)
    sys.exit(app.exec_())
