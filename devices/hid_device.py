from __future__ import annotations

from devices.base import BaseDevice, DeviceInfo

try:
    import hid as _hid
    HID_AVAILABLE = True
except ImportError:
    HID_AVAILABLE = False


class HidDevice(BaseDevice):
    """hidapi を使った HID デバイス。

    hidapi がインストールされていない場合は scan() が空リストを返し、
    connect() 呼び出し時に ImportError を送出する。
    """

    READ_TIMEOUT_MS = 100   # hid.read() のタイムアウト(ms)
    REPORT_SIZE = 64        # HID レポートサイズ(バイト)

    def __init__(self) -> None:
        super().__init__()
        self._device = None

    @staticmethod
    def scan() -> list[DeviceInfo]:
        """接続中の HID デバイスを列挙して返す。"""
        if not HID_AVAILABLE:
            return []

        result: list[DeviceInfo] = []
        seen: set[str] = set()

        for info in _hid.enumerate():
            path = info.get("path", b"")
            path_str = path.decode("utf-8", errors="replace") if isinstance(path, bytes) else str(path)

            # 重複除去
            if path_str in seen:
                continue
            seen.add(path_str)

            vid = info.get("vendor_id", 0)
            pid = info.get("product_id", 0)
            manufacturer = info.get("manufacturer_string", "") or ""
            product = info.get("product_string", "") or ""

            parts = [f"VID:{vid:04X} PID:{pid:04X}"]
            if manufacturer:
                parts.append(manufacturer)
            if product:
                parts.append(product)
            display_name = " — ".join(parts)

            result.append(
                DeviceInfo(
                    device_type="hid",
                    display_name=display_name,
                    port_or_path=path_str,
                    vid=vid,
                    pid=pid,
                )
            )

        return result

    def connect(self, device_info: DeviceInfo) -> None:
        """HID デバイスを開く。失敗時は例外を送出する。"""
        if not HID_AVAILABLE:
            raise ImportError(
                "hidapi がインストールされていません。\n"
                "pip install hidapi を実行してください。"
            )

        path = device_info.port_or_path
        self._device = _hid.device()
        self._device.open_path(
            path.encode("utf-8") if isinstance(path, str) else path
        )
        self._device.set_nonblocking(False)
        self._running = True
        self.signals.connected.emit()

    def disconnect(self) -> None:
        """受信ループを停止してデバイスを閉じる。"""
        self._running = False
        if self._device is not None:
            try:
                self._device.close()
            except Exception:
                pass
            self._device = None
        self.signals.disconnected.emit()

    def read_loop(self) -> None:
        """バックグラウンドスレッドで呼び出されるブロッキング受信ループ。"""
        try:
            while self._running:
                if self._device is None:
                    break
                data = self._device.read(self.REPORT_SIZE, timeout_ms=self.READ_TIMEOUT_MS)
                if data:
                    self.signals.data_received.emit(bytes(data))
        except Exception as e:
            self.signals.error_occurred.emit(str(e))
        finally:
            self._running = False
