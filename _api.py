# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import base64
import json
import os
import socket
import ssl
import struct
import threading
import time
import traceback
import uuid
from typing import Any, Callable, Optional
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlparse
from urllib.error import HTTPError

from ._constants import _API_BASE_URL as _BASE_URL
_DEVICE_UUID_KEY = "party_device_uuid"
_refresh_lock = threading.RLock()
_last_refreshed_token: Optional[str] = None
_last_refreshed_at = 0.0
_TOKEN_REUSE_SECS = 3.0
_last_refresh_status = 0
_LAST_HTTP: dict = {}


def last_http_info() -> dict:
    return dict(_LAST_HTTP)


def _note_http(status: int, headers) -> None:
    info: dict = {"status": status, "retry_after": None, "ratelimit_reset": None}
    if headers is not None:
        try:
            ra = headers.get("Retry-After")
            if ra is not None:
                info["retry_after"] = int(str(ra).split(",")[0].strip())
        except Exception:
            pass
        try:
            rr = headers.get("RateLimit-Reset")
            if rr is not None:
                info["ratelimit_reset"] = int(str(rr).split(",")[0].strip())
        except Exception:
            pass
    _LAST_HTTP.clear()
    _LAST_HTTP.update(info)

_ENDPOINTS: dict[str, tuple[str, str, bool]] = {
    "auth_login":             ("POST",   "/auth/login",                     False),
    "auth_register":          ("POST",   "/auth/register",                  False),
    "auth_refresh":           ("POST",   "/auth/refresh",                   False),
    "auth_me":                ("GET",    "/auth/me",                        True),
    "auth_me_ban":            ("GET",    "/auth/me/ban",                    True),
    "manage_account_proxy":   ("POST",   "/auth/manage-account-proxy",      True),
    "session_token":          ("POST",   "/auth/session/token",             False),
    "session_revoke":         ("POST",   "/auth/session/revoke",            False),
    "session_revoke_all":     ("POST",   "/auth/session/revoke-all",        True),
    "sessions_list":          ("GET",    "/auth/sessions",                  True),
    "session_upgrade":        ("POST",   "/auth/session/upgrade",           False),
    "user_by_uid":            ("GET",    "/users/{uid}",                    True),
    "user_me":                ("GET",    "/users/me",                       True),
    "user_me_nickname":       ("PUT",    "/users/me/nickname",              True),
    "user_me_name":           ("PUT",    "/users/me/name",                  True),
    "user_me_description":    ("PUT",    "/users/me/description",           True),
    "user_me_v2":             ("PUT",    "/users/me/v2",                    True),
    "user_me_password":       ("PUT",    "/users/me/password",              True),
    "user_me_delete":         ("DELETE", "/users/me",                       True),
    "friends_list":           ("GET",    "/friends/",                       True),
    "friends_add":            ("POST",   "/friends/",                       True),
    "friends_check":          ("GET",    "/friends/check/{friendUid}",      True),
    "friends_pending":        ("GET",    "/friends/pending",                True),
    "friends_sent":           ("GET",    "/friends/sent",                   True),
    "friends_remove":         ("DELETE", "/friends/{friendUid}",            True),
    "friends_accept":         ("POST",   "/friends/requests/{uid}/accept",  True),
    "friends_reject":         ("POST",   "/friends/requests/{uid}/reject",  True),
    "replay_send":            ("POST",   "/replays/send/{friendUid}",       True),
    "mod_send":               ("POST",   "/mods/send/{friendUid}",          True),
    "image_send":             ("POST",   "/images/send/{friendUid}",        True),
    "replay_download":        ("GET",    "/replays/{transfer_id}/download", True),
    "global_chat_mode_get":   ("GET",    "/global-chat/mode",               True),
    "global_chat_mode_set":   ("POST",   "/global-chat/mode",               True),
    "reports_create":         ("POST",   "/reports",                        True),
    "health":                 ("GET",    "/",                               False),
    "accounts_fetch":         ("GET",    "/accounts",                       False),
    "accounts_search":        ("GET",    "/accounts",                       False),
    "accounts_preview":       ("GET",    "/accounts/preview",               False),
    "game_account":           ("GET",    "/account",                        True),
    "servers_register":       ("POST",   "/api/servers",                    False),
    "servers_heartbeat":      ("PATCH",  "/api/servers/{id}",               False),
    "servers_unregister":     ("DELETE", "/api/servers/{id}",               False),
    "servers_list":           ("GET",    "/api/servers",                    False),
    "servers_check_access":   ("GET",    "/api/servers/check-access",        False),
    "admin_users":            ("GET",    "/admin/users",                    True),
    "admin_bans":             ("GET",    "/admin/bans",                     True),
    "admin_logs":             ("GET",    "/admin/logs",                     True),
    "admin_ban_remove":       ("DELETE", "/admin/bans/{uid}",               True),
    "admin_user_delete":      ("DELETE", "/admin/users/{uid}",              True),
    "admin_ban_create":       ("POST",   "/admin/bans",                     True),
    "admin_user_role":        ("POST",   "/admin/users/{uid}/role",         True),
    "admin_user_profile":     ("PUT",    "/admin/users/{uid}/profile",      True),
    "ballistica_players":         ("GET",   "/ballistica/players",           False),
    "ballistica_players_search": ("GET", "/ballistica/players/search",      False),
    "ballistica_servers_search": ("GET", "/ballistica/servers/search",       False),
    "ballistica_server_detail":  ("GET", "/ballistica/servers/{address}/{port}", False),
    "ballistica_presence":        ("POST",  "/ballistica/presence",          True),
    "ballistica_finder_command":      ("POST", "/ballistica/finder/command",      True),
    "ballistica_finder_command_poll": ("POST", "/ballistica/finder/command/poll", True),
}

