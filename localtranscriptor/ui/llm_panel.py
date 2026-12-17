"""LLM picker: backend / provider / model, filled from what is actually installed."""
from __future__ import annotations

import threading

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QToolButton

from ..i18n import tr as _
from ..llm import prompts as P
from ..llm.backends import AUTO_ORDER, agent_warning, backend_label, detect as detect_llm, get_backend, \
    resolve_backend


class LLMPanel(QGroupBox):
    """Backend / provider / model pickers, filled from what is actually installed."""

    _detected = Signal(dict)
    _providers = Signal(str, list)
    _models = Signal(str, str, list)

    def __init__(self, cfg, parent=None):
        super().__init__(_("Summary with LLM"), parent)
        self.cfg = cfg
        self.statuses: dict = {}
        self._loading = False
        form = QFormLayout(self)
        brow = QHBoxLayout()
        self.cb_backend = QComboBox()
        self.btn_detect = QToolButton(text="⟳")
        self.btn_detect.setToolTip(_("Detect installed LLMs again"))
        brow.addWidget(self.cb_backend, 1)
        brow.addWidget(self.btn_detect)
        self.cb_provider = QComboBox()
        mrow = QHBoxLayout()
        self.cb_model = QComboBox()
        self.cb_model.setEditable(True)
        self.cb_model.setMinimumWidth(220)
        self.cb_model.lineEdit().setPlaceholderText(_("backend default"))
        self.btn_models = QToolButton(text="⟳")
        self.btn_models.setToolTip(_("List the provider's models again"))
        mrow.addWidget(self.cb_model, 1)
        mrow.addWidget(self.btn_models)
        self.cb_prompt = QComboBox()
        self.cb_prompt.setToolTip(_("What the LLM does with the transcript. Edit or add prompts in "
                                    "Preferences → Prompts."))
        self.chk_auto = QCheckBox(_("Summarize automatically when the meeting ends"))
        self.chk_auto.setChecked(cfg.llm.auto_summary)
        self.lbl_info = QLabel()
        self.lbl_info.setStyleSheet("color:palette(mid);")
        self.lbl_info.setWordWrap(True)
        form.addRow(_("Run with"), brow)
        form.addRow(_("Provider"), self.cb_provider)
        form.addRow(_("Model"), mrow)
        form.addRow(_("Prompt"), self.cb_prompt)
        form.addRow(self.lbl_info)
        self.lbl_agent = QLabel()  # agent with file access: shown only for those backends
        self.lbl_agent.setStyleSheet("color:#b26a00;")
        self.lbl_agent.setWordWrap(True)
        self.lbl_agent.hide()
        form.addRow(self.lbl_agent)
        form.addRow(self.chk_auto)

        self._detected.connect(self._on_detected)
        self._providers.connect(self._on_providers)
        self._models.connect(self._on_models)
        self.btn_detect.clicked.connect(self.detect)
        self.btn_models.clicked.connect(self._load_models)
        self.cb_backend.currentIndexChanged.connect(self._on_backend)
        self.cb_provider.currentIndexChanged.connect(self._on_provider)
        self.cb_model.currentTextChanged.connect(self.save)
        self.chk_auto.toggled.connect(self.save)
        self.cb_prompt.currentIndexChanged.connect(self.save)
        self.reload_prompts()
        self._fill_backends()
        self.detect()

    def reload_prompts(self) -> None:
        """Fill the prompt list (call again after Preferences changed the prompts)."""
        self._loading = True
        self.cb_prompt.clear()
        for info in P.list_prompts():
            self.cb_prompt.addItem(info.name, info.id)
        self.cb_prompt.setCurrentIndex(max(0, self.cb_prompt.findData(self.cfg.llm.prompt)))
        self._loading = False

    # ---------------------------------------------------------- detection (background)
    def detect(self) -> None:
        self.lbl_info.setText(_("Detecting installed LLMs…"))
        threading.Thread(target=lambda: self._detected.emit(detect_llm(self.cfg.llm)), daemon=True).start()

    def _fill_backends(self) -> None:
        self._loading = True
        self.cb_backend.clear()
        auto = resolve_backend(self.cfg.llm, self.statuses) if self.statuses else ""
        self.cb_backend.addItem(_("Automatic") + (f" → {backend_label(auto)}" if auto else ""), "auto")
        for bid in AUTO_ORDER:
            st = self.statuses.get(bid)
            label = backend_label(bid)
            if st is not None and not st.available:
                label += "  — " + st.detail
            self.cb_backend.addItem(label, bid)
            if st is not None and not st.available:
                self.cb_backend.model().item(self.cb_backend.count() - 1).setEnabled(bid == self.cfg.llm.backend)
        self.cb_backend.setCurrentIndex(max(0, self.cb_backend.findData(self.cfg.llm.backend)))
        self._loading = False

    def _on_detected(self, statuses: dict) -> None:
        self.statuses = statuses
        self._fill_backends()
        self._on_backend(initial=True)

    def effective_backend(self) -> str:
        bid = self.cb_backend.currentData() or "auto"
        if bid == "auto":
            return resolve_backend(self.cfg.llm, self.statuses) if self.statuses else ""
        return bid

    def _on_backend(self, *_args, initial: bool = False) -> None:
        if self._loading:
            return
        bid = self.effective_backend()
        st = self.statuses.get(bid)
        self.lbl_info.setText(f"{backend_label(bid)}: {st.detail}" if st else
                              (_("No LLM found") if self.statuses else _("Detecting installed LLMs…")))
        if not initial:
            self.cfg.llm.backend = self.cb_backend.currentData() or "auto"
            self.cfg.llm.provider, self.cfg.llm.model = "", ""
            self.cfg.save()
        self._update_agent_warning()
        if not bid:
            self.cb_provider.clear()
            return
        threading.Thread(target=lambda: self._providers.emit(
            bid, get_backend(bid, self.cfg.llm).providers()), daemon=True).start()

    def _on_providers(self, bid: str, providers: list) -> None:
        if bid != self.effective_backend():
            return
        self._loading = True
        self.cb_provider.clear()
        for p in providers:
            self.cb_provider.addItem(p.display_name + (f"  [{p.name}]" if p.name and p.name != p.display_name else ""),
                                     p.name)
        want = self.cfg.llm.provider
        idx = self.cb_provider.findData(want)
        if idx < 0 and want and bid == "goose":  # provider typed by hand in Goose
            self.cb_provider.addItem(want, want)
            idx = self.cb_provider.count() - 1
        self.cb_provider.setCurrentIndex(max(0, idx))
        self._loading = False
        self._update_agent_warning()
        self._load_models()

    def _update_agent_warning(self) -> None:
        text = agent_warning(self.effective_backend(), self.cb_provider.currentData() or "")
        self.lbl_agent.setText(("⚠ " + text) if text else "")
        self.lbl_agent.setVisible(bool(text))

    def _on_provider(self) -> None:
        if self._loading:
            return
        self._update_agent_warning()
        self.cfg.llm.provider = self.cb_provider.currentData() or ""
        self.cfg.llm.model = ""
        self.cfg.save()
        self._load_models()

    def _load_models(self) -> None:
        bid, prov = self.effective_backend(), self.cb_provider.currentData() or ""
        if not bid:
            return

        def work():
            b = get_backend(bid, self.cfg.llm)
            models = b.models(prov)
            default = b.default_model(prov)
            if default and default not in models:
                models.insert(0, default)
            self._models.emit(bid, prov, models)

        threading.Thread(target=work, daemon=True).start()

    def _on_models(self, bid: str, prov: str, models: list) -> None:
        if bid != self.effective_backend() or prov != (self.cb_provider.currentData() or ""):
            return
        self._loading = True
        want = self.cfg.llm.model
        self.cb_model.clear()
        self.cb_model.addItems(models)
        if want:
            self.cb_model.setCurrentText(want)
        elif bid == "goose" or bid == "command":
            self.cb_model.setCurrentText("")  # let the tool use its configured model
        elif models:
            self.cb_model.setCurrentIndex(0)
        self._loading = False
        self.save()

    def save(self) -> None:
        if self._loading:
            return
        l = self.cfg.llm
        l.backend = self.cb_backend.currentData() or "auto"
        l.provider = self.cb_provider.currentData() or ""
        l.model = self.cb_model.currentText().strip()
        l.auto_summary = self.chk_auto.isChecked()
        l.prompt = self.cb_prompt.currentData() or P.BUILTIN
        self.cfg.save()
