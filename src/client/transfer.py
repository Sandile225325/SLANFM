import os
import socket
import struct
import tempfile
from pathlib import Path

from protocol.filenames import is_valid_filename
from protocol.protocol import (
    HEADER_FORMAT,
    HEADER_SIZE,
    Command,
    InvalidChunk,
    Status,
    check_chunk_size,
    compute_hashes,
    send_chunk,
)
from client.connection import response_error


class FileTransfer:
    def __init__(self, client):
        self.client = client

    @property
    def conn(self):
        return self.client.conn

    def download(self, filename, save_path=None, progress_callback=None):
        client = self.client
        if not is_valid_filename(filename):
            return "Недопустимое имя файла"
        if not save_path:
            if client.download_dir is None:
                return "Не задана папка для скачивания"
            save_path = client.download_dir / filename

        save_path = Path(save_path)
        try:
            save_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return "Не удалось создать папку для сохранения файла"

        if not self.conn.send({"command": Command.DOWNLOAD, "filename": filename}):
            return "Соединение потеряно перед началом скачивания"

        response = self.conn.receive()
        err = response_error(response)
        if err:
            return err
        if response.get("status") != Status.SUCCESS:
            return response.get("message", "Неизвестная ошибка")

        file_size = response.get("size")
        if type(file_size) is not int or file_size < 0:
            self.conn.close()
            return "Сервер передал некорректные данные о размере файла"
        if file_size > client.max_file_size:
            self.conn.close()
            return "Файл слишком большой"
        server_md5 = response.get("md5", "")
        server_sha256 = response.get("sha256", "")

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(dir=save_path.parent, prefix=".",
                                             suffix=".slanfm.part", delete=False) as output:
                temp_path = Path(output.name)
                if not self.conn.send({"status": Status.READY}):
                    return "Соединение потеряно перед приёмом файла"
                self._receive_body(output, file_size, progress_callback)

            error = self._verify_hashes(temp_path, server_md5, server_sha256)
            if error:
                return error

            try:
                os.replace(temp_path, save_path)
            except OSError:
                return "Не удалось сохранить файл"

            if progress_callback:
                progress_callback(100)
            return True

        except InvalidChunk:
            self.conn.close()
            return "Файл повреждён при передаче. Попробуйте скачать его ещё раз"
        except socket.timeout:
            return "Таймаут при скачивании"
        except ConnectionError as e:
            return f"Ошибка скачивания: {e}"
        except Exception:
            self.conn.close()
            return "Ошибка скачивания"
        finally:
            if temp_path is not None:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    def upload(self, filepath, progress_callback=None):
        path = Path(filepath)
        if not path.exists():
            return "Файл не найден"
        if not is_valid_filename(path.name):
            return "Недопустимое имя файла"

        file_size = path.stat().st_size
        if file_size > self.client.max_file_size:
            return "Файл слишком большой"

        original_md5, original_sha256 = compute_hashes(path)

        if not self.conn.send({
            "command": Command.UPLOAD,
            "filename": path.name,
            "size": file_size,
            "md5": original_md5,
            "sha256": original_sha256,
        }):
            return "Соединение потеряно перед началом загрузки"

        response = self.conn.receive()
        err = response_error(response)
        if err:
            return err
        if response.get("status") != Status.READY:
            return response.get("message", "Неизвестная ошибка")

        err = self._send_body(path, file_size, progress_callback)
        if err:
            return err

        response = self.conn.receive()
        err = response_error(response)
        if err:
            return err
        if response.get("status") != Status.SUCCESS:
            return response.get("message", "Неизвестная ошибка")

        response_md5 = response.get("md5", "")
        response_sha256 = response.get("sha256", "")
        if response_md5 and response_md5 != original_md5:
            return "Файл повреждён при передаче. Попробуйте загрузить его ещё раз"
        if response_sha256 and response_sha256 != original_sha256:
            return "Файл повреждён при передаче. Попробуйте загрузить его ещё раз"

        if progress_callback:
            progress_callback(100)
        return True

    def _receive_body(self, output, file_size, progress_callback):
        received = 0
        while received < file_size:
            header = self.conn.receive_exact(HEADER_SIZE)
            chunk_size = struct.unpack(HEADER_FORMAT, header)[0]
            check_chunk_size(chunk_size, self.client.chunk_size, file_size - received)
            chunk = self.conn.receive_exact(chunk_size)
            output.write(chunk)
            received += len(chunk)
            if progress_callback:
                progress_callback((received / file_size) * 100)

    @staticmethod
    def _verify_hashes(path, server_md5, server_sha256):
        if not (server_md5 or server_sha256):
            return None
        md5, sha256 = compute_hashes(path)
        if server_md5 and md5 != server_md5:
            return "Файл повреждён при передаче. Попробуйте скачать его ещё раз"
        if server_sha256 and sha256 != server_sha256:
            return "Файл повреждён при передаче. Попробуйте скачать его ещё раз"
        return None

    def _send_body(self, path, file_size, progress_callback):
        uploaded = 0
        with open(path, "rb") as f:
            while True:
                chunk = f.read(self.client.chunk_size)
                if not chunk:
                    return None

                if not self.conn.socket:
                    return "Соединение потеряно при отправке файла"

                try:
                    send_chunk(self.conn.socket, chunk)
                except socket.timeout:
                    self.conn.close()
                    return "Таймаут при отправке файла"
                except ConnectionError as e:
                    self.conn.close()
                    return f"Соединение разорвано при отправке: {e}"
                except OSError as e:
                    self.conn.close()
                    return f"Ошибка сети при отправке: {e}"

                uploaded += len(chunk)
                if progress_callback and file_size > 0:
                    progress_callback((uploaded / file_size) * 100)
