# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import random
import socket
import threading
import time
from typing import Any, override

import babase
import bascenev1 as bs
import bauiv1 as bui

from ._misc import back_button
from ._storage import get_lang_text
from ._theme import _theme

_PORT = 43210
_PROTOCOL_VERSION = 121
_REQUEST_V2 = 50
_REQUEST_ID = 42

_PKT_GAME_QUERY = 8
_PKT_GAME_RESPONSE = 9
_PKT_ID_REQUEST = 2
_PKT_ID_RESPONSE = 3
_PKT_DISCONNECT = 4
_PKT_STATE_ACK = 6
_PKT_DISCONNECT_ACK = 7
_PKT_STATE2 = 10

_SCAN_INTERVAL = 1.0
_SERVER_TTL = 5.0
_CONNECT_TIMEOUT = 6.0
_REQUEST_RETRY = 0.5
_STATE_INTERVAL = 1.0 / 30.0

_BTN_JUMP = 1 << 1
_BTN_PUNCH = 1 << 2
_BTN_THROW = 1 << 3
_BTN_BOMB = 1 << 4
_BTN_RUN = 1 << 5

_ERROR_KEYS = {
    0: 'BSRemote.errorVersion',
    1: 'BSRemote.errorShutdown',
    2: 'BSRemote.errorRefused',
    3: 'BSRemote.errorLost',
}

_LEVEL_NAME = 'BsRemote'

_MAP_NAMES = [
    'The Pad',
    'Courtyard',
    'Rampage',
    'Zigzag',
    'Roundabout',
    'Doom Shroom',
    'Tip Top',
    'Crag Castle',
    'Tower D',
    'Happy Thoughts',
    'Step Right Up',
    'Monkey Face',
    'Bridgit',
    'Big G',
    'Lake Frigid',
]

MAP_SETTINGS: dict[str, dict] = {
    'The Pad': {'camera': 'rotate'},
}

_DESC_KEYS = [
    'BSRemote.desc1',
    'BSRemote.desc2',
    'BSRemote.desc3',
    'BSRemote.desc4',
    'BSRemote.desc5',
    'BSRemote.desc6',
    'BSRemote.desc7',
    'BSRemote.desc8',
]

_SHOWCASE_MAX_BOTS = 15

_CFG_BOTS = 'BsRemote SpawnBots'
_CFG_DISCO = 'BsRemote Disco'
_CFG_DISCO_SPEED = 'BsRemote DiscoSpeed'
_CFG_RANDOM_MAP = 'BsRemote RandomMap'
_CFG_MAP = 'BsRemote Map'
_CFG_MUSIC = 'BsRemote MusicType'
_CFG_MUSIC_RANDOM = 'BsRemote MusicRandom'

_MUSIC_TYPES = [
    'Menu',
    'CharSelect',
    'ToTheDeath',
    'Onslaught',
    'Keep Away',
    'Race',
    'Epic Race',
    'ForwardMarch',
    'FlagCatcher',
    'Survival',
    'Epic',
    'Hockey',
    'Football',
    'Flying',
    'Scary',
    'Marching',
    'GrandRomp',
    'Chosen One',
    'Scores',
    'Victory',
]

_current_music_type = ''


def _config_bool(key: str, default: bool) -> bool:
    try:
        return bool(babase.app.config.get(key, default))
    except Exception:
        return default


def _config_float(key: str, default: float) -> float:
    try:
        return float(babase.app.config.get(key, default))
    except Exception:
        return default


def _config_str(key: str, default: str) -> str:
    try:
        return str(babase.app.config.get(key, default))
    except Exception:
        return default


def _config_list(key: str, default: list[str]) -> list[str]:
    try:
        value = babase.app.config.get(key, default)
    except Exception:
        return list(default)
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return list(default)


def _config_set(key: str, value: Any) -> None:
    try:
        babase.app.config[key] = value
        babase.app.config.commit()
    except Exception:
        import traceback

        traceback.print_exc()

_showcase_bot_names: list[str] = []
_showcase_spawn_timers: list[Any] = []
_controls_hint_shown = False
_level_info_shown = False
_next_map_name = ''
_next_map_at = 0.0
_map_cycle_timer: Any = None
_showcase_timer: Any = None

_current_map_name = ''
_current_light_level = 1.0


def get_debug_state() -> dict:
    return {
        'map': _current_map_name,
        'lights': _current_light_level,
    }


def _close_party_window() -> None:
    try:
        from ._misc import get_active_party_window

        window = get_active_party_window()
        if window is not None:
            window.close_with_sound()
    except Exception:
        pass

_client: RemoteClient | None = None


def get_client() -> RemoteClient:
    global _client
    if _client is None:
        _client = RemoteClient()
        _client.start()
    return _client


def stop_client() -> None:
    global _client
    if _client is not None:
        _client.stop()
        _client = None


