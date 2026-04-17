from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QThread, QTimer, Qt, pyqtSlot
from PyQt6.QtGui import QFont, QColor
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QLabel, QLineEdit, QFileDialog, QGroupBox, QHeaderView,
    QStatusBar, QMessageBox, QSplitter, QSizePolicy,
)

from devices.base import BaseDevice, DeviceInfo
from devices.serial_device import SerialDevice
from devices.hid_device import HidDevice
from logger.csv_logger import CsvLogger


class DeviceWorker(QThread):
    """デバイスの受信ループを QThread で実行するワーカー。"""

    def __init__(self, device: BaseDevice) -> None:
        super().__init__()
        self._device = device

    def run(self) -> None:
        self._device.read_loop()


class MainWindow(QMainWindow):
    """USB データロガーのメインウィンドウ。"""

    MAX_TABLE_ROWS = 10_000   # メモリ保護のための最大表示行数
    UI_FLUSH_INTERVAL_MS = 50
    CSV_TIME_FLUSH_INTERVAL_MS = 500
    MONO_FONT = QFont("Consolas", 9)

    # デバイスタイプ定義: (表示名, クラス)
    DEVICE_TYPES = [
        ("Serial (COM)", SerialDevice),
        ("HID", HidDevice),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._device: BaseDevice | None = None
        self._worker: DeviceWorker | None = None
        self._logger = CsvLogger()
        self._total_bytes = 0
        self._current_device_info: DeviceInfo | None = None
        self._pending_rows: list[tuple[str, str, str]] = []

        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(self.UI_FLUSH_INTERVAL_MS)
        self._ui_timer.timeout.connect(self._flush_pending_rows)

        self._csv_flush_timer = QTimer(self)
        self._csv_flush_timer.setInterval(self.CSV_TIME_FLUSH_INTERVAL_MS)
        self._csv_flush_timer.timeout.connect(self._logger.flush)

        self.setWindowTitle("USB データロガー")
        self.setMinimumSize(900, 600)
        self._setup_ui()

    # ------------------------------------------------------------------ #
    # UI 構築
    # ------------------------------------------------------------------ #

    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)

        layout.addWidget(self._create_device_group())
        layout.addWidget(self._create_log_group(), stretch=1)
        layout.addWidget(self._create_save_group())

        self.statusBar().showMessage("未接続")
        self._set_connected_state(False)

    def _create_device_group(self) -> QGroupBox:
        group = QGroupBox("デバイス設定")
        row = QHBoxLayout(group)

        # デバイスタイプ
        row.addWidget(QLabel("タイプ:"))
        self._type_combo = QComboBox()
        for label, _ in self.DEVICE_TYPES:
            self._type_combo.addItem(label)
        self._type_combo.currentIndexChanged.connect(self._on_device_type_changed)
        row.addWidget(self._type_combo)

        # デバイス一覧
        row.addWidget(QLabel("デバイス:"))
        self._device_combo = QComboBox()
        self._device_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row.addWidget(self._device_combo, stretch=1)

        self._scan_btn = QPushButton("スキャン")
        self._scan_btn.clicked.connect(self._on_scan_clicked)
        row.addWidget(self._scan_btn)

        # ボーレート (Serial のみ表示)
        self._baud_label = QLabel("ボーレート:")
        row.addWidget(self._baud_label)
        self._baud_combo = QComboBox()
        for rate in SerialDevice.DEFAULT_BAUD_RATES:
            self._baud_combo.addItem(str(rate))
        self._baud_combo.setCurrentText("115200")
        row.addWidget(self._baud_combo)

        # 接続/切断
        self._connect_btn = QPushButton("接続")
        self._connect_btn.clicked.connect(self._on_connect_clicked)
        row.addWidget(self._connect_btn)

        self._disconnect_btn = QPushButton("切断")
        self._disconnect_btn.clicked.connect(self._on_disconnect_clicked)
        row.addWidget(self._disconnect_btn)

        return group

    def _create_log_group(self) -> QGroupBox:
        group = QGroupBox("受信ログ")
        layout = QVBoxLayout(group)

        # テーブル
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["タイムスタンプ", "HEX", "UTF-8"])
        self._table.setFont(self.MONO_FONT)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table.setAlternatingRowColors(True)
        layout.addWidget(self._table)

        # ツールバー行
        bar = QHBoxLayout()
        self._clear_btn = QPushButton("クリア")
        self._clear_btn.clicked.connect(self._on_clear_clicked)
        bar.addWidget(self._clear_btn)
        bar.addStretch()
        self._row_count_label = QLabel("行数: 0")
        bar.addWidget(self._row_count_label)
        layout.addLayout(bar)

        return group

    def _create_save_group(self) -> QGroupBox:
        group = QGroupBox("保存設定")
        row = QHBoxLayout(group)

        row.addWidget(QLabel("保存先:"))
        self._save_dir_edit = QLineEdit()
        default_dir = str(Path.home() / "usb_logs")
        self._save_dir_edit.setText(default_dir)
        self._save_dir_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row.addWidget(self._save_dir_edit, stretch=1)

        browse_btn = QPushButton("参照...")
        browse_btn.clicked.connect(self._on_browse_clicked)
        row.addWidget(browse_btn)

        row.addWidget(QLabel("CSVファイル:"))
        self._csv_file_label = QLabel("(接続後に自動生成)")
        self._csv_file_label.setFont(self.MONO_FONT)
        row.addWidget(self._csv_file_label)

        return group

    # ------------------------------------------------------------------ #
    # イベントハンドラ
    # ------------------------------------------------------------------ #

    def _on_device_type_changed(self, index: int) -> None:
        is_serial = (index == 0)
        self._baud_label.setVisible(is_serial)
        self._baud_combo.setVisible(is_serial)
        self._device_combo.clear()

    def _on_scan_clicked(self) -> None:
        idx = self._type_combo.currentIndex()
        _, device_class = self.DEVICE_TYPES[idx]
        try:
            devices = device_class.scan()
        except Exception as e:
            QMessageBox.warning(self, "スキャンエラー", str(e))
            return

        self._device_combo.clear()
        self._scan_results: list[DeviceInfo] = devices
        if devices:
            for d in devices:
                self._device_combo.addItem(d.display_name)
        else:
            self._device_combo.addItem("(デバイスが見つかりません)")

    def _on_connect_clicked(self) -> None:
        idx = self._type_combo.currentIndex()
        _, device_class = self.DEVICE_TYPES[idx]

        device_idx = self._device_combo.currentIndex()
        if not hasattr(self, "_scan_results") or not self._scan_results:
            QMessageBox.warning(self, "接続エラー", "先にスキャンを実行してください。")
            return
        if device_idx < 0 or device_idx >= len(self._scan_results):
            QMessageBox.warning(self, "接続エラー", "デバイスを選択してください。")
            return

        device_info = self._scan_results[device_idx]
        if device_info.device_type == "serial":
            device_info.baud_rate = int(self._baud_combo.currentText())

        # CSV ロガーを開く
        save_dir = Path(self._save_dir_edit.text().strip() or str(Path.home() / "usb_logs"))
        try:
            csv_path = self._logger.open(save_dir)
            self._csv_file_label.setText(csv_path.name)
        except Exception as e:
            QMessageBox.critical(self, "ロガーエラー", f"CSV を開けませんでした:\n{e}")
            return

        # デバイスに接続
        self._device = device_class()
        self._device.signals.data_received.connect(self._on_data_received)
        self._device.signals.error_occurred.connect(self._on_error_occurred)
        self._device.signals.disconnected.connect(self._on_device_disconnected)

        try:
            self._device.connect(device_info)
        except Exception as e:
            self._logger.close()
            self._device = None
            QMessageBox.critical(self, "接続エラー", str(e))
            return

        self._current_device_info = device_info
        self._total_bytes = 0

        # ワーカースレッド開始
        self._worker = DeviceWorker(self._device)
        self._worker.start()

        # UI / CSV flush タイマー開始
        self._ui_timer.start()
        self._csv_flush_timer.start()

        self._set_connected_state(True)
        self._update_status_bar()

    def _on_disconnect_clicked(self) -> None:
        self._do_disconnect()

    def _do_disconnect(self) -> None:
        # タイマー停止 + 残ペンディング行を反映
        self._ui_timer.stop()
        self._csv_flush_timer.stop()
        self._flush_pending_rows()

        if self._device is not None:
            self._device.disconnect()
        if self._worker is not None:
            self._worker.wait(2000)
            self._worker = None
        self._logger.flush()
        self._logger.close()
        self._device = None
        self._current_device_info = None
        self._set_connected_state(False)
        self.statusBar().showMessage("切断しました")

    def _on_browse_clicked(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, "保存先フォルダを選択", self._save_dir_edit.text()
        )
        if directory:
            self._save_dir_edit.setText(directory)

    def _on_clear_clicked(self) -> None:
        self._table.setRowCount(0)
        self._row_count_label.setText("行数: 0")

    # ------------------------------------------------------------------ #
    # シグナル受信スロット (メインスレッドで実行)
    # ------------------------------------------------------------------ #

    @pyqtSlot(bytes)
    def _on_data_received(self, data: bytes) -> None:
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        hex_str = data.hex(" ").upper()
        utf8_str = data.decode("utf-8", errors="replace")

        # UI 反映はタイマー側でバッチ処理。ここではキューに積むだけ。
        self._pending_rows.append((ts, hex_str, utf8_str))

        # CSV に書き込む (内部で FLUSH_EVERY_ROWS ごとにのみ flush)
        self._logger.write(ts, data)

        # 受信バイト数を累積
        self._total_bytes += len(data)

    def _flush_pending_rows(self) -> None:
        """蓄積された受信行をテーブルへ一括反映する。"""
        if not self._pending_rows:
            return

        rows = self._pending_rows
        self._pending_rows = []

        table = self._table
        start = table.rowCount()

        # MAX_TABLE_ROWS を超える分を先頭から間引く
        need_trim = start + len(rows) - self.MAX_TABLE_ROWS
        if need_trim > 0:
            for _ in range(need_trim):
                table.removeRow(0)
            start = table.rowCount()

        table.setUpdatesEnabled(False)
        try:
            table.setRowCount(start + len(rows))
            for i, (ts, hex_str, utf8_str) in enumerate(rows):
                ts_item = QTableWidgetItem(ts)
                ts_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                table.setItem(start + i, 0, ts_item)
                table.setItem(start + i, 1, QTableWidgetItem(hex_str))
                table.setItem(start + i, 2, QTableWidgetItem(utf8_str))
        finally:
            table.setUpdatesEnabled(True)

        table.scrollToBottom()
        self._row_count_label.setText(f"行数: {table.rowCount()}")
        self._update_status_bar()

    @pyqtSlot(str)
    def _on_error_occurred(self, message: str) -> None:
        QMessageBox.critical(self, "デバイスエラー", message)
        self._do_disconnect()

    @pyqtSlot()
    def _on_device_disconnected(self) -> None:
        pass  # _do_disconnect() 側で処理済み

    # ------------------------------------------------------------------ #
    # ユーティリティ
    # ------------------------------------------------------------------ #

    def _update_status_bar(self) -> None:
        if self._current_device_info is None:
            self.statusBar().showMessage("未接続")
            return

        info = self._current_device_info
        if info.device_type == "serial":
            conn_str = f"{info.port_or_path} @ {info.baud_rate} bps"
        else:
            conn_str = info.display_name

        size = self._total_bytes
        if size < 1024:
            size_str = f"{size} B"
        elif size < 1024 ** 2:
            size_str = f"{size / 1024:.1f} KB"
        else:
            size_str = f"{size / 1024 ** 2:.1f} MB"

        self.statusBar().showMessage(f"接続中  |  {conn_str}  |  受信: {size_str}")

    def _set_connected_state(self, connected: bool) -> None:
        self._connect_btn.setEnabled(not connected)
        self._disconnect_btn.setEnabled(connected)
        self._scan_btn.setEnabled(not connected)
        self._type_combo.setEnabled(not connected)
        self._device_combo.setEnabled(not connected)
        self._baud_combo.setEnabled(not connected)

    def closeEvent(self, event) -> None:
        self._do_disconnect()
        event.accept()