_ssl_context = ssl.create_default_context()

_access_token_getter: Optional[Callable[[], Optional[str]]] = None
_secret_getter: Optional[Callable[[], Optional[str]]] = None
_token_saver: Optional[Callable[[str], None]] = None
_session_id_saver: Optional[Callable[[str], None]] = None


def set_access_token_getter(getter: Callable[[], Optional[str]]) -> None:
    global _access_token_getter
    _access_token_getter = getter


def set_secret_getter(getter: Callable[[], Optional[str]]) -> None:
    global _secret_getter
    _secret_getter = getter


def set_token_saver(saver: Callable[[str], None]) -> None:
    global _token_saver

    def _wrapped(token: str) -> None:
        invalidate_access_token_cache()
        saver(token)

    _token_saver = _wrapped


def set_session_id_saver(saver: Callable[[str], None]) -> None:
    global _session_id_saver
    _session_id_saver = saver


def _get_access_token() -> Optional[str]:
    if _access_token_getter:
        return _access_token_getter()
    return None


def _get_secret() -> Optional[str]:
    if _secret_getter:
        return _secret_getter()
    return None


def refresh_access_token() -> Optional[str]:
    global _last_refreshed_token, _last_refreshed_at
    with _refresh_lock:
        now = time.monotonic()
        if _last_refreshed_token and now - _last_refreshed_at < _TOKEN_REUSE_SECS:
            return _last_refreshed_token
        token = _refresh_access_token_locked()
        if token:
            _last_refreshed_token = token
            _last_refreshed_at = now
        return token


def invalidate_access_token_cache() -> None:
    global _last_refreshed_token, _last_refreshed_at
    with _refresh_lock:
        _last_refreshed_token = None
        _last_refreshed_at = 0.0


def last_refresh_status() -> int:
    with _refresh_lock:
        return _last_refresh_status


def _refresh_access_token_locked() -> Optional[str]:
    global _last_refresh_status
    secret = _get_secret()
    if not secret:
        return None
    body, status = _raw_call(
        "POST",
        "/auth/session/token",
        None,
        {"sessionSecret": secret, "deviceUuid": get_device_uuid()},
    )
    _last_refresh_status = status
    if status == 200 and isinstance(body, dict) and body.get("accessToken"):
        new_token = body["accessToken"]
        if _token_saver:
            _token_saver(new_token)
        session_id = body.get("sessionId")
        if session_id and _session_id_saver:
            _session_id_saver(session_id)
        return new_token
    if status in (401, 403):
        code = body.get("code") if isinstance(body, dict) else None
        print(f"[party/api] session token rejected status={status} code={code}")
    return None


_cached_uuid: Optional[str] = None


def get_device_uuid() -> str:
    global _cached_uuid
    if _cached_uuid is not None:
        return _cached_uuid
    import babase
    cfg = babase.app.config
    uid = cfg.get(_DEVICE_UUID_KEY, "")
    if not uid:
        uid = str(uuid.uuid4())
        cfg[_DEVICE_UUID_KEY] = uid
        babase.pushcall(cfg.apply_and_commit, from_other_thread=True)
    _cached_uuid = uid
    return uid


