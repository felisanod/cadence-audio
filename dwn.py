import math
import os
import sys
from html import escape
from pathlib import Path

from PyQt5.QtCore import (Qt, QThread, pyqtSignal, QSettings, QUrl, QPointF,
                          QTimer, QStandardPaths, QDir)
from PyQt5.QtGui import QPainter, QColor, QPen, QIcon, QDesktopServices, QPolygonF, QPixmap
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox, QFileDialog,
    QProgressBar, QMessageBox, QSizePolicy, QButtonGroup, QFrame, QGridLayout)

# pythonw has no console. Libraries such as yt-dlp still expect file objects.
if __name__ == '__main__' and sys.platform == 'win32':
    os.environ.setdefault('DENO_NO_UPDATE_CHECK', '1')
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w', encoding='utf-8')
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w', encoding='utf-8')

import engine

QDir.addSearchPath('cadence', str(engine.ROOT))


def default_folder(video):
    if sys.platform == 'win32':
        location = QStandardPaths.MoviesLocation if video else QStandardPaths.MusicLocation
        folder = QStandardPaths.writableLocation(location)
        if folder:
            return Path(folder) / 'Cadence'
    return Path.home() / ('Videos' if video else 'Music') / 'Cadence'


class Cancelled(Exception):
    pass


class Worker(QThread):
    progress = pyqtSignal(int, str)

    def __init__(self, *args, video_limit=None, preview=False):
        super().__init__()
        self.args = args
        self.video_limit = video_limit
        self.preview = preview
        self.cancelled = False
        self.error = ''
        self.result = None

    def check(self):
        if self.cancelled or self.isInterruptionRequested():
            raise Cancelled()

    def run(self):
        try:
            if self.preview:
                self.result = engine.preview(*self.args, self.progress.emit, self.check)
            else:
                self.result = engine.download(*self.args, self.progress.emit, self.check,
                                              video_limit=self.video_limit)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.error = str(exc) or ('Could not read media details.' if self.preview
                                          else 'Unable to save this file.')


class Cover(QWidget):
    video = False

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
        if self.video:
            p.rotate(-10)
            p.drawRoundedRect(-92, -65, 184, 130, 10, 10)
            p.setBrush(QColor('#284441'))
            p.drawRoundedRect(-82, -46, 164, 92, 5, 5)
            p.setBrush(QColor('#72bea4'))
            for x in range(-80, 81, 20):
                for y in (-56, 56):
                    p.drawRoundedRect(x-5, y-4, 10, 8, 2, 2)
            p.setBrush(QColor('#ffaf79'))
            p.drawPolygon(QPolygonF([QPointF(-15, -24), QPointF(24, 0), QPointF(-15, 24)]))
            return
        p.drawEllipse(QPointF(), 94, 94)
        p.setBrush(Qt.NoBrush)
        for r in range(38, 94, 4):
            p.setPen(QColor('#284441' if r % 12 else '#40605a'))
            p.drawEllipse(QPointF(), r, r)
        for r, color in [(34,'#ffaf79'), (6,'#103b38')]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(), r, r)


class PreviewLine(QLabel):
    """Fit site-provided text without letting long titles widen the window."""
    def __init__(self, name, *, two_lines=False):
        super().__init__(objectName=name)
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.two_lines = two_lines
        self.full_text = ''

    def display(self, text):
        self.full_text = text
        self.setAccessibleName(text)
        self.setToolTip(f'<p>{escape(text)}</p>' if text else '')
        self.fit_text()

    def fit_text(self):
        metrics = self.fontMetrics()
        text = metrics.elidedText(self.full_text, Qt.ElideRight, self.width())
        if self.two_lines and text != self.full_text:
            split = self.full_text.rfind(' ', 0, len(text))
            if split > 0:
                second = metrics.elidedText(self.full_text[split+1:], Qt.ElideRight, self.width())
                text = self.full_text[:split] + '\n' + second
        self.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_text()


