import threading
import time

from protocol.protocol import error, ok


class PingHandler:
    CLEANUP_INTERVAL = 60

    def __init__(self, config):
        self.config = config
        self.state = {}
        self.lock = threading.Lock()
        self.last_cleanup = 0.0

    def build_response(self, client_ip=None):
        cfg = self.config
        now = time.time()
        response = ok(timestamp=now)

        if not (cfg.ping_rate_limit_enabled and client_ip):
            return response

        with self.lock:
            entry = self.state.get(client_ip)
            if entry is None:
                entry = {"times": [], "last": 0.0}
                self.state[client_ip] = entry

            if cfg.ping_min_interval > 0 and (now - entry["last"]) < cfg.ping_min_interval:
                wait = cfg.ping_min_interval - (now - entry["last"])
                return error("Слишком частые пинги", retry_after=max(1, int(wait) + 1))

            entry["times"] = [t for t in entry["times"] if now - t <= cfg.ping_rate_limit_window]
            if len(entry["times"]) >= cfg.ping_rate_limit_max:
                retry = int(cfg.ping_rate_limit_window - (now - entry["times"][0])) + 1
                return error("Превышен лимит пингов", retry_after=max(1, retry))

            entry["times"].append(now)
            entry["last"] = now
            self._cleanup(now)

        return response

    def _cleanup(self, now):
        if now - self.last_cleanup < self.CLEANUP_INTERVAL:
            return
        self.last_cleanup = now
        max_idle = max(60.0, self.config.ping_rate_limit_window * 3)
        stale = []
        for ip, entry in self.state.items():
            last_activity = entry["times"][-1] if entry["times"] else entry["last"]
            if now - last_activity > max_idle:
                stale.append(ip)
        for ip in stale:
            del self.state[ip]