def _build_path(path_template: str, params: Optional[dict]) -> str:
    if params is None:
        params = {}
    path = path_template
    remaining: dict[str, str] = {}
    for key, val in params.items():
        placeholder = "{" + key + "}"
        if placeholder in path:
            path = path.replace(placeholder, str(val))
        else:
            remaining[key] = str(val)
    if remaining:
        path += "?" + urlencode(remaining)
    return path


def _read_response(response) -> tuple[Any, int]:
    raw = response.read()
    if not raw:
        return None, response.status
    try:
        return json.loads(raw), response.status
    except json.JSONDecodeError:
        return raw.decode("utf-8", errors="replace"), response.status


def _raw_call(method: str, path: str, params: Optional[dict],
              body: Optional[dict]) -> tuple[Any, int]:
    url = _BASE_URL.rstrip("/") + path
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (compatible)"}
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=15, context=_ssl_context) as response:
            return _read_response(response)
    except HTTPError as e:
        try:
            error_body = json.loads(e.read())
        except Exception:
            error_body = {}
        return error_body, e.code
    except Exception as e:
        return {"error": str(e)}, 0


def _make_headers(requires_auth: bool, extra: Optional[dict] = None) -> dict:
    headers = {"User-Agent": "Mozilla/5.0 (compatible)"}
    if extra:
        headers.update(extra)
    if requires_auth:
        token = _get_access_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return headers


def api_call(key: str, params: Optional[dict] = None,
             body: Optional[dict] = None) -> tuple[Any, int]:
    endpoint = _ENDPOINTS.get(key)
    if endpoint is None:
        return {"error": f"Unknown endpoint: {key}"}, 404

    method, path_template, requires_auth = endpoint
    path = _build_path(path_template, params)
    url = _BASE_URL.rstrip("/") + path

    data = None
    headers = _make_headers(requires_auth, {"Content-Type": "application/json"})
    if body is not None:
        data = json.dumps(body).encode("utf-8")

    req = Request(url, data=data, headers=headers, method=method)

    try:
        with urlopen(req, timeout=15, context=_ssl_context) as response:
            result, status = _read_response(response)
            if status == 401 and requires_auth:
                new_token = refresh_access_token()
                if new_token:
                    headers["Authorization"] = f"Bearer {new_token}"
                    req2 = Request(url, data=data, headers=headers, method=method)
                    try:
                        with urlopen(req2, timeout=15, context=_ssl_context) as resp2:
                            return _read_response(resp2)
                    except HTTPError as e2:
                        try:
                            err_body = json.loads(e2.read())
                        except Exception:
                            err_body = {}
                        _note_http(e2.code, e2.headers)
                        return err_body, e2.code
            return result, status
    except HTTPError as e:
        if e.code == 401 and requires_auth:
            new_token = refresh_access_token()
            if new_token:
                headers["Authorization"] = f"Bearer {new_token}"
                req2 = Request(url, data=data, headers=headers, method=method)
                try:
                    with urlopen(req2, timeout=15, context=_ssl_context) as resp2:
                        return _read_response(resp2)
                except HTTPError as e2:
                    try:
                        err_body = json.loads(e2.read())
                    except Exception:
                        err_body = {}
                    _note_http(e2.code, e2.headers)
                    return err_body, e2.code
        try:
            err_body = json.loads(e.read())
        except Exception:
            err_body = {}
        _note_http(e.code, e.headers)
        return err_body, e.code
    except Exception as e:
        return {"error": str(e)}, 0


