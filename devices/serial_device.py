from __future__ import annotations

import serial
import serial.tools.list_ports

from devices.base import BaseDevice, DeviceInfo


class SerialDevice(BaseDevice):
    """pyserial を使った COM ポートデバイス"""

    DEFAULT_BAUD_RATES = [
        1200, 2400, 4800, 9600, 19200, 38400, 57600,
        115200, 230400, 460800, 921600,
    ]
    READ_TIMEOUT = 0.1   # seconds — read() のブロッキング上限
    CHUNK_SIZE = 4096    # bytes

    def __init__(self) -> None:
        super().__init__()
        self._serial: serial.Serial | None = None

    @staticmethod
    def scan() -> list[DeviceInfo]:
        """接続中の COM ポートを列挙して返す。"""
        result: list[DeviceInfo] = []
        for port in serial.tools.list_ports.comports():
            name = f"{port.device}"
            if port.description and port.description != "n/a":
                name = f"{port.device} — {port.description}"
            result.append(
                DeviceInfo(
                    device_type="serial",
                    display_name=name,
                    port_or_path=port.device,
                )
            )
        return result

    def connect(self, device_info: DeviceInfo) -> None:
        """シリアルポートを開く。失敗時は例外を送出する。"""
        baud = device_info.baud_rate or 115200
        self._serial = serial.Serial(
            port=device_info.port_or_path,
            baudrate=baud,
            timeout=self.READ_TIMEOUT,
        )
        self._running = True
        self.signals.connected.emit()

    def disconnect(self) -> None:
        """受信ループを停止してポートを閉じる。"""
        self._running = False
        if self._serial and self._serial.is_open:
            self._serial.close()
        self._serial = None
        self.signals.disconnected.emit()

    def read_loop(self) -> None:
        """バックグラウンドスレッドで呼び出されるブロッキング受信ループ。"""
        try:
            while self._running:
                if self._serial is None or not self._serial.is_open:
                    break
                data = self._serial.read(self.CHUNK_SIZE)
                if data:
                    self.signals.data_received.emit(data)
        except Exception as e:
            self.signals.error_occurred.emit(str(e))
        finally:
            self._running = False
