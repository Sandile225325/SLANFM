import logging
import os
import threading

from protocol.filenames import is_valid_filename


class FileStorage:
    def __init__(self, config):
        self.config = config
        self.config.upload_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir.mkdir(exist_ok=True)
        self._lock = threading.Lock()

    @property
    def files_dir(self):
        return self.config.upload_dir

    @property
    def temp_dir(self):
        return self.config.temp_dir

    def path_for(self, filename):
        return self.files_dir / filename

    def is_safe_path(self, filename):
        if not is_valid_filename(filename):
            return False
        try:
            base_path = self.files_dir.resolve()
            requested_path = (base_path / filename).resolve()
            if requested_path == self.temp_dir.resolve() or requested_path.is_dir():
                return False
            return requested_path.parent == base_path
        except Exception:
            return False

    def _iter_files(self):
        for f in self.files_dir.iterdir():
            if f.is_file() and self.is_safe_path(f.name):
                yield f

    def list_files(self):
        files = []
        for f in self._iter_files():
            st = f.stat()
            files.append({"name": f.name, "size": st.st_size, "modified": st.st_mtime})
        return files

    def totals(self):
        total_files = 0
        total_size = 0
        for f in self._iter_files():
            total_files += 1
            total_size += f.stat().st_size
        return total_files, total_size

    def count_files(self):
        return sum(1 for _ in self._iter_files())

    def limit_reached(self, filename):
        if not self.config.max_files_quantity_enabled:
            return False
        if self.path_for(filename).exists():
            return False
        return self.count_files() >= self.config.max_files_quantity

    def save_file(self, tmp_path, filename):
        with self._lock:
            if self.limit_reached(filename):
                return False
            os.replace(tmp_path, self.path_for(filename))
            return True

    def cleanup_temp_dir(self):
        try:
            for f in self.temp_dir.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                        logging.info("Удалён устаревший временный файл %r", f.name)
                    except Exception as e:
                        logging.warning("Не удалось удалить %r: %r", f.name, e)
        except Exception:
            pass
