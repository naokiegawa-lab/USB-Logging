from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal


@dataclass
class DeviceInfo:
    """スキャン結果を格納するデータクラス"""
    device_type: str          # "serial" | "hid"
    display_name: str         # UI に表示する文字列
    port_or_path: str         # COM ポート名 or HID デバイスパス
    vid: Optional[int] = None         # Vendor ID (HID のみ)
    pid: Optional[int] = None         # Product ID (HID のみ)
    baud_rate: Optional[int] = None   # ボーレート (Serial のみ)
    extra: dict = field(default_factory=dict)

    def __str__(self) -> str:
        return self.display_name


class DataReceivedSignalEmitter(QObject):
    """スレッド間通信用シグナルホルダー。
    QObject は ABC と多重継承できないため別クラスに分離する。"""

    data_received = pyqtSignal(bytes)   # 生バイト列
    error_occurred = pyqtSignal(str)    # エラーメッセージ
    connected = pyqtSignal()
    disconnected = pyqtSignal()


class BaseDevice(ABC):
    """全デバイス種別の抽象基底クラス"""

    def __init__(self) -> None:
        self.signals = DataReceivedSignalEmitter()
        self._running = False

    @abstractmethod
    def connect(self, device_info: DeviceInfo) -> None:
        """デバイスへ接続。失敗時は例外を送出する。"""
        ...

    @abstractmethod
    def disconnect(self) -> None:
        """デバイスを切断し、受信ループを停止する。"""
        ...

    @abstractmethod
    def read_loop(self) -> None:
        """QThread から呼ばれるブロッキング受信ループ。"""
        ...

    @staticmethod
    @abstractmethod
    def scan() -> list[DeviceInfo]:
        """利用可能なデバイスの一覧を返す。"""
        ...

    @property
    def is_running(self) -> bool:
        return self._running