class RemoteClient:

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

        self._servers: dict[tuple[str, int], dict] = {}
        self._target: tuple[str, int] | None = None
        self._target_name = ''
        self._name = 'The Spaz'
        self._connecting = False
        self._connected = False
        self._client_id: int | None = None
        self._next_state_id = 0
        self._state_times: dict[int, float] = {}
        self._rtt_ms: float | None = None
        self._error_key = ''
        self._connect_deadline = 0.0
        self._next_request_time = 0.0

    def start(self) -> None:
        if self._thread is not None:
            return
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self._socket.bind(('', 0))
        self._socket.setblocking(False)
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._send_disconnect()
        self._stop.set()
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(0.5)
        self._thread = None
        self._socket = None

    def connect(self, address: str, port: int, name: str) -> None:
        with self._lock:
            old_target = self._target
            old_id = self._client_id
            had_connection = self._connected or self._connecting
            sock = self._socket
        sent_disconnect = False
        if (
            sock is not None
            and had_connection
            and old_target is not None
            and old_id is not None
        ):
            try:
                sock.sendto(bytes([_PKT_DISCONNECT, old_id]), old_target)
                sent_disconnect = True
            except OSError:
                pass
        with self._lock:
            self._target = (address, port)
            self._target_name = address
            self._name = name[:100]
            self._connecting = True
            self._connected = False
            self._client_id = None
            self._next_state_id = 0
            self._state_times.clear()
            self._rtt_ms = None
            self._error_key = ''
            self._connect_deadline = time.monotonic() + _CONNECT_TIMEOUT
            self._next_request_time = time.monotonic() + (
                0.15 if sent_disconnect else 0.0
            )

    def disconnect(self) -> None:
        self._send_disconnect()
        with self._lock:
            self._connecting = False
            self._connected = False
            self._client_id = None
            self._target = None
            self._error_key = ''

    def send_state(self, buttons: int, h: float, v: float) -> None:
        with self._lock:
            if not self._connected or self._client_id is None:
                return
            if self._target is None:
                return
            client_id = self._client_id
            target = self._target
            state_id = self._next_state_id
            self._next_state_id = (state_id + 1) & 0xFF
            self._state_times[state_id] = time.monotonic()
            if len(self._state_times) > 60:
                oldest = min(self._state_times)
                self._state_times.pop(oldest, None)
            sock = self._socket
        if sock is None:
            return
        h_raw = max(0, min(255, int((h + 1.0) * 0.5 * 255.0)))
        v_raw = max(0, min(255, int((v + 1.0) * 0.5 * 255.0)))
        packet = bytes(
            [_PKT_STATE2, client_id, 1, state_id, buttons & 0xFF, h_raw, v_raw]
        )
        try:
            sock.sendto(packet, target)
        except OSError:
            pass

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self._lock:
            servers = [
                {'address': addr, 'port': port, 'name': info['name']}
                for (addr, port), info in self._servers.items()
                if now - info['seen'] <= _SERVER_TTL
            ]
            servers.sort(key=lambda item: (item['name'].lower(), item['address']))
            return {
                'servers': servers,
                'connecting': self._connecting,
                'connected': self._connected,
                'client_id': self._client_id,
                'target': self._target,
                'target_name': self._target_name,
                'error_key': self._error_key,
                'rtt_ms': self._rtt_ms,
            }

    def _send_disconnect(self) -> None:
        with self._lock:
            client_id = self._client_id
            target = self._target
            was_connected = self._connected
        if not was_connected or client_id is None or target is None:
            return
        if self._socket is None:
            return
        try:
            self._socket.sendto(bytes([_PKT_DISCONNECT, client_id]), target)
        except OSError:
            pass

    def _run(self) -> None:
        sock = self._socket
        if sock is None:
            return
        next_scan = 0.0
        while not self._stop.is_set():
            now = time.monotonic()

            if now >= next_scan:
                self._send_query(sock)
                next_scan = now + _SCAN_INTERVAL

            payload = None
            target = None
            with self._lock:
                if self._connecting and self._target is not None:
                    target = self._target
                    if now >= self._next_request_time:
                        payload = self._id_request(self._name)
                        self._next_request_time = now + _REQUEST_RETRY
                    if now > self._connect_deadline:
                        self._connecting = False
                        if not self._connected:
                            self._error_key = 'BSRemote.errorTimeout'

            if payload is not None and target is not None:
                try:
                    sock.sendto(payload, target)
                except OSError:
                    pass

            try:
                import select

                readable, _, _ = select.select([sock], [], [], 0.05)
            except (OSError, ValueError):
                break
            if not readable:
                continue

            while True:
                try:
                    data, addr = sock.recvfrom(2048)
                except (BlockingIOError, InterruptedError):
                    break
                except OSError:
                    return
                self._handle(data, addr)

    @staticmethod
    def _send_query(sock: socket.socket) -> None:
        destinations = {('255.255.255.255', _PORT)}
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect(('8.8.8.8', 80))
            local_ip = probe.getsockname()[0]
            probe.close()
            destinations.add((local_ip.rsplit('.', 1)[0] + '.255', _PORT))
        except OSError:
            pass
        for destination in destinations:
            try:
                sock.sendto(bytes([_PKT_GAME_QUERY]), destination)
            except OSError:
                pass

    @staticmethod
    def _id_request(name: str) -> bytes:
        return (
            bytes(
                [
                    _PKT_ID_REQUEST,
                    _PROTOCOL_VERSION,
                    _REQUEST_ID & 0xFF,
                    (_REQUEST_ID >> 8) & 0xFF,
                    _REQUEST_V2,
                ]
            )
            + name.encode('utf-8')[:100]
        )

    def _handle(self, data: bytes, addr: tuple[str, int]) -> None:
        if not data:
            return
        kind = data[0]

        if kind == _PKT_GAME_RESPONSE:
            name = data[1:].split(b'\0', 1)[0].decode('utf-8', 'replace')
            with self._lock:
                self._servers[(addr[0], addr[1])] = {
                    'name': name or addr[0],
                    'seen': time.monotonic(),
                }
            return

        if kind == _PKT_ID_RESPONSE:
            if len(data) < 3:
                return
            with self._lock:
                if self._target is None or addr != self._target:
                    return
                self._client_id = data[1]
                self._connected = True
                self._connecting = False
                self._next_state_id = 0
                self._state_times.clear()
                self._rtt_ms = None
                self._error_key = ''
            return

        if kind == _PKT_DISCONNECT:
            code = data[1] if len(data) > 1 else 3
            with self._lock:
                if self._target is not None and addr != self._target:
                    return
                self._connected = False
                self._connecting = False
                self._client_id = None
                self._error_key = _ERROR_KEYS.get(code, 'BSRemote.errorLost')
            return

        if kind == _PKT_STATE_ACK:
            next_id = data[1] if len(data) > 1 else -1
            acked_id = (next_id - 1) & 0xFF
            with self._lock:
                sent = self._state_times.pop(acked_id, None)
                if sent is None and self._state_times:
                    acked_id = max(self._state_times)
                    sent = self._state_times.pop(acked_id, None)
                if sent is not None:
                    self._rtt_ms = (time.monotonic() - sent) * 1000.0
            return

        if kind == _PKT_DISCONNECT_ACK:
            with self._lock:
                self._connected = False
                self._client_id = None
                self._state_times.clear()
                self._rtt_ms = None


