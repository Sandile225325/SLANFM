import threading
import time


class PingMonitor:
    BACKOFF_MAX = 300.0

    def __init__(self, config, get_client, socket_lock, is_connected, on_result):
        self.apply_config(config)

        self.get_client = get_client
        self.socket_lock = socket_lock
        self.is_connected = is_connected
        self.on_result = on_result

        self.suspended = False
        self.backoff = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def apply_config(self, config):
        cfg = config.get("ping_config")
        enabled = bool(cfg.get("ping_enabled", True))
        try:
            interval = max(1.0, float(cfg.get("ping_interval", 5.0)))
        except (TypeError, ValueError):
            interval = 5.0
        if not config.get("status_bar_config", "show_rtt", True):
            enabled = False
        self.interval = interval
        self.enabled = enabled

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def reset_backoff(self):
        self.backoff = 0.0

    def handle_result(self, result):
        if result.get("error"):
            try:
                retry = float(result.get("retry_after") or 0)
            except (TypeError, ValueError):
                retry = 0.0
            self.backoff = min(max(retry, self.interval), self.BACKOFF_MAX) if retry > 0 else 0.0
            return "ошибка"

        self.backoff = 0.0
        rtt_ms = result["rtt"] * 1000.0
        return f"{rtt_ms:.0f} мс"

    def _ping_once(self):
        if not (self.enabled and self.is_connected() and not self.suspended):
            return None
        if not self.socket_lock.acquire(blocking=False):
            return None
        try:
            client = self.get_client()
            if client and self.is_connected():
                return client.ping()
        except Exception:
            return {"error": "Ошибка пинга"}
        finally:
            self.socket_lock.release()
        return None

    def _loop(self):
        while not self._stop.is_set():
            try:
                result = self._ping_once()
            except Exception:
                result = {"error": "Ошибка пинга"}

            if result is not None and not self.suspended:
                self.on_result(self.handle_result(result))

            started = time.time()
            while time.time() < started + max(self.interval, self.backoff):
                if self._stop.is_set():
                    return
                time.sleep(0.1)