class PreviewHeader(QFrame):
    def __init__(self):
        super().__init__(objectName='previewHeader')
        self.setFixedHeight(136)
        row = QHBoxLayout(self)
        row.setContentsMargins(32, 12, 32, 12)
        row.setSpacing(20)
        self.art = QLabel(objectName='art', alignment=Qt.AlignCenter)
        self.art.setFixedSize(144, 104)
        row.addWidget(self.art)
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(2)
        row.addLayout(grid, 1)
        self.title = PreviewLine('previewTitle', two_lines=True)
        self.creator = PreviewLine('previewCreator')
        self.duration = QLabel(objectName='duration')
        grid.addWidget(self.title, 0, 0, 1, 2)
        grid.addWidget(self.duration, 0, 2, Qt.AlignRight | Qt.AlignTop)
        grid.addWidget(self.creator, 1, 0, 1, 3)
        self.video_label = QLabel('Video', objectName='previewKey')
        self.video = PreviewLine('previewValue')
        self.audio = PreviewLine('previewValue')
        grid.addWidget(self.video_label, 2, 0)
        grid.addWidget(self.video, 2, 1, 1, 2)
        grid.addWidget(QLabel('Audio', objectName='previewKey'), 3, 0)
        grid.addWidget(self.audio, 3, 1, 1, 2)

    def display(self, details):
        image = QPixmap()
        if details.thumbnail and image.loadFromData(details.thumbnail, 'JPEG'):
            self.art.setPixmap(image.scaled(self.art.size(), Qt.KeepAspectRatio,
                                            Qt.SmoothTransformation))
            self.art.setAccessibleName('Media thumbnail')
        else:
            self.art.setPixmap(QIcon('cadence:cadence.svg').pixmap(64, 64))
            self.art.setAccessibleName('Thumbnail unavailable')
        self.title.display(details.title)
        self.creator.display(details.creator)
        self.duration.setText(details.duration)
        self.video_label.setVisible(bool(details.video))
        self.video.setVisible(bool(details.video))
        self.video.display(details.video)
        self.audio.display(details.audio)

    def clear(self):
        self.art.clear()
        self.duration.clear()
        for line in (self.title, self.creator, self.video, self.audio):
            line.display('')