class BSRemoteWindow(bui.Window):

    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 640
        self._height = 620
        self._scroll_width = self._width - 60 - 15
        self._scroll_height = self._height - 260 - 25

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=(
                    1.0 if uiscale is babase.UIScale.SMALL else
                    1.05 if uiscale is babase.UIScale.MEDIUM else 1.0
                ),
            )
        )

        self._client = get_client()

        self._last_keys: tuple | None = None
        self._rows: list[bui.Widget] = []
        self._disconnect_btn: bui.Widget | None = None
        self._entered_activity = False

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 30),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('BSRemote.title'),
            scale=0.95,
            color=_theme.get_color('COLOR_TERTIARY'),
        )

        self._back_btn = back_button(
            parent=self._root_widget,
            position=(45, self._height - 46),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=self._back_btn)

        label_x = 40
        field_x = label_x + 90
        field_w = self._width - field_x - 40
        connect_w = 110
        connect_x = field_x + field_w - connect_w

        name = str(babase.app.config.get('BSRemote PlayerName', 'The Spaz'))

        bui.textwidget(
            parent=self._root_widget,
            position=(label_x, self._height - 86),
            size=(0, 0),
            text=get_lang_text('BSRemote.name'),
            scale=0.8,
            h_align='left',
            v_align='center',
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        self._name_field = bui.textwidget(
            parent=self._root_widget,
            position=(field_x, self._height - 103),
            size=(field_w, 52),
            text=name,
            editable=True,
            maxwidth=field_w - 10,
            shadow=0.3,
            flatness=1.0,
            v_align='center',
            corner_scale=0.7,
            color=_theme.get_color('COLOR_TERTIARY'),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(label_x, self._height - 137),
            size=(0, 0),
            text=get_lang_text('BSRemote.ip'),
            scale=0.8,
            h_align='left',
            v_align='center',
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        self._ip_field = bui.textwidget(
            parent=self._root_widget,
            position=(field_x, self._height - 154),
            size=(field_w - connect_w + 37, 52),
            text='',
            editable=True,
            maxwidth=field_w - connect_w + 27,
            shadow=0.3,
            flatness=1.0,
            v_align='center',
            corner_scale=0.7,
            color=_theme.get_color('COLOR_TERTIARY'),
            on_submit_call=self._connect_manual,
        )
        self._connect_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(connect_x + 6, self._height - 154),
            size=(connect_w, 52),
            label=get_lang_text('BSRemote.connect'),
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=self._connect_manual,
        )

        self._status_text = bui.textwidget(
            parent=self._root_widget,
            position=(label_x, self._height - 200),
            size=(0, 0),
            text=get_lang_text('BSRemote.searching'),
            scale=0.7,
            h_align='left',
            v_align='center',
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=((self._width - self._scroll_width) * 0.5, 59),
            size=(self._scroll_width, self._scroll_height),
            selection_loops_to_parent=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._col = bui.columnwidget(
            parent=self._scroll,
            selection_loops_to_parent=True,
        )

        self._timer = babase.AppTimer(
            0.25, babase.WeakCallStrict(self._refresh), repeat=True
        )
        self._refresh()

    def _refresh(self) -> None:
        if not self._root_widget.exists():
            self._timer = None  # type: ignore[assignment]
            if not self._client.snapshot()['connected']:
                stop_client()
            return

        state = self._client.snapshot()
        connected = bool(state['connected'])

        if state['error_key']:
            status = get_lang_text(state['error_key'])
            status_color = (1.0, 0.4, 0.4)
        elif connected:
            status = get_lang_text('BSRemote.connectedAs').format(
                id=state['client_id']
            )
            status_color = (0.3, 1.0, 0.3)
        elif state['connecting']:
            status = get_lang_text('BSRemote.connecting').format(
                name=state['target_name']
            )
            status_color = (0.6, 0.9, 1.0)
        elif state['servers']:
            status = get_lang_text('BSRemote.found').format(
                n=len(state['servers'])
            )
            status_color = _theme.get_color('COLOR_PRIMARY')
        else:
            status = get_lang_text('BSRemote.searching')
            status_color = _theme.get_color('COLOR_PRIMARY')

        bui.textwidget(edit=self._status_text, text=status, color=status_color)

        if connected and self._disconnect_btn is None:
            self._disconnect_btn = bui.buttonwidget(
                parent=self._root_widget,
                position=(self._width * 0.5 - 68, self._height - 216),
                size=(180, 34),
                label=get_lang_text('BSRemote.disconnect'),
                autoselect=True,
                color=(0.65, 0.2, 0.2),
                textcolor=(1.0, 1.0, 1.0),
                on_activate_call=self._disconnect,
            )
        elif not connected and self._disconnect_btn is not None:
            self._disconnect_btn.delete()
            self._disconnect_btn = None

        if connected and not self._entered_activity:
            self._entered_activity = True
            babase.apptimer(0.2, babase.CallStrict(self._enter_mode))

        keys = tuple(
            (server['address'], server['port'], server['name'])
            for server in state['servers']
        )
        if keys != self._last_keys:
            self._last_keys = keys
            self._rebuild_rows(state['servers'])

    def _enter_mode(self) -> None:
        self._close(keep_client=True)
        babase.apptimer(0.2, babase.CallStrict(enter_bsremote_mode))

    def _rebuild_rows(self, servers: list[dict]) -> None:
        for row in self._rows:
            row.delete()
        self._rows = []

        if not servers:
            self._rows.append(
                bui.textwidget(
                    parent=self._col,
                    size=(self._scroll_width - 20, 40),
                    text=get_lang_text('BSRemote.none'),
                    color=_theme.get_color('COLOR_TERTIARY'),
                    h_align='center',
                    v_align='center',
                )
            )
            return

        for server in servers:
            label = f"{server['name']}  ({server['address']})"
            row = bui.textwidget(
                parent=self._col,
                size=(self._scroll_width - 20, 40),
                text=label,
                color=(0.7, 1.0, 0.7, 1.0),
                maxwidth=self._scroll_width - 40,
                h_align='left',
                v_align='center',
                flatness=1.0,
                selectable=True,
                click_activate=True,
                on_activate_call=bui.CallStrict(self._connect_server, server),
            )
            bui.widget(edit=row, allow_preserve_selection=False)
            self._rows.append(row)

    def _read_name(self) -> str:
        name = str(bui.textwidget(query=self._name_field)).strip() or 'The Spaz'
        babase.app.config['BSRemote PlayerName'] = name
        babase.app.config.commit()
        return name

    def _connect_server(self, server: dict) -> None:
        _close_party_window()
        self._client.connect(
            server['address'], server['port'], self._read_name()
        )

    def _connect_manual(self) -> None:
        address = str(bui.textwidget(query=self._ip_field)).strip()
        if not address:
            return
        _close_party_window()
        babase.app.config['BSRemote LastIP'] = address
        babase.app.config.commit()
        self._client.connect(address, _PORT, self._read_name())

    def _disconnect(self) -> None:
        self._client.disconnect()

    def _close(self, keep_client: bool = False) -> None:
        self._timer = None  # type: ignore[assignment]
        if not keep_client and not self._client.snapshot()['connected']:
            stop_client()
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class Player(bs.Player['Team']):
    """Player for the BSRemote activity"""


class Team(bs.Team[Player]):
    """Team for the BSRemote activity"""


class BsRemoteActivity(bs.CoopGameActivity[Player, Team]):

    name = 'BsRemote'
    tips: list[str | bs.GameTip] = []
    default_music = bs.MusicType.GRAND_ROMP

    def get_score_type(self) -> str:
        return 'time'

    def get_instance_display_string(self, *, langstr: bool = False) -> Any:
        if langstr:
            return babase.Lstr(value='BsRemote')
        return 'BsRemote'

    def get_instance_scoreboard_display_string(
        self, *, langstr: bool = False
    ) -> Any:
        if langstr:
            return babase.Lstr(value='BsRemote')
        return 'BsRemote'

    def get_instance_description(self) -> str:
        return get_lang_text(self._desc_key)

    def get_instance_description_short(self) -> str:
        return get_lang_text(self._desc_key)

    def __init__(self, settings: dict) -> None:
        self._desc_key = random.choice(_DESC_KEYS)
        self._light_level = 1.0
        self._base_tint = (1.0, 1.0, 1.0)
        self._disco_enabled = False
        self._disco_timer: Any = None
        self._state_timer: bs.AppTimer | None = None
        self._remote_botsets: list = []
        self._activate_text: bs.Node | None = None
        self._ping_text: bs.Node | None = None
        self._ping_timer: Any = None
        self._music_timer: Any = None
        self._bots_enabled = True
        self._allow_level_info = True
        self._lr = 0.0
        self._ud = 0.0
        self._buttons = 0
        super().__init__(settings)

    @override
    def on_transition_in(self) -> None:
        global _current_music_type

        bs.Activity.on_transition_in(self)

        self._map = self._map_type()
        if _config_bool(_CFG_MUSIC_RANDOM, True):
            if _current_music_type not in _MUSIC_TYPES:
                _current_music_type = random.choice(_MUSIC_TYPES)
        else:
            selected = _config_str(_CFG_MUSIC, 'GrandRomp')
            if selected == '':
                _current_music_type = ''
            else:
                _current_music_type = (
                    selected if selected in _MUSIC_TYPES else 'GrandRomp'
                )
        try:
            bs.setmusic(
                bs.MusicType(_current_music_type) if _current_music_type else None,
                continuous=True,
            )
        except Exception:
            pass

    @override
    def on_begin(self) -> None:
        global _current_map_name, _current_light_level, _level_info_shown

        self._allow_level_info = not _level_info_shown
        _level_info_shown = True
        super().on_begin()

        _current_map_name = self.map.name
        self._bots_enabled = _config_bool(_CFG_BOTS, True)
        gnode = self.globalsnode
        self._base_tint = tuple(gnode.tint)
        config = MAP_SETTINGS.get(_current_map_name, {})
        if 'lights' in config:
            self._light_level = float(config['lights'])
        else:
            self._light_level = random.uniform(0.65, 1.0)
        _current_light_level = self._light_level

        if config.get('camera') == 'rotate':
            gnode.camera_mode = 'rotate'
        elif config.get('position') and config.get('target'):
            try:
                import _babase

                _babase.set_camera_manual(True)
                _babase.set_camera_position(*config['position'])
                _babase.set_camera_target(*config['target'])
            except Exception:
                pass

        self._apply_lights()

        self._state_timer = bs.AppTimer(
            _STATE_INTERVAL, bs.WeakCallStrict(self._tick_state), repeat=True
        )

        if not _controls_hint_shown:
            self.show_controls_hint()

        if _showcase_bot_names and self._bots_enabled:
            for index, name in enumerate(list(_showcase_bot_names)):
                _showcase_spawn_timers.append(
                    bs.Timer(
                        3.0 + index * 1.0,
                        bs.WeakCallStrict(self._spawn_bot, name),
                    )
                )
        if _config_bool(_CFG_DISCO, False):
            self.set_disco_enabled(random.random() < 0.5)
        else:
            self.set_disco_enabled(False)

        try:
            self._ping_text = bs.newnode(
                'text',
                attrs={
                    'text': get_lang_text('BSRemote.ping').format(ms='--'),
                    'maxwidth': 400,
                    'scale': 0.9,
                    'vr_depth': 100,
                    'position': (0, 18),
                    'h_align': 'center',
                    'v_align': 'bottom',
                    'v_attach': 'bottom',
                    'color': (0.7, 0.7, 0.7),
                    'shadow': 1.0,
                    'flatness': 0.5,
                    'host_only': True,
                },
            )
            self._ping_timer = bs.AppTimer(
                0.5, bs.WeakCallStrict(self._update_ping), repeat=True
            )
        except Exception:
            self._ping_text = None

        self._start_music_rotation()

    def _start_music_rotation(self) -> None:
        if not _config_bool(_CFG_MUSIC_RANDOM, True):
            self._music_timer = None
            return
        self._music_timer = bs.AppTimer(
            random.uniform(90.0, 150.0),
            bs.WeakCallStrict(self._rotate_music),
        )

    def _rotate_music(self) -> None:
        global _current_music_type

        if not _config_bool(_CFG_MUSIC_RANDOM, True):
            self._music_timer = None
            return
        choices = [item for item in _MUSIC_TYPES if item != _current_music_type]
        if not choices:
            choices = list(_MUSIC_TYPES)
        _current_music_type = random.choice(choices)
        _start_music_now(_current_music_type)
        self._music_timer = bs.AppTimer(
            random.uniform(90.0, 150.0),
            bs.WeakCallStrict(self._rotate_music),
        )

    def _update_ping(self) -> None:
        if self._ping_text is None or _client is None:
            return
        try:
            if not self._ping_text.exists():
                self._ping_text = None
                return
            state = _client.snapshot()
            rtt = state.get('rtt_ms')
            if not state.get('connected') or rtt is None:
                self._ping_text.text = get_lang_text('BSRemote.ping').format(
                    ms='--'
                )
                self._ping_text.color = (0.7, 0.7, 0.7)
                return
            ms = int(round(rtt))
            if ms < 80:
                color = (0.3, 1.0, 0.4)
            elif ms < 160:
                color = (1.0, 0.9, 0.3)
            else:
                color = (1.0, 0.3, 0.3)
            self._ping_text.text = get_lang_text('BSRemote.ping').format(
                ms=ms
            )
            self._ping_text.color = color
        except Exception:
            pass

    def show_controls_hint(self) -> None:
        if self._activate_text is not None:
            return
        try:
            with self.context:
                self._activate_text = bs.newnode(
                    'text',
                    attrs={
                        'text': get_lang_text('BSRemote.activateControls'),
                        'maxwidth': 900,
                        'scale': 1.2,
                        'vr_depth': 100,
                        'position': (0, 60),
                        'h_align': 'center',
                        'v_align': 'center',
                        'v_attach': 'bottom',
                        'color': (1.0, 1.0, 1.0),
                        'shadow': 1.0,
                        'flatness': 0.5,
                        'host_only': True,
                    },
                )
                bs.animate(
                    self._activate_text, 'opacity', {0.4: 0.0, 1.2: 1.0}
                )
                bs.animate(
                    self._activate_text,
                    'scale',
                    {0.0: 1.0, 0.6: 1.22, 1.2: 1.0},
                    loop=True,
                )
        except Exception:
            import traceback

            traceback.print_exc()
            self._activate_text = None

    def _hide_activate_text(self) -> None:
        if self._activate_text is not None:
            try:
                if self._activate_text.exists():
                    self._activate_text.delete()
            except Exception:
                pass
            self._activate_text = None

    def _show_remaining_achievements(self) -> None:
        return

    def _show_info(self) -> None:
        if self._allow_level_info:
            super()._show_info()

    def _show_scoreboard_info(self) -> None:
        if self._allow_level_info:
            super()._show_scoreboard_info()

    def _show_tip(self) -> None:
        if self._allow_level_info:
            super()._show_tip()

    def _preload_achievements(self) -> None:
        return

    def _apply_lights(self) -> None:
        value = max(0.0, min(1.0, self._light_level))
        self.globalsnode.tint = tuple(
            channel * value for channel in self._base_tint
        )

    def set_light_level(self, level: float) -> None:
        global _current_light_level

        self._light_level = max(0.0, min(1.0, float(level)))
        _current_light_level = self._light_level
        if not self._disco_enabled:
            self._apply_lights()

    def set_disco_enabled(self, enabled: bool) -> None:
        self._disco_enabled = bool(enabled)
        if not self._disco_enabled:
            self._disco_timer = None
            self._apply_lights()
            return
        speed = max(0.1, _config_float(_CFG_DISCO_SPEED, 0.4))
        try:
            self._disco_timer = bs.Timer(
                speed, bs.WeakCallStrict(self._disco_tick), repeat=True
            )
        except Exception:
            self._disco_timer = babase.AppTimer(
                speed, bs.WeakCallStrict(self._disco_tick), repeat=True
            )

    def _disco_tick(self) -> None:
        if not self._disco_enabled:
            return
        value = max(0.0, min(1.0, self._light_level))
        self.globalsnode.tint = (
            random.uniform(0.0, 1.0) * value,
            random.uniform(0.0, 1.0) * value,
            random.uniform(0.0, 1.0) * value,
        )

    def _handle_input(self, kind: str, value: Any) -> None:
        if kind == 'lr':
            self._lr = max(-1.0, min(1.0, float(value)))
        elif kind == 'ud':
            self._ud = max(-1.0, min(1.0, float(value)))
        elif kind == 'run':
            if float(value) > 0.0:
                self._buttons |= _BTN_RUN
            else:
                self._buttons &= ~_BTN_RUN
        else:
            bit = {
                'jump': _BTN_JUMP,
                'punch': _BTN_PUNCH,
                'throw': _BTN_THROW,
                'bomb': _BTN_BOMB,
            }.get(kind)
            if bit is None:
                return
            if value:
                self._buttons |= bit
            else:
                self._buttons &= ~bit

    def _tick_state(self) -> None:
        if _client is None:
            return
        _client.send_state(self._buttons, self._lr, -self._ud)

    @override
    def spawn_player(self, player: bs.Player) -> Any:
        global _controls_hint_shown

        _controls_hint_shown = True
        self._hide_activate_text()
        actor = super().spawn_player(player)
        try:
            player.resetinput()
        except Exception:
            pass
        self._assign_controls(player)
        try:
            if actor is not None and actor.node.exists():
                actor.node.delete()
        except Exception:
            pass
        player.actor = None
        return actor

    def _assign_controls(self, player: bs.Player) -> None:
        input_type = bs.InputType
        try:
            player.assigninput(
                input_type.LEFT_RIGHT,
                lambda value: self._handle_input('lr', value),
            )
            player.assigninput(
                input_type.UP_DOWN,
                lambda value: self._handle_input('ud', value),
            )
            player.assigninput(
                input_type.RUN,
                lambda value: self._handle_input('run', value),
            )
            for name, kind in (
                ('JUMP', 'jump'),
                ('PUNCH', 'punch'),
                ('BOMB', 'bomb'),
                ('PICK_UP', 'throw'),
            ):
                press = getattr(input_type, f'{name}_PRESS')
                release = getattr(input_type, f'{name}_RELEASE')
                player.assigninput(
                    press, lambda kind=kind: self._handle_input(kind, True)
                )
                player.assigninput(
                    release, lambda kind=kind: self._handle_input(kind, False)
                )
        except Exception:
            import traceback

            traceback.print_exc()

    def respawn_player(self, player: bs.Player, respawn_time: Any = None) -> None:
        return

    @override
    def on_expire(self) -> None:
        self._disco_timer = None
        self._state_timer = None
        self._ping_timer = None
        self._music_timer = None
        self._ping_text = None
        self._hide_activate_text()
        for bot_set in list(self._remote_botsets):
            try:
                bot_set.clear()
            except Exception:
                pass
        self._remote_botsets.clear()
        try:
            import _babase

            _babase.set_camera_manual(False)
        except Exception:
            pass
        super().on_expire()

    def _spawn_random(self) -> None:
        self._spawn_bot(None)

    def _spawn_bot(self, name: str | None = None) -> None:
        if bs.get_foreground_host_activity() is not self:
            return
        if not self._bots_enabled:
            return
        name = name or random.choice(_character_names())
        position = self._spawn_position()
        try:
            from bascenev1lib.actor.spazbot import DemoBot, DemoSpazBotSet

            with self.context:
                bot_set = DemoSpazBotSet()
                DemoBot.randomize_traits(name)
                bot_set.spawn_bot(DemoBot, position, 0.0)
            self._remote_botsets.append(bot_set)
            print(
                f'[BsRemote] bot spawned {name} at {position}',
                flush=True,
            )
        except Exception:
            import traceback

            traceback.print_exc()

    def _despawn_bots(self) -> None:
        activity = bs.get_foreground_host_activity()
        if activity is None:
            return
        with activity.context:
            for bot_set in list(self._remote_botsets):
                try:
                    bot_set.clear()
                except Exception:
                    pass
        self._remote_botsets.clear()
        babase.screenmessage(
            get_lang_text('BSRemote.despawnBots'), color=(0.8, 0.8, 0.8)
        )

    @staticmethod
    def _spawn_position() -> tuple[float, float, float]:
        try:
            map_class = bs.get_map_class(_current_map_name)
            points = getattr(getattr(map_class, 'defs', None), 'points', {})
            candidates = [
                point
                for key, point in points.items()
                if key.startswith('bot_spawn') and len(point) >= 3
            ]
            if not candidates:
                candidates = [
                    point
                    for key, point in points.items()
                    if key.startswith('spawn') and len(point) >= 3
                ]
            if candidates:
                point = random.choice(candidates)
                return (
                    float(point[0]) + random.uniform(-1.5, 1.5),
                    float(point[1]),
                    float(point[2]) + random.uniform(-1.5, 1.5),
                )
        except Exception:
            pass
        return (0.0, 3.0, 0.0)

    def _on_light_drag(self, value: float) -> None:
        self.set_light_level(value)

    def _on_light_change(self, value: float) -> None:
        self.set_light_level(value)


def _showcase_available_maps() -> list[str]:
    names = [name for name in _available_maps() if name != _current_map_name]
    return names or _available_maps()


def _showcase_change_map(session: Any) -> None:
    map_name = random.choice(_showcase_available_maps())
    try:
        with session.context:
            session.setactivity(
                bs.newactivity(BsRemoteActivity, {'map': map_name})
            )
    except Exception:
        pass


def _random_bot_count() -> int:
    return random.choices(
        [2, 3, 4, 5, 6, 8],
        weights=[30, 25, 20, 12, 8, 5],
    )[0]


def _showcase_spawn_wave(activity: Any) -> None:
    remaining = _SHOWCASE_MAX_BOTS - len(_showcase_bot_names)
    if remaining <= 0:
        return
    if not activity._bots_enabled:
        return
    count = min(remaining, _random_bot_count())
    print(
        f'[BsRemote] showcase wave: {count} bot(s) scheduled',
        flush=True,
    )
    for index in range(count):
        name = random.choice(_character_names())
        _showcase_bot_names.append(name)
        _showcase_spawn_timers.append(
            bs.Timer(
                0.5 + index * 1.0,
                bs.WeakCallStrict(activity._spawn_bot, name),
            )
        )


def _schedule_next_map() -> None:
    global _next_map_name, _next_map_at

    names = [name for name in _available_maps() if name != _current_map_name]
    if not names:
        names = _available_maps()
    _next_map_name = random.choice(names)
    _next_map_at = babase.apptime() + random.uniform(18.0, 35.0)


def _map_cycle_tick() -> None:
    global _next_map_name, _map_cycle_timer

    session = bs.get_foreground_host_session()
    if not isinstance(session, BsRemoteSession):
        _map_cycle_timer = None
        return
    activity = bs.get_foreground_host_activity()
    if not isinstance(activity, BsRemoteActivity):
        return
    if not _config_bool(_CFG_RANDOM_MAP, True):
        return
    if not _next_map_name:
        _schedule_next_map()
    remaining = max(0, int(round(_next_map_at - babase.apptime())))
    if remaining > 0:
        return
    map_name = _next_map_name
    _next_map_name = ''
    try:
        with session.context:
            session.setactivity(
                bs.newactivity(BsRemoteActivity, {'map': map_name})
            )
    except Exception:
        pass


def _start_map_cycle() -> None:
    global _map_cycle_timer
    if _map_cycle_timer is not None:
        return
    _map_cycle_timer = bs.Timer(1.0, _map_cycle_tick, repeat=True)


def _showcase_tick() -> None:
    global _showcase_timer

    session = bs.get_foreground_host_session()
    if not isinstance(session, BsRemoteSession):
        _showcase_timer = None
        _showcase_bot_names.clear()
        try:
            stop_client()
        except Exception:
            pass
        return
    activity = bs.get_foreground_host_activity()
    if not isinstance(activity, BsRemoteActivity):
        return

    _showcase_spawn_wave(activity)


def _start_showcase() -> None:
    global _showcase_timer
    if _showcase_timer is not None:
        return
    _showcase_timer = bs.Timer(7.0, _showcase_tick, repeat=True)
    _start_map_cycle()


def _stop_showcase() -> None:
    global _showcase_timer, _map_cycle_timer, _next_map_name, _next_map_at
    _showcase_timer = None
    _map_cycle_timer = None
    _next_map_name = ''
    _next_map_at = 0.0
    _showcase_bot_names.clear()
    _showcase_spawn_timers.clear()
    try:
        stop_client()
    except Exception:
        pass


def _character_names() -> list[str]:
    classic = babase.app.classic
    if classic is None:
        return ['Spaz']
    try:
        names = sorted(classic.spaz_appearances.keys())
        return names or ['Spaz']
    except Exception:
        return ['Spaz']


class BSRemoteMusicPickerWindow(bui.Window):

    def __init__(self, config: Any) -> None:
        self._config = config
        width = 420
        height = 440
        super().__init__(
            root_widget=bui.containerwidget(
                size=(width, height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=1.0,
            )
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(width * 0.5, height - 24),
            size=(0, 0),
            text=get_lang_text('BSRemote.music'),
            scale=0.95,
            h_align='center',
            v_align='center',
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        close_btn = back_button(
            parent=self._root_widget,
            position=(26, height - 40),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=close_btn)

        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 30),
            size=(width - 70, height - 90),
            selection_loops_to_parent=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        col = bui.columnwidget(
            parent=scroll,
            selection_loops_to_parent=True,
        )

        current = _config_str(_CFG_MUSIC, 'GrandRomp')
        col_w = width - 140
        for music_type in _MUSIC_TYPES:
            button = bui.buttonwidget(
                parent=col,
                position=(6, 0),
                size=(col_w, 34),
                label=_music_type_name(music_type),
                autoselect=True,
                color=(
                    _theme.get_color('COLOR_ACCENT')
                    if music_type == current
                    else _theme.get_color('COLOR_BUTTON')
                ),
                textcolor=_theme.get_color('COLOR_TERTIARY'),
                on_activate_call=bui.CallStrict(
                    self._select, music_type
                ),
            )
            if music_type == current:
                bui.containerwidget(edit=col, selected_child=button)
            bui.textwidget(parent=col, text='', size=(col_w, 5))

        no_music_btn = bui.buttonwidget(
            parent=col,
            position=(6, 0),
            size=(col_w, 34),
            label=get_lang_text('BSRemote.noMusic'),
            autoselect=True,
            color=(
                _theme.get_color('COLOR_ACCENT')
                if current == ''
                else _theme.get_color('COLOR_BUTTON')
            ),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=bui.CallStrict(self._select, ''),
        )
        if current == '':
            bui.containerwidget(edit=col, selected_child=no_music_btn)

    def _select(self, music_type: str) -> None:
        self._config._select_music(music_type)
        self._close()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
        try:
            if self._config is not None:
                self._config._build_content()
        except Exception:
            pass



class BSRemoteMapPickerWindow(bui.Window):

    def __init__(self, config: Any) -> None:
        self._config = config
        maps = list(config._maps)
        cols = 3
        btn_w = 120.0
        btn_h = 64.0
        gap = 14.0
        rows = (len(maps) + cols - 1) // cols
        sub_w = cols * (btn_w + gap * 2)
        sub_h = rows * (btn_h + gap * 2) + 10
        width = sub_w + 76
        height = 440.0
        scroll_h = height - 100

        super().__init__(
            root_widget=bui.containerwidget(
                size=(width, height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=1.0,
            )
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(width * 0.5, height - 24),
            size=(0, 0),
            text=get_lang_text('BSRemote.map'),
            scale=0.95,
            h_align='center',
            v_align='center',
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        close_btn = back_button(
            parent=self._root_widget,
            position=(26, height - 40),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=close_btn)

        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 30),
            size=(width - 60, scroll_h),
            border_opacity=0.4,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        bui.containerwidget(edit=scroll, claims_left_right=True)
        sub = bui.containerwidget(
            parent=scroll, size=(sub_w, sub_h), background=False
        )

        current = config._maps[config._map_index]
        for index, name in enumerate(maps):
            row = index // cols
            col = index % cols
            x = col * (btn_w + gap * 2) + gap
            y = sub_h - (row + 1) * (btn_h + gap * 2) + 10
            button = bui.buttonwidget(
                parent=sub,
                position=(x, y),
                size=(btn_w, btn_h),
                button_type='square',
                texture=_map_preview_texture(name),
                mesh_opaque=bui.getmesh('level_select_button_opaque'),
                mesh_transparent=bui.getmesh('level_select_button_transparent'),
                mask_texture=bui.gettexture('mapPreviewMask'),
                color=(1.0, 1.0, 1.0),
                label='',
                autoselect=True,
                extra_touch_border_scale=0.0,
                on_activate_call=bui.CallStrict(self._select, name),
            )
            bui.widget(edit=button, allow_preserve_selection=False)
            bui.textwidget(
                parent=sub,
                position=(x + btn_w * 0.5, y - 10),
                size=(0, 0),
                text=name,
                draw_controller=button,
                h_align='center',
                v_align='center',
                scale=0.6,
                maxwidth=btn_w + 20,
                color=_theme.get_color('COLOR_PRIMARY'),
            )
            if name == current:
                bui.containerwidget(
                    edit=sub, selected_child=button, visible_child=button
                )

    def _select(self, name: str) -> None:
        self._config._select_map(name)
        self._close()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


def _start_music_now(music_type: str) -> None:
    try:
        classic = babase.app.classic
        if classic is not None:
            classic.music.do_play_music(
                music_type or None, mode=classic.MusicPlayMode.REGULAR
            )
            return
    except Exception:
        import traceback

        traceback.print_exc()
    try:
        bs.setmusic(
            bs.MusicType(music_type) if music_type else None,
            continuous=False,
        )
    except Exception:
        pass


def _music_type_name(music_type: str) -> str:
    if not music_type:
        return get_lang_text('BSRemote.noMusic')
    try:
        names = bui.app.lang.get_resource('soundtrackTypeNames') or {}
        return str(names.get(music_type, music_type))
    except Exception:
        return music_type


def _map_preview_texture(name: str) -> Any:
    try:
        texture = bs.get_map_class(name).get_preview_texture()
        if texture is not None:
            return texture
    except Exception:
        pass
    return bui.gettexture('empty')


class BSRemoteConfigWindow(bui.Window):

    def __init__(self) -> None:
        width = 370
        height = 430
        super().__init__(
            root_widget=bui.containerwidget(
                size=(width, height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=1.0,
            )
        )

        self._width = width
        self._height = height
        self._col_w = width - 90
        self._maps = _available_maps()
        self._map_index = 0
        selected = _config_str(_CFG_MAP, 'The Pad')
        if selected in self._maps:
            self._map_index = self._maps.index(selected)
        elif _current_map_name in self._maps:
            self._map_index = self._maps.index(_current_map_name)

        bui.textwidget(
            parent=self._root_widget,
            position=(width * 0.5, height - 24),
            size=(0, 0),
            text=get_lang_text('BSRemote.config'),
            scale=0.95,
            h_align='center',
            v_align='center',
            color=_theme.get_color('COLOR_TERTIARY'),
        )

        back = back_button(
            parent=self._root_widget,
            position=(26, height - 40),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back)

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 24),
            size=(width - 60, height - 88),
            selection_loops_to_parent=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._col = bui.columnwidget(
            parent=self._scroll,
            selection_loops_to_parent=True,
        )
        self._build_content()

    def _build_content(self) -> None:
        if self._col.exists():
            self._col.delete()
        self._col = bui.columnwidget(
            parent=self._scroll,
            selection_loops_to_parent=True,
        )
        col_w = self._col_w

        self._disco_check = bui.checkboxwidget(
            parent=self._col,
            size=(col_w, 38),
            maxwidth=col_w - 10,
            scale=0.85,
            text=get_lang_text('BSRemote.disco'),
            value=_config_bool(_CFG_DISCO, False),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_value_change_call=self._on_disco,
        )

        if _config_bool(_CFG_DISCO, False):
            bui.textwidget(
                parent=self._col,
                size=(col_w, 26),
                maxwidth=col_w,
                text=get_lang_text('BSRemote.discoSpeed'),
                color=_theme.get_color('COLOR_TERTIARY'),
                h_align='left',
            )
            bui.textwidget(parent=self._col, text='', size=(col_w, 7))
            bui.sliderwidget(
                parent=self._col,
                size=(col_w, 28),
                min_value=0.1,
                max_value=2.0,
                increment=0.1,
                value=_config_float(_CFG_DISCO_SPEED, 0.4),
                autoselect=True,
                on_drag_call=self._on_speed,
                on_change_call=self._on_speed,
            )
        bui.textwidget(parent=self._col, text='', size=(col_w, 10))

        self._bots_check = bui.checkboxwidget(
            parent=self._col,
            size=(col_w, 38),
            maxwidth=col_w - 10,
            scale=0.85,
            text=get_lang_text('BSRemote.spawnBots'),
            value=_config_bool(_CFG_BOTS, True),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_value_change_call=self._on_bots,
        )
        bui.textwidget(parent=self._col, text='', size=(col_w, 10))

        self._random_check = bui.checkboxwidget(
            parent=self._col,
            size=(col_w, 38),
            maxwidth=col_w - 10,
            scale=0.85,
            text=get_lang_text('BSRemote.randomMap'),
            value=_config_bool(_CFG_RANDOM_MAP, True),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_value_change_call=self._on_random_map,
        )

        if not _config_bool(_CFG_RANDOM_MAP, True):
            self._add_map_selector(col_w)
        bui.textwidget(parent=self._col, text='', size=(col_w, 10))

        self._music_random_check = bui.checkboxwidget(
            parent=self._col,
            size=(col_w, 38),
            maxwidth=col_w - 10,
            scale=0.85,
            text=get_lang_text('BSRemote.randomMusic'),
            value=_config_bool(_CFG_MUSIC_RANDOM, True),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_value_change_call=self._on_music_random,
        )

        if not _config_bool(_CFG_MUSIC_RANDOM, True):
            music_name = _config_str(_CFG_MUSIC, 'GrandRomp')
            bui.textwidget(
                parent=self._col,
                size=(col_w, 26),
                maxwidth=col_w,
                text=get_lang_text('BSRemote.music'),
                color=_theme.get_color('COLOR_TERTIARY'),
                h_align='left',
            )
            bui.textwidget(parent=self._col, text='', size=(col_w, 6))
            self._music_btn = bui.buttonwidget(
                parent=self._col,
                position=(0, 0),
                size=(min(col_w, 240), 40),
                label=_music_type_name(music_name),
                autoselect=True,
                color=_theme.get_color('COLOR_BUTTON'),
                textcolor=_theme.get_color('COLOR_TERTIARY'),
                on_activate_call=self._open_music_picker,
            )
        bui.textwidget(parent=self._col, text='', size=(col_w, 10))

        bui.imagewidget(
            parent=self._col,
            size=(col_w - 20, 1),
            texture=bui.gettexture('white'),
            color=_theme.get_color('COLOR_ACCENT'),
            opacity=0.25,
        )
        bui.textwidget(parent=self._col, text='', size=(col_w, 12))

        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(col_w, 220), 40),
            label=get_lang_text('BSRemote.resetConfig'),
            autoselect=True,
            color=(0.6, 0.1, 0.1),
            textcolor=(1.0, 1.0, 1.0),
            on_activate_call=self._reset_config,
        )

    def _add_map_selector(self, col_w: float) -> None:
        map_name = self._maps[self._map_index]
        button = bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(col_w, 140), 70),
            autoselect=True,
            button_type='square',
            texture=_map_preview_texture(map_name),
            mesh_opaque=bui.getmesh('level_select_button_opaque'),
            mesh_transparent=bui.getmesh('level_select_button_transparent'),
            mask_texture=bui.gettexture('mapPreviewMask'),
            color=(1.0, 1.0, 1.0),
            label='',
            on_activate_call=self._open_map_picker,
        )
        bui.textwidget(
            parent=self._col,
            size=(col_w, 26),
            text=map_name,
            draw_controller=button,
            h_align='center',
            v_align='center',
            scale=0.75,
            maxwidth=col_w - 10,
            color=_theme.get_color('COLOR_PRIMARY'),
        )
        bui.textwidget(parent=self._col, text='', size=(col_w, 6))

    def _on_bots(self, value: bool) -> None:
        _config_set(_CFG_BOTS, bool(value))
        activity = bs.get_foreground_host_activity()
        if isinstance(activity, BsRemoteActivity):
            activity._bots_enabled = bool(value)
            if not value:
                _showcase_bot_names.clear()
                activity._despawn_bots()

    def _on_disco(self, value: bool) -> None:
        _config_set(_CFG_DISCO, bool(value))
        activity = bs.get_foreground_host_activity()
        if isinstance(activity, BsRemoteActivity):
            if value:
                activity.set_disco_enabled(random.random() < 0.5)
            else:
                activity.set_disco_enabled(False)
        self._build_content()

    def _on_speed(self, value: float) -> None:
        _config_set(_CFG_DISCO_SPEED, round(float(value), 2))
        activity = bs.get_foreground_host_activity()
        if isinstance(activity, BsRemoteActivity) and activity._disco_enabled:
            activity.set_disco_enabled(True)

    def _on_random_map(self, value: bool) -> None:
        global _next_map_name

        _config_set(_CFG_RANDOM_MAP, bool(value))
        if value:
            _schedule_next_map()
        else:
            _next_map_name = ''
            _config_set(_CFG_MAP, self._maps[self._map_index])
        self._build_content()

    def _on_music_random(self, value: bool) -> None:
        global _current_music_type

        _config_set(_CFG_MUSIC_RANDOM, bool(value))
        activity = bs.get_foreground_host_activity()
        if value:
            _current_music_type = random.choice(_MUSIC_TYPES)
        else:
            selected = _config_str(_CFG_MUSIC, 'GrandRomp')
            if selected == '':
                _current_music_type = ''
            else:
                _current_music_type = (
                    selected if selected in _MUSIC_TYPES else 'GrandRomp'
                )
        try:
            _start_music_now(_current_music_type)
        except Exception:
            pass
        if isinstance(activity, BsRemoteActivity):
            if value:
                activity._start_music_rotation()
            else:
                activity._music_timer = None
        self._build_content()

    def _select_music(self, music_type: str) -> None:
        global _current_music_type

        if music_type and music_type not in _MUSIC_TYPES:
            return
        _config_set(_CFG_MUSIC, music_type)
        _current_music_type = music_type
        activity = bs.get_foreground_host_activity()
        if isinstance(activity, BsRemoteActivity):
            activity._music_timer = None
        _start_music_now(music_type)

    def _open_music_picker(self) -> None:
        BSRemoteMusicPickerWindow(self)

    def _open_map_picker(self) -> None:
        BSRemoteMapPickerWindow(self)

    def _select_map(self, name: str) -> None:
        if name in self._maps:
            self._map_index = self._maps.index(name)
        _config_set(_CFG_MAP, name)
        if not _config_bool(_CFG_RANDOM_MAP, True):
            session = bs.get_foreground_host_session()
            if session is not None:
                try:
                    with session.context:
                        session.setactivity(
                            bs.newactivity(
                                BsRemoteActivity, {'map': name}
                            )
                        )
                except Exception:
                    pass
        self._build_content()


    def _reset_config(self) -> None:
        for key, value in (
            (_CFG_BOTS, True),
            (_CFG_DISCO, False),
            (_CFG_DISCO_SPEED, 0.4),
            (_CFG_RANDOM_MAP, True),
            (_CFG_MAP, 'The Pad'),
            (_CFG_MUSIC_RANDOM, True),
            (_CFG_MUSIC, 'GrandRomp'),
        ):
            _config_set(key, value)
        activity = bs.get_foreground_host_activity()
        if isinstance(activity, BsRemoteActivity):
            activity._bots_enabled = True
            activity.set_disco_enabled(False)
        _schedule_next_map()
        self._map_index = 0
        babase.apptimer(0.05, self._refresh_after_reset)

    def _refresh_after_reset(self) -> None:
        if not self._root_widget.exists():
            return
        for widget, value in (
            (self._bots_check, True),
            (self._disco_check, False),
            (self._random_check, True),
        ):
            try:
                bui.checkboxwidget(edit=widget, value=value)
            except Exception:
                pass
        self._build_content()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