def api_upload(key: str, params: Optional[dict],
               file_path: str, field_name: str) -> tuple[Any, int]:
    endpoint = _ENDPOINTS.get(key)
    if endpoint is None:
        return {"error": f"Unknown endpoint: {key}"}, 404

    method, path_template, requires_auth = endpoint
    path = _build_path(path_template, params)
    url = _BASE_URL.rstrip("/") + path

    boundary = "----FormBoundary" + uuid.uuid4().hex[:16]
    lower = file_path.lower()
    if lower.endswith('.py'):
        mime_type = 'text/x-python'
    elif lower.endswith('.ppm'):
        mime_type = 'image/x-portable-pixmap'
    elif lower.endswith('.brp'):
        mime_type = 'application/octet-stream'
    else:
        mime_type = 'application/octet-stream'
    filename = os.path.basename(file_path)

    with open(file_path, "rb") as f:
        file_data = f.read()

    body_parts = [
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"{field_name}\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"),
        file_data,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body_data = b"".join(body_parts)

    headers = _make_headers(
        requires_auth,
        {"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    req = Request(url, data=body_data, headers=headers, method=method)

    try:
        with urlopen(req, timeout=30, context=_ssl_context) as response:
            body, status = _read_response(response)
            return body, status
    except HTTPError as e:
        try:
            error_body = json.loads(e.read())
        except Exception:
            error_body = {}
        print(f'[SEND] http error {e.code} {str(error_body)[:300]}')
        return error_body, e.code
    except Exception as e:
        traceback.print_exc()
        return {"error": str(e)}, 0


def api_download(key: str,
                 params: Optional[dict] = None) -> tuple[Optional[bytes], int]:
    endpoint = _ENDPOINTS.get(key)
    if endpoint is None:
        return None, 404

    method, path_template, requires_auth = endpoint
    path = _build_path(path_template, params)
    url = _BASE_URL.rstrip("/") + path

    headers = _make_headers(requires_auth)
    req = Request(url, headers=headers, method=method)

    try:
        with urlopen(req, timeout=30, context=_ssl_context) as response:
            return response.read(), response.status
    except HTTPError as e:
        return None, e.code
    except Exception:
        return None, 0


def http_get(url: str) -> str:
    headers = {"User-Agent": "Mozilla/5.0 (compatible)"}
    req = Request(url, headers=headers)
    try:
        with urlopen(req, timeout=15, context=_ssl_context) as response:
            return response.read().decode("utf-8", errors="replace")
    except Exception:
        return ""

_CLOUD_WS_URL = _BASE_URL.replace("https://", "wss://").replace(
    "http://", "ws://"
) + "/ws_transport"
_PROTO_HDR = b"\x00\xff\xfa"


def _generate_ws_key() -> str:
    return base64.b64encode(os.urandom(16)).decode()


def ws_mask(data: bytes, mask: bytes) -> bytes:
    return bytes(b ^ mask[i % 4] for i, b in enumerate(data))


class Cloud:
    def __init__(self) -> None:
        self._sock: Optional[socket.socket] = None
        self._closed = False
        self._handshaken = False

    def connect(self, timeout: float = 10.0) -> None:
        parsed = urlparse(_CLOUD_WS_URL)
        host = parsed.hostname or "localhost"
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/ws_transport"

        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)

        if parsed.scheme == "wss":
            ctx = ssl.create_default_context()
            self._sock = ctx.wrap_socket(
                self._sock, server_hostname=host
            )

        key = _generate_ws_key()
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"User-Agent: Mozilla/5.0 (compatible)\r\n"
            f"\r\n"
        ).encode()
        self._sock.sendall(req)

        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket handshake: no response")
            response += chunk

        first_line = response.split(b"\r\n")[0].decode()
        if "101" not in first_line:
            body_start = response.find(b"\r\n\r\n") + 4
            body = response[body_start:].decode("utf-8", errors="replace")[:500]
            raise ConnectionError(
                f"WebSocket handshake failed: {first_line} | body: {body}"
            )

        self._do_handshake()

        self._sock.settimeout(5.0)

    def _do_handshake(self) -> None:
        handshake_msg = json.dumps({"b": 1, "i": {"plat": "python"}})
        self._send_raw(handshake_msg.encode("utf-8"))

        response_text = self._recv_raw_text()
        if response_text is None:
            raise ConnectionError("Handshake: no response from server")

        self._handshaken = True

    def send_json(self, data: dict) -> None:
        json_str = json.dumps(data, ensure_ascii=False)
        frame_data = _PROTO_HDR + json_str.encode("utf-8")
        self._send_frame(0x2, frame_data)

    def recv_json(self) -> Optional[dict]:
        raw = self._recv_raw()
        if raw is None:
            return None
        if raw[:3] == _PROTO_HDR:
            raw = raw[3:]
        try:
            return json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    def _send_raw(self, data: bytes) -> None:
        self._send_frame(0x1, data)

    def _recv_raw_text(self) -> Optional[str]:
        raw = self._recv_raw()
        if raw is None:
            return None
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin-1")

    def _recv_raw(self) -> Optional[bytes]:
        while True:
            try:
                opcode, data = self._recv_frame()
            except (socket.timeout, TimeoutError, BlockingIOError):
                return None
            except Exception:
                return None
            if opcode in (0x1, 0x2):
                return data
            if opcode == 0x8:
                return None
            if opcode == 0x9:
                self._send_frame(0xA, data)

    def _send_frame(self, opcode: int, data: bytes) -> None:
        if self._sock is None:
            return
        frame = bytes([0x80 | opcode])
        length = len(data)
        if length < 126:
            frame += bytes([length | 0x80])
        elif length < 65536:
            frame += bytes([126 | 0x80]) + struct.pack(">H", length)
        else:
            frame += bytes([127 | 0x80]) + struct.pack(">Q", length)
        mask = os.urandom(4)
        frame += mask + ws_mask(data, mask)
        try:
            self._sock.sendall(frame)
        except Exception:
            pass

    def _recv_frame(self) -> tuple[int, bytes]:
        if self._sock is None:
            raise ConnectionError("Socket closed")
        header = self._recv_exact(2)
        if len(header) < 2:
            raise ConnectionError("Incomplete frame header")
        opcode = header[0] & 0x0F
        masked = bool(header[1] & 0x80)
        length = header[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._recv_exact(8))[0]
        if masked:
            mask = self._recv_exact(4)
        data = self._recv_exact(length)
        if masked:
            data = ws_mask(data, mask)
        return opcode, data

    def _recv_exact(self, n: int) -> bytes:
        if self._sock is None:
            raise ConnectionError("Socket closed")
        data = b""
        while len(data) < n:
            chunk = self._sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError("Connection closed")
            data += chunk
        return data

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._send_frame(0x8, b"")
        except Exception:
            pass
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

