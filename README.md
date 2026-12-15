<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/branding/SLANFM-dark.png">
    <img src="./docs/assets/branding/SLANFM.png" alt="SLANFM">
  </picture>
</p>

<h3 align="center">Простое клиент-серверное приложение для передачи файлов.</h3>

<h4 align="center">

**Русский** | [English](./docs/translations/README-en.md)

</h4>

<p align="center">
  <a href="https://github.com/Sandile225325/SLANFM/actions/workflows/build-and-release.yml?query=branch%3Av2"><img src="https://img.shields.io/github/actions/workflow/status/Sandile225325/SLANFM/build-and-release.yml?branch=v2&style=flat-square&label=build" alt="Сборка"></a>
  <a href="https://github.com/Sandile225325/SLANFM/actions/workflows/tests.yml?query=branch%3Av2"><img src="https://img.shields.io/github/actions/workflow/status/Sandile225325/SLANFM/tests.yml?branch=v2&style=flat-square&label=tests" alt="Тесты"></a>
</p>

## Установка и запуск

1. Перейдите на [страницу релизов](https://github.com/Sandile225325/SLANFM/releases) и скачайте [последние версии архивов](https://github.com/Sandile225325/SLANFM/releases/latest):

   - `SLANFM-client-windows.zip`, `SLANFM-client-windows.rar` или `SLANFM-client-windows.tar.gz` – клиент;
   - `SLANFM-server-windows.zip`, `SLANFM-server-windows.rar` или `SLANFM-server-windows.tar.gz` – сервер.

2. Распакуйте каждый архив.

3. Запустите `SLANFM-server-windows.exe` для хостинга сервера.

4. Запустите `SLANFM-client-windows.exe` для использования клиента.

**ИЛИ**

1. Клонируйте репозиторий и перейдите в его корневую папку:

   ```
   git clone -b v2 https://github.com/Sandile225325/SLANFM.git
   cd SLANFM
   ```

2. Установите необходимые библиотеки:

   ```
   pip install -r requirements.txt
   ```

3. Запуск сервера:

   ```
   python src/run_server.py
   ```

4. Запуск клиента:
   ```
   python src/run_client.py
   ```

## Настройка

### Сервер

Конфигурация сервера хранится в файле **`config/server/server_config.json`** (в релизе — `server_config.json` рядом с `SLANFM-server-windows.exe`).

Параметры сгруппированы по разделам; в таблице указан полный путь в виде `раздел.параметр`.

| Параметр                                                    | Тип     | Описание                                                                                                                                                |
| ----------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `network_config.host`                                       | string  | IP-адрес для прослушивания (`0.0.0.0` — все интерфейсы)                                                                                                 |
| `network_config.port`                                       | number  | Порт, на котором работает сервер                                                                                                                        |
| `paths_config.upload_dir`                                   | string  | Путь для хранения файлов (может быть относительный или абсолютный)                                                                                      |
| `transfer_config.max_file_size`                             | number  | Максимальный размер файла при загрузке и скачивании в байтах                                                                                            |
| `transfer_config.chunk_size`                                | number  | Размер блока данных при передаче в байтах                                                                                                               |
| `transfer_config.timeout`                                   | number  | Таймаут сокета в секундах                                                                                                                               |
| `transfer_config.max_json_size`                             | number  | Максимальный размер JSON-команды в байтах                                                                                                               |
| `files_config.can_clients_delete_files`                     | boolean | Разрешать ли клиентам удаление файлов                                                                                                                   |
| `files_config.max_files_quantity_enabled`                   | boolean | Включать ли ограничение количества файлов на сервере                                                                                                    |
| `files_config.max_files_quantity`                           | number  | Максимальное количество файлов на сервере. Используется только при `files_config.max_files_quantity_enabled` = `true`                                   |
| `authentication_config.auth_token`                          | string  | Токен для аутентификации клиентов. Если пустая строка или только пробелы — аутентификация не требуется                                                  |
| `authentication_config.handshake_timeout`                   | number  | Общий таймаут на весь процесс подключения                                                                                                               |
| `authentication_config.max_pending_sessions`                | number  | Максимальное количество одновременных подключений, ещё не завершивших аутентификацию. Применяется, только если задан `authentication_config.auth_token` |
| `authentication_config.auth_rate_limit_enabled`             | boolean | Использовать ли защиту от брутфорса токена                                                                                                              |
| `authentication_config.auth_rate_limit_max_attempts`        | number  | Сколько неудачных попыток аутентификации с одного IP допускается за окно `authentication_config.auth_rate_limit_window` до блокировки                   |
| `authentication_config.auth_rate_limit_window`              | number  | Окно подсчёта неудачных попыток в секундах                                                                                                              |
| `authentication_config.auth_rate_limit_lockout`             | number  | Длительность блокировки IP в секундах после исчерпания попыток                                                                                          |
| `authentication_config.auth_rate_limit_failure_delay`       | number  | Задержка в секундах перед ответом на неверный токен                                                                                                     |
| `authentication_config.auth_rate_limit_global_max_attempts` | number  | Глобальный лимит неудачных попыток со всех IP за `authentication_config.auth_rate_limit_global_window`                                                  |
| `authentication_config.auth_rate_limit_global_window`       | number  | Окно глобального лимита в секундах                                                                                                                      |
| `tls_config.tls_enabled`                                    | boolean | Использовать ли шифрование TLS. Если `false`, параметры `tls_config.cert_file` и `tls_config.key_file` игнорируются                                     |
| `tls_config.cert_file`                                      | string  | Путь к файлу сертификата (необходим для работы TLS)                                                                                                     |
| `tls_config.key_file`                                       | string  | Путь к файлу приватного ключа (необходим для работы TLS)                                                                                                |
| `ping_config.ping_rate_limit_enabled`                       | boolean | Использовать ли защиту от частых ping-запросов                                                                                                          |
| `ping_config.ping_rate_limit_max`                           | number  | Сколько ping-запросов с одного IP допускается за окно `ping_config.ping_rate_limit_window`                                                              |
| `ping_config.ping_rate_limit_window`                        | number  | Окно подсчёта ping-запросов в секундах                                                                                                                  |
| `ping_config.ping_min_interval`                             | number  | Минимальный интервал между ping-запросами с одного IP в секундах                                                                                        |
| `progress_config.progress_log_unit`                         | string  | Единица логирования прогресса передачи. `percent` — в процентах, `mb` — в мегабайтах                                                                    |
| `progress_config.progress_log_value`                        | number  | Значение интервала для логирования прогресса в единицах `progress_config.progress_log_unit`                                                             |
| `clients_config.clients_limit_enabled`                      | boolean | Включать ли ограничение количества одновременных клиентов                                                                                               |
| `clients_config.clients_limit`                              | number  | Максимальное количество одновременных клиентов. Используется только при `clients_config.clients_limit_enabled` = `true`                                 |
| `versions_config.allowed_client_versions`                   | array   | Список версий клиента, которым разрешено подключаться. Пустой список отключает проверку версии                                                          |

### Клиент

Конфигурация клиента хранится в файле **`config/client/client_config.json`** (в релизе — `client_config.json` рядом с `SLANFM-client-windows.exe`).

Параметры сгруппированы по разделам; в таблице указан полный путь в виде `раздел.параметр`.

**Все параметры клиентской конфигурации можно редактировать через графический интерфейс в настройках приложения.**

| Параметр                            | Тип     | Описание                                                                                                                  |
| ----------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------- |
| `connect_config.default_port`       | string  | Порт по умолчанию. Используется, если в поле подключения указан только IP без `:порт`                                     |
| `connect_config.non-tls_timeout`    | number  | Таймаут подключения в секундах при работе без TLS                                                                         |
| `connect_config.tls_timeout`        | number  | Таймаут подключения в секундах при работе с TLS                                                                           |
| `values_config.chunk_size_range`    | array   | Допустимый диапазон размера чанка в байтах. Если сервер предлагает значения вне диапазона — клиент откажется подключаться |
| `values_config.timeout_range`       | array   | Допустимый диапазон таймаута в секундах. Если сервер предлагает значения вне диапазона — клиент откажется подключаться    |
| `input_save_config.ip`              | string  | Последний введённый IP-адрес                                                                                              |
| `input_save_config.port`            | string  | Последний введённый порт                                                                                                  |
| `authentication_config.token`       | string  | Токен для аутентификации при подключении. Можно оставить пустым для ручного ввода при подключении                         |
| `paths_config.download_dir`         | string  | Путь для сохранения скачанных файлов (может быть относительный или абсолютный)                                            |
| `status_bar_config.status_bar`      | boolean | Показывать ли строку состояния                                                                                            |
| `status_bar_config.show_connection` | boolean | Показывать ли статус подключения в строке состояния                                                                       |
| `status_bar_config.show_rtt`        | boolean | Показывать ли ping (RTT) в строке состояния                                                                               |
| `ping_config.ping_enabled`          | boolean | Включить ли периодический ping                                                                                            |
| `ping_config.ping_interval`         | number  | Интервал между ping-запросами в секундах                                                                                  |

### Генерация самоподписанного сертификата и приватного ключа для TLS

Для включения шифрования можно сгенерировать собственный сертификат и ключ с помощью OpenSSL:

```
openssl req -x509 -newkey rsa:4096 -keyout private_key.key -out certificate.crt -days 3650 -nodes -subj "/CN=SLANFM"
```

После выполнения появятся файлы **`private_key.key`** и **`certificate.crt`**.

## Использование

### Сервер

Сервер работает в консольном режиме. При запуске выводится путь к файлу конфигурации, а также информация о хосте и порте, папке для серверных файлов, разрешении клиентам удалять файлы, ограничении количества файлов на сервере, аутентификации, TLS, проверке версии клиента, защите от брутфорса токена, защите от слишком частых ping-запросов, логировании прогресса и статусе ограничения количества клиентов.  
В процессе работы логируются действия клиентов (подключения, отключения, попытки аутентификации, загрузки, скачивания, удаления).

### Клиент

**`Подключиться`** — подключиться к указанному серверу;  
**`Отключиться`** — закрыть соединение;  
**`Обновить список`** — обновить список файлов на сервере;  
**`Загрузить на сервер`** — выбрать локальный файл и отправить его на сервер;  
**`Скачать с сервера`** — выбрать файл в списке и сохранить его;  
**`Удалить с сервера`** — удалить выбранный файл (если разрешено на сервере);  
**`?`** — отображает информацию о версии, подключении, параметрах сервера или допустимых диапазонах.

## Тестирование

Тесты написаны на стандартном `unittest` и не требуют установки дополнительных зависимостей. Запуск из корня проекта:

```powershell
python -m unittest discover -s tests -t . -v
```

Подробнее о покрытии и добавлении тестов — в [docs/TESTING.md](./docs/TESTING.md).

## Скриншоты

![client](./docs/screenshots/client.png)
![server](./docs/screenshots/server.png)

## Лицензия

[Apache-2.0 license](https://github.com/Sandile225325/SLANFM/blob/v2/LICENSE)
