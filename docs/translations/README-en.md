<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../assets/branding/SLANFM-dark.png">
    <img src="../assets/branding/SLANFM.png" alt="SLANFM">
  </picture>
</p>

<h3 align="center"><b>A simple client-server application for file transfer.</b></h3>

<h4 align="center">

[Русский](../../README.md) | **English**

</h4>

<p align="center">
  <a href="https://github.com/Sandile225325/SLANFM/actions/workflows/build-and-release.yml?query=branch%3Av2"><img src="https://img.shields.io/github/actions/workflow/status/Sandile225325/SLANFM/build-and-release.yml?branch=v2&style=flat-square&label=build" alt="Сборка"></a>
  <a href="https://github.com/Sandile225325/SLANFM/actions/workflows/tests.yml?query=branch%3Av2"><img src="https://img.shields.io/github/actions/workflow/status/Sandile225325/SLANFM/tests.yml?branch=v2&style=flat-square&label=tests" alt="Тесты"></a>
</p>

## Installation and Launch

1. Go to the [releases page](https://github.com/Sandile225325/SLANFM/releases) and download the [latest archive versions](https://github.com/Sandile225325/SLANFM/releases/latest):

   - `SLANFM-client-windows.zip`, `SLANFM-client-windows.rar` or `SLANFM-client-windows.tar.gz` – client;
   - `SLANFM-server-windows.zip`, `SLANFM-server-windows.rar` or `SLANFM-server-windows.tar.gz` – server.

2. Extract each archive.

3. Run `SLANFM-server-windows.exe` to host the server.

4. Run `SLANFM-client-windows.exe` to use the client.

**OR**

1. Clone the repository and go to its root folder:

   ```
   git clone -b v2 https://github.com/Sandile225325/SLANFM.git
   cd SLANFM
   ```

2. Install the required libraries:

   ```
   pip install -r requirements.txt
   ```

3. Start the server:

   ```
   python src/run_server.py
   ```

4. Start the client:
   ```
   python src/run_client.py
   ```

## Configuration

### Server

The server configuration is stored in the file **`config/server/server_config.json`** (in a release build, `server_config.json` next to `SLANFM-server-windows.exe`).

The parameters are grouped into sections; the table shows the full path as `section.parameter`.

| Parameter                                                   | Type    | Description                                                                                                                                      |
| ----------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `network_config.host`                                       | string  | IP address to listen on (`0.0.0.0` — all interfaces)                                                                                             |
| `network_config.port`                                       | number  | Port on which the server runs                                                                                                                    |
| `paths_config.upload_dir`                                   | string  | Path for storing files (can be relative or absolute)                                                                                             |
| `transfer_config.max_file_size`                             | number  | Maximum file size for uploads and downloads in bytes                                                                                             |
| `transfer_config.chunk_size`                                | number  | Data block size during transfer in bytes                                                                                                         |
| `transfer_config.timeout`                                   | number  | Socket timeout in seconds                                                                                                                        |
| `transfer_config.max_json_size`                             | number  | Maximum JSON command size in bytes                                                                                                               |
| `files_config.can_clients_delete_files`                     | boolean | Whether to allow clients to delete files                                                                                                         |
| `files_config.max_files_quantity_enabled`                   | boolean | Whether to limit the number of files on the server                                                                                               |
| `files_config.max_files_quantity`                           | number  | Maximum number of files on the server. Only used when `files_config.max_files_quantity_enabled` is `true`                                        |
| `authentication_config.auth_token`                          | string  | Token for client authentication. If an empty string or whitespace only — authentication is not required                                          |
| `authentication_config.handshake_timeout`                   | number  | Overall timeout for the entire connection process                                                                                                |
| `authentication_config.max_pending_sessions`                | number  | Maximum number of concurrent connections that have not completed authentication yet. Applies only when `authentication_config.auth_token` is set |
| `authentication_config.auth_rate_limit_enabled`             | boolean | Whether to use brute-force token protection                                                                                                      |
| `authentication_config.auth_rate_limit_max_attempts`        | number  | How many failed authentication attempts from one IP are allowed per `authentication_config.auth_rate_limit_window` before blocking               |
| `authentication_config.auth_rate_limit_window`              | number  | Window for counting failed attempts in seconds                                                                                                   |
| `authentication_config.auth_rate_limit_lockout`             | number  | IP lockout duration in seconds after attempts are exhausted                                                                                      |
| `authentication_config.auth_rate_limit_failure_delay`       | number  | Delay in seconds before responding to an invalid token                                                                                           |
| `authentication_config.auth_rate_limit_global_max_attempts` | number  | Global limit of failed attempts from all IPs per `authentication_config.auth_rate_limit_global_window`                                           |
| `authentication_config.auth_rate_limit_global_window`       | number  | Global limit window in seconds                                                                                                                   |
| `tls_config.tls_enabled`                                    | boolean | Whether to use TLS encryption. If `false`, the `tls_config.cert_file` and `tls_config.key_file` parameters are ignored                           |
| `tls_config.cert_file`                                      | string  | Path to the certificate file (required for TLS)                                                                                                  |
| `tls_config.key_file`                                       | string  | Path to the private key file (required for TLS)                                                                                                  |
| `ping_config.ping_rate_limit_enabled`                       | boolean | Whether to use ping rate limit protection                                                                                                        |
| `ping_config.ping_rate_limit_max`                           | number  | How many ping requests from one IP are allowed per `ping_config.ping_rate_limit_window`                                                          |
| `ping_config.ping_rate_limit_window`                        | number  | Ping rate limit window in seconds                                                                                                                |
| `ping_config.ping_min_interval`                             | number  | Minimum interval between ping requests from one IP in seconds                                                                                    |
| `progress_config.progress_log_unit`                         | string  | Unit for logging transfer progress. `percent` — as a percentage, `mb` — in megabytes                                                             |
| `progress_config.progress_log_value`                        | number  | Interval value for progress logging in `progress_config.progress_log_unit` units                                                                 |
| `clients_config.clients_limit_enabled`                      | boolean | Whether to limit the number of concurrent clients                                                                                                |
| `clients_config.clients_limit`                              | number  | Maximum number of concurrent clients. Only used when `clients_config.clients_limit_enabled` is `true`                                            |
| `versions_config.allowed_client_versions`                   | array   | List of client versions allowed to connect. An empty list disables the version check                                                             |

### Client

The client configuration is stored in the file **`config/client/client_config.json`** (in a release build, `client_config.json` next to `SLANFM-client-windows.exe`).

The parameters are grouped into sections; the table shows the full path as `section.parameter`.

**All client configuration parameters can be edited through the graphical interface in the application settings.**

| Parameter                           | Type    | Description                                                                                                        |
| ----------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------ |
| `connect_config.default_port`       | string  | Default port. Used if only an IP without `:port` is specified in the connection field                              |
| `connect_config.non-tls_timeout`    | number  | Connection timeout in seconds when operating without TLS                                                           |
| `connect_config.tls_timeout`        | number  | Connection timeout in seconds when operating with TLS                                                              |
| `values_config.chunk_size_range`    | array   | Valid chunk size range in bytes. If the server offers values outside the range — the client will refuse to connect |
| `values_config.timeout_range`       | array   | Valid timeout range in seconds. If the server offers values outside the range — the client will refuse to connect  |
| `input_save_config.ip`              | string  | Last entered IP address                                                                                            |
| `input_save_config.port`            | string  | Last entered port                                                                                                  |
| `authentication_config.token`       | string  | Token for authentication when connecting. Can be left empty for manual entry when connecting                       |
| `paths_config.download_dir`         | string  | Path for saving downloaded files (can be relative or absolute)                                                     |
| `status_bar_config.status_bar`      | boolean | Whether to show the status bar                                                                                     |
| `status_bar_config.show_connection` | boolean | Whether to show connection status in the status bar                                                                |
| `status_bar_config.show_rtt`        | boolean | Whether to show ping (RTT) in the status bar                                                                       |
| `ping_config.ping_enabled`          | boolean | Whether to enable periodic ping                                                                                    |
| `ping_config.ping_interval`         | number  | Interval between ping requests in seconds                                                                          |

### Generating a self-signed certificate and private key for TLS

To enable encryption, you can generate your own certificate and key using OpenSSL:

```
openssl req -x509 -newkey rsa:4096 -keyout private_key.key -out certificate.crt -days 3650 -nodes -subj "/CN=SLANFM"
```

After execution, the files **`private_key.key`** and **`certificate.crt`** will appear.

## Usage

### Server

The server runs in console mode. On startup, the configuration file path is displayed, along with information about the host and port, server files folder, whether clients are allowed to delete files, the server files quantity limit, authentication, TLS, client version check, brute-force token protection, ping rate limiting, progress logging, and the clients limit status.
During operation, client actions (connections, disconnections, authentication attempts, uploads, downloads, deletions) are logged.

### Client

**`Подключиться` (Connect)** — connect to the specified server;  
**`Отключиться` (Disconnect)** — close the connection;  
**`Обновить список` (Refresh list)** — refresh the file list on the server;  
**`Загрузить на сервер` (Upload to server)** — select a local file and send it to the server;  
**`Скачать с сервера` (Download from server)** — select a file in the list and save it;  
**`Удалить с сервера` (Delete from server)** — delete the selected file (if allowed on the server);  
**`?`** — displays information about the version, connection, server parameters, or valid ranges.

## Testing

The tests use the standard `unittest` module and require no extra dependencies. Run from the project root:

```powershell
python -m unittest discover -s tests -t . -v
```

See [docs/translations/TESTING-en.md](./TESTING-en.md) for coverage details and how to add tests.

## Screenshots

![client](../screenshots/client.png)
![server](../screenshots/server.png)

## License

[Apache-2.0 license](https://github.com/Sandile225325/SLANFM/blob/v2/LICENSE)