class WSTimeout(Exception):
    """Raised when no frame arrives before the socket timeout"""


def _length_bytes(length: int) -> bytes:
    if length < 126:
        return bytes([length | 0x80])
    if length < 65536:
        return bytes([126 | 0x80]) + struct.pack(">H", length)
    return bytes([127 | 0x80]) + struct.pack(">Q", length)


class WebSocketClient:
    def __init__(
        self,
        url: str,
        headers: Optional[dict] = None,
        timeout: float = 10.0,
        read_timeout: float = 90.0,
    ) -> None:
        parsed = urlparse(url)
        self._secure = parsed.scheme in ("wss", "https")
        self._host = parsed.hostname or "localhost"
        self._port = parsed.port or (443 if self._secure else 80)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        self._path = path
        self._headers = dict(headers or {})
        self._read_timeout = read_timeout
        self._sock: Optional[socket.socket] = None
        self._pending = b""
        self._closed = False
        self._write_lock = threading.Lock()
        self._frag_opcode: Optional[int] = None
        self._frag_buffer = bytearray()
        self._connect(timeout)

    @property
    def host(self) -> str:
        return self._host

    def is_open(self) -> bool:
        return self._sock is not None and not self._closed

    def _connect(self, timeout: float) -> None:
        sock = socket.create_connection((self._host, self._port), timeout=timeout)
        try:
            sock.settimeout(timeout)
            if self._secure:
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=self._host)

            key = base64.b64encode(os.urandom(16)).decode()
            host_header = self._host
            default_port = 443 if self._secure else 80
            if self._port != default_port:
                host_header = f"{self._host}:{self._port}"

            request_headers = {
                "Host": host_header,
                "Upgrade": "websocket",
                "Connection": "Upgrade",
                "Sec-WebSocket-Key": key,
                "Sec-WebSocket-Version": "13",
                "User-Agent": "Mozilla/5.0 (compatible)",
            }
            request_headers.update(self._headers)

            lines = [f"GET {self._path} HTTP/1.1"]
            for name, value in request_headers.items():
                lines.append(f"{name}: {value}")
            request = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")
            sock.sendall(request)

            response = b""
            while b"\r\n\r\n" not in response:
                chunk = sock.recv(4096)
                if not chunk:
                    raise ConnectionError("WebSocket handshake: no response")
                response += chunk

            header_part, _, extra = response.partition(b"\r\n\r\n")
            first_line = header_part.split(b"\r\n")[0].decode("utf-8", "replace")
            if "101" not in first_line:
                body = extra.decode("utf-8", "replace")[:300]
                raise ConnectionError(f"WebSocket handshake failed: {first_line} | {body}")

            self._pending = extra
            sock.settimeout(self._read_timeout)
            self._sock = sock
        except Exception:
            try:
                sock.close()
            except Exception:
                pass
            raise

    def set_read_timeout(self, timeout: float) -> None:
        self._read_timeout = timeout
        sock = self._sock
        if sock is not None:
            try:
                sock.settimeout(timeout)
            except Exception:
                pass

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def _send_frame(self, opcode: int, data: bytes) -> None:
        sock = self._sock
        if sock is None or self._closed:
            raise ConnectionError("WebSocket closed")
        frame = bytes([0x80 | opcode]) + _length_bytes(len(data))
        mask = os.urandom(4)
        frame += mask + ws_mask(data, mask)
        with self._write_lock:
            sock.sendall(frame)

    def recv_text(self) -> str:
        while True:
            fin, opcode, data = self._read_frame()

            if opcode == 0x9:  # ping
                self._send_frame(0xA, data)
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode == 0x8:  # close
                try:
                    self._send_frame(0x8, b"")
                except Exception:
                    pass
                self._closed = True
                raise ConnectionError("WebSocket closed by peer")

            if opcode == 0x0:  # continuation
                if self._frag_opcode is None:
                    continue
                self._frag_buffer += data
                if fin:
                    opcode = self._frag_opcode
                    data = bytes(self._frag_buffer)
                    self._frag_opcode = None
                    self._frag_buffer = bytearray()
                else:
                    continue
            elif opcode in (0x1, 0x2):
                if not fin:
                    self._frag_opcode = opcode
                    self._frag_buffer = bytearray(data)
                    continue
            else:
                continue

            if opcode == 0x1:
                try:
                    return data.decode("utf-8")
                except UnicodeDecodeError:
                    return data.decode("latin-1")
            # binary frames carry no JSON in this client; skip them
            continue

    def _read_frame(self) -> tuple[bool, int, bytes]:
        header = self._recv_exact(2)
        fin = bool(header[0] & 0x80)
        opcode = header[0] & 0x0F
        masked = bool(header[1] & 0x80)
        length = header[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._recv_exact(8))[0]
        mask = self._recv_exact(4) if masked else b""
        data = self._recv_exact(length) if length else b""
        if masked:
            data = ws_mask(data, mask)
        return fin, opcode, data

    def _recv_exact(self, n: int) -> bytes:
        sock = self._sock
        if sock is None:
            raise ConnectionError("WebSocket closed")
        if self._pending:
            take = self._pending[:n]
            self._pending = self._pending[len(take):]
            if len(take) == n:
                return take
            data = bytearray(take)
        else:
            data = bytearray()
        while len(data) < n:
            try:
                chunk = sock.recv(n - len(data))
            except socket.timeout:
                if not data:
                    raise WSTimeout()
                raise
            if not chunk:
                raise ConnectionError("Connection closed")
            data += chunk
        return bytes(data)

    def shutdown(self) -> None:
        sock = self._sock
        if sock is None:
            return
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._send_frame(0x8, b"")
        except Exception:
            pass
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                sock.close()
            except Exception:
                pass