def open_config_window() -> None:
    try:
        BSRemoteConfigWindow()
    except Exception:
        import traceback

        traceback.print_exc()
        babase.screenmessage('BsRemote config failed', color=(1.0, 0.4, 0.4))


def _stop_controlling() -> None:
    global _controls_hint_shown

    _controls_hint_shown = False
    session = bs.get_foreground_host_session()
    if session is not None:
        with session.context:
            for sessionplayer in list(session.sessionplayers):
                try:
                    sessionplayer.remove_from_game()
                except Exception:
                    pass
    activity = bs.get_foreground_host_activity()
    if isinstance(activity, BsRemoteActivity):
        activity.show_controls_hint()


def _exit_bsremote() -> None:
    try:
        stop_client()
    except Exception:
        pass
    session = bs.get_foreground_host_session()
    if session is None:
        return
    with session.context:
        session.end()


def _menu_resume(window: Any) -> None:
    window._resume()


def _menu_config(window: Any) -> None:
    window._resume_and_call(open_config_window)


def _menu_stop_control(window: Any) -> None:
    window._resume_and_call(_stop_controlling)


def _menu_exit(window: Any) -> None:
    window._resume_and_call(_exit_bsremote)


def _build_bsremote_menu(window: Any) -> None:
    root = window._root_widget
    for child in root.get_children():
        child.delete()

    uiscale = bui.app.ui_v1.uiscale
    scale = (
        2.15
        if uiscale is babase.UIScale.SMALL
        else 1.6 if uiscale is babase.UIScale.MEDIUM else 1.0
    )

    session = bs.get_foreground_host_session()
    is_controlling = bool(
        getattr(session, 'sessionplayers', None)
    ) if session is not None else False

    entries = [
        ('BSRemote.resume', _menu_resume, None),
        ('BSRemote.config', _menu_config, None),
    ]
    if is_controlling:
        entries.append(('BSRemote.stopControl', _menu_stop_control, None))
    entries.append(('BSRemote.exit', _menu_exit, (0.6, 0.1, 0.1)))

    width = 250
    height = 106 + (len(entries) - 1) * 58
    bui.containerwidget(edit=root, size=(width, height), scale=scale)

    v = height - 60.0
    first = None
    prefix = getattr(window, 'main_window_id_prefix', 'bsremote')
    for index, (key, call, color) in enumerate(entries):
        kwargs: dict[str, Any] = {
            'parent': root,
            'id': f'{prefix}|bsremote{index}',
            'position': (width * 0.5 - 100, v),
            'size': (200, 48),
            'label': get_lang_text(key),
            'autoselect': True,
            'on_activate_call': bui.CallStrict(call, window),
        }
        if color is not None:
            kwargs['color'] = color
            kwargs['textcolor'] = (1.0, 0.72, 0.7)
        button = bui.buttonwidget(**kwargs)
        if first is None:
            first = button
        v -= 58
    if first is not None:
        bui.containerwidget(edit=root, cancel_button=first)


