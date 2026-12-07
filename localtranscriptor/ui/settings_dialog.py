"""Preferences dialog."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QKeySequenceEdit, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from .. import APP_NAME, desktop, models
from ..audio import devices
from ..config import AppConfig
from ..hardware import detect
from ..i18n import LANGUAGES, tr as _
from ..llm.prompts import default_prompt, prompt_file, raw_prompt, save_prompt
from ..platforms import IS_LINUX, IS_MAC
from .setup_dialog import gnome_to_qt, qt_to_gnome


def _path_row(edit: QLineEdit) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    b = QPushButton("…")
    b.setFixedWidth(32)

    def pick():
        p = QFileDialog.getExistingDirectory(w, _("Choose folder"), edit.text() or edit.placeholderText())
        if p:
            edit.setText(p)

    b.clicked.connect(pick)
    h.addWidget(edit, 1)
    h.addWidget(b)
    return w


class SettingsDialog(QDialog):
    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle(_("Preferences · {app}", app=APP_NAME))
        self.resize(660, 500)
        tabs = QTabWidget()

        # --- Speech to text
        stt = QWidget()
        f = QFormLayout(stt)
        self.backend = QComboBox()
        for label, val in ((_("Automatic (service if present, otherwise local)"), "auto"),
                           (_("Local in this process (OpenVINO)"), "local"),
                           (_("Remote HTTP service"), "remote")):
            self.backend.addItem(label, val)
        self.backend.setCurrentIndex(self.backend.findData(cfg.stt.backend))
        self.device = QComboBox()
        self.device.addItem("AUTO (NPU → GPU → CPU)", "AUTO")
        for d, name in detect().ov_devices.items():
            self.device.addItem(f"{d} · {name}", d)
        self.device.setCurrentIndex(max(0, self.device.findData(cfg.stt.device)))
        self.model_id = QComboBox()
        for m in models.WHISPER_MODELS:
            ok = "✔ " if models.is_valid_model_dir(cfg.models_path / m.id) else ""
            self.model_id.addItem(f"{ok}{m.id} · {m.size_mb} MB", m.id)
        self.model_id.setCurrentIndex(max(0, self.model_id.findData(cfg.stt.model_id)))
        self.model_path = QLineEdit(cfg.stt.model_path)
        self.model_path.setPlaceholderText(_("empty = use the catalog model"))
        self.models_dir = QLineEdit(cfg.models_dir)
        self.models_dir.setPlaceholderText(str(cfg.models_path))
        self.remote_url = QLineEdit(cfg.stt.remote_url)
        self.language = QComboBox()
        self.language.setEditable(True)
        self.language.addItem(_("auto-detect"), "")
        for code in ("es", "en", "pt", "fr", "de", "it"):
            self.language.addItem(code, code)
        idx = self.language.findData(cfg.stt.language)
        if idx >= 0:
            self.language.setCurrentIndex(idx)
        else:
            self.language.setCurrentText(cfg.stt.language)
        f.addRow(_("Engine"), self.backend)
        f.addRow(_("Whisper device"), self.device)
        f.addRow(_("Catalog model"), self.model_id)
        f.addRow(_("Custom model path"), _path_row(self.model_path))
        f.addRow(_("Models folder"), _path_row(self.models_dir))
        f.addRow(QLabel(_("If the model is not downloaded, {app} will offer to download it.", app=APP_NAME)))
        f.addRow(_("Remote service URL"), self.remote_url)
        f.addRow(_("Speech language"), self.language)
        tabs.addTab(stt, _("Speech to text"))

        # --- Audio
        aud = QWidget()
        f = QFormLayout(aud)
        self.mic = QComboBox()
        self.mic.addItem(_("System default"), "")
        for name, desc in devices.list_sources():
            self.mic.addItem(desc, name)
        self.mic.setCurrentIndex(max(0, self.mic.findData(cfg.audio.mic_source)))
        self.vad = QDoubleSpinBox(minimum=0.1, maximum=0.95, singleStep=0.05, value=cfg.audio.vad_threshold)
        self.silence = QDoubleSpinBox(minimum=0.3, maximum=3.0, singleStep=0.1, value=cfg.audio.silence_sec, suffix=" s")
        self.dsilence = QDoubleSpinBox(minimum=0.3, maximum=3.0, singleStep=0.1,
                                       value=cfg.audio.dictation_silence_sec, suffix=" s")
        self.maxseg = QDoubleSpinBox(minimum=5, maximum=30, singleStep=1, value=cfg.audio.max_segment_sec, suffix=" s")
        self.dead = QDoubleSpinBox(minimum=0.5, maximum=10, singleStep=0.5, value=cfg.audio.dead_signal_sec, suffix=" s")
        self.diar = QCheckBox(_("Identify speakers in system audio (CPU)"))
        self.diar.setChecked(cfg.diarization.enabled)
        self.threads = QSpinBox(minimum=1, maximum=detect().cpu_threads, value=cfg.cpu_threads)
        self.mic_label = QLineEdit(cfg.audio.mic_label)
        self.mic_label.setPlaceholderText(cfg.mic_label)
        self.sys_label = QLineEdit(cfg.audio.system_label)
        self.sys_label.setPlaceholderText(cfg.system_label)
        f.addRow(_("Microphone"), self.mic)
        f.addRow(_("Speech threshold (VAD)"), self.vad)
        f.addRow(_("Silence that ends a phrase (meeting)"), self.silence)
        f.addRow(_("Silence that ends a phrase (dictation)"), self.dsilence)
        f.addRow(_("Maximum segment length"), self.maxseg)
        f.addRow(_("Dead signal = mic off after"), self.dead)
        f.addRow(self.diar)
        f.addRow(_("CPU threads for VAD/embeddings"), self.threads)
        f.addRow(_("Label for your voice"), self.mic_label)
        f.addRow(_("Label for system audio"), self.sys_label)
        tabs.addTab(aud, "Audio")

        # --- Dictation and files
        out = QWidget()
        f = QFormLayout(out)
        self.output = QComboBox()
        for label, val in ((_("Type into the active window"), "type"), (_("Copy to clipboard"), "clipboard"),
                           (_("Both"), "both")):
            self.output.addItem(label, val)
        self.output.setCurrentIndex(self.output.findData(cfg.dictation.output))
        self.layout_kb = QLineEdit(cfg.dictation.xkb_layout)
        self.layout_kb.setPlaceholderText(_("automatic (from GNOME)"))
        self.layout_kb.setVisible(IS_LINUX)  # only dotool needs it
        self.out_dir = QLineEdit(cfg.output_dir)
        self.out_dir.setPlaceholderText(str(cfg.output_path))
        f.addRow(_("Dictation output"), self.output)
        if IS_LINUX:
            f.addRow(_("Keyboard layout (dotool)"), self.layout_kb)
        f.addRow(_("Transcripts folder"), _path_row(self.out_dir))
        tabs.addTab(out, _("Dictation and files"))

        # --- LLM (advanced; the main window picks backend/provider/model)
        lw = QWidget()
        f = QFormLayout(lw)
        self.ollama_url = QLineEdit(cfg.llm.ollama_url)
        self.ollama_url.setPlaceholderText("http://127.0.0.1:11434")
        self.scan = QCheckBox(_("Look for local servers (LM Studio, llama.cpp, vLLM, Jan…)"))
        self.scan.setChecked(cfg.llm.scan_local_servers)
        self.command = QLineEdit(cfg.llm.command)
        self.command.setPlaceholderText("my-llm --model {model}")
        self.temperature = QDoubleSpinBox(minimum=0.0, maximum=2.0, singleStep=0.1, value=cfg.llm.temperature)
        self.secrets = QCheckBox(_("Use API keys from ~/.config/goose/secrets.yaml for direct calls"))
        self.secrets.setChecked(cfg.llm.use_goose_secrets)
        f.addRow(_("Ollama URL"), self.ollama_url)
        f.addRow(self.scan)
        f.addRow(_("Custom CLI command"), self.command)
        f.addRow(QLabel(_("The prompt is sent on stdin; {model} is replaced by the chosen model.")))
        f.addRow(_("Temperature (APIs)"), self.temperature)
        f.addRow(self.secrets)
        f.addRow(QLabel(_("More OpenAI-compatible providers: \"llm.extra_providers\" in config.json.")))
        tabs.addTab(lw, "LLM")

        # --- System (per user)
        sysw = QWidget()
        f = QFormLayout(sysw)
        self.ui_lang = QComboBox()
        self.ui_lang.addItem(_("System language"), "auto")
        for code, name in LANGUAGES.items():
            self.ui_lang.addItem(name, code)
        self.ui_lang.setCurrentIndex(max(0, self.ui_lang.findData(cfg.ui_language)))
        self.autostart = QCheckBox(_("Start with the session"))
        self.autostart.setChecked(desktop.autostart_enabled())
        self.hidden = QCheckBox(_("Start hidden in the tray"))
        self.hidden.setChecked(cfg.start_hidden)
        self.gnome = desktop.shortcuts_available()  # GNOME on Linux; always on Windows/macOS
        self.key_dict = QKeySequenceEdit(gnome_to_qt(desktop.get_shortcut("dictate") if self.gnome else ""))
        self.key_meet = QKeySequenceEdit(gnome_to_qt(desktop.get_shortcut("meeting") if self.gnome else ""))
        self._keys0 = (self.key_dict.keySequence().toString(), self.key_meet.keySequence().toString())
        for k in (self.key_dict, self.key_meet):
            k.setMaximumSequenceLength(1)
            k.setEnabled(self.gnome)
        f.addRow(_("Interface language"), self.ui_lang)
        f.addRow(self.autostart)
        f.addRow(self.hidden)
        f.addRow(_("Dictation shortcut"), self.key_dict)
        f.addRow(_("Meeting shortcut"), self.key_meet)
        if not IS_LINUX:
            note = _("{app} listens for these shortcuts while it runs. Empty = no shortcut.", app=APP_NAME)
            if IS_MAC:
                note += " " + _("macOS asks for the Accessibility permission the first time.")
        elif self.gnome:
            note = _("Shortcuts are registered in GNOME (Settings → Keyboard). Empty = no shortcut.")
        else:
            note = _("GNOME not available: bind «local-transcriptor-ctl dictate» in your desktop.")
        lbl = QLabel(note)
        lbl.setWordWrap(True)
        f.addRow(lbl)
        tabs.addTab(sysw, _("System"))

        # --- Prompt (per content language)
        pw = QWidget()
        pl = QVBoxLayout(pw)
        top = QHBoxLayout()
        self.prompt_lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.prompt_lang.addItem(name, code)
        self.prompt_lang.setCurrentIndex(max(0, self.prompt_lang.findData(cfg.content_language)))
        top.addWidget(QLabel(_("Summary prompt for transcripts in")))
        top.addWidget(self.prompt_lang)
        top.addStretch(1)
        pl.addLayout(top)
        self.prompt_info = QLabel()
        self.prompt_info.setWordWrap(True)
        pl.addWidget(self.prompt_info)
        self.prompt = QPlainTextEdit()
        pl.addWidget(self.prompt, 1)
        reset = QPushButton(_("Restore default template"))
        reset.clicked.connect(lambda: self.prompt.setPlainText(default_prompt("summary", self._plang)))
        pl.addWidget(reset)
        tabs.addTab(pw, _("Summary prompt"))
        self._prompts: dict[str, str] = {}
        self._plang = self.prompt_lang.currentData()
        self._load_prompt()
        self.prompt_lang.currentIndexChanged.connect(self._switch_prompt)

        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    def _load_prompt(self) -> None:
        lang = self._plang
        self.prompt.setPlainText(self._prompts.get(lang, raw_prompt("summary", lang)))
        self.prompt_info.setText(_("Use {{transcript}} where the transcript goes. Saved to {path}",
                                   path=prompt_file("summary", lang)))

    def _switch_prompt(self) -> None:
        self._prompts[self._plang] = self.prompt.toPlainText()
        self._plang = self.prompt_lang.currentData()
        self._load_prompt()

    def apply(self) -> bool:
        """Copy values into the config. Returns True if the STT engine must be reloaded."""
        c = self.cfg
        old = (c.stt.backend, c.stt.device, c.stt.model_path, c.stt.remote_url, c.stt.model_id, c.models_dir)
        c.stt.model_id = self.model_id.currentData()
        c.models_dir = self.models_dir.text().strip()
        c.stt.backend = self.backend.currentData()
        c.stt.device = self.device.currentData()
        c.stt.model_path = self.model_path.text().strip()
        c.stt.remote_url = self.remote_url.text().strip()
        lang = self.language.currentData() if self.language.currentText() == self.language.itemText(
            self.language.currentIndex()) else self.language.currentText().strip()
        c.stt.language = lang or ""
        c.audio.mic_source = self.mic.currentData()
        c.audio.vad_threshold = self.vad.value()
        c.audio.silence_sec = self.silence.value()
        c.audio.dictation_silence_sec = self.dsilence.value()
        c.audio.max_segment_sec = self.maxseg.value()
        c.audio.dead_signal_sec = self.dead.value()
        c.diarization.enabled = self.diar.isChecked()
        c.cpu_threads = self.threads.value()
        c.dictation.output = self.output.currentData()
        c.dictation.xkb_layout = self.layout_kb.text().strip()
        c.audio.mic_label = self.mic_label.text().strip()
        c.audio.system_label = self.sys_label.text().strip()
        c.output_dir = self.out_dir.text().strip()
        c.llm.ollama_url = self.ollama_url.text().strip()
        c.llm.scan_local_servers = self.scan.isChecked()
        c.llm.command = self.command.text().strip()
        c.llm.temperature = self.temperature.value()
        c.llm.use_goose_secrets = self.secrets.isChecked()
        c.ui_language = self.ui_lang.currentData()
        c.start_hidden = self.hidden.isChecked()
        desktop.set_autostart(self.autostart.isChecked())
        if self.gnome:  # only when the user changed it (don't rewrite special keys Qt can't edit)
            for action, edit, before in (("dictate", self.key_dict, self._keys0[0]),
                                         ("meeting", self.key_meet, self._keys0[1])):
                if edit.keySequence().toString() != before:
                    desktop.set_shortcut(action, qt_to_gnome(edit.keySequence()))
        self._prompts[self._plang] = self.prompt.toPlainText()
        for plang, text in self._prompts.items():
            save_prompt("summary", plang, text)
        c.save()
        return old != (c.stt.backend, c.stt.device, c.stt.model_path, c.stt.remote_url, c.stt.model_id, c.models_dir)
