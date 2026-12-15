import hmac
import math
import threading
import time
from dataclasses import dataclass, field


@dataclass
class Attempt:
    allowed: bool = True
    authenticated: bool = False
    retry_after: int = 0
    lockout: int = 0
    attempts_left: int = 0
    lockout_messages: list = field(default_factory=list)


class AuthSessionCounter:
    """Limits sessions that have not completed authentication yet."""

    def __init__(self, config):
        self.config = config
        self.count = 0
        self.lock = threading.Lock()

    def try_acquire(self):
        with self.lock:
            if self.count >= self.config.max_pending_sessions:
                return False
            self.count += 1
            return True

    def release(self):
        with self.lock:
            self.count -= 1


class AuthRateLimiter:
    CLEANUP_INTERVAL = 60

    def __init__(self, config):
        self.config = config
        self.state = {}
        self.global_failures = []
        self.global_locked_until = 0.0
        self.last_cleanup = 0.0
        self.lock = threading.Lock()

    def verify(self, ip, token):
        """Reserve both budgets and finalize the comparison in the same critical section."""
        cfg = self.config
        if not cfg.auth_rate_limit_enabled:
            return Attempt(authenticated=token_matches(token, cfg.auth_token))
        with self.lock:
            now = time.monotonic()
            self._cleanup(now)
            remaining = self._remaining_lock(ip, now)
            if remaining:
                return Attempt(allowed=False, retry_after=remaining)

            e = self.state.get(ip)
            if e is None:
                e = {"failures": [], "locked_until": 0.0}
                self.state[ip] = e

            e["failures"] = [t for t in e["failures"] if now - t <= cfg.auth_window]
            e["failures"].append(now)
            self.global_failures = [t for t in self.global_failures if now - t <= cfg.auth_global_window]
            self.global_failures.append(now)

            if token_matches(token, cfg.auth_token):
                del self.state[ip]
                self.global_failures.pop()
                return Attempt(authenticated=True)

            attempt = Attempt(attempts_left=max(0, cfg.auth_max_attempts - len(e["failures"])))

            if len(e["failures"]) >= cfg.auth_max_attempts:
                e["locked_until"] = now + cfg.auth_lockout
                e["failures"].clear()
                attempt.lockout = cfg.auth_lockout
                attempt.lockout_messages.append(
                    f"IP {ip} заблокирован на {cfg.auth_lockout}с "
                    f"после {cfg.auth_max_attempts} попыток аутентификации"
                )

            if len(self.global_failures) >= cfg.auth_global_max_attempts:
                self.global_locked_until = now + cfg.auth_lockout
                self.global_failures = []
                attempt.lockout = cfg.auth_lockout
                attempt.lockout_messages.append(
                    f"Глобальная блокировка аутентификации на {cfg.auth_lockout}с "
                    f"({cfg.auth_global_max_attempts} попыток за {cfg.auth_global_window}с)"
                )

            return attempt

    def _remaining_lock(self, ip, now):
        e = self.state.get(ip)
        until = max(e["locked_until"] if e else 0, self.global_locked_until)
        return max(0, math.ceil(until - now))

    def _cleanup(self, now):
        if now - self.last_cleanup < self.CLEANUP_INTERVAL:
            return
        self.last_cleanup = now
        stale = []
        for ip, e in self.state.items():
            if e["locked_until"] > now:
                continue
            if e["failures"] and now - e["failures"][-1] <= self.config.auth_window:
                continue
            stale.append(ip)
        for ip in stale:
            del self.state[ip]


def token_matches(received, expected):
    if not isinstance(received, str):
        return False
    try:
        return hmac.compare_digest(received.encode("utf-8"), expected.encode("utf-8"))
    except UnicodeEncodeError:
        return False