def _install_menu_patch() -> None:
    try:
        from bauiv1lib.ingamemenu import InGameMenuWindow

        if getattr(InGameMenuWindow, '_bsremote_patch', False):
            return
        original = InGameMenuWindow._refresh

        def refresh(self) -> None:
            try:
                activity = bs.get_foreground_host_activity()
                if isinstance(activity, BsRemoteActivity):
                    _build_bsremote_menu(self)
                    return
            except Exception:
                pass
            original(self)

        InGameMenuWindow._refresh = refresh
        InGameMenuWindow._bsremote_patch = True
    except Exception:
        pass


class _DirectChooser:

    def __init__(self, sessionplayer: bs.SessionPlayer) -> None:
        self._sessionplayer = sessionplayer

    def getplayer(self) -> bs.SessionPlayer:
        return self._sessionplayer

    def get_color(self) -> tuple[float, float, float]:
        return (1.0, 1.0, 1.0)

    def get_highlight(self) -> tuple[float, float, float]:
        return (0.5, 0.5, 0.5)

    def get_character_name(self) -> str:
        return 'Spaz'

    def get_cloud_look_json(self) -> None:
        return None

    def get_name_depiction_json(self) -> None:
        return None


class BsRemoteSession(bs.Session):

    def __init__(self) -> None:
        global _controls_hint_shown, _level_info_shown

        _controls_hint_shown = False
        _level_info_shown = False
        super().__init__()

        classic = babase.app.classic
        self.campaign = (
            classic.getcampaign('Challenges') if classic is not None else None
        )
        self.campaign_level_name = _LEVEL_NAME
        self.tournament_id = None
        self._current_game_instance = None
        self._next_game_instance = None
        self._next_game_level_name = None

        if _config_bool(_CFG_RANDOM_MAP, True):
            map_name = random.choice(_available_maps())
        else:
            map_name = _config_str(_CFG_MAP, 'The Pad') or random.choice(
                _available_maps()
            )
        self.setactivity(bs.newactivity(BsRemoteActivity, {'map': map_name}))
        _start_showcase()

    @override
    def _request_player(self, sessionplayer: bs.SessionPlayer) -> bool:
        if self._ending:
            return False
        if sessionplayer in self.sessionplayers:
            return True
        self.sessionplayers.append(sessionplayer)
        try:
            with self.context:
                self._add_chosen_player(_DirectChooser(sessionplayer))
        except Exception:
            import traceback

            traceback.print_exc()
            if sessionplayer in self.sessionplayers:
                self.sessionplayers.remove(sessionplayer)
            return False
        return True

    @override
    def get_custom_menu_entries(self) -> list[dict]:
        return [
            {
                'label': get_lang_text('BSRemote.debugTitle'),
                'call': bui.CallStrict(open_config_window),
            }
        ]

    @override
    def on_activity_end(self, activity: bs.Activity, results: Any) -> None:
        from bascenev1._activitytypes import EndSessionActivity

        if isinstance(activity, EndSessionActivity):
            _stop_showcase()
            return
        self.end()