STYLE = """
QWidget { color:#183733; font: 14px "DejaVu Sans"; }
#window { background:#f7f8f4; }
#title { font-size:35px; font-weight:bold; color:white; }
#subtitle { color:#a6e8ce; font-size:15px; }
#previewHeader { background:#103b38; }
#art { background:#0a2c2a; border-radius:8px; }
#previewTitle { color:white; font-size:18px; font-weight:bold; }
#previewCreator { color:#a6e8ce; }
#duration { color:white; font-size:13px; font-weight:bold; background:#285451;
 border-radius:6px; padding:4px 8px; }
#previewKey { color:#8dd1bb; font-size:13px; font-weight:bold; }
#previewValue { color:white; font-size:13px; }
#heading { font-weight:bold; }
#source { color:#14674f; font-size:13px; font-weight:bold; }
QPushButton, QComboBox, QLineEdit { background:white; border:1px solid #cddad4;
 border-radius:8px; padding:0 14px; min-height:42px; }
QPushButton { font-weight:bold; }
QComboBox::drop-down { border:none; width:30px; }
QComboBox::down-arrow { image:url(cadence:arrow.svg); width:14px; height:14px; }
QPushButton:hover { background:#e1f2e9; }
QPushButton:checked { background:#dbf5e8; color:#105440; border:2px solid #228668; }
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
        self.setWindowTitle('Cadence — Media Downloader')
        self.resize(682, 642)
        self.setMinimumWidth(610)
        self.settings = QSettings('Cadence', 'Audio')
        self.worker = None
        self.updates = None
        self.source = None
        self.restore_video = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.cover = Cover()
        self.cover.setFixedHeight(136)
        header = QVBoxLayout(self.cover)
        header.setContentsMargins(32, 24, 0, 28)
        header.addWidget(QLabel('Cadence', objectName='title'))
        header.addWidget(QLabel('Universal media downloader', objectName='subtitle'))
        layout.addWidget(self.cover)
        self.details = PreviewHeader()
        self.details.hide()
        layout.addWidget(self.details)
        body = QVBoxLayout()
        body.setContentsMargins(32, 20, 32, 24)
        body.setSpacing(10)
        layout.addLayout(body)

        def row(*widgets):
            line = QHBoxLayout()
            for widget in widgets:
                line.addWidget(widget)
            body.addLayout(line)

        self.source_label = QLabel(objectName='source', alignment=Qt.AlignRight | Qt.AlignVCenter)
        row(QLabel('Media link', objectName='heading'), self.source_label)
        self.link = QLineEdit(placeholderText='Paste a link to a video, post or track')
        self.link.setClearButtonEnabled(True)
        self.link.returnPressed.connect(self.start)
        self.paste = QPushButton('Paste', clicked=self.clipboard)
        self.preview = QPushButton('Preview', clicked=self.toggle_preview)
        self.preview.setMinimumWidth(self.preview.sizeHint().width())
        self.preview.setToolTip('Show or hide media details without saving a file.')
        self.preview.setEnabled(False)
        row(self.link, self.paste, self.preview)
        body.addWidget(QLabel('   ·   '.join(engine.PLATFORMS), objectName='muted', wordWrap=True))
        body.addSpacing(6)
        self.modes = QButtonGroup(self)
        self.audio = QPushButton('Audio  ·  MP3', checkable=True)
        self.video = QPushButton('Video  ·  MP4', checkable=True)
        self.modes.addButton(self.audio)
        self.modes.addButton(self.video)
        row(self.audio, self.video)
        self.quality = QLabel(objectName='heading')
        self.rate = QComboBox()
        for rate in (128, 192, 256, 320):
            self.rate.addItem(f'{rate} kbps', rate)
        self.rate.setCurrentIndex(int(self.settings.value('rate', 1)))
        self.limit = QComboBox()
        self.limit.addItem('Best available', 0)
        for size in engine.VIDEO_RESOLUTIONS:
            self.limit.addItem(f'{size}p' + (' (4K)' if size == 2160 else ''), size)
        self.limit.setCurrentIndex(self.limit.findData(self.settings.value('videoLimit', 1080, int)))
        self.limit.setToolTip('Choose the highest resolution available up to this limit.')
        self.limit.setMinimumWidth(175)
        self.rate.setMinimumWidth(175)
        self.chrome = QCheckBox()
        self.update_chrome_option()
        row(self.quality, self.rate, self.limit, self.chrome)
        body.addSpacing(6)
        body.addWidget(QLabel('Save to', objectName='heading'))
        self.path = QLineEdit(readOnly=True)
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
        # The Debian package owns this installation path. Source and Windows
        # builds must not try to run the privileged Debian installer.
        if sys.platform.startswith('linux') and engine.ROOT == Path('/opt/cadence'):
            from update_ui import UpdateController
            self.updates = UpdateController(self)
            row(QLabel(f'Version {self.updates.installed}', objectName='muted'),
                self.updates.button)
        self.controls = [self.link, self.paste, self.change, self.chrome, self.rate,
                         self.audio, self.video, self.limit]
        self.video.toggled.connect(self.set_mode)
        self.link.textChanged.connect(self.detect_source)
        self.chrome.toggled.connect(self.clear_preview)
        if self.settings.value('mode') == 'mp4':
            self.video.setChecked(True)
        else:
            self.audio.setChecked(True)
            self.set_mode(False)
        self.link.setFocus()

    def update_chrome_option(self):
        available = engine.chrome_profile_available()
        self.chrome.setEnabled(available)
        if available:
            self.chrome.setText('Use Chrome cookies')
            self.chrome.setToolTip('Use your local Chrome session for media requiring sign-in.')
        else:
            self.chrome.setChecked(False)
            self.chrome.setText('No Chrome profile')
            self.chrome.setToolTip('Public links can be tried without cookies. '
                                   'The Windows app needs a Windows Chrome profile. '
                                   'Under Wine, use the Linux app for Linux Chrome.')

    def detect_source(self, text):
        link = engine.parse_link(text.strip())
        if self.source and (not link or self.source.platform != link.platform):
            self.chrome.setChecked(False)
        self.source = link
        self.clear_preview()
        audio_only = bool(link and link.audio_only)
        if audio_only and self.video.isChecked():
            self.restore_video = True
            self.audio.setChecked(True)
        self.video.setEnabled(not audio_only)
        self.video.setToolTip('SoundCloud is audio only' if audio_only else '')
        if not audio_only and self.restore_video:
            self.restore_video = False
            self.video.setChecked(True)
        label = link.platform if link else ''
        if audio_only:
            label += '  ·  Audio only'
        elif label == 'X':
            label += '  ·  Experimental'
        self.source_label.setText(label)
        hint = 'Video Pins only. Choose MP4 for silent videos.' if label == 'Pinterest' else 'Ready'
        self.update_status(0, hint)

    def set_mode(self, video):
        self.cover.video = video
        self.cover.update()
        self.rate.setVisible(not video)
        self.limit.setVisible(video)
        self.quality.setText('Max resolution' if video else 'Audio bitrate')
        self.quality.setBuddy(self.limit if video else self.rate)
        self.folder_key = 'videoFolder' if video else 'folder'
        self.folder = Path(self.settings.value(self.folder_key, str(default_folder(video))))
        self.show_folder()
        self.action.setText('Download MP4' if video else 'Download MP3')
        if not self.worker:
            self.update_status(0, 'Ready')

    def clipboard(self):
        self.link.setText(QApplication.clipboard().text().strip())
        self.link.setFocus()

    def show_folder(self):
        self.path.setText(str(self.folder))
        self.path.setToolTip(str(self.folder))

    def choose(self):
        name = QFileDialog.getExistingDirectory(self, 'Save downloads to', str(self.folder))
        if name:
            self.folder = Path(name)
            self.settings.setValue(self.folder_key, name)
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
            self.worker.cancelled = True
            self.worker.requestInterruption()
            button = self.preview if self.worker.preview else self.action
            button.setText('Cancelling…')
            button.setEnabled(False)
        else:
            self.start()

    def clear_preview(self):
        if self.worker and self.worker.preview:
            self.toggle()
        if not self.details.isHidden():
            self.details.hide()
            self.details.clear()
            self.cover.show()
            self.update_status(0, 'Ready')
        if not self.worker:
            self.preview.setText('Preview')
            self.preview.setEnabled(bool(self.source))

    def toggle_preview(self):
        if self.worker:
            if self.worker.preview:
                self.toggle()
            return
        if not self.details.isHidden():
            self.clear_preview()
            return
        if not self.source or (self.updates and self.updates.installing):
            return
        self.preview.setText('Cancel')
        self.action.setEnabled(False)
        self.worker = Worker(self.link.text().strip(), self.chrome.isChecked(), preview=True)
        self.run_worker()

    def start(self):
        if self.worker or (self.updates and self.updates.installing):
            return
        url = self.link.text().strip()
        if not self.source:
            if engine.platform_for_host(QUrl(url).host()) == 'Pinterest':
                self.update_status(0, 'Paste a single video Pin. Boards and profiles aren’t supported.')
            else:
                self.update_status(0, 'Paste a direct media link from one of the listed sites.')
            self.link.setFocus()
            return
        for control in self.controls:
            control.setEnabled(False)
        self.preview.setEnabled(False)
        self.settings.setValue('rate', self.rate.currentIndex())
        self.settings.setValue('videoLimit', self.limit.currentData())
        self.settings.setValue('mode', 'mp4' if self.video.isChecked() else 'mp3')
        self.action.setText('Cancel download')
        self.worker = Worker(url, self.folder, self.rate.currentData(), self.chrome.isChecked(),
                             video_limit=self.limit.currentData() if self.video.isChecked() else None)
        self.run_worker()

    def run_worker(self):
        self.update_status(-1, f'Reading {self.source.platform} details…')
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
        self.preview.setEnabled(bool(self.source))
        if worker.preview:
            self.action.setEnabled(True)
            self.preview.setText('Preview')
            if worker.cancelled:
                self.update_status(0, 'Preview cancelled')
            elif worker.error:
                self.update_status(0, 'Preview unavailable. ' + worker.error)
            else:
                self.details.display(worker.result)
                self.cover.hide()
                self.details.show()
                self.preview.setText('Hide')
                self.update_status(0, 'Preview ready')
            return
        for control in self.controls + [self.action]:
            control.setEnabled(True)
        self.update_chrome_option()
        self.video.setEnabled(not self.source.audio_only)
        self.action.setText('Download MP4' if self.video.isChecked() else 'Download MP3')
        if worker.error:
            self.update_status(0, 'Download failed')
            QMessageBox.warning(self, 'Download failed', worker.error)
        elif worker.result:
            self.update_status(100, 'Saved   ·   ' + worker.result.name)
            self.link.selectAll()
        else:
            self.update_status(0, 'Download cancelled')

    def closeEvent(self, event):
        if self.updates and not self.updates.close_requested():
            event.ignore()
            return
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
    app.setStyleSheet(STYLE.replace('DejaVu Sans', 'Segoe UI') if sys.platform == 'win32' else STYLE)
    icon = engine.ROOT / 'cadence.ico'
    app.setWindowIcon(QIcon(str(icon if icon.is_file() else engine.ROOT / 'cadence.svg')))
    window = Window()
    window.show()
    if '--smoke-test' in sys.argv:
        QTimer.singleShot(300, app.quit)
    sys.exit(app.exec_())
