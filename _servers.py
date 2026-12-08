# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import json
import logging
import os
from typing import Any

import babase
import bauiv1 as bui

import time

from ._constants import (
    LAST_SERVERS_FILE, BLOCKED_SERVERS_FILE, CFG_NAME_MAX_RECENT_SERVERS,
    JSONS_DEFAULT_INDENT_FILE, MY_DIRECTORY,
)
from ._storage import get_lang_text, lparty_config, format_relative_time
from ._theme import _theme
from ._misc import ThemedOverlayWindow, popup_header, list_row_text_pair, peek_button, join_button, empty_list_message
from ._filter import ServerViewOverlay, _Modal, _Card


_LOG = logging.getLogger(__name__)

_recent_servers_monitor_timer: Any = None
_recent_servers_monitor_connected_name: str | None = None
_recent_servers_monitor_connected_address: str | None = None
_recent_servers_monitor_connected_port: int | None = None
_recent_servers_monitor_was_connected: bool = False


def _load() -> list[dict[str, Any]]:
    try:
        if os.path.exists(LAST_SERVERS_FILE):
            with open(LAST_SERVERS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as exc:
        _LOG.exception('[lastservers] load failed: %s', exc)
    return []


def _save(servers: list[dict[str, Any]]) -> None:
    try:
        if not os.path.exists(MY_DIRECTORY):
            os.makedirs(MY_DIRECTORY)
        with open(LAST_SERVERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(servers, f, indent=JSONS_DEFAULT_INDENT_FILE)
    except Exception as exc:
        _LOG.exception('[lastservers] save failed: %s', exc)


def record_server(name: str, address: str, port: int) -> None:
    """Record a server entry, replacing the oldest if at capacity"""
    if not address:
        return
    max_count = int(lparty_config.get(CFG_NAME_MAX_RECENT_SERVERS, 5))
    servers = _load()
    now = time.time()

    # If already exists, move it to the top with updated timestamp
    for i, entry in enumerate(servers):
        if entry.get('address') == address and entry.get('port') == port:
            servers.pop(i)
            servers.insert(0, {
                'name': name or entry.get('name', ''),
                'address': address,
                'port': port,
                'timestamp': now,
            })
            _save(servers)
            return

    if len(servers) >= max_count:
        oldest_idx = min(range(len(servers)), key=lambda i: servers[i].get('timestamp', 0))
        servers.pop(oldest_idx)

    servers.insert(0, {'name': name, 'address': address, 'port': port, 'timestamp': now})

    _save(servers)
    _LOG.debug('[lastservers] recorded "%s" %s:%d', name, address, port)


def _blocked_key(address: str, port: int) -> str:
    return f'{address}:{port}'


def _load_blocked() -> list[dict[str, Any]]:
    try:
        if os.path.exists(BLOCKED_SERVERS_FILE):
            with open(BLOCKED_SERVERS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
    except Exception as exc:
        _LOG.exception('[blockedservers] load failed: %s', exc)
    return []


def _save_blocked(servers: list[dict[str, Any]]) -> None:
    try:
        if not os.path.exists(MY_DIRECTORY):
            os.makedirs(MY_DIRECTORY)
        with open(BLOCKED_SERVERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(servers, f, indent=JSONS_DEFAULT_INDENT_FILE)
    except Exception as exc:
        _LOG.exception('[blockedservers] save failed: %s', exc)


def _blocked_keys_set() -> set[str]:
    """Return the set of 'address:port' keys currently blocked."""
    return {str(e.get('key', '')) for e in _load_blocked()}


def is_server_blocked(address: str, port: int) -> bool:
    return _blocked_key(address, port) in _blocked_keys_set()


def block_server(name: str, address: str, port: int) -> None:
    """Block a server by address/port; no-op if already blocked."""
    if not address:
        return
    key = _blocked_key(address, port)
    blocked = _load_blocked()
    for entry in blocked:
        if entry.get('key') == key:
            return
    blocked.insert(0, {
        'key': key,
        'name': name or address,
        'address': address,
        'port': port,
        'timestamp': time.time(),
    })
    _save_blocked(blocked)
    _LOG.debug('[blockedservers] blocked "%s" %s:%d', name, address, port)


def unblock_server(address: str, port: int) -> None:
    key = _blocked_key(address, port)
    blocked = _load_blocked()
    remaining = [e for e in blocked if e.get('key') != key]
    if len(remaining) != len(blocked):
        _save_blocked(remaining)


class LastServersWindow(ThemedOverlayWindow):

    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def __init__(
        self,
        party_window: bui.Window | None = None,
        servers: list[dict[str, Any]] | None = None,
        title: str = '',
    ) -> None:
        self._party_window = party_window
        width, height = 400, 380
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.8 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )

        super().__init__(width=width, height=height, scale=scale, close_call=self.close)
        accent_color = _theme.get_color('COLOR_ACCENT')

        popup_header(
            root_widget=self._root_widget,
            width=width,
            height=height,
            title=title or get_lang_text('RecentServers.title'),
            text_color=self._text_color,
            btn_color=self._btn_color,
            close_call=self.close,
        )

        scroll_width = width - 65
        scroll_height = height - 73
        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=((width - scroll_width) / 2, 20),
            size=(scroll_width, scroll_height),
            color=accent_color,
            capture_arrows=True,
        )
        _servers = servers if servers is not None else sorted(
            _load(), key=lambda e: e.get('timestamp', 0), reverse=True
        )
        content_h = max(60, len(_servers) * 56 + 10)
        self._container = bui.containerwidget(
            parent=scroll,
            size=(width - 71, content_h),
            background=False,
        )
        self._build_list(_servers)

    def _relative_time(self, ts: float) -> str:
        return format_relative_time(ts, prefix='RecentServers', fallback='')

    def _build_list(self, servers: list[dict[str, Any]]) -> None:
        if not servers:
            empty_list_message(
                parent=self._container,
                width=self._width,
                text=get_lang_text('RecentServers.empty'),
            )
            return

        row_h = 50
        gap = 6
        total = len(servers)
        for i, entry in enumerate(servers):
            y = (total - 1 - i) * (row_h + gap) + 6
            name = entry.get('name') or entry.get('address', '?')
            addr = entry.get('address', '')
            port = entry.get('port', 0)
            ts = entry.get('timestamp', 0)
            date_str = self._relative_time(ts) if ts else ''

            list_row_text_pair(
                parent=self._container,
                y=y,
                row_h=row_h,
                primary_text=name,
                secondary_text=date_str,
                text_color=self._text_color,
                width=self._width,
            )

            peek_btn = peek_button(
                parent=self._container,
                size=(row_h - 8, row_h - 8),
                position=(self._width - 188, y + 4),
            )
            bui.buttonwidget(
                edit=peek_btn,
                on_activate_call=lambda a=addr, p=port, n=name, b=peek_btn: self._peek(a, p, n, b),
            )

            join_button(
                parent=self._container,
                size=(58, row_h - 8),
                position=(self._width - 142, y + 4),
                on_activate_call=lambda a=addr, p=port: self._join(a, p),
            )

    def _peek(self, address: str, port: int, name: str, btn: bui.Widget) -> None:
        if btn.exists():
            ServerViewOverlay(address=address, port=port, source_widget=btn, name=name)

    def _join(self, address: str, port: int) -> None:
        try:
            from bascenev1 import connect_to_party
            self.close()
            if self._party_window is not None:
                self._party_window.close()
            connect_to_party(address, int(port), False)
        except Exception as exc:
            _LOG.exception('[lastservers] join failed: %s', exc)
            babase.screenmessage(
                get_lang_text('RecentServers.joinFailed'),
                color=(1.0, 0.3, 0.3),
            )


class BlockedServersWindow:
    """Lists blocked servers as a modal similar to the filter editor."""

    W = 320
    H = 330

    def __init__(self, title: str = '') -> None:
        w, h = self.W, self.H
        self._modal = _Modal(
            w, h, title or get_lang_text('ServerBlock.title'),
            subtitle=get_lang_text('ServerBlock.hint'))
        root = self._root = self._modal.root
        pal = self._modal.pal

        sx = 12.0
        sw = w - 24
        self._modal.card(sx, 20, sw, 204, 10, kind='field')
        self._scroll = bui.scrollwidget(
            parent=root, position=(sx, 20), size=(sw, 204),
            color=pal['accent'], border_opacity=0.0, background=False,
            center_small_content_horizontally=False)
        self._col = bui.columnwidget(
            parent=self._scroll, border=0, left_border=0, margin=0)
        self._build_list()

    def _build_list(self) -> None:
        pal = self._modal.pal
        row_w = self.W - 2 * 18 - 6
        servers = sorted(
            _load_blocked(), key=lambda e: e.get('timestamp', 0), reverse=True)
        if not servers:
            row = bui.containerwidget(parent=self._col, size=(row_w, 34),
                                      background=False)
            bui.textwidget(
                parent=row, position=(-14, 9), size=(row_w, 16),
                text=get_lang_text('ServerBlock.noServers'), scale=0.7,
                h_align='left', v_align='center', maxwidth=160,
                color=pal['light'])
            return
        for entry in servers:
            name = entry.get('name') or entry.get('address', '?')
            addr = entry.get('address', '')
            port = entry.get('port', 0)
            row = bui.containerwidget(parent=self._col, size=(row_w, 48),
                                      background=False)
            bui.textwidget(
                parent=row, position=(-32, 24), size=(row_w, 16), text=name,
                scale=0.7, h_align='left', v_align='center', maxwidth=155,
                color=pal['text'])
            bui.textwidget(
                parent=row, position=(-32, 8), size=(row_w, 16),
                text=f'{addr}:{port}', scale=0.45, h_align='left',
                v_align='center', maxwidth=200, color=pal['light'])
            card = _Card(row, row_w - 96, 8, 88, 28, 8)
            card.recolor((0.75, 0.18, 0.18), (0.42, 0.07, 0.07))
            bui.buttonwidget(
                parent=row, position=(row_w - 96, 8), size=(88, 28),
                texture=bui.gettexture('empty'),
                label=get_lang_text('ServerBlock.unblock'),
                textcolor=(1, 1, 1), text_scale=0.55, autoselect=True,
                on_activate_call=bui.CallStrict(self._unblock, addr, port))

    def _unblock(self, address: str, port: int) -> None:
        unblock_server(address, port)
        bui.getsound('gunCocking').play()
        babase.screenmessage(
            get_lang_text('ServerBlock.unblocked'), color=(0.4, 1.0, 0.5))
        self._modal.close()
        if _load_blocked():
            BlockedServersWindow()


def _recent_servers_monitor_tick() -> None:
    """Detect leaving a connected server and record it as recent"""
    global _recent_servers_monitor_connected_name, _recent_servers_monitor_connected_address, _recent_servers_monitor_connected_port, _recent_servers_monitor_was_connected
    try:
        import bascenev1 as bs
        info = bs.get_connection_to_host_info_2()
        connected = info is not None and bool(getattr(info, 'address', None))
        name = getattr(info, 'name', '') if info is not None else ''
        address = getattr(info, 'address', '') if info is not None else ''
        port = getattr(info, 'port', 0) if info is not None else 0
        if connected and address:
            _recent_servers_monitor_connected_name = name
            _recent_servers_monitor_connected_address = address
            _recent_servers_monitor_connected_port = port
        elif not connected and _recent_servers_monitor_was_connected \
                and _recent_servers_monitor_connected_address:
            record_server(
                _recent_servers_monitor_connected_name or '',
                _recent_servers_monitor_connected_address,
                _recent_servers_monitor_connected_port or 0,
            )
            _recent_servers_monitor_connected_name = None
            _recent_servers_monitor_connected_address = None
            _recent_servers_monitor_connected_port = None
        _recent_servers_monitor_was_connected = connected
    except Exception as exc:
        _LOG.exception('[lastservers] monitor tick failed: %s', exc)


def start_recent_servers_monitor() -> None:
    global _recent_servers_monitor_timer
    if _recent_servers_monitor_timer is not None:
        return
    try:
        _recent_servers_monitor_timer = babase.AppTimer(
            1.0, babase.CallStrict(_recent_servers_monitor_tick), repeat=True
        )
    except Exception as exc:
        _LOG.exception('[lastservers] monitor start failed: %s', exc)


def stop_recent_servers_monitor() -> None:
    """Stop the global monitor so it can be restarted after a reload"""
    global _recent_servers_monitor_timer
    if _recent_servers_monitor_timer is not None:
        try:
            _recent_servers_monitor_timer.cancel()
        except Exception:
            pass
        _recent_servers_monitor_timer = None