def _available_maps() -> list[str]:
    names = list(_MAP_NAMES)
    classic = babase.app.classic
    if classic is not None:
        try:
            unowned = set(classic.store.get_unowned_maps())
            owned = [name for name in names if name not in unowned]
            if owned:
                names = owned
        except Exception:
            pass
    valid = []
    for name in names:
        try:
            bs.get_map_class(name)
            valid.append(name)
        except Exception:
            continue
    return valid or ['The Pad']


def enter_bsremote_mode() -> None:
    classic = babase.app.classic
    if classic is None:
        babase.screenmessage('BsRemote unavailable', color=(1, 0, 0))
        stop_client()
        return

    _close_party_window()
    _install_menu_patch()

    from bascenev1 import Level, get_map_class

    try:
        campaign = classic.campaigns['Challenges']
        campaign._levels = [
            level for level in campaign._levels if level.name != _LEVEL_NAME
        ]
        classic.custom_coop_practice_games = [
            game
            for game in classic.custom_coop_practice_games
            if game != f'Challenges:{_LEVEL_NAME}'
        ]
    except Exception:
        pass

    map_name = random.choice(_available_maps())
    preview_texture = None
    try:
        preview_texture = get_map_class(map_name).get_preview_texture_spec()
    except Exception:
        pass

    try:
        if preview_texture is not None:
            level = Level(
                name=_LEVEL_NAME,
                gametype=BsRemoteActivity,
                settings={'map': map_name},
                preview_texture=preview_texture,
            )
        else:
            level = Level(
                name=_LEVEL_NAME,
                gametype=BsRemoteActivity,
                settings={'map': map_name},
                preview_texture_name='',
            )
        classic.add_coop_practice_level(level)
    except Exception:
        import traceback

        traceback.print_exc()

    try:
        classic.save_ui_state()
    except Exception:
        pass
    try:
        babase.app.ui_v1.clear_main_window()
    except Exception:
        pass
    try:
        stack = bui.get_special_widget('overlay_stack')
        for child in list(stack.get_children()):
            try:
                child.delete()
            except Exception:
                pass
    except Exception:
        pass

    def _fade_end() -> None:
        try:
            bs.new_host_session(BsRemoteSession)
        except Exception:
            import traceback

            traceback.print_exc()
            babase.screenmessage('BsRemote failed to start', color=(1, 0, 0))
            stop_client()

    try:
        babase.fade_screen(False, endcall=_fade_end)
    except Exception:
        import traceback

        traceback.print_exc()
        babase.screenmessage('BsRemote failed to start', color=(1, 0, 0))
        stop_client()
