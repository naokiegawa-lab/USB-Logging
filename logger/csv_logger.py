from __future__ import annotations

import csv
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional


class CsvLogger:
    """スレッドセーフな CSV ロガー。

    使い方:
        logger = CsvLogger()
        path = logger.open(Path("C:/logs"))
        logger.write("14:23:01.123", b"Hello\\r\\n")
        logger.close()
    """

    HEADER = ["timestamp", "hex", "utf8_text"]
    FLUSH_EVERY_ROWS = 200

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._file = None
        self._writer = None
        self._filepath: Optional[Path] = None
        self._rows_since_flush = 0

    def open(self, save_dir: Path) -> Path:
        """ログファイルを開く。ファイル名にタイムスタンプを付与する。

        Args:
            save_dir: 保存先ディレクトリ

        Returns:
            生成したファイルの絶対パス
        """
        save_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._filepath = save_dir / f"usb_log_{timestamp}.csv"

        with self._lock:
            self._file = open(self._filepath, "w", newline="", encoding="utf-8")
            self._writer = csv.writer(self._file)
            self._writer.writerow(self.HEADER)
            self._file.flush()
            self._rows_since_flush = 0

        return self._filepath

    def write(self, timestamp: str, raw_bytes: bytes) -> None:
        """1 行分のデータを CSV に書き込む。

        Args:
            timestamp: タイムスタンプ文字列 (例: "14:23:01.123")
            raw_bytes: 受信した生バイト列
        """
        hex_str = raw_bytes.hex(" ").upper()
        utf8_str = raw_bytes.decode("utf-8", errors="replace")

        with self._lock:
            if self._writer is None:
                return
            self._writer.writerow([timestamp, hex_str, utf8_str])
            self._rows_since_flush += 1
            if self._rows_since_flush >= self.FLUSH_EVERY_ROWS:
                self._file.flush()
                self._rows_since_flush = 0

    def flush(self) -> None:
        """バッファ済みデータをディスクへフラッシュする。"""
        with self._lock:
            if self._file is None:
                return
            self._file.flush()
            self._rows_since_flush = 0

    def close(self) -> None:
        """ログファイルを閉じる。"""
        with self._lock:
            if self._file is not None:
                self._file.close()
                self._file = None
                self._writer = None

    @property
    def filepath(self) -> Optional[Path]:
        """現在のログファイルパス。未オープン時は None。"""
        return self._filepath

    @property
    def is_open(self) -> bool:
        return self._file is not None
