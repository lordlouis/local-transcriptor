"""Main window: live transcript + LLM panel."""
from __future__ import annotations

import html
import subprocess
import threading
import time

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QSplitter, QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from .. import APP_NAME, desktop
from ..controller import DICTATION, FILE, IDLE, MEETING, PROCESSING, Controller
from ..hardware import detect
from ..i18n import tr as _
from ..platforms import shortcut_label
from ..transcript import CONTENT, Segment, Transcript
from .icons import icon_button, set_icon, state_icon
from .llm_panel import LLMPanel
from .transcript_tools import FindBar, SpeakersDialog
from .widgets import LevelMeter, MicIndicator

SPEAKER_COLORS = ["#4f8cff", "#e67e22", "#16a085", "#c0392b", "#8e44ad", "#2c3e50", "#d35400", "#27ae60"]


class MainWindow(QMainWindow):
    update_found = Signal(object)  # updates.Release, from a worker thread

    def __init__(self, ctl: Controller, on_settings):
        super().__init__()
        self.ctl = ctl
        self.cfg = ctl.cfg
        self.on_settings = on_settings
        self.on_doctor = lambda: None  # set by app.py
        self.on_setup = lambda: None
        self._speaker_colors: dict[str, str] = {}
        self._minutes = ""  # the last summary, as Markdown
        self.setWindowTitle(f"{APP_NAME} · " + _("Local transcription"))
        self.setWindowIcon(state_icon("idle"))
        self.resize(1180, 720)
        self._build()
        self._connect()

    # ------------------------------------------------------------ UI
    def _build(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)

        bar = QHBoxLayout()
        self.btn_dict = QPushButton()
        self.btn_meet = QPushButton()
        self._keys = {"dictate": "", "meeting": ""}  # global shortcut labels, see refresh_shortcuts()
        self._mode = IDLE
        self.chk_mic = QCheckBox(_("Include my microphone"))
        self.chk_mic.setChecked(True)
        for b in (self.btn_dict, self.btn_meet):
            b.setMinimumHeight(38)
        self.mic_ind = MicIndicator()
        self.lbl_engine = QLabel(_("Engine: loading…"))
        self.lbl_engine.setStyleSheet("color:palette(mid);")
        bar.addWidget(self.btn_dict)
        bar.addWidget(self.btn_meet)
        bar.addWidget(self.chk_mic)
        bar.addSpacing(12)
        bar.addWidget(self.mic_ind)
        bar.addStretch(1)
        bar.addWidget(self.lbl_engine)
        # Progress while the speech engine loads; recording can start meanwhile.
        self.load_bar = QProgressBar()
        self.load_bar.setRange(0, 0)
        self.load_bar.setFixedWidth(120)
        self.load_bar.setMaximumHeight(14)
        self.load_bar.setTextVisible(False)
        self.load_bar.hide()
        bar.addWidget(self.load_bar)
        self._load_t0, self._load_eta = 0.0, 0.0
        self._load_timer = QTimer(self, interval=500)
        self._load_timer.timeout.connect(self._tick_load)
        root.addLayout(bar)

        meters = QHBoxLayout()
        self.m_mic = LevelMeter(_("Microphone"))
        self.m_sys = LevelMeter(_("System"))
        for m in (self.m_mic, self.m_sys):
            m.threshold = self.cfg.audio.vad_threshold
            meters.addWidget(m)
        root.addLayout(meters)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        hdr = QHBoxLayout()
        self.lbl_file = QLabel(_("Live transcript"))
        self.lbl_file.setStyleSheet("font-weight:600;")
        self.btn_speakers = icon_button("system-users", _("Participants…"), _("Rename the participants"))
        self.btn_edit = icon_button("document-edit", _("Edit"), _("Edit the transcript text (also while recording)"))
        self.btn_edit.setCheckable(True)
        self.btn_undo = icon_button("edit-undo", _("Undo"), _("Undo (Ctrl+Z)"))
        self.btn_redo = icon_button("edit-redo", _("Redo"), _("Redo (Ctrl+Shift+Z)"))
        self.btn_find = icon_button("edit-find", _("Find…"), _("Find and replace (Ctrl+F, Ctrl+H)"))
        self.btn_copy = icon_button("edit-copy", _("Copy"), _("Copy the transcript"))
        hdr.addWidget(self.lbl_file)
        hdr.addStretch(1)
        for b in (self.btn_speakers, self.btn_edit, self.btn_undo, self.btn_redo, self.btn_find, self.btn_copy):
            hdr.addWidget(b)
        for b in (self.btn_undo, self.btn_redo):
            b.setEnabled(False)
            b.hide()  # only while editing
        ll.addLayout(hdr)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.setStyleSheet("font-size:14px;")
        self.editor = QPlainTextEdit()
        self.editor.setStyleSheet("font-size:14px;")
        self.stack = QStackedWidget()
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.editor)
        self.find_bar = FindBar(lambda: self.stack.currentWidget())
        self.find_bar.hide()
        ll.addWidget(self.find_bar)
        ll.addWidget(self.stack)
        self._edit_tr: Transcript | None = None
        self._edit_seen = 0
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.llm = LLMPanel(self.cfg)
        brow = QHBoxLayout()
        self.btn_sum = QPushButton(_("Generate summary"))
        self.btn_cancel = QPushButton(_("Cancel"))
        self.btn_cancel.setEnabled(False)
        self.btn_open = QPushButton(_("Open file"))
        self.btn_copy_sum = icon_button("edit-copy", _("Copy"), _("Copy the summary (Markdown)"))
        brow.addWidget(self.btn_sum)
        brow.addWidget(self.btn_cancel)
        brow.addWidget(self.btn_open)
        brow.addWidget(self.btn_copy_sum)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText(_("Extra instructions for the summary (optional): who took part (e.g. "
                                        "«Participants: Ana, Luis, Marco»), what it was about, what to focus on…"))
        self.notes.setToolTip(_("Sent to the LLM with the transcript, also for the automatic summary at the end "
                                "of a meeting. Kept until you clear it."))
        self.notes.setFixedHeight(self.notes.fontMetrics().lineSpacing() * 3 + 12)
        self.llm.layout().addRow(self.notes)
        self.llm.layout().addRow(brow)
        rl.addWidget(self.llm)
        self.summary = QTextBrowser()
        self.summary.setOpenExternalLinks(True)
        self.summary.setPlaceholderText(_("The summary will appear here while it is generated…"))
        rl.addWidget(self.summary, 1)
        split.addWidget(right)
        split.setSizes([700, 480])
        root.addWidget(split, 1)
        self.setCentralWidget(central)

        hw = detect()
        short = {"NPU": "NPU", "CPU": "CPU"}
        devs = " · ".join(short.get(d, "iGPU" if "iGPU" in n else "dGPU" if "dGPU" in n else d)
                          for d, n in hw.ov_devices.items())
        lbl_hw = QLabel(_("Accelerators: {devices}", devices=devs or "CPU"))
        lbl_hw.setToolTip(hw.summary())
        self.statusBar().addPermanentWidget(lbl_hw)
        self.file_bar = QProgressBar()
        self.file_bar.setMinimumWidth(380)
        self.file_bar.setMaximumHeight(16)
        self.file_bar.hide()
        self.statusBar().addPermanentWidget(self.file_bar)
        self.btn_update = QToolButton()
        self.btn_update.setStyleSheet("color:#0a7d2c; font-weight:600;")
        self.btn_update.hide()
        self.statusBar().addPermanentWidget(self.btn_update)
        self._release = None
        self.btn_update.clicked.connect(self._open_release)
        self.update_found.connect(self._on_update)
        QTimer.singleShot(90_000, self._auto_check_updates)  # not during startup
        self.setAcceptDrops(True)  # drop an audio or video file to transcribe it

        m = self.menuBar().addMenu(_("&File"))
        a_open = QAction(_("Open transcript to summarize…"), self, shortcut=QKeySequence.Open)
        a_open.triggered.connect(self._open_transcript)
        a_file = QAction(_("Transcribe audio or video file…"), self, shortcut=QKeySequence("Ctrl+T"))
        a_file.triggered.connect(self._pick_media)
        a_dir = QAction(_("Open transcripts folder"), self)
        a_dir.triggered.connect(self._open_folder)
        a_hide = QAction(_("Hide to tray"), self, shortcut=QKeySequence("Ctrl+W"))
        a_hide.triggered.connect(self.hide)
        m.addActions([a_file, a_open, a_dir])
        m.addSeparator()
        m.addAction(a_hide)
        s = self.menuBar().addMenu(_("&Settings"))
        a_pref = QAction(_("Preferences…"), self, shortcut=QKeySequence("Ctrl+,"))
        a_pref.triggered.connect(self.on_settings)
        a_doc = QAction(_("System diagnostics…"), self)
        a_doc.triggered.connect(lambda: self.on_doctor())
        a_setup = QAction(_("Speech model and setup wizard…"), self)
        a_setup.triggered.connect(lambda: self.on_setup())
        s.addActions([a_pref, a_doc, a_setup])
        h = self.menuBar().addMenu(_("&Help"))
        a_about = QAction(_("About {app}…", app=APP_NAME), self)
        a_about.triggered.connect(self.show_about)
        h.addAction(a_about)

    def show_about(self) -> None:
        from .about_dialog import AboutDialog

        AboutDialog(self).exec()

    # ------------------------------------------------------------ updates
    def _auto_check_updates(self) -> None:
        from .. import updates

        QTimer.singleShot(6 * 3600 * 1000, self._auto_check_updates)  # long-running sessions
        if not self.cfg.check_updates or time.time() - self.cfg.update_checked < updates.CHECK_EVERY:
            return

        def work():
            try:
                rel = updates.latest()
            except Exception as exc:  # noqa: BLE001 - offline: try again another day
                print(f"[updates] {exc}")
                return
            self.cfg.update_checked = time.time()
            self.cfg.save()
            if updates.is_newer(rel.version):
                self.update_found.emit(rel)

        threading.Thread(target=work, name="updates", daemon=True).start()

    def _on_update(self, rel) -> None:
        self._release = rel
        self.btn_update.setText(_("⬆ Version {version} available", version=rel.version))
        self.btn_update.setToolTip(_("Open the download page"))
        self.btn_update.show()
        if rel.version != self.cfg.update_notified:
            self.cfg.update_notified = rel.version
            self.cfg.save()
            self.ctl.notify.emit(APP_NAME, _("Version {version} is available. Download it from Help → About.",
                                             version=rel.version))

    def _open_release(self) -> None:
        if self._release:
            QDesktopServices.openUrl(QUrl(self._release.url))

    # ------------------------------------------------------------ signals
    def _connect(self) -> None:
        c = self.ctl
        self.btn_dict.clicked.connect(c.toggle_dictation)
        self.btn_meet.clicked.connect(
            lambda: c.cancel_file() if self._mode == FILE else c.toggle_meeting(self.chk_mic.isChecked()))
        self.btn_sum.clicked.connect(lambda: c.summarize())
        self.btn_cancel.clicked.connect(c.cancel_summary)
        self.btn_open.clicked.connect(self._open_file)
        self.btn_copy.clicked.connect(lambda: self._copy(self.stack.currentWidget().toPlainText()))
        self.btn_undo.clicked.connect(self.editor.undo)
        self.btn_redo.clicked.connect(self.editor.redo)
        self.editor.undoAvailable.connect(self.btn_undo.setEnabled)
        self.editor.redoAvailable.connect(self.btn_redo.setEnabled)
        self.btn_copy_sum.clicked.connect(self._copy_summary)
        self.notes.textChanged.connect(lambda: setattr(c, "summary_notes", self.notes.toPlainText().strip()))
        self.btn_speakers.clicked.connect(self._edit_speakers)
        self.btn_edit.toggled.connect(self._toggle_edit)
        self.btn_find.clicked.connect(lambda: self.find_bar.open())
        self.find_bar.want_edit.connect(lambda: self.btn_edit.setChecked(True))
        self.find_bar.message.connect(lambda m: self.statusBar().showMessage(m, 5000))
        for seq, replace in ((QKeySequence.Find, False), (QKeySequence.Replace, True), (QKeySequence("Ctrl+H"), True)):
            a = QAction(self, shortcut=seq)
            a.triggered.connect(lambda _c=False, r=replace: self.find_bar.open(r))
            self.addAction(a)

        c.stt_loading.connect(self._on_stt_loading)
        c.stt_ready.connect(self._on_stt_ready)
        c.stt_unloaded.connect(lambda: (self.lbl_engine.setText(_("Engine: freed (loads when needed)")),
                                        self.lbl_engine.setToolTip("")))
        for sig in (c.stt_ready, c.stt_error, c.model_missing):
            sig.connect(lambda *_a: (self._load_timer.stop(), self.load_bar.hide()))
        c.stt_error.connect(lambda e: (self.lbl_engine.setText(_("Engine: error")),
                                       QMessageBox.warning(self, _("Speech engine"), e)))
        c.mic_state.connect(self.mic_ind.set_state)
        c.level.connect(self._on_level)
        c.segment.connect(self._on_segment)
        c.mode_changed.connect(self._on_mode)
        c.status.connect(lambda s: self.statusBar().showMessage(s, 8000))
        c.summary_started.connect(self._on_sum_start)
        c.summary_chunk.connect(self._on_sum_chunk)
        c.summary_done.connect(self._on_sum_done)
        c.summary_error.connect(self._on_sum_error)
        c.speakers_changed.connect(self._rerender)
        c.diarization_missing.connect(self._offer_diarization)
        c.file_progress.connect(self._on_file_progress)
        self._on_mode(IDLE)

    def _on_stt_loading(self, eta: float) -> None:
        self._load_t0, self._load_eta = time.monotonic(), eta
        self.load_bar.setRange(0, 0 if eta <= 0 else 100)
        self.load_bar.show()
        self.lbl_engine.setStyleSheet("color:#1565c0;")  # stands out until the engine is ready
        self.lbl_engine.setToolTip(_("You can start a dictation or a meeting now: the audio is recorded and "
                                     "transcribed as soon as the engine is ready."))
        self._tick_load()
        self._load_timer.start()

    def _tick_load(self) -> None:
        elapsed = time.monotonic() - self._load_t0
        if self._load_eta > 0:
            self.load_bar.setValue(min(95, int(100 * elapsed / self._load_eta)))
            left = max(1, round(self._load_eta - elapsed))
            text = (_("Engine: loading · about {n} s left", n=left) if elapsed < self._load_eta
                    else _("Engine: loading · almost ready"))
        else:
            text = _("Engine: loading · {n} s", n=int(elapsed))
        if self._mode in (DICTATION, MEETING, FILE):
            text += " · " + _("recording, text comes when ready")
        self.lbl_engine.setText(text)

    def _on_stt_ready(self, name: str, device: str) -> None:
        self.lbl_engine.setStyleSheet("color:palette(mid);")
        self.lbl_engine.setText(_("Engine: {name}", name=name))
        why = getattr(self.ctl.stt, "reason", "")
        self.lbl_engine.setToolTip(
            _("Whisper runs on the integrated GPU because the vocabulary has words: the NPU cannot use it. "
              "With an empty vocabulary it runs on the NPU.") if why == "vocabulary" else "")

    def _on_level(self, ch: str, level: float, prob: float) -> None:
        (self.m_mic if ch == "mic" else self.m_sys).set_values(level, prob)

    def _color(self, speaker: str) -> str:
        if speaker in (self.cfg.mic_label, *(c["you"] for c in CONTENT.values())):
            return "#2e7d32"
        if speaker not in self._speaker_colors:
            self._speaker_colors[speaker] = SPEAKER_COLORS[len(self._speaker_colors) % len(SPEAKER_COLORS)]
        return self._speaker_colors[speaker]

    def _seg_html(self, s: Segment) -> str:
        return (f'<p style="margin:4px 0"><span style="color:gray">{s.ts}</span> '
                f'<b style="color:{self._color(s.speaker)}">{html.escape(s.speaker)}</b>: '
                f'{html.escape(s.text)}</p>')

    def _on_segment(self, s: Segment) -> None:
        if self._edit_tr is not None and s.channel != "dictation":
            # Editing while recording: new phrases are added at the end of the editor.
            self._edit_seen += 1
            self.editor.appendPlainText(s.line())
        sb = self.view.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 30
        self.view.moveCursor(QTextCursor.End)
        self.view.insertHtml(self._seg_html(s))
        self.view.insertPlainText("\n")
        if at_bottom:
            sb.setValue(sb.maximum())

    def _rerender(self) -> None:
        tr = self.ctl.transcript or self.ctl.last_transcript
        if tr:
            self.view.setHtml("".join(self._seg_html(s) for s in tr.segments))
            self.view.moveCursor(QTextCursor.End)

    # ------------------------------------------------------------ editing
    def _current_tr(self) -> Transcript | None:
        return self.ctl.transcript or self.ctl.last_transcript

    def _edit_speakers(self) -> None:
        tr = self._current_tr()
        if tr is None:
            QMessageBox.information(self, APP_NAME, _("There is no transcript yet."))
            return
        if self._edit_tr is not None:
            self.btn_edit.setChecked(False)  # save the text edits first
        dlg = SpeakersDialog(tr, self)
        if not dlg.exec() or not dlg.mapping():
            return
        with self.ctl._lock:
            tr.rename_speakers(dlg.mapping(), remember=tr is self.ctl.transcript)
            if tr is not self.ctl.transcript:
                tr.rewrite()
        if tr is self.ctl.transcript:
            tr.rewrite()
        self._speaker_colors.clear()
        self._rerender()

    def _toggle_edit(self, on: bool) -> None:
        if on:
            tr = self._current_tr()
            if tr is None:
                self.btn_edit.setChecked(False)
                QMessageBox.information(self, APP_NAME, _("There is no transcript yet."))
                return
            with self.ctl._lock:
                self._edit_tr, self._edit_seen = tr, len(tr.segments)
                self.editor.setPlainText(tr.edited_text())
            self.stack.setCurrentWidget(self.editor)
            set_icon(self.btn_edit, "document-save", _("Save edits"))
            self.btn_edit.setToolTip(_("Save edits"))
            for b in (self.btn_undo, self.btn_redo):
                b.show()
            self.editor.setFocus()
            return
        tr, self._edit_tr = self._edit_tr, None
        self.stack.setCurrentWidget(self.view)
        set_icon(self.btn_edit, "document-edit", _("Edit"))
        self.btn_edit.setToolTip(_("Edit the transcript text (also while recording)"))
        for b in (self.btn_undo, self.btn_redo):
            b.hide()
        if tr is None:
            return
        labels = (self.cfg.mic_label, *(c["you"] for c in CONTENT.values()))
        with self.ctl._lock:
            late = tr.segments[self._edit_seen:]  # arrived after the editor last saw them
            tr.apply_edit(self.editor.toPlainText(), labels)
            tr.segments += late
            tr.rewrite()
        self._speaker_colors.clear()
        self._rerender()
        self.statusBar().showMessage(_("Transcript saved to {path}", path=tr.path), 6000)

    def refresh_shortcuts(self) -> None:
        """Show the configured global shortcuts on the buttons (also after GNOME Settings changed them)."""
        for action in self._keys:
            try:
                binding = desktop.get_shortcut(action)
            except Exception:  # noqa: BLE001 - gsettings missing or slow: just show no shortcut
                binding = ""
            self._keys[action] = shortcut_label(binding) if binding else ""
        where = _("Change it in Preferences → System.")
        for btn, action, what in ((self.btn_dict, "dictate", _("Dictate into the focused application")),
                                  (self.btn_meet, "meeting", _("Transcribe the meeting or system audio"))):
            key = self._keys[action]
            btn.setToolTip(f"{what}. " + (_("Global shortcut: {key}.", key=key) if key else
                                          _("No global shortcut is set.")) + " " + where)
        self._on_mode(self._mode)

    def _button_text(self, icon: str, text: str, action: str) -> str:
        return f"{icon} {text}   ·   {self._keys[action] or _('no shortcut')}"

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.refresh_shortcuts()
        super().showEvent(event)

    def _on_mode(self, mode: str) -> None:
        # Also called again with the same mode to refresh the buttons (e.g. when the window is shown
        # from the tray); only a real change starts a new transcript view.
        changed, self._mode = mode != self._mode, mode
        self.setWindowIcon(state_icon(mode))
        self.btn_dict.setText(self._button_text("■", _("Stop dictation"), "dictate") if mode == DICTATION
                              else self._button_text("🎙", _("Dictate"), "dictate"))
        self.btn_meet.setText(self._button_text("■", _("Stop meeting"), "meeting") if mode == MEETING
                              else "■ " + _("Cancel file transcription") if mode == FILE
                              else self._button_text("🖥", _("Transcribe meeting / system"), "meeting"))
        self.btn_dict.setEnabled(mode in (IDLE, DICTATION))
        self.btn_meet.setEnabled(mode in (IDLE, MEETING, FILE))
        self.chk_mic.setEnabled(mode == IDLE)
        red = "background:#e53935; color:white;"
        self.btn_dict.setStyleSheet("font-weight:600; padding:0 16px;" + (red if mode == DICTATION else ""))
        self.btn_meet.setStyleSheet("font-weight:600; padding:0 16px;" + (red if mode in (MEETING, FILE) else ""))
        self.file_bar.setVisible(mode == FILE)
        if not changed:
            pass
        elif mode in (MEETING, FILE) and self.ctl.transcript:
            if self.btn_edit.isChecked():
                self.btn_edit.setChecked(False)  # save edits of the previous transcript
            self.view.clear()
            self.summary.clear()  # the previous meeting's summary
            self._speaker_colors.clear()
            self.lbl_file.setText(("● " + _("Recording · {file}", file=self.ctl.transcript.path.name)) if mode == MEETING
                                  else _("Transcribing · {file}", file=self.ctl.transcript.path.name))
            if mode == FILE:
                self.file_bar.setRange(0, 0)
                self._file_t0 = time.monotonic()
        elif mode == PROCESSING:
            if self.btn_edit.isChecked():
                self.btn_edit.setChecked(False)  # save before the speakers are re-clustered
            self.lbl_file.setText(_("Processing…"))
        elif mode == IDLE:
            tr = self.ctl.last_transcript
            self.lbl_file.setText(_("Transcript · {file}", file=tr.path.name) if tr else _("Live transcript"))

    def _offer_diarization(self) -> None:
        from .. import extras

        if QMessageBox.question(
                self, _("Speaker identification"),
                _("Speaker identification is turned on but not installed, so this meeting labels the system "
                  "audio as «{system}». Install it now (~{mb} MB)? The meeting keeps recording meanwhile.",
                  system=self.cfg.system_label, mb=extras.DIARIZATION_MB)) != QMessageBox.Yes:
            return
        from .extras_dialog import DiarizationInstallDialog

        if DiarizationInstallDialog(self.cfg, self).exec():
            self.ctl.load_diarization()

    def _on_sum_start(self, label: str) -> None:
        self._minutes = ""
        self.summary.setPlainText(_("Generating with {llm}…", llm=label) + "\n\n")
        self.btn_sum.setEnabled(False)
        self.btn_cancel.setEnabled(True)

    def _on_sum_chunk(self, chunk: str) -> None:
        self.summary.moveCursor(QTextCursor.End)
        self.summary.insertPlainText(chunk)

    def _on_sum_done(self, minutes: str, path: str) -> None:
        self._minutes = minutes
        self.summary.setMarkdown(minutes)
        self.btn_sum.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.statusBar().showMessage(_("Summary saved to {path}", path=path), 10000)

    def _on_sum_error(self, err: str) -> None:
        self.btn_sum.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.summary.append(f"\n⚠ {err}")

    # ------------------------------------------------------------ audio/video files
    def _pick_media(self) -> None:
        from ..audio.decode import AUDIO_VIDEO_EXT

        exts = " ".join(f"*.{e}" for e in AUDIO_VIDEO_EXT)
        path, _f = QFileDialog.getOpenFileName(self, _("Transcribe audio or video file"), "",
                                               _("Audio and video ({exts})", exts=exts) + ";;" + _("All files (*)"))
        if path:
            self.ctl.transcribe_file(path)

    def dragEnterEvent(self, ev):  # noqa: N802 - Qt API
        if ev.mimeData().hasUrls() and self._mode == IDLE:
            ev.acceptProposedAction()

    def dropEvent(self, ev):  # noqa: N802 - Qt API
        urls = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.ctl.transcribe_file(urls[0])

    def _on_file_progress(self, done: float, total: float) -> None:
        if total <= 0:
            return
        self.file_bar.setRange(0, 1000)
        self.file_bar.setValue(int(min(done / total, 1) * 1000))
        el = time.monotonic() - getattr(self, "_file_t0", time.monotonic())
        speed = done / el if el > 1 else 0
        left = (total - done) / speed if speed else 0
        fmt = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"  # noqa: E731
        self.file_bar.setFormat(_("{pct}% · {done} of {total} · {speed}× · {left} left", pct=int(done * 100 / total),
                                  done=fmt(done), total=fmt(total), speed=f"{speed:.1f}", left=fmt(left)))
        self.file_bar.setTextVisible(True)

    # ------------------------------------------------------------ files
    def _open_folder(self) -> None:
        out = self.cfg.output_path
        out.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(out)])

    def _open_transcript(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, _("Open transcript"), str(self.cfg.output_path),
                                                    _("Transcripts (*.md *.txt)"))
        if not path:
            return
        labels = (self.cfg.mic_label, *(c["you"] for c in CONTENT.values()))
        tr = Transcript.from_file(path, labels)
        if not tr.segments:
            QMessageBox.information(self, APP_NAME, _("The file has no lines formatted as [hh:mm:ss] [Speaker] text"))
            return
        self.ctl.last_transcript = tr
        self._speaker_colors.clear()
        self._rerender()
        self.lbl_file.setText(_("Transcript · {file}", file=tr.path.name))
        self.summary.setMarkdown(tr.summary or "")

    def _open_file(self) -> None:
        tr = self.ctl.transcript or self.ctl.last_transcript
        if tr and tr.path.exists():
            subprocess.Popen(["xdg-open", str(tr.path)])

    def _copy_summary(self) -> None:
        text = self._minutes or self.summary.toPlainText()
        if text.strip():
            self._copy(text)
            self.statusBar().showMessage(_("Summary copied"), 4000)

    def _copy(self, text: str) -> None:
        from PySide6.QtGui import QGuiApplication

        QGuiApplication.clipboard().setText(text)

    def closeEvent(self, ev):  # noqa: N802 - closing = hide to tray
        ev.ignore()
        self.hide()
