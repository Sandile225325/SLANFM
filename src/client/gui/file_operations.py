import os
import threading
from tkinter import filedialog, messagebox

from protocol.protocol import Status
from protocol.filenames import is_valid_filename
from client.gui.disk import enough_disk_space


class FileOperations:
    def __init__(self, app):
        self.app = app

    def refresh(self, dont_reset_progress=False):
        app = self.app
        if not app.require_client() or app.warn_if_busy():
            return
        self._run(self._refresh_worker, dont_reset_progress)

    def upload(self):
        app = self.app
        if not app.require_client() or app.warn_if_busy():
            return

        filepath = filedialog.askopenfilename(title="Выберите файл для загрузки")
        if not filepath:
            return

        try:
            if os.path.getsize(filepath) > app.client.max_file_size:
                messagebox.showerror("Ошибка", "Файл слишком большой")
                return
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось проверить размер файла: {e}")
            return

        self._run(self._upload_worker, filepath)

    def download(self):
        app = self.app
        if not app.require_client() or app.warn_if_busy():
            return

        filename = app.file_list.selected_filename()
        if filename is None:
            messagebox.showwarning("Предупреждение", "Выберите файл для скачивания")
            return

        self._run(self._download_worker, filename)

    def delete(self):
        app = self.app
        if not app.require_client() or app.warn_if_busy():
            return

        filename = app.file_list.selected_filename()
        if filename is None:
            messagebox.showwarning("Предупреждение", "Выберите файл для удаления")
            return

        if not messagebox.askyesno("Подтверждение", f"Вы уверены, что хотите удалить файл '{filename}' с сервера?"):
            return

        self._run(self._delete_worker, filename)

    def _run(self, worker, *args):
        threading.Thread(target=self._guarded, args=(worker, args), daemon=True).start()

    def _guarded(self, worker, args):
        app = self.app
        app.operation_in_progress = True
        app.set_buttons_state("disabled")
        succeeded = False
        try:
            succeeded = bool(worker(*args))
        except Exception as e:
            app.progress.post(status=f"Ошибка: {e}")
            app.show_later(messagebox.showerror, "Ошибка", f"Ошибка: {e}")
        finally:
            # Обновляем список в этом же потоке, пока кнопки ещё заблокированы,
            # иначе после завершения операции кнопки мигают: вкл → выкл → вкл.
            try:
                if succeeded and worker != self._refresh_worker:
                    self._refresh_worker(True)
            except Exception as e:
                app.progress.post(status=f"Ошибка обновления списка: {e}")
            app.operation_in_progress = False
            app.set_buttons_state("normal")

    def _fetch_listing(self):
        app = self.app
        with app.socket_lock:
            return app.client.list_files()

    @staticmethod
    def _error_text(response):
        return response.get("message", "Неизвестная ошибка") if response else "Нет ответа от сервера"

    def _refresh_worker(self, dont_reset_progress):
        app = self.app
        app.progress.post(status="Получение списка файлов...")
        response = self._fetch_listing()

        if response and response.get("status") == Status.SUCCESS:
            app.root.after(0, lambda files=response.get("files", []): app.file_list.set_files(files))
            app.progress.post(status="Список файлов обновлен")
            app.file_list.reset_totals()
            if not dont_reset_progress:
                app.progress.reset(immediate=True)
            return True

        error_msg = self._error_text(response)
        app.progress.post(status=f"Ошибка: {error_msg}")
        app.show_later(messagebox.showerror, "Ошибка", f"Не удалось получить список файлов: {error_msg}")
        return False

    def _upload_worker(self, filepath):
        app = self.app
        filename = os.path.basename(filepath)

        app.progress.post(status="Проверка наличия файла на сервере...")
        response = self._fetch_listing()
        if not (response and response.get("status") == Status.SUCCESS):
            error_msg = self._error_text(response)
            app.progress.post(status=f"Ошибка получения списка файлов: {error_msg}")
            app.show_later(messagebox.showerror, "Ошибка", f"Не удалось проверить наличие файла: {error_msg}")
            return False

        if any(f["name"] == filename for f in response.get("files", [])):
            if not app.progress.ask_yes_no(
                "Файл существует",
                f'Файл "{filename}" уже существует на сервере.\nПерезаписать?'
            ):
                app.progress.post(status="Загрузка отменена")
                return False

        app.progress.post(status=f"Загрузка файла {filename}...", percent=0)

        def on_progress(percent):
            app.progress.post(status=f"Загрузка: {percent:.1f}%", percent=percent)

        with app.socket_lock:
            result = app.client.upload_file(filepath, on_progress)

        if result is True:
            app.progress.post(status="Файл успешно загружен", percent=100)
            app.show_later(messagebox.showinfo, "Успех", "Файл успешно загружен на сервер")
            return True

        app.progress.post(status=f"Ошибка: {result}")
        app.show_later(messagebox.showerror, "Ошибка", f"Не удалось загрузить файл:\n{result}")
        return False

    def _download_worker(self, filename):
        app = self.app
        if not is_valid_filename(filename):
            app.show_later(messagebox.showerror, "Ошибка", "Недопустимое имя файла")
            return False
        save_path = app.download_dir / filename

        file_info = app.file_list.find(filename)
        required_space = file_info["size"] if file_info else 0

        if required_space and not enough_disk_space(str(app.download_dir), required_space, app.root):
            app.progress.post(status="Недостаточно места на диске")
            app.show_later(messagebox.showerror, "Ошибка", "Недостаточно места для сохранения файла")
            return False

        if save_path.exists():
            if not app.progress.ask_yes_no(
                "Файл существует",
                f'У вас уже существует файл "{save_path}".\nПерезаписать?'
            ):
                app.progress.post(status="Скачивание отменено")
                return False

        app.progress.post(status=f"Скачивание файла {filename}...", percent=0)

        def on_progress(percent):
            app.progress.post(status=f"Скачивание: {percent:.1f}%", percent=percent)

        with app.socket_lock:
            result = app.client.download_file(filename, save_path, on_progress)

        if result is True:
            app.progress.post(status="Файл успешно скачан", percent=100)
            app.show_later(messagebox.showinfo, "Успех",
                           f"Файл {filename} успешно скачан в папку {app.download_dir}")
            return True

        app.progress.post(status=f"Ошибка: {result}")
        app.show_later(messagebox.showerror, "Ошибка", f"Не удалось скачать файл {filename}:\n{result}")
        return False

    def _delete_worker(self, filename):
        app = self.app
        app.progress.post(status=f"Удаление файла {filename}...")

        with app.socket_lock:
            result = app.client.delete_file(filename)

        if isinstance(result, str):
            message = "Удаление файлов запрещено настройками сервера" if result == "Недостаточно прав" else result
            app.progress.post(status=f"Ошибка: {message}")
            app.show_later(messagebox.showerror, "Ошибка", f"Ошибка удаления: {message}")
            return False

        app.progress.post(status="Файл успешно удален")
        app.show_later(messagebox.showinfo, "Успех", "Файл успешно удален с сервера")
        return True
