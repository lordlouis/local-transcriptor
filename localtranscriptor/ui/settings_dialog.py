"""Preferences dialog."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QInputDialog, QKeySequenceEdit, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from .. import APP_NAME, desktop, models
from ..audio import devices
from ..config import AppConfig
from ..hardware import detect
from ..i18n import LANGUAGES, tr as _
from ..llm import prompts as P
from ..platforms import IS_LINUX, IS_MAC
from .setup_dialog import gnome_to_qt, qt_to_gnome
from .stt_engine import STTEngineBox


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


def _hint(form: QFormLayout, target, text: str) -> None:
    """A short gray explanation under the row holding ``target`` (a widget or a layout), also as its tooltip."""
    row = -1
    if isinstance(target, QWidget):
        w = target
        while w is not None and row < 0:
            row = form.getWidgetPosition(w)[0]
            w = w.parentWidget()
        target.setToolTip(text)
    else:
        row = form.getLayoutPosition(target)[0]
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setObjectName("hint")
    lbl.setStyleSheet("color: palette(placeholder-text); font-size: small; margin-bottom: 4px;")
    if row < 0:
        form.addRow(lbl)
    else:
        form.insertRow(row + 1, "", lbl)


def _scroll(w: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QScrollArea.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sa.setWidget(w)
    return sa


class SettingsDialog(QDialog):
    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle(_("Preferences · {app}", app=APP_NAME))
        self.resize(700, 620)
        tabs = QTabWidget()

        # --- Speech to text
        stt = QWidget()
        sl = QVBoxLayout(stt)
        self.engine = STTEngineBox(cfg.stt)
        sl.addWidget(self.engine)
        lbox = QGroupBox(_("Local Whisper"))
        sl.addWidget(lbox)
        sl.addStretch(1)
        f = QFormLayout(lbox)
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
        f.addRow(_("Whisper device"), self.device)
        f.addRow(_("Catalog model"), self.model_id)
        f.addRow(_("Custom model path"), _path_row(self.model_path))
        f.addRow(_("Models folder"), _path_row(self.models_dir))
        f.addRow(QLabel(_("If the model is not downloaded, {app} will offer to download it.", app=APP_NAME)))
        f.addRow(_("Speech language"), self.language)
        self.unload = QSpinBox()
        self.unload.setRange(0, 24 * 60)
        self.unload.setSuffix(" min")
        self.unload.setSpecialValueText(_("never"))
        self.unload.setValue(cfg.stt.unload_after_min)
        self.unload.setToolTip(_("The model takes about 2 GB of memory. Freed, it loads again in a few seconds the "
                                 "next time you dictate or record; audio is captured meanwhile, nothing is lost."))
        f.addRow(_("Free memory when idle for"), self.unload)
        _hint(f, self.device, _("Where Whisper runs. AUTO uses the NPU, or the integrated GPU while the vocabulary has "
                                "words. Change it only to compare devices or if one fails."))
        _hint(f, self.model_id, _("Bigger models make fewer mistakes but load slower and use more memory. "
                                  "✔ = already downloaded."))
        _hint(f, self.model_path, _("A Whisper model in OpenVINO format that you got yourself; it replaces the "
                                    "catalog model."))
        _hint(f, self.models_dir, _("Where downloaded models are kept (1–2 GB each). Move it to a disk with more "
                                    "space if needed."))
        _hint(f, self.language, _("The language people speak. A fixed language is faster and more accurate; "
                                  "auto-detect suits meetings that mix languages."))
        _hint(f, self.unload, _("After this long without use the model is freed (about 2 GB). It loads again by "
                                "itself; audio is not lost."))
        tabs.addTab(_scroll(stt), _("Speech to text"))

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
        diar_row = QHBoxLayout()
        diar_row.addWidget(self.diar)
        self.btn_diar = QPushButton()
        self.btn_diar.clicked.connect(self._install_diarization)
        diar_row.addWidget(self.btn_diar)
        diar_row.addStretch(1)
        self._diar_state()
        f.addRow(diar_row)
        f.addRow(_("CPU threads for VAD/embeddings"), self.threads)
        f.addRow(_("Label for your voice"), self.mic_label)
        f.addRow(_("Label for system audio"), self.sys_label)
        _hint(f, self.mic, _("The microphone for dictation and for your voice in meetings."))
        _hint(f, self.vad, _("How sure the detector must be that someone is talking. Raise it if noise turns "
                             "into text; lower it if quiet words are lost."))
        _hint(f, self.silence, _("The pause that closes a phrase in meetings. Longer: fewer, more complete "
                                 "phrases, but text shows up later."))
        _hint(f, self.dsilence, _("The same while dictating; each phrase is transcribed as soon as it closes."))
        _hint(f, self.maxseg, _("A phrase that goes on without a pause is cut at this length. Whisper reads at "
                                "most 30 s at a time."))
        _hint(f, self.dead, _("If the microphone sends pure silence this long (muted or unplugged), {app} warns "
                              "you.", app=APP_NAME))
        _hint(f, diar_row, _("Tells apart the people heard in system audio (Participant 1, 2…); the summary then "
                             "puts names on them. Uses the CPU and about 1 GB of packages."))
        _hint(f, self.threads, _("CPU cores for voice detection and speaker identification. More is faster, but "
                                 "leaves less for other programs."))
        _hint(f, self.mic_label, _("The name on your own lines in the transcript."))
        _hint(f, self.sys_label, _("The name on system-audio lines when speakers are not identified."))
        tabs.addTab(_scroll(aud), "Audio")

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
        _hint(f, self.output, _("Where dictated text goes. While a {app} window has the focus, nothing is typed: "
                                "the text stays in that window.", app=APP_NAME))
        if IS_LINUX:
            _hint(f, self.layout_kb, _("Only if typed text comes out with wrong characters (é, ñ, @): your keyboard "
                                       "layout, for example latam or es."))
        _hint(f, self.out_dir, _("Where transcripts and summaries are saved, as Markdown files."))
        tabs.addTab(_scroll(out), _("Dictation and files"))

        # --- Vocabulary: names and terms for Whisper (spelling) and the LLM (meaning)
        vw = QWidget()
        vl = QVBoxLayout(vw)
        vhint = QLabel(_(
            "Words that Whisper tends to write wrong: names of people and companies, acronyms, technical terms. "
            "Write one per line, spelled exactly as you want it in the transcript.\n\n"
            "How it is used: together with each phrase of audio, {app} gives Whisper this list as text heard just "
            "before it. Whisper then prefers these spellings when it hears something that sounds alike, for example "
            "«PostgreSQL» instead of «post gres cual», or «Kubernetes» instead of «kaburn heats». It also catches pronunciations "
            "you never wrote down. It works in dictation, meetings and audio/video files, with local Whisper and "
            "with every cloud service in the list (Groq, Gemini, Deepgram, OpenAI, Mistral) and with servers that "
            "accept a prompt (faster-whisper). On a computer with an NPU, "
            "the device AUTO runs Whisper on the integrated GPU while this list has words (the NPU cannot take "
            "it; in tests the integrated GPU was also faster and used less energy), and on the NPU when it is "
            "empty.\n\n"
            "The LLM also gets the list, so the summary writes the names correctly. Nothing in the transcript is "
            "replaced afterwards.", app=APP_NAME))
        vhint.setWordWrap(True)
        vl.addWidget(vhint)
        self.vocab = QPlainTextEdit(cfg.vocabulary)
        self.vocab.setPlaceholderText("Kubernetes\nPostgreSQL\nGitHub\nJira\nOKR")
        vl.addWidget(self.vocab, 1)
        self.vocab_info = QLabel()
        self.vocab_info.setWordWrap(True)
        vl.addWidget(self.vocab_info)
        self.vocab_npu = QLabel()
        self.vocab_npu.setWordWrap(True)
        self.vocab_npu.setStyleSheet("color:#a15c00;")
        vl.addWidget(self.vocab_npu)
        self.device.currentIndexChanged.connect(lambda _i: self._vocab_state())
        self.vocab.textChanged.connect(self._vocab_state)
        self._vocab_state()
        tabs.addTab(vw, _("Vocabulary"))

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
        f.addRow(QLabel(_("The prompt is sent on stdin, as an argument with {prompt}, or as a file to read with "
                                 "{prompt_file}; {model} is replaced by the chosen model.")))
        f.addRow(_("Temperature (APIs)"), self.temperature)
        f.addRow(self.secrets)
        f.addRow(QLabel(_("More OpenAI-compatible providers: \"llm.extra_providers\" in config.json.")))
        _hint(f, self.ollama_url, _("Change it only if Ollama runs on another port or computer."))
        _hint(f, self.scan, _("At startup, look on this computer for OpenAI-compatible servers and offer them as "
                              "providers."))
        _hint(f, self.command, _("Any program that reads a prompt and prints the answer, for an LLM that is not "
                                 "in the list."))
        _hint(f, self.temperature, _("Lower: more literal summaries. Higher: freer wording. 0.2–0.4 suits minutes."))
        _hint(f, self.secrets, _("Lets {app} call OpenAI, Anthropic and others directly with the keys Goose "
                                 "already has, without going through Goose.", app=APP_NAME))
        tabs.addTab(_scroll(lw), "LLM")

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
        self.api_on = QCheckBox(_("Let other programs on this computer use the speech engine"))
        self.api_on.setChecked(cfg.api_server)
        self.api_port = QSpinBox()
        self.api_port.setRange(1024, 65535)
        self.api_port.setValue(cfg.api_port)
        self.api_token = QLineEdit(cfg.api_token)
        self.api_token.setEchoMode(QLineEdit.Password)
        self.api_token.setPlaceholderText(_("optional"))
        self.api_token.setToolTip(_("If set, programs must send it as their API key (Authorization: Bearer …). "
                                    "Keeps out other users and sandboxed apps on this computer."))
        api_info = QLabel()
        api_info.setWordWrap(True)
        api_info.setTextInteractionFlags(Qt.TextSelectableByMouse)

        def api_text():
            api_info.setText(_("OpenAI-compatible API at http://127.0.0.1:{port}/v1 (audio/transcriptions), for "
                               "example for Open WebUI, scripts or another dictation app. Only this computer can "
                               "connect; requests wait their turn with dictation and meetings.",
                               port=self.api_port.value()))
        self.api_port.valueChanged.connect(lambda _v: api_text())
        api_text()
        self.chk_updates = QCheckBox(_("Check for new versions once a day (one anonymous request to GitHub)"))
        self.chk_updates.setChecked(cfg.check_updates)
        f.addRow(self.chk_updates)
        f.addRow(self.api_on)
        f.addRow(_("Port"), self.api_port)
        f.addRow(_("API key"), self.api_token)
        f.addRow(api_info)
        _hint(f, self.ui_lang, _("Language of windows and menus. Summaries follow the language spoken in the "
                                 "meeting."))
        _hint(f, self.autostart, _("Opens {app} when you log in, so the shortcuts work right away.", app=APP_NAME))
        _hint(f, self.hidden, _("Starts in the tray without showing the window."))
        tabs.addTab(_scroll(sysw), _("System"))

        # --- LLM prompts: the built-in minutes (per content language) and the user's own
        pw = QWidget()
        pl = QVBoxLayout(pw)
        row = QHBoxLayout()
        self.prompt_sel = QComboBox()
        self.prompt_sel.setMinimumWidth(240)
        b_new, b_ren, b_del = QPushButton(_("New…")), QPushButton(_("Rename…")), QPushButton(_("Delete"))
        row.addWidget(QLabel(_("Prompt")))
        row.addWidget(self.prompt_sel, 1)
        for b in (b_new, b_ren, b_del):
            row.addWidget(b)
        pl.addLayout(row)
        lrow = QHBoxLayout()
        self.prompt_lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.prompt_lang.addItem(name, code)
        self.prompt_lang.setCurrentIndex(max(0, self.prompt_lang.findData(cfg.content_language)))
        self.lbl_plang = QLabel(_("Version for transcripts in"))
        lrow.addWidget(self.lbl_plang)
        lrow.addWidget(self.prompt_lang)
        lrow.addStretch(1)
        pl.addLayout(lrow)
        self.prompt_info = QLabel()
        self.prompt_info.setWordWrap(True)
        pl.addWidget(self.prompt_info)
        self.prompt = QPlainTextEdit()
        pl.addWidget(self.prompt, 1)
        self.btn_reset = QPushButton(_("Restore default template"))
        self.btn_reset.clicked.connect(lambda: self.prompt.setPlainText(P.default_prompt(P.BUILTIN, self._plang)))
        pl.addWidget(self.btn_reset)
        tabs.addTab(pw, _("Prompts"))
        self._b_ren, self._b_del = b_ren, b_del
        self._builtin: dict[str, str] = {}  # edited built-in text per language
        self._custom = P.load_custom()
        self._plang = self.prompt_lang.currentData()
        self._pcur = ""
        self._fill_prompts(cfg.llm.prompt)
        self.prompt_sel.currentIndexChanged.connect(self._switch_prompt)
        self.prompt_lang.currentIndexChanged.connect(self._switch_prompt)
        b_new.clicked.connect(self._new_prompt)
        b_ren.clicked.connect(self._rename_prompt)
        b_del.clicked.connect(self._delete_prompt)

        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    # ---------------------------------------------------------- prompts
    def _fill_prompts(self, select: str) -> None:
        self.prompt_sel.blockSignals(True)
        self.prompt_sel.clear()
        self.prompt_sel.addItem(P.builtin_name() + "  " + _("(default)"), P.BUILTIN)
        for d in self._custom:
            self.prompt_sel.addItem(d["name"], d["id"])
        self.prompt_sel.setCurrentIndex(max(0, self.prompt_sel.findData(select)))
        self.prompt_sel.blockSignals(False)
        self._pcur = ""
        self._show_prompt()

    def _stash_prompt(self) -> None:
        text = self.prompt.toPlainText()
        if self._pcur == P.BUILTIN:
            self._builtin[self._plang] = text
        elif self._pcur:
            for d in self._custom:
                if d["id"] == self._pcur:
                    d["text"] = text

    def _show_prompt(self) -> None:
        pid = self.prompt_sel.currentData() or P.BUILTIN
        builtin = pid == P.BUILTIN
        self._pcur, self._plang = pid, self.prompt_lang.currentData()
        for w in (self.lbl_plang, self.prompt_lang, self.btn_reset):
            w.setVisible(builtin)
        self._b_ren.setEnabled(not builtin)
        self._b_del.setEnabled(not builtin)
        if builtin:
            self.prompt.setPlainText(self._builtin.get(self._plang, P.raw_prompt(P.BUILTIN, self._plang)))
            path = P.prompt_file(P.BUILTIN, self._plang)
        else:
            self.prompt.setPlainText(next(d["text"] for d in self._custom if d["id"] == pid))
            path = P.PROMPTS_DIR / "custom.json"
        self.prompt_info.setText(_("Use {{transcript}} where the transcript goes (otherwise it is added at the end). "
                                   "Saved to {path}", path=path))

    def _switch_prompt(self) -> None:
        self._stash_prompt()
        self._show_prompt()

    def _new_prompt(self) -> None:
        name, ok = QInputDialog.getText(self, _("New prompt"), _("Name (for example: Action items, Interview notes)"))
        if not ok or not name.strip():
            return
        self._stash_prompt()
        text = P.NEW_PROMPT_ES if self.cfg.content_language == "es" else P.NEW_PROMPT_EN
        d = {"id": P.new_prompt_id(), "name": name.strip(), "text": text}
        self._custom.append(d)
        self._fill_prompts(d["id"])

    def _rename_prompt(self) -> None:
        d = next((d for d in self._custom if d["id"] == self.prompt_sel.currentData()), None)
        if not d:
            return
        name, ok = QInputDialog.getText(self, _("Rename prompt"), _("Name"), text=d["name"])
        if ok and name.strip():
            self._stash_prompt()
            d["name"] = name.strip()
            self._fill_prompts(d["id"])

    def _delete_prompt(self) -> None:
        pid = self.prompt_sel.currentData()
        d = next((d for d in self._custom if d["id"] == pid), None)
        if not d or QMessageBox.question(self, APP_NAME, _("Delete the prompt «{name}»?", name=d["name"])) \
                != QMessageBox.Yes:
            return
        self._custom.remove(d)
        self._pcur = ""
        self._fill_prompts(P.BUILTIN)

    def _vocab_state(self) -> None:
        from ..vocabulary import whisper_usage

        from ..stt.engines import device_label, integrated_gpu

        local = self.cfg.stt.backend != "remote"
        dev = self.device.currentData() or "AUTO"
        devs = detect().ov_devices
        has_words = bool(self.vocab.toPlainText().strip())
        best = detect().best_stt_device(dev)
        igpu = integrated_gpu(devs)
        if local and has_words and best == "NPU" and dev == "AUTO" and igpu:
            self.vocab_npu.setStyleSheet("color:palette(mid);")
            self.vocab_npu.setText(_("With these words, Whisper runs on the {gpu} instead of the NPU. With an "
                                     "empty list it goes back to the NPU.", gpu=device_label(igpu, devs)))
            self.vocab_npu.show()
        elif local and has_words and best == "NPU":
            self.vocab_npu.setStyleSheet("color:#a15c00;")
            self.vocab_npu.setText(_("Whisper is set to the NPU, which does not accept the vocabulary: Whisper "
                                     "will not use it (the summary still does). To use it, choose AUTO or a GPU "
                                     "as the Whisper device in Speech to text."))
            self.vocab_npu.show()
        else:
            self.vocab_npu.hide()

        used, total = whisper_usage(self.vocab.toPlainText())
        if total and used < total:
            self.vocab_info.setText(_("Whisper reads the first {used} of {total} terms (it only takes a short text); "
                                      "put the ones it gets wrong most at the top. The LLM gets all of them.",
                                      used=used, total=total))
        else:
            self.vocab_info.setText(_("{total} terms.", total=total) if total else "")

    def _diar_state(self) -> None:
        from .. import extras

        ok = extras.diarization_available()
        self.btn_diar.setText(_("Installed ✔") if ok else
                              _("Install speaker identification (~{mb} MB)…", mb=extras.DIARIZATION_MB))
        self.btn_diar.setEnabled(not ok)

    def _install_diarization(self) -> None:
        from .extras_dialog import DiarizationInstallDialog

        if DiarizationInstallDialog(self.cfg, self).exec():
            self.diar.setChecked(True)
        self._diar_state()

    def apply(self) -> bool:
        """Copy values into the config. Returns True if the STT engine must be reloaded."""
        c = self.cfg
        old = self._stt_key()
        c.stt.model_id = self.model_id.currentData()
        c.models_dir = self.models_dir.text().strip()
        self.engine.apply(c.stt)
        c.stt.device = self.device.currentData()
        c.stt.unload_after_min = self.unload.value()
        c.stt.model_path = self.model_path.text().strip()
        lang = self.language.currentData() if self.language.currentText() == self.language.itemText(
            self.language.currentIndex()) else self.language.currentText().strip()
        c.stt.language = lang or ""
        c.audio.mic_source = self.mic.currentData()
        c.audio.vad_threshold = self.vad.value()
        c.audio.silence_sec = self.silence.value()
        c.audio.dictation_silence_sec = self.dsilence.value()
        c.audio.max_segment_sec = self.maxseg.value()
        c.audio.dead_signal_sec = self.dead.value()
        if self.diar.isChecked() != c.diarization.enabled:
            c.diarization.user_set = True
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
        c.api_server, c.api_port = self.api_on.isChecked(), self.api_port.value()
        c.api_token = self.api_token.text().strip()
        c.check_updates = self.chk_updates.isChecked()
        desktop.set_autostart(self.autostart.isChecked())
        if self.gnome:  # only when the user changed it (don't rewrite special keys Qt can't edit)
            for action, edit, before in (("dictate", self.key_dict, self._keys0[0]),
                                         ("meeting", self.key_meet, self._keys0[1])):
                if edit.keySequence().toString() != before:
                    desktop.set_shortcut(action, qt_to_gnome(edit.keySequence()))
        self._stash_prompt()
        for plang, text in self._builtin.items():
            P.save_prompt(P.BUILTIN, plang, text)
        P.save_custom(self._custom)
        c.vocabulary = self.vocab.toPlainText().strip()
        if c.llm.prompt != P.BUILTIN and not any(d["id"] == c.llm.prompt for d in self._custom):
            c.llm.prompt = P.BUILTIN
        c.save()
        return old != self._stt_key()

    def _stt_key(self) -> tuple:
        """Everything that requires reloading the speech engine."""
        c = self.cfg
        return (bool(c.vocabulary.strip()), c.stt.backend, c.stt.device, c.stt.model_path, c.stt.remote_url, c.stt.model_id, c.models_dir,
                c.stt.remote_provider, c.stt.remote_model, c.stt.remote_api_key, c.stt.fallback_local,
                c.stt.language)
