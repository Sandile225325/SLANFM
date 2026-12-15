import logging
import math

MB = 1024 * 1024


class ProgressLogger:
    def __init__(self, config):
        self.config = config

    def read_size(self, total_size):
        cfg = self.config
        if total_size <= 0:
            return cfg.chunk_size
        if cfg.progress_log_unit == "percent":
            step = min(100.0, max(0.0001, float(cfg.progress_log_value)))
            num_steps = max(1, int(100.0 / step))
            target = math.ceil(total_size / num_steps)
            return max(1, min(cfg.chunk_size, target))
        target = int(max(1, cfg.progress_log_value) * MB)
        return min(cfg.chunk_size, target)

    def track(self, action, filename, total):
        return ProgressTracker(self.config, action, filename, total)


class ProgressTracker:
    def __init__(self, config, action, filename, total):
        self.action = action
        self.filename = filename
        self.total = total
        if config.progress_log_unit == "percent":
            self.unit = "percent"
            self.step = float(max(0.0001, config.progress_log_value))
        else:
            self.unit = "mb"
            self.step = int(max(1, config.progress_log_value) * MB)
        self.next = self.step

    def update(self, done):
        for threshold in self._crossed(done):
            self._log(threshold, done)

    def _crossed(self, done):
        if self.total <= 0:
            return []
        crossed = []
        if self.unit == "percent":
            percent = (done / self.total) * 100.0
            while percent + 1e-9 >= self.next:
                crossed.append(self.next)
                self.next += self.step
        else:
            while done >= self.next:
                crossed.append(self.next)
                self.next += self.step
        return crossed

    @staticmethod
    def _format(value):
        return f"{value:.6f}".rstrip("0").rstrip(".") or "0"

    def _log(self, threshold, done):
        if self.unit == "percent":
            label = f"{self._format(threshold)}%"
        else:
            label = f"{self._format(threshold / MB)} МБ"
        logging.info("%s %r: %s (%d/%d байт)", self.action, self.filename, label, done, self.total)
