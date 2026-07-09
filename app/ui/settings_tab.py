"""Settings Tab – Tesseract/Poppler paths, folders, OCR settings, cache."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget, QFormLayout, QLineEdit, QPushButton, QHBoxLayout, QSpinBox,
    QFileDialog, QMessageBox, QLabel, QVBoxLayout, QComboBox, QCheckBox,
    QGroupBox,
)

from ..context import AppContext


class SettingsTab(QWidget):
    def __init__(self, ctx: AppContext, on_changed=None):
        super().__init__()
        self.ctx = ctx
        self.on_changed = on_changed
        self._build()

    # ── helpers ──────────────────────────────────────────────────────────────
    def _path_row(self, initial: str, pick_dir=False, file_filter="") -> tuple[QLineEdit, QHBoxLayout]:
        ed = QLineEdit(initial)
        btn = QPushButton("…")
        btn.setFixedWidth(36)

        def pick():
            if pick_dir:
                p = QFileDialog.getExistingDirectory(self, "เลือกโฟลเดอร์", ed.text())
            else:
                p, _ = QFileDialog.getOpenFileName(self, "เลือกไฟล์", ed.text(), file_filter)
            if p:
                ed.setText(p)

        btn.clicked.connect(pick)
        h = QHBoxLayout()
        h.addWidget(ed)
        h.addWidget(btn)
        return ed, h

    @staticmethod
    def _wrap(layout) -> QWidget:
        w = QWidget()
        w.setLayout(layout)
        return w

    # ── build UI ─────────────────────────────────────────────────────────────
    def _build(self):
        outer = QVBoxLayout(self)
        c = self.ctx.cfg

        # ── Path settings ────────────────────────────────────────────────────
        path_grp = QGroupBox("เส้นทางโปรแกรม (Paths)")
        pform = QFormLayout(path_grp)
        self.ed_tess, r1 = self._path_row(c["tesseract_path"] or "", file_filter="tesseract.exe (*.exe)")
        self.ed_popp, r2 = self._path_row(c["poppler_path"] or "", pick_dir=True)
        self.ed_root, r3 = self._path_row(c["root_folder"] or "", pick_dir=True)
        self.ed_wh, r4 = self._path_row(c["warehouse_file"] or "", file_filter="Excel (*.xlsx)")
        pform.addRow("Tesseract (tesseract.exe):", self._wrap(r1))
        pform.addRow("Poppler (โฟลเดอร์ bin):", self._wrap(r2))
        pform.addRow("โฟลเดอร์หลัก (ลูกค้าอยู่ข้างใน):", self._wrap(r3))
        pform.addRow("ไฟล์คลังสินค้า:", self._wrap(r4))
        outer.addWidget(path_grp)

        # ── OCR settings ─────────────────────────────────────────────────────
        ocr_grp = QGroupBox("การตั้งค่า OCR")
        oform = QFormLayout(ocr_grp)

        # OCR Engine
        self.cmb_engine = QComboBox()
        self.cmb_engine.addItems(["Auto", "PaddleOCR Local", "Tesseract"])
        self.cmb_engine.setCurrentText(str(c.get("ocr_engine", "Auto") or "Auto"))
        oform.addRow("OCR Engine:", self.cmb_engine)

        # OCR Mode
        self.cmb_ocr_mode = QComboBox()
        self.cmb_ocr_mode.addItems(["Fast", "Balanced", "Accurate"])
        self.cmb_ocr_mode.setCurrentText(str(c.get("ocr_mode", "Balanced") or "Balanced"))
        self.cmb_ocr_mode.setToolTip(
            "Fast: DPI 200, ไม่ใช้ Angle, กรอง auto\n"
            "Balanced: DPI 250, กรอง auto+colored lines (แนะนำ)\n"
            "Accurate: DPI 300, Angle correction, กรอง strong_contrast"
        )
        oform.addRow("OCR Mode:", self.cmb_ocr_mode)

        # DPI
        self.sp_dpi = QSpinBox()
        self.sp_dpi.setRange(150, 600)
        self.sp_dpi.setValue(int(c.get("dpi", 250) or 250))
        self.sp_dpi.setToolTip("ความละเอียดในการแปลง PDF เป็นภาพ (200/250/300 แนะนำ)")
        oform.addRow("DPI (override Mode):", self.sp_dpi)

        # Filter mode
        self.cmb_filter = QComboBox()
        filter_opts = [
            ("none", "ไม่ปรับภาพ"),
            ("auto", "อัตโนมัติ (แนะนำ)"),
            ("faded_document", "เอกสารจาง"),
            ("strong_contrast", "Contrast แรงมาก"),
            ("remove_colored_lines", "ลบเส้นสี"),
            ("numeric_focus", "เน้นตัวเลข"),
        ]
        for val, label in filter_opts:
            self.cmb_filter.addItem(label, val)
        saved_filter = str(c.get("ocr_filter_mode", "auto") or "auto")
        for i in range(self.cmb_filter.count()):
            if self.cmb_filter.itemData(i) == saved_filter:
                self.cmb_filter.setCurrentIndex(i)
                break
        oform.addRow("Filter mode:", self.cmb_filter)

        # Angle correction
        self.chk_angle = QCheckBox("เปิดใช้ Angle Correction (ช้าลง)")
        self.chk_angle.setChecked(bool(c.get("ocr_use_angle_cls", False)))
        oform.addRow("", self.chk_angle)

        # Remove colored lines
        self.chk_rm_lines = QCheckBox("ลบเส้นสีในเอกสาร (Remove Colored Lines)")
        self.chk_rm_lines.setChecked(bool(c.get("ocr_remove_colored_lines", True)))
        oform.addRow("", self.chk_rm_lines)

        outer.addWidget(ocr_grp)

        # ── Match settings ────────────────────────────────────────────────────
        match_grp = QGroupBox("การจับคู่สินค้า")
        mform = QFormLayout(match_grp)
        self.sp_fuzzy = QSpinBox()
        self.sp_fuzzy.setRange(50, 100)
        self.sp_fuzzy.setValue(int(c.get("fuzzy_threshold", 72) or 72))
        mform.addRow("เกณฑ์จับคู่ชื่อสินค้า (fuzzy %):", self.sp_fuzzy)
        outer.addWidget(match_grp)

        # ── Cache management ──────────────────────────────────────────────────
        cache_grp = QGroupBox("OCR Cache")
        cv = QVBoxLayout(cache_grp)
        row_cache = QHBoxLayout()
        self.lbl_cache_stat = QLabel("–")
        btn_clear_all = QPushButton("🗑 ล้าง Cache ทั้งหมด")
        btn_clear_all.clicked.connect(self._clear_all_cache)
        btn_refresh_stat = QPushButton("↻ สถานะ")
        btn_refresh_stat.clicked.connect(self._refresh_cache_stat)
        row_cache.addWidget(btn_clear_all)
        row_cache.addWidget(btn_refresh_stat)
        row_cache.addStretch()
        cv.addLayout(row_cache)
        cv.addWidget(self.lbl_cache_stat)
        outer.addWidget(cache_grp)
        self._refresh_cache_stat()

        # ── Action row ────────────────────────────────────────────────────────
        row = QHBoxLayout()
        b_save = QPushButton("💾 บันทึกการตั้งค่า")
        b_save.clicked.connect(self.save)
        b_test = QPushButton("ทดสอบ Tesseract")
        b_test.clicked.connect(self.test_tess)
        b_test_paddle = QPushButton("ทดสอบ PaddleOCR")
        b_test_paddle.clicked.connect(self.test_paddle)
        row.addWidget(b_save)
        row.addWidget(b_test)
        row.addWidget(b_test_paddle)
        row.addStretch()
        outer.addLayout(row)

        self.lbl = QLabel("")
        self.lbl.setWordWrap(True)
        outer.addWidget(self.lbl)
        outer.addStretch()

    # ── actions ──────────────────────────────────────────────────────────────
    def save(self):
        c = self.ctx.cfg
        c.set("tesseract_path", self.ed_tess.text().strip())
        c.set("poppler_path", self.ed_popp.text().strip())
        c.set("root_folder", self.ed_root.text().strip())
        c.set("warehouse_file", self.ed_wh.text().strip())
        c.set("dpi", self.sp_dpi.value())
        c.set("fuzzy_threshold", self.sp_fuzzy.value())
        c.set("ocr_engine", self.cmb_engine.currentText())
        c.set("ocr_mode", self.cmb_ocr_mode.currentText())
        c.set("ocr_filter_mode", self.cmb_filter.currentData())
        c.set("ocr_use_angle_cls", self.chk_angle.isChecked())
        c.set("ocr_remove_colored_lines", self.chk_rm_lines.isChecked())
        c.save()
        self.ctx.apply_tesseract()
        self.ctx.reload_warehouse()
        self.lbl.setText("✔ บันทึกการตั้งค่าแล้ว")
        if self.on_changed:
            self.on_changed()

    def test_tess(self):
        import shutil
        import subprocess
        path = self.ed_tess.text().strip()
        exe = path if shutil.which(path) or path.endswith(".exe") else "tesseract"
        try:
            out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15)
            self.lbl.setText("✔ " + (out.stdout or out.stderr).splitlines()[0])
        except Exception as e:
            QMessageBox.critical(self, "Tesseract", f"เรียกใช้ไม่สำเร็จ:\n{e}")

    def test_paddle(self):
        try:
            from ..paddle_ocr_engine import is_paddle_available
            if is_paddle_available():
                self.lbl.setText("✔ PaddleOCR พร้อมใช้งาน")
            else:
                self.lbl.setText("✘ PaddleOCR ไม่พร้อม – ตรวจสอบ paddlepaddle/paddleocr")
        except Exception as e:
            self.lbl.setText(f"✘ PaddleOCR error: {e}")

    def _clear_all_cache(self):
        try:
            from .. import ocr_cache
            n = ocr_cache.clear_all_cache()
            self.lbl.setText(f"✔ ล้าง OCR Cache แล้ว ({n} ไฟล์)")
            self._refresh_cache_stat()
        except Exception as e:
            QMessageBox.warning(self, "Cache", str(e))

    def _refresh_cache_stat(self):
        try:
            from .. import ocr_cache
            s = ocr_cache.stats()
            mb = s.get("size_bytes", 0) / (1024 * 1024)
            self.lbl_cache_stat.setText(
                f"Cache: {s.get('count', 0)} รายการ | {mb:.2f} MB | {s.get('dir', '')}"
            )
        except Exception:
            self.lbl_cache_stat.setText("–")


# === PHASE7 AUTO PATH PATCH ===
try:
    from ..auto_paths import (
        find_tesseract as _phase7_find_tesseract,
        find_poppler as _phase7_find_poppler,
        diagnostic as _phase7_diagnostic,
    )
    _phase7_original_build = SettingsTab._build

    def _phase7_auto_detect_paths(self):
        from pathlib import Path
        starts = []
        try:
            if self.ed_root.text().strip():
                starts.extend([self.ed_root.text().strip(), str(Path(self.ed_root.text().strip()).parent)])
        except Exception:
            pass
        tess = _phase7_find_tesseract(self.ed_tess.text().strip(), start_dirs=starts)
        popp = _phase7_find_poppler(self.ed_popp.text().strip(), start_dirs=starts)
        if tess:
            self.ed_tess.setText(tess)
        if popp:
            self.ed_popp.setText(popp)
        c = self.ctx.cfg
        if tess:
            c.set("tesseract_path", tess)
        if popp or not self.ed_popp.text().strip():
            c.set("poppler_path", popp)
        c.save()
        try:
            self.ctx.apply_tesseract()
        except Exception:
            pass
        self.lbl.setText(
            "✔ ค้นหา Path อัตโนมัติแล้ว\n"
            f"Tesseract: {tess or 'ไม่พบ'}\n"
            f"Poppler: {popp or 'พบใน PATH หรือไม่พบ'}"
        )
        if self.on_changed:
            self.on_changed()

    def _phase7_show_auto_diagnostic(self):
        try:
            msg = _phase7_diagnostic(
                self.ed_tess.text().strip(),
                self.ed_popp.text().strip(),
                [self.ed_root.text().strip()],
            )
            QMessageBox.information(self, "Auto Path Diagnostic", msg)
        except Exception as e:
            QMessageBox.warning(self, "Auto Path Diagnostic", str(e))

    def _phase7_build(self):
        _phase7_original_build(self)
        try:
            row = QHBoxLayout()
            b_auto = QPushButton("🔎 ค้นหา Path อัตโนมัติ")
            b_auto.clicked.connect(self.auto_detect_paths)
            b_diag = QPushButton("ตรวจ Path")
            b_diag.clicked.connect(self.show_auto_diagnostic)
            row.addWidget(b_auto)
            row.addWidget(b_diag)
            row.addStretch()
            self.layout().insertLayout(max(0, self.layout().count() - 2), row)
        except Exception:
            pass

    SettingsTab.auto_detect_paths = _phase7_auto_detect_paths
    SettingsTab.show_auto_diagnostic = _phase7_show_auto_diagnostic
    SettingsTab._build = _phase7_build
except Exception:
    pass
# === END PHASE7 AUTO PATH PATCH ===
