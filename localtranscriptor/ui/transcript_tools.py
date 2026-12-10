"""Transcript tools: rename participants, find and replace."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QToolButton,
    QWidget,
)

from ..i18n import tr as _
from ..transcript import Transcript


class SpeakersDialog(QDialog):
    """One field per participant of the transcript; returns {old: new} for the changed ones."""

    def __init__(self, tr: Transcript, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Participants"))
        self.setMinimumWidth(420)
        f = QFormLayout(self)
        hint = QLabel(_("Type the real name of each participant. While recording, later phrases of that "
                        "voice get the new name too."))
        hint.setWordWrap(True)
        f.addRow(hint)
        self.edits: dict[str, QLineEdit] = {}
        for spk in tr.speakers():
            n = sum(1 for s in tr.segments if s.speaker == spk)
            e = QLineEdit(spk)
            e.selectAll()
            self.edits[spk] = e
            f.addRow(_("{name} ({n} phrases)", name=spk, n=n), e)
        if not self.edits:
            f.addRow(QLabel(_("The transcript has no participants yet.")))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def mapping(self) -> dict[str, str]:
        return {old: e.text().strip() for old, e in self.edits.items() if e.text().strip() not in ("", old)}


class FindBar(QWidget):
    """Find (in the transcript view or the editor) and replace (in the editor)."""

    want_edit = Signal()  # replacing needs the editor
    message = Signal(str)

    def __init__(self, target, parent=None):
        super().__init__(parent)
        self._target = target  # callable -> QTextEdit | QPlainTextEdit currently shown
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText(_("Find"))
        self.find_edit.setClearButtonEnabled(True)
        self.repl_edit = QLineEdit()
        self.repl_edit.setPlaceholderText(_("Replace with"))
        # Compact toggles (like editors' Aa / ab buttons), so both text fields keep their room
        self.case = QToolButton(text="Aa", checkable=True, toolTip=_("Match case"))
        self.words = QToolButton(text="«ab»", checkable=True, toolTip=_("Whole words"))
        for e in (self.find_edit, self.repl_edit):
            e.setMinimumWidth(150)
        prev, nxt = QToolButton(text="▲"), QToolButton(text="▼")
        prev.setToolTip(_("Previous (Shift+Enter)"))
        nxt.setToolTip(_("Next (Enter)"))
        b_repl, b_all = QToolButton(text=_("Replace")), QToolButton(text=_("Replace all"))
        close = QToolButton(text="✕")
        for w in (self.find_edit, prev, nxt, self.repl_edit, b_repl, b_all, self.case, self.words, close):
            lay.addWidget(w, 2 if isinstance(w, QLineEdit) else 0)
        nxt.clicked.connect(lambda: self.find(True))
        prev.clicked.connect(lambda: self.find(False))
        self.find_edit.returnPressed.connect(lambda: self.find(True))
        b_repl.clicked.connect(self.replace_one)
        b_all.clicked.connect(self.replace_all)
        close.clicked.connect(self.hide)
        self.find_edit.textChanged.connect(lambda _t: self.find(True, from_start=True))

    def keyPressEvent(self, ev):  # noqa: N802 - Qt API
        if ev.key() == Qt.Key_Escape:
            self.hide()
        elif ev.key() in (Qt.Key_Return, Qt.Key_Enter) and ev.modifiers() & Qt.ShiftModifier:
            self.find(False)
        else:
            super().keyPressEvent(ev)

    def open(self, replace: bool = False) -> None:
        self.show()
        ed = self._target()
        sel = ed.textCursor().selectedText()
        if sel and " " not in sel:
            self.find_edit.setText(sel)
        (self.repl_edit if replace and self.find_edit.text() else self.find_edit).setFocus()
        self.find_edit.selectAll()

    def _flags(self, forward: bool = True):
        f = QTextDocument.FindFlag(0)
        if not forward:
            f |= QTextDocument.FindBackward
        if self.case.isChecked():
            f |= QTextDocument.FindCaseSensitively
        if self.words.isChecked():
            f |= QTextDocument.FindWholeWords
        return f

    def find(self, forward: bool = True, from_start: bool = False) -> bool:
        ed, text = self._target(), self.find_edit.text()
        if not text:
            return False
        if from_start:
            c = ed.textCursor()
            c.movePosition(QTextCursor.Start)
            ed.setTextCursor(c)
        if ed.find(text, self._flags(forward)):
            self.find_edit.setStyleSheet("")
            return True
        c = ed.textCursor()  # wrap around
        c.movePosition(QTextCursor.Start if forward else QTextCursor.End)
        ed.setTextCursor(c)
        found = ed.find(text, self._flags(forward))
        self.find_edit.setStyleSheet("" if found else "background:#fdd;")
        return found

    def _editor(self) -> QPlainTextEdit | None:
        ed = self._target()
        if isinstance(ed, QPlainTextEdit):
            return ed
        self.want_edit.emit()
        ed = self._target()
        return ed if isinstance(ed, QPlainTextEdit) else None

    def _matches(self, selected: str) -> bool:
        a, b = selected, self.find_edit.text()
        return a == b if self.case.isChecked() else a.lower() == b.lower()

    def replace_one(self) -> None:
        ed = self._editor()
        if not ed or not self.find_edit.text():
            return
        c = ed.textCursor()
        if c.hasSelection() and self._matches(c.selectedText()):
            c.insertText(self.repl_edit.text())
        self.find(True)

    def replace_all(self) -> None:
        ed = self._editor()
        text = self.find_edit.text()
        if not ed or not text:
            return
        n = 0
        doc = ed.document()
        edit = QTextCursor(doc)
        edit.beginEditBlock()  # one Ctrl+Z undoes them all
        pos = QTextCursor(doc)
        while True:
            found = doc.find(text, pos, self._flags(True))
            if found.isNull():
                break
            edit.setPosition(found.selectionStart())
            edit.setPosition(found.selectionEnd(), QTextCursor.KeepAnchor)
            edit.insertText(self.repl_edit.text())
            pos = QTextCursor(edit)  # continue after the replacement
            n += 1
        edit.endEditBlock()
        self.message.emit(_("{n} replacements", n=n))