_BACKOFF_MIN = 1.0
_BACKOFF_MAX = 30.0
_CONNECT_TIMEOUT = 15.0
_SIO_READ_TIMEOUT = 90.0

_handles: dict[int, "SioHandle"] = {}
_next_handle_id = 0


def _ws_url() -> str:
    base = _BASE_URL.rstrip("/")
    if base.startswith("https://"):
        base = "wss://" + base[len("https://"):]
    elif base.startswith("http://"):
        base = "ws://" + base[len("http://"):]
    return base + "/socket.io/?EIO=4&transport=websocket"


class SioHandle:
    def __init__(self, namespace: str, token: str = "") -> None:
        self.namespace = namespace
        self._running = False
        self._listener: Optional[Callable[[str, str], None]] = None
        self._sid: Optional[str] = None
        self._token: str = token
        self._thread: Optional[threading.Thread] = None
        self._thread_alive = False
        self._connected = False
        self._attempting = False
        self._auth_error = False
        self._refresh_failed = False
        self._token_refresher: Optional[Callable[[], Optional[str]]] = None
        self._ws: Optional[WebSocketClient] = None
        self._ack_counter = 0
        self._ping_interval = 25.0
        self._ping_timeout = 20.0
        self._last_activity = 0.0

    def start(self) -> None:
        self._running = True
        self._auth_error = False
        self._connected = False
        self._refresh_failed = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._connected = False
        self._send_disconnect_best_effort()
        ws = self._ws
        self._ws = None
        if ws is not None:
            ws.close()

    def emit(self, event: str, data_json: str) -> bool:
        return self._send_sio_event(event, data_json, 0)

    def emit_ack(self, event: str, data_json: str, timeout_secs: int) -> bool:
        self._ack_counter += 1
        return self._send_sio_event(event, data_json, self._ack_counter)

    def set_listener(self, cb: Callable[[str, str], None]) -> None:
        self._listener = cb

    def set_token_refresher(self, cb: Callable[[], Optional[str]]) -> None:
        self._token_refresher = cb

    def _connect_packet(self) -> str:
        auth = json.dumps({"token": f"Bearer {self._token}"} if self._token else {})
        ns = self.namespace
        if ns == "/":
            return "40" + auth
        return "40" + ns + "," + auth

    def _send_sio_event(self, event: str, data_json: str, ack_id: int) -> bool:
        if not self._running or not self._connected:
            return False
        ws = self._ws
        if ws is None:
            return False
        try:
            data_obj = json.loads(data_json) if data_json else {}
        except json.JSONDecodeError:
            data_obj = {}
        payload = json.dumps([event, data_obj], ensure_ascii=False)
        ns = self.namespace
        if ns == "/":
            prefix = "2" + (str(ack_id) if ack_id > 0 else "")
        else:
            prefix = "2" + ns + "," + (str(ack_id) if ack_id > 0 else "")
        try:
            ws.send_text("4" + prefix + payload)
            return True
        except Exception:
            return False

    def _send_disconnect_best_effort(self) -> None:
        ws = self._ws
        if ws is None:
            return
        ns = self.namespace
        try:
            ws.send_text("41" + (ns if ns != "/" else "") + ",")
        except Exception:
            pass

    def _apply_open(self, data: str) -> None:
        try:
            open_data = json.loads(data)
        except json.JSONDecodeError:
            return
        sid = open_data.get("sid")
        if isinstance(sid, str):
            self._sid = sid
        ping_interval = open_data.get("pingInterval")
        ping_timeout = open_data.get("pingTimeout")
        if isinstance(ping_interval, (int, float)) and ping_interval > 0:
            self._ping_interval = float(ping_interval) / 1000.0
        if isinstance(ping_timeout, (int, float)) and ping_timeout > 0:
            self._ping_timeout = float(ping_timeout) / 1000.0

    def _handle_engineio(self, text: str) -> None:
        if not text:
            return
        packet_type = text[0]
        if packet_type == "0":
            self._apply_open(text[1:])
        elif packet_type == "2":
            self._send_engineio("3")
        elif packet_type == "3":
            pass
        elif packet_type == "4":
            self._handle_socketio(text[1:])
        elif packet_type == "1":
            self._connected = False
            raise ConnectionError("engine.io closed")

    def _send_engineio(self, packet: str) -> None:
        ws = self._ws
        if ws is None:
            return
        try:
            ws.send_text(packet)
        except Exception:
            pass

    def _handle_socketio(self, msg: str) -> None:
        if not msg:
            return
        sio_type = msg[0]
        rest = msg[1:]

        if rest.startswith("/"):
            comma = rest.find(",")
            if comma != -1:
                rest = rest[comma + 1:]

        while rest and rest[0].isdigit():
            rest = rest[1:]
        payload_str = rest

        if sio_type == "0":
            self._connected = True
            self._auth_error = False
            self._refresh_failed = False
        elif sio_type == "2":
            if payload_str and self._listener is not None:
                try:
                    event_data = json.loads(payload_str)
                    if isinstance(event_data, list) and len(event_data) >= 2:
                        self._listener(
                            event_data[0],
                            json.dumps(event_data[1], ensure_ascii=False),
                        )
                except Exception:
                    pass
        elif sio_type == "3":
            if payload_str and self._listener is not None:
                try:
                    ack_data = json.loads(payload_str)
                    self._listener("_sio_ack", json.dumps(ack_data, ensure_ascii=False))
                except Exception:
                    pass
        elif sio_type == "4":
            self._auth_error = True
            self._connected = False
            if self._token_refresher is not None and "Unauthorized" in payload_str:
                try:
                    fresh = self._token_refresher()
                except Exception:
                    fresh = None
                if fresh:
                    self._token = fresh
                    self._refresh_failed = False
                else:
                    self._refresh_failed = True
                    print(f"[party/sio] token refresh failed ns={self.namespace}")
        elif sio_type == "1":
            self._connected = False

    def _connect_once(self) -> Optional[WebSocketClient]:
        self._attempting = True
        try:
            headers = {}
            if self._token:
                headers["Authorization"] = f"Bearer {self._token}"
            try:
                ws = WebSocketClient(_ws_url(), headers=headers, timeout=_CONNECT_TIMEOUT)
            except Exception:
                return None

            ws.set_read_timeout(_CONNECT_TIMEOUT)
            try:
                open_packet = ws.recv_text()
            except WSTimeout:
                ws.close()
                return None
            except Exception:
                ws.close()
                return None

            if not open_packet or open_packet[0] != "0":
                ws.close()
                return None
            self._apply_open(open_packet[1:])
            ws.send_text(self._connect_packet())

            deadline = time.time() + _CONNECT_TIMEOUT
            while self._running and time.time() < deadline:
                try:
                    text = ws.recv_text()
                except WSTimeout:
                    continue
                except Exception:
                    ws.close()
                    return None
                if not text:
                    break
                try:
                    self._handle_engineio(text)
                except Exception:
                    ws.close()
                    return None
                if self._connected:
                    self._last_activity = time.time()
                    ws.set_read_timeout(_SIO_READ_TIMEOUT)
                    return ws
                if self._auth_error:
                    ws.close()
                    return None
            ws.close()
            return None
        finally:
            self._attempting = False

    def _read_loop(self, ws: WebSocketClient) -> None:
        keepalive = self._ping_interval + self._ping_timeout + 5.0
        while self._running and ws.is_open():
            try:
                text = ws.recv_text()
            except WSTimeout:
                if time.time() - self._last_activity > keepalive:
                    break
                continue
            except Exception:
                break
            self._last_activity = time.time()
            try:
                self._handle_engineio(text)
            except Exception:
                break

    def _run(self) -> None:
        self._thread_alive = True
        try:
            if not self._token:
                try:
                    import babase
                    self._token = babase.app.config.get("dm_auth", {}).get("accessToken", "")
                except Exception:
                    self._token = ""
            if not self._token:
                print(f"[party/sio] no access token, aborting ns={self.namespace}")
                return

            backoff = _BACKOFF_MIN
            while self._running:
                try:
                    ws = self._connect_once()
                    if ws is None:
                        if not self._running:
                            break
                        if self._auth_error:
                            time.sleep(15.0 if self._refresh_failed else 1.0)
                        else:
                            time.sleep(min(backoff, _BACKOFF_MAX))
                            backoff = min(backoff * 2, _BACKOFF_MAX)
                        continue

                    backoff = _BACKOFF_MIN
                    self._ws = ws
                    self._connected = True
                    self._auth_error = False
                    self._refresh_failed = False
                    self._last_activity = time.time()
                    self._read_loop(ws)

                    if not self._running:
                        break
                    self._connected = False
                    self._ws = None
                    ws.close()
                    if self._auth_error:
                        time.sleep(15.0 if self._refresh_failed else 1.0)
                    else:
                        time.sleep(min(backoff, _BACKOFF_MAX))
                        backoff = min(backoff * 2, _BACKOFF_MAX)
                except Exception:
                    if not self._running:
                        break
                    self._connected = False
                    self._ws = None
                    time.sleep(min(backoff, _BACKOFF_MAX))
                    backoff = min(backoff * 2, _BACKOFF_MAX)
        finally:
            self._connected = False
            self._thread_alive = False


