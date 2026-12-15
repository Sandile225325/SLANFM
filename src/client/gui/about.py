from tkinter import messagebox

from client.gui.formatting import format_size, format_size_text, format_total_size


def show_about(version, download_dir, config, client, ip, port, total_number, total_size_mb):
    if client is not None:
        total_size, ts_unit = format_total_size(total_size_mb)
        max_file_size, mfs_unit = format_size(client.max_file_size)
        chunk_size, chs_unit = format_size(client.chunk_size)

        text = f"""
            SLANFM

            Версия: {version}

            Подключено к {ip}:{port}

            Количество файлов на сервере: {total_number}
            Общий размер файлов на сервере: {total_size} {ts_unit}

            Путь для сохранения файлов:
            {download_dir}

            Максимальный размер файла: {max_file_size} {mfs_unit}
            Размер чанка: {chunk_size} {chs_unit}
            Таймаут: {client.timeout} с
            """
    else:
        chunk_min, chunk_max = config.chunk_size_range()
        timeout_min, timeout_max = config.timeout_range()

        text = f"""
            SLANFM

            Версия: {version}

            Нет подключения к серверу

            Путь для сохранения файлов:
            • {download_dir}

            Разрешённый диапазон размера чанка:
            • Минимум: {format_size_text(chunk_min)}
            • Максимум: {format_size_text(chunk_max)}

            Разрешённый диапазон таймаута:
            • Минимум: {timeout_min} с
            • Максимум: {timeout_max} с
            """

    messagebox.showinfo("Информация", text)
