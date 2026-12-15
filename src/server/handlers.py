import logging
import os
import shutil
import socket
import ssl
import tempfile
from pathlib import Path

from protocol.protocol import (
    InvalidChunk,
    Status,
    check_chunk_size,
    compute_hashes,
    error,
    ok,
    ready,
    recv_chunk_size,
    recv_exact,
    recv_message,
    send_chunk,
    send_message,
)

NETWORK_ERRORS = (socket.timeout, ConnectionError, ssl.SSLError, InvalidChunk)


class CommandHandler:
    def __init__(self, config, storage, progress, ping_handler):
        self.config = config
        self.storage = storage
        self.progress = progress
        self.ping_handler = ping_handler

    def handle_list(self, sock):
        try:
            response = ok(files=self.storage.list_files())
        except Exception as e:
            logging.error(f"Ошибка получения списка файлов: {e}", exc_info=True)
            response = error("Внутренняя ошибка сервера")
        send_message(sock, response)

    def handle_info(self, sock):
        try:
            total_files, total_size = self.storage.totals()
            response = ok(info={"total_files": total_files, "total_size": total_size})
        except Exception as e:
            logging.error(f"Ошибка получения информации о файлах: {e}", exc_info=True)
            response = error("Внутренняя ошибка сервера")
        send_message(sock, response)

    def handle_ping(self, sock, client_ip):
        send_message(sock, self.ping_handler.build_response(client_ip))

    def handle_delete(self, sock, command):
        if not self.config.can_clients_delete_files:
            send_message(sock, error("Недостаточно прав"))
            return

        try:
            filename = command.get("filename")
            if not self.storage.is_safe_path(filename):
                response = error("Некорректное имя файла")
            else:
                filepath = self.storage.path_for(filename)
                if filepath.exists():
                    filepath.unlink()
                    logging.info("Файл %r удалён с сервера", filename)
                    response = ok(message="Файл удален")
                else:
                    response = error("Файл не найден")
        except Exception as e:
            logging.error(f"Ошибка удаления файла: {e}", exc_info=True)
            response = error("Внутренняя ошибка сервера")

        send_message(sock, response)

    def handle_download(self, sock, command):
        filename = command.get("filename")
        try:
            if not filename or not self.storage.is_safe_path(filename):
                send_message(sock, error("Некорректное имя файла"))
                return
            filepath = self.storage.path_for(filename)
            if not filepath.exists():
                send_message(sock, error("Файл не найден"))
                return
            file_size = filepath.stat().st_size
            if file_size > self.config.max_file_size:
                send_message(sock, error("Файл слишком большой"))
                return
            file_md5, file_sha256 = compute_hashes(filepath)
        except Exception as e:
            logging.error(f"Ошибка подготовки отправки файла: {e}", exc_info=True)
            send_message(sock, error("Внутренняя ошибка сервера"))
            return

        send_message(sock, ok(size=file_size, filename=filename, md5=file_md5, sha256=file_sha256))

        response = recv_message(sock, max_size=self.config.max_json_size)
        if not response or response.get("status") != Status.READY:
            logging.error("Клиент не подтвердил готовность к приёму файла")
            raise ConnectionError("Клиент не готов к приёму файла")

        read_size = self.progress.read_size(file_size)
        tracker = self.progress.track("Отправка", filename, file_size)
        sent_total = 0
        with open(filepath, "rb") as f:
            while True:
                chunk = f.read(read_size)
                if not chunk:
                    break
                send_chunk(sock, chunk)
                sent_total += len(chunk)
                tracker.update(sent_total)

        logging.info("Файл %r отправлен клиенту (%d байт)", filename, file_size)

    def handle_upload(self, sock, command):
        params, rejection = self._validate_upload(command)
        if rejection:
            send_message(sock, rejection)
            return
        filename, file_size = params
        expected_md5 = command.get("md5")
        expected_sha256 = command.get("sha256")

        try:
            tmp_fd, tmp_path_str = tempfile.mkstemp(suffix=".slanfm.part", dir=self.storage.temp_dir)
        except OSError as e:
            logging.error("Не удалось создать временный файл: %r", e)
            send_message(sock, error("Не удалось подготовить файл для записи"))
            return
        os.close(tmp_fd)
        tmp_path = Path(tmp_path_str)

        try:
            send_message(sock, ready())
            self._receive_body(sock, tmp_path, filename, file_size)

            computed_md5, computed_sha256 = compute_hashes(tmp_path)

            if expected_md5 and computed_md5 != expected_md5:
                send_message(sock, error("Файл повреждён при передаче. Попробуйте загрузить его ещё раз"))
                logging.error("MD5 не совпадает для %r", filename)
                return

            if expected_sha256 and computed_sha256 != expected_sha256:
                send_message(sock, error("Файл повреждён при передаче. Попробуйте загрузить его ещё раз"))
                logging.error("SHA-256 не совпадает для %r", filename)
                return

            try:
                stored = self.storage.save_file(tmp_path, filename)
            except OSError as e:
                send_message(sock, error("Не удалось сохранить файл"))
                logging.error("Не удалось сохранить %r: %r", filename, e)
                return

            if not stored:
                send_message(sock, self._file_limit_error())
                logging.warning(
                    "Загрузка %r отклонена: достигнут лимит количества файлов (%d)",
                    filename, self.config.max_files_quantity,
                )
                return

            send_message(sock, ok(message="Файл загружен", md5=computed_md5, sha256=computed_sha256))
            logging.info("Файл %r успешно загружен на сервер (%d байт)", filename, file_size)

        except NETWORK_ERRORS:
            logging.error("Сетевая ошибка/ошибка протокола при приёме %r", filename)
            raise
        finally:
            if tmp_path.exists():
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _validate_upload(self, command):
        try:
            filename = command.get("filename")
            if not filename or not self.storage.is_safe_path(filename):
                return None, error("Некорректное имя файла")

            file_size = command.get("size")
            if type(file_size) is not int or file_size < 0:
                return None, error("Некорректный размер файла")
            if file_size > self.config.max_file_size:
                return None, error("Файл слишком большой")

            if self.storage.limit_reached(filename):
                return None, error("Достигнут лимит количества файлов на сервере")

            try:
                usage = shutil.disk_usage(self.storage.files_dir)
                if usage.free < file_size * 1.1:
                    return None, error("На сервере недостаточно свободного места")
            except OSError:
                pass

            return (filename, file_size), None
        except Exception as e:
            logging.error(f"Ошибка валидации загрузки: {e}", exc_info=True)
            return None, error("Внутренняя ошибка сервера")

    def _receive_body(self, sock, tmp_path, filename, file_size):
        received = 0
        tracker = self.progress.track("Приём", filename, file_size)
        piece_limit = self.progress.read_size(file_size)

        with open(tmp_path, "wb") as f:
            while received < file_size:
                chunk_size = recv_chunk_size(sock)
                check_chunk_size(chunk_size, self.config.chunk_size, file_size - received)

                left = chunk_size
                while left > 0:
                    piece = recv_exact(sock, min(piece_limit, left))
                    f.write(piece)
                    received += len(piece)
                    left -= len(piece)
                    tracker.update(received)