def sio_create(namespace: str, token: str = "") -> int:
    global _next_handle_id
    _next_handle_id += 1
    hid = _next_handle_id
    _handles[hid] = SioHandle(namespace, token)
    return hid


def sio_start(handle_id: int) -> None:
    h = _handles.get(handle_id)
    if h is not None:
        h.start()


def sio_stop(handle_id: int) -> None:
    h = _handles.get(handle_id)
    if h is not None:
        h.stop()


def sio_destroy(handle_id: int) -> None:
    h = _handles.pop(handle_id, None)
    if h is not None:
        h.stop()


def sio_emit(handle_id: int, event: str, data: str) -> bool:
    h = _handles.get(handle_id)
    if h is None:
        return False
    return h.emit(event, data)


def sio_emit_ack(handle_id: int, event: str, data: str,
                 timeout_secs: int) -> bool:
    h = _handles.get(handle_id)
    if h is None:
        return False
    return h.emit_ack(event, data, timeout_secs)


def sio_set_listener(handle_id: int,
                     cb: Callable[[str, str], None]) -> None:
    h = _handles.get(handle_id)
    if h is not None:
        h.set_listener(cb)


def sio_set_token_refresher(handle_id: int,
                            cb: Callable[[], Optional[str]]) -> None:
    h = _handles.get(handle_id)
    if h is not None:
        h.set_token_refresher(cb)


def sio_is_connected(handle_id: int) -> bool:
    h = _handles.get(handle_id)
    if h is None:
        return False
    return bool(h._running and h._connected and not h._auth_error and h._ws is not None)


def sio_is_alive(handle_id: int) -> bool:
    h = _handles.get(handle_id)
    if h is None:
        return False
    if not h._running or not h._thread_alive:
        return False
    return bool(h._connected or h._attempting)


def sio_is_connecting(handle_id: int) -> bool:
    h = _handles.get(handle_id)
    if h is None:
        return False
    return bool(h._running and h._thread_alive and not h._connected)


def sio_has_auth_error(handle_id: int) -> bool:
    h = _handles.get(handle_id)
    return h is not None and h._auth_error
