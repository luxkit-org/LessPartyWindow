# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from enum import Enum
from itertools import count
from threading import Thread
import time
import weakref

import babase
import bauiv1 as bui
from bauiv1lib.confirm import ConfirmWindow
from bauiv1lib.gather._gather import GatherWindow
from bauiv1lib.gather.publictab import PublicGatherTab
from bauiv1lib.popup import PopupMenuWindow, PopupWindow
from bauiv1lib.tabs import TabRow

from ._constants import (
    CFG_NAME_GLOBAL_GATHER,
    CFG_NAME_PLAYER_FINDER_MODE,
    V2_LOGO,
)
from ._storage import (
    lparty_config,
    get_lang_text,
    format_relative_time,
    update_lparty_config,
    add_friend,
    remove_friend,
    load_friends,
    load_saved_server_favorites,
)
from ._info import (
    load_blacklist, load_blacklist_ordered, set_blocked, is_blocked,
    find_friend_entry_by_name,
)
from ._network import (
    api,
)
from ._misc import (
    spinner, spinner_set_visible, _get_popup_window_scale, hard_wrap_text,
)
from ._theme import _global_theme, _theme


class _JoinMode(Enum):
    """Modes for the custom tabs on the public gather join tab"""

    SERVERS = 'servers'
    SEARCH = 'search'
    FAVORITES = 'favorites'
    RECENTS = 'recents'


_OFFSCREEN = 100000.0

_DEBUG = False

_ROW_BATCH = 12

_WIDGET_ID_SEQ = count(1)


def _widget_ref(widget):
    try:
        return weakref.ref(widget)
    except TypeError:
        return widget


def _resolve_widget(value):
    return value() if isinstance(value, weakref.ref) else value


def _v2_name(entry) -> str:
    if isinstance(entry, dict):
        return str(entry.get('name', '') or '')
    return str(entry or '')


def _profile_name(entry) -> str:
    if isinstance(entry, dict):
        return str(entry.get('profile', '') or '') or _v2_name(entry)
    return _v2_name(entry)


def _player_label(v2: str, profile: str) -> str:
    shown = f'{V2_LOGO}{v2}' if v2 else profile
    if profile and profile != v2:
        return f'{shown}  |  {profile}'
    return shown


class _GatherPlayerSearch:
    """Player search results rendered in the existing gather scroll"""

    MODE_PLAYERS = 'players'
    MODE_SERVERS = 'servers'
    MODE_FAVORITES = 'favorites'
    MODE_RECENTS = 'recents'

    def __init__(
        self,
        tab: PublicGatherTab,
        region_width: float,
        region_height: float,
    ) -> None:
        self._tab = tab
        self._rows: list[bui.Widget] = []
        self._hits: list[dict] = []
        self._pinned_hits: list[dict] = []
        self._all_players: list[dict] = []
        self._all_servers: list[dict] = []
        self._all_favorites: list[dict] = []
        self._all_recents: list[dict] = []
        self._lookup_targets: set = set()
        self._lookup_blocked: set = set()
        self._render_token = 0
        self._render_gen = None
        self._all_loaded = False
        self._loading = False
        self._query = ''
        self._total_servers = 0
        self._pagination_widgets: list[bui.Widget] = []
        self._auto_scanned = False
        self._search_scroll: bui.Widget | None = None
        self._scroll_pos = (0.0, 0.0)
        self._is_active = False
        self._mode = bui.app.ui_v1.window_states.get(
            ('GatherPlayerSearch', 'mode'), self.MODE_PLAYERS
        )
        self._last_search_mode = self._mode
        self._last_ping_refresh = 0.0
        self._friends_mode = bui.app.ui_v1.window_states.get(
            ('GatherPlayerSearch', 'friends_mode'),
            lparty_config.get(CFG_NAME_PLAYER_FINDER_MODE, 'friends'),
        )
        self._online_count = 0
        self._friend_menu_open = False
        self._action_popup_open = False
        self._action_player: str | None = None
        self._request_seq = 0
        self._last_scan_time: dict[str, float] = {}
        self._scan_ttl = 15.0
        self._header_widgets: list[tuple[bui.Widget, str, tuple]] = []
        self._no_results_text: bui.Widget | None = None
        self._c_width = 0.0
        self._c_height = 0.0
        self._last_ui_filter_state = self._ui_filter_state()
        self._build(region_width, region_height)

    def _build(self, region_width: float, region_height: float) -> None:
        sub_scroll_width = min(1200, region_width - 80)
        sub_scroll_height = (region_height - 20) - 125
        self._sub_scroll_width = sub_scroll_width
        self._col_w = sub_scroll_width - 40
        self._c_width = region_width
        c_width = region_width
        self._c_height = region_height - 20
        c_height = self._c_height
        scroll_x = (c_width - sub_scroll_width) * 0.5
        scroll_y = 7.0
        self._scroll_pos = (scroll_x, scroll_y)
        self._pagination_y = scroll_y - 55.0
        self._search_scroll = bui.scrollwidget(
            parent=self._tab._container,
            simple_culling_v=10,
            position=self._scroll_pos,
            size=(sub_scroll_width, sub_scroll_height - 50),
            claims_up_down=False,
            claims_left_right=True,
            autoselect=True,
            id=self._next_id(),
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )
        self._column = bui.containerwidget(
            parent=self._search_scroll,
            size=(self._col_w, 10),
            background=False,
            position=(0, 0),
        )
        self._status = bui.textwidget(
            parent=self._column,
            position=(self._col_w * 0.5, 120),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('gatherWindow.searchPlaceholder'),
            scale=0.85,
            color=_global_theme.get_color('COLOR_TERTIARY'),
            maxwidth=self._col_w - 40,
        )
        self._spinner = spinner(
            parent=self._search_scroll,
            position=(
                sub_scroll_width * 0.5 - 25,
                (sub_scroll_height - 50) * 0.5 - 25,
            ),
            size=(50, 50),
            visible=False,
        )
        self._no_results_text = bui.textwidget(
            parent=self._tab._container,
            text='',
            size=(0, 0),
            scale=0.9,
            flatness=1.0,
            shadow=0.0,
            h_align='center',
            v_align='top',
            color=(0.6, 0.6, 0.6),
            position=(self._c_width * 0.5, self._c_height * 0.5),
        )

        tab_y = c_height - 155
        mode_btn_pos = (
            c_width * 0.5 + sub_scroll_width * 0.5 - 95,
            tab_y - 9,
        )
        mode_label = (
            get_lang_text('PlayerFinder.filterServers')
            if self._mode == self.MODE_SERVERS
            else get_lang_text('PlayerFinder.filterPlayers')
        )
        self._mode_btn = bui.buttonwidget(
            parent=self._tab._container,
            position=mode_btn_pos,
            size=(90, 32),
            label=mode_label,
            autoselect=True,
            id=self._next_id(),
            color=_global_theme.get_color('COLOR_BUTTON'),
            textcolor=_global_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.65,
            on_activate_call=bui.WeakCallStrict(self._show_filter_popup),
        )
        friends_btn_pos = (scroll_x + 54, tab_y - 9)
        self._friends_btn = bui.buttonwidget(
            parent=self._tab._container,
            position=friends_btn_pos,
            size=(95, 32),
            label=get_lang_text('Button.friends'),
            color=(0.3, 0.5, 0.9),
            textcolor=(1, 1, 1),
            icon=bui.gettexture('cuteSpaz'),
            iconscale=0.8,
            autoselect=True,
            id=self._next_id(),
            on_activate_call=bui.WeakCallStrict(self._show_friends_menu),
        )
        add_btn_pos = (friends_btn_pos[0] + 95 + 12, tab_y - 8)
        self._add_btn = bui.buttonwidget(
            parent=self._tab._container,
            position=add_btn_pos,
            size=(26, 26),
            label='',
            texture=bui.gettexture('plusButton'),
            color=(1, 1, 1),
            autoselect=True,
            id=self._next_id(),
            on_activate_call=bui.WeakCallStrict(self._open_current_list_popup),
        )
        badge_pos = (scroll_x + 8, tab_y - 13)
        self._online_badge = bui.imagewidget(
            parent=self._tab._container,
            position=badge_pos,
            size=(40, 40),
            texture=bui.gettexture('usersButton'),
            color=(1, 1, 1),
        )
        counter_pos = (badge_pos[0] - 3, badge_pos[1] - 4)
        self._online_counter = bui.textwidget(
            parent=self._tab._container,
            position=counter_pos,
            size=(42, 42),
            h_align='center',
            v_align='center',
            text='0',
            scale=0.65,
            color=(0.3, 1.0, 0.4),
        )
        self._apply_friends_btn_style()
        self._header_widgets = [
            (self._mode_btn, 'button', mode_btn_pos),
            (self._friends_btn, 'button', friends_btn_pos),
            (self._add_btn, 'button', add_btn_pos),
            (self._online_badge, 'image', badge_pos),
            (self._online_counter, 'text', counter_pos),
        ]
        babase.apptimer(0.2, self._poll_filter)

    def _next_id(self) -> str:
        return f'lparty|g{next(_WIDGET_ID_SEQ)}'

    def _data_ready_for_mode(self) -> bool:
        if self._mode == self.MODE_SERVERS:
            return bool(self._all_servers)
        if self._mode == self.MODE_FAVORITES:
            return bool(self._all_favorites)
        if self._mode == self.MODE_RECENTS:
            return bool(self._all_recents)
        return self._all_loaded

    def _is_scan_fresh(self) -> bool:
        last = self._last_scan_time.get(self._mode, 0)
        return time.time() - last < self._scan_ttl

    def _mark_scan_time(self) -> None:
        self._last_scan_time[self._mode] = time.time()

    def _refresh_lookups(self) -> None:
        from ._servers import _blocked_keys_set

        try:
            self._lookup_targets = {
                self._normalize_name(n) for n in self._load_target_names()
            }
            self._lookup_targets.discard('')
        except Exception:
            self._lookup_targets = set()
        try:
            self._lookup_blocked = _blocked_keys_set()
        except Exception:
            self._lookup_blocked = set()

    def set_active(self, active: bool) -> None:
        self._is_active = active
        if self._search_scroll is not None and self._search_scroll.exists():
            pos = self._scroll_pos if active else (0, -_OFFSCREEN)
            bui.scrollwidget(edit=self._search_scroll, position=pos)
        show_header = active and self._mode not in (
            self.MODE_FAVORITES, self.MODE_RECENTS
        )
        off = (0, -_OFFSCREEN)
        for w, kind, pos in self._header_widgets:
            if w is None or not w.exists():
                continue
            p = pos if show_header else off
            if kind == 'button':
                bui.buttonwidget(edit=w, position=p)
            elif kind == 'image':
                bui.imagewidget(edit=w, position=p)
            else:
                bui.textwidget(edit=w, position=p)
        if not active:
            self._show_no_results(False)

    def clear_content(self) -> None:
        self._clear_rows()
        self._clear_pagination()
        self._show_loading_spinner(False)
        self._show_no_results(False)
        self._set_status(get_lang_text('gatherWindow.searchPlaceholder'))

    def _read_filter_text(self) -> str:
        filter_input = getattr(self._tab, '_filter_text', None)
        if filter_input is not None and filter_input.exists():
            return bui.textwidget(query=filter_input).strip()
        return ''

    def _auto_scan(self, force: bool = False) -> None:
        if self._mode == self.MODE_SERVERS:
            self._auto_scan_servers(force=force)
            return
        if self._mode == self.MODE_FAVORITES:
            self._auto_scan_favorites(force=force)
            return
        if self._mode == self.MODE_RECENTS:
            self._auto_scan_recents(force=force)
            return
        if not force and self._is_scan_fresh() and self._data_ready_for_mode():
            self._refresh_with_filters()
            return
        self._mark_scan_time()
        self._request_seq += 1
        my_seq = self._request_seq
        self._query = self._read_filter_text()
        self._loading = True
        self._hits = []
        self._pinned_hits = []
        self._set_status('')
        self._show_loading_spinner(True)
        self._clear_rows()
        self._clear_pagination()

        def _load_page(page: int) -> tuple:
            body, status = api('ballistica_players', {
                'page': str(page),
                'per_page': '500',
                'max': 'all',
            })
            if status != 200 or not isinstance(body, dict):
                return [], 1
            return body.get('servers', []), body.get('pages', 1)

        def _run_all() -> None:
            try:
                if not self._all_loaded:
                    servers, total_pages = _load_page(1)
                    servers = list(servers)
                    for page in range(2, total_pages + 1):
                        if my_seq != self._request_seq:
                            return
                        more, _ = _load_page(page)
                        servers.extend(more)
                    self._all_players = []
                    for s in servers:
                        addr = s.get('address', '')
                        port = s.get('port', 0)
                        sname = s.get('server_name', '?')
                        pcount = s.get('player_count', 0)
                        pmax = s.get('players_max', pcount)
                        for p in s.get('players', []):
                            p_name = _v2_name(p)
                            p_profile = _profile_name(p)
                            self._all_players.append({
                                'player_name': p_name,
                                'player_profile': p_profile,
                                '_nn': self._normalize_name(p_name),
                                '_np': self._normalize_name(p_profile),
                                'address': addr,
                                'port': port,
                                'server_name': sname,
                                'player_count': pcount,
                                'players_max': pmax,
                                'scanned_at': s.get('scanned_at', 0),
                            })
                    self._all_loaded = True
            except Exception:
                pass

            if my_seq != self._request_seq:
                return

            def _apply() -> None:
                if my_seq != self._request_seq:
                    return
                if not self._is_active:
                    self._loading = False
                    self._show_loading_spinner(False)
                    return
                self._loading = False
                self._show_loading_spinner(False)
                if self._all_loaded:
                    self._rebuild_hits()
                else:
                    self._hits = []
                self._update_ui()

            babase.pushcall(_apply, from_other_thread=True)

        Thread(target=_run_all, daemon=True).start()

    def _auto_scan_servers(self, force: bool = False) -> None:
        if not force and self._is_scan_fresh() and self._data_ready_for_mode():
            self._refresh_with_filters()
            return
        self._mark_scan_time()
        self._request_seq += 1
        my_seq = self._request_seq
        self._query = self._read_filter_text()
        self._loading = True
        self._all_servers = []
        self._hits = []
        self._set_status('')
        self._show_loading_spinner(True)
        self._clear_rows()
        self._clear_pagination()

        def _load_page(page: int) -> tuple:
            body, status = api('ballistica_players', {
                'page': str(page),
                'per_page': '100',
                'max': 'all',
            })
            if status != 200 or not isinstance(body, dict):
                return [], 1, 0
            hits = [s for s in body.get('servers', []) if s.get('players')]
            return hits, body.get('pages', 1), body.get('total_servers', 0)

        def _run() -> None:
            def _apply() -> None:
                if my_seq != self._request_seq:
                    return
                if not self._is_active:
                    self._loading = False
                    self._show_loading_spinner(False)
                    return
                self._apply_server_filter()
                self._loading = False
                self._show_loading_spinner(False)
                self._update_ui()

            try:
                hits, total_pages, total_servers = _load_page(1)
                if my_seq != self._request_seq:
                    return
                self._all_servers = list(hits)
                self._total_servers = total_servers
                if self._is_active:
                    babase.pushcall(_apply, from_other_thread=True)
                for page in range(2, total_pages + 1):
                    if my_seq != self._request_seq:
                        return
                    page_hits, _, _ = _load_page(page)
                    if my_seq != self._request_seq:
                        return
                    if page_hits:
                        self._all_servers = self._dedupe_server_hits(
                            self._all_servers + page_hits
                        )
                        if self._is_active:
                            babase.pushcall(_apply, from_other_thread=True)
            except Exception:
                if my_seq == self._request_seq and self._is_active:
                    babase.pushcall(_apply, from_other_thread=True)

        Thread(target=_run, daemon=True).start()

    def _load_favorites(self) -> list:
        return load_saved_server_favorites()

    def _auto_scan_favorites(self, force: bool = False) -> None:
        if not force and self._is_scan_fresh() and self._data_ready_for_mode():
            self._refresh_with_filters()
            return
        self._mark_scan_time()
        self._request_seq += 1
        my_seq = self._request_seq
        self._query = self._read_filter_text()
        self._loading = True
        self._hits = []
        self._all_favorites = []
        self._set_status('')
        self._clear_rows()
        self._clear_pagination()

        favorites = self._load_favorites()
        if not favorites:
            self._total_servers = 0
            self._loading = False
            self._show_loading_spinner(False)
            self._set_status(get_lang_text('gatherWindow.noResults'))
            self._update_ui()
            return

        self._show_loading_spinner(False)

        self._all_favorites = self._build_favorite_hits(favorites, {})
        self._total_servers = len(favorites)
        self._loading = False
        self._apply_favorites_filter()
        self._update_ui()

    def _load_recents(self) -> list:
        from ._servers import _load as _load_recent_servers
        entries = _load_recent_servers()
        if not isinstance(entries, list):
            return []
        return [
            {
                'key': f"{e.get('address', '')}:{e.get('port', 0)}",
                'name': e.get('name') or e.get('address', '?'),
                'address': e.get('address', ''),
                'port': int(e.get('port', -1) or -1),
                'timestamp': float(e.get('timestamp', 0) or 0),
            }
            for e in entries
            if e.get('address')
        ]

    def _auto_scan_recents(self, force: bool = False) -> None:
        if not force and self._is_scan_fresh() and self._data_ready_for_mode():
            self._refresh_with_filters()
            return
        self._mark_scan_time()
        self._request_seq += 1
        my_seq = self._request_seq
        self._query = self._read_filter_text()
        self._loading = True
        self._hits = []
        self._all_recents = []
        self._set_status('')
        self._clear_rows()
        self._clear_pagination()

        recents = self._load_recents()
        if not recents:
            self._total_servers = 0
            self._loading = False
            self._show_loading_spinner(False)
            self._set_status(get_lang_text('RecentServers.noServers'))
            self._update_ui()
            return

        self._show_loading_spinner(False)

        self._all_recents = self._build_recent_hits(recents, {})
        self._total_servers = len(recents)
        self._loading = False
        self._apply_recents_filter()
        self._update_ui()

    def _build_recent_hits(self, recents: list, live_map: dict) -> list:
        parties = getattr(self._tab, '_parties', {})
        hits: list = []
        for recent in recents:
            key = (recent['address'], recent['port'])
            live = live_map.get(key)
            party = parties.get(f'{recent["address"]}_{recent["port"]}') if parties else None
            if live is not None:
                players = live.get('players', [])
                hits.append({
                    'server_name': live.get('server_name') or recent['name'],
                    'address': recent['address'],
                    'port': recent['port'],
                    'players': players,
                    'player_count': live.get('player_count', len(players)),
                    'players_max': live.get('players_max', len(players)),
                    'ping': party.ping if party is not None else None,
                    'online': True,
                    'timestamp': recent.get('timestamp', 0),
                })
            else:
                hits.append({
                    'server_name': recent['name'],
                    'address': recent['address'],
                    'port': recent['port'],
                    'players': [],
                    'player_count': 0,
                    'players_max': 0,
                    'ping': None,
                    'online': True,
                    'timestamp': recent.get('timestamp', 0),
                })
        return hits

    def _build_favorite_hits(self, favorites: list, live_map: dict) -> list:
        parties = getattr(self._tab, '_parties', {})
        hits: list = []
        for fav in favorites:
            key = (fav['address'], fav['port'])
            live = live_map.get(key)
            party = parties.get(f'{fav["address"]}_{fav["port"]}') if parties else None
            if live is not None:
                players = live.get('players', [])
                hits.append({
                    'server_name': live.get('server_name') or fav['name'],
                    'address': fav['address'],
                    'port': fav['port'],
                    'players': players,
                    'player_count': live.get('player_count', len(players)),
                    'players_max': live.get('players_max', len(players)),
                    'ping': party.ping if party is not None else None,
                    'online': True,
                })
            else:
                hits.append({
                    'server_name': fav['name'],
                    'address': fav['address'],
                    'port': fav['port'],
                    'players': [],
                    'player_count': 0,
                    'players_max': 0,
                    'ping': None,
                    'online': True,
                })
        return hits

    def _ui_filter_state(self) -> tuple:
        return (
            GatherModified._filter_frozen,
            GatherModified._filter_hide_full,
            GatherModified._filter_hide_empty,
            GatherModified._filter_only_empty,
            GatherModified._filter_ffa,
            GatherModified._filter_teams,
            tuple(sorted(GatherModified._active_custom_filters)),
        )

    def _apply_ui_filters(self, hits: list) -> list:
        if GatherModified._filter_frozen:
            return hits
        result = []
        for h in hits:
            size = h.get('player_count', h.get('size', 0))
            size_max = h.get('players_max', h.get('size_max', 0))
            has_size_info = 'player_count' in h or 'size' in h
            if has_size_info:
                if GatherModified._filter_hide_full and size_max > 0 and size >= size_max:
                    continue
                if GatherModified._filter_hide_empty and size <= 0:
                    continue
                if GatherModified._filter_only_empty and size > 0:
                    continue
            name = (
                h.get('server_name', h.get('player_name', ''))
            ).lower()
            if GatherModified._filter_ffa and 'ffa' not in name:
                continue
            if GatherModified._filter_teams and 'team' not in name:
                continue
            for kw in GatherModified._active_custom_filters:
                if str(kw).lower() not in name:
                    break
            else:
                result.append(h)
        return result

    def _apply_favorites_filter(self) -> None:
        self._refresh_lookups()
        blocked = self._lookup_blocked
        q = self._query.lower()
        hits = [
            h for h in self._all_favorites
            if (not q or q in h.get('server_name', '').lower())
            and f"{h.get('address', '')}:{h.get('port', 0)}" not in blocked
        ]
        self._hits = self._apply_ui_filters(hits)

    def _apply_recents_filter(self) -> None:
        self._refresh_lookups()
        blocked = self._lookup_blocked
        q = self._query.lower()
        hits = [
            h for h in self._all_recents
            if (not q or q in h.get('server_name', '').lower())
            and f"{h.get('address', '')}:{h.get('port', 0)}" not in blocked
        ]
        self._hits = self._apply_ui_filters(hits)

    def _refresh_with_filters(self) -> None:
        if not self._is_active:
            return
        if self._mode == self.MODE_FAVORITES:
            if self._all_favorites:
                self._apply_favorites_filter()
                self._update_ui()
        elif self._mode == self.MODE_RECENTS:
            if self._all_recents:
                self._apply_recents_filter()
                self._update_ui()
        elif self._mode == self.MODE_SERVERS:
            if self._all_servers:
                self._apply_server_filter()
                self._update_ui()
        else:
            if self._all_loaded:
                self._rebuild_hits()
                self._update_ui()

    def _update_favorite_pings(self) -> None:
        if not self._is_active or self._mode != self.MODE_FAVORITES:
            return
        parties = getattr(self._tab, '_parties', {})
        if not parties:
            return
        changed = False
        for hit in self._all_favorites:
            party = parties.get(
                f'{hit.get("address", "")}_{hit.get("port", 0)}'
            )
            ping = party.ping if party is not None else None
            if hit.get('ping') != ping:
                hit['ping'] = ping
                changed = True
        if changed:
            self._apply_favorites_filter()
            self._update_ui()

    def _update_recent_pings(self) -> None:
        if not self._is_active or self._mode != self.MODE_RECENTS:
            return
        parties = getattr(self._tab, '_parties', {})
        if not parties:
            return
        changed = False
        for hit in self._all_recents:
            party = parties.get(
                f'{hit.get("address", "")}_{hit.get("port", 0)}'
            )
            ping = party.ping if party is not None else None
            if hit.get('ping') != ping:
                hit['ping'] = ping
                changed = True
        if changed:
            self._apply_recents_filter()
            self._update_ui()

    def _load_target_names(self) -> list:
        if self._friends_mode == 'blacklist':
            return sorted(load_blacklist())
        return [f.get('name', '') for f in load_friends() if f.get('name')]

    def _target_names(self) -> set:
        return self._lookup_targets

    def _server_match_count(self, hit: dict) -> int:
        targets = self._target_names()
        if not targets:
            return 0
        players = [
            self._normalize_name(_v2_name(p))
            for p in hit.get('players', [])
        ]
        return sum(1 for p in players if p in targets)

    def _count_matched_players(self, hits: list) -> int:
        targets = self._target_names()
        if not targets:
            return 0
        seen: set = set()
        for hit in hits:
            for p in hit.get('players', []):
                clean = self._normalize_name(_v2_name(p))
                if clean in targets:
                    seen.add(clean)
        return len(seen)

    def _row_name_color(self, player_name: str) -> tuple:
        clean = self._normalize_name(player_name)
        if not clean:
            return (1.0, 1.0, 1.0)
        if clean in self._lookup_targets:
            if self._friends_mode == 'blacklist':
                return (1.0, 0.35, 0.35)
            return (0.5, 1.0, 0.6)
        return (1.0, 1.0, 1.0)

    def _normalize_name(self, name: str) -> str:
        return name.replace(V2_LOGO, '').strip().lower()

    def _norm_name_of(self, hit: dict) -> str:
        cached = hit.get('_nn')
        if isinstance(cached, str):
            return cached
        return self._normalize_name(hit.get('player_name', ''))

    def _norm_profile_of(self, hit: dict) -> str:
        cached = hit.get('_np')
        if isinstance(cached, str):
            return cached
        return self._normalize_name(hit.get('player_profile', ''))

    def _pinned_hits_local(self) -> list:
        targets = self._lookup_targets
        best: dict = {}
        matches: dict = {}
        for p in self._all_players:
            key = self._norm_name_of(p)
            if key not in targets:
                continue
            matches[key] = matches.get(key, 0) + 1
            current = best.get(key)
            if current is None or (
                p.get('scanned_at', 0) > current.get('scanned_at', 0)
            ):
                best[key] = p
        if _DEBUG:
            for key, count in matches.items():
                chosen = best.get(key, {})
                print(
                    f'[gather] pinned target={key!r} raw_matches={count} '
                    f'chosen={chosen.get("address")}:{chosen.get("port")} '
                    f'scanned_at={chosen.get("scanned_at")}'
                )
        return list(best.values())

    def _dedupe_players(self, hits: list) -> list:
        seen: set = set()
        out: list = []
        for h in hits:
            key = self._norm_name_of(h)
            if key in seen:
                continue
            seen.add(key)
            out.append(h)
        return out

    def _server_key(self, hit: dict) -> tuple:
        return (hit.get('address', ''), hit.get('port', 0))

    def _dedupe_server_hits(self, hits: list) -> list:
        seen: set = set()
        out: list = []
        for h in hits:
            key = self._server_key(h)
            if key in seen:
                continue
            seen.add(key)
            out.append(h)
        return out

    def _rebuild_hits(self) -> None:
        self._refresh_lookups()
        blocked = self._lookup_blocked
        self._pinned_hits = [
            p for p in self._pinned_hits_local()
            if f"{p.get('address', '')}:{p.get('port', 0)}" not in blocked
        ]
        self._online_count = len(self._pinned_hits)
        q = self._query.lower()
        rest = []
        pinned_names = {
            self._norm_name_of(p) for p in self._pinned_hits
        }
        for p in self._all_players:
            if self._norm_name_of(p) in pinned_names:
                continue
            if f"{p.get('address', '')}:{p.get('port', 0)}" in blocked:
                continue
            if q and q not in self._norm_name_of(p) and q not in self._norm_profile_of(p):
                continue
            rest.append(p)
        rest.sort(key=lambda p: p.get('scanned_at', 0), reverse=True)
        self._hits = self._apply_ui_filters(
            self._dedupe_players(self._pinned_hits + rest)
        )
        if _DEBUG:
            counts: dict = {}
            for h in self._hits:
                k = self._normalize_name(h.get('player_name', ''))
                counts[k] = counts.get(k, 0) + 1
            dupes = {k: v for k, v in counts.items() if v > 1}
            print(
                f'[gather] rebuild mode={self._mode} '
                f'all_players={len(self._all_players)} '
                f'targets={sorted(self._target_names())} '
                f'pinned={len(self._pinned_hits)} rest={len(rest)} '
                f'hits={len(self._hits)} dupes={dupes}'
            )

    def _apply_server_filter(self) -> None:
        self._refresh_lookups()
        blocked = self._lookup_blocked
        q = self._query.lower()
        def _matches(s: dict) -> bool:
            if q in s.get('server_name', '').lower():
                return True
            if not q:
                return False
            for p in s.get('players', []):
                if q in self._normalize_name(_v2_name(p)):
                    return True
                if q in self._normalize_name(_profile_name(p)):
                    return True
            return False

        servers = [
            s for s in self._all_servers
            if _matches(s)
            and f"{s.get('address', '')}:{s.get('port', 0)}" not in blocked
        ]
        servers.sort(key=self._server_match_count, reverse=True)
        self._hits = self._apply_ui_filters(servers)
        self._online_count = self._count_matched_players(self._hits)

    def _on_search(self) -> None:
        if self._mode == self.MODE_FAVORITES:
            self._auto_scan_favorites(force=True)
            return
        if self._mode == self.MODE_RECENTS:
            self._auto_scan_recents(force=True)
            return
        if self._mode == self.MODE_SERVERS:
            if not self._all_servers:
                self._auto_scan_servers(force=True)
            else:
                self._apply_live_filter()
            return
        if not self._all_loaded:
            self._auto_scan(force=True)
            return
        self._apply_live_filter()

    def _apply_live_filter(self) -> None:
        filter_input = getattr(self._tab, '_filter_text', None)
        if filter_input is None or not filter_input.exists():
            return
        text = bui.textwidget(query=filter_input).strip()
        if text == self._query:
            return
        self._query = text
        if self._mode == self.MODE_FAVORITES:
            filter_tab_key = _JoinMode.FAVORITES.value
        elif self._mode == self.MODE_RECENTS:
            filter_tab_key = _JoinMode.RECENTS.value
        else:
            filter_tab_key = _JoinMode.SEARCH.value
        bui.app.ui_v1.window_states[
            ('PublicGatherTab', 'filter', filter_tab_key)
        ] = text
        if self._mode == self.MODE_FAVORITES:
            self._apply_favorites_filter()
            self._update_ui()
            return
        if self._mode == self.MODE_RECENTS:
            self._apply_recents_filter()
            self._update_ui()
            return
        if self._mode == self.MODE_SERVERS:
            if not self._all_servers:
                return
            self._apply_server_filter()
        else:
            if not self._all_loaded:
                return
            self._rebuild_hits()
        self._update_ui()

    def _poll_filter(self) -> None:
        if not self._tab._container.exists():
            return
        if self._is_active:
            if self._mode in (self.MODE_FAVORITES, self.MODE_RECENTS):
                now = time.time()
                if now - self._last_ping_refresh >= 1.0:
                    self._last_ping_refresh = now
                    if self._mode == self.MODE_FAVORITES:
                        self._update_favorite_pings()
                    else:
                        self._update_recent_pings()
            self._apply_live_filter()
        babase.apptimer(0.2, self._poll_filter)

    def _update_ui(self) -> None:
        if not self._column.exists():
            return
        self._refresh_online_counter()
        self._clear_rows()
        self._clear_pagination()
        if not self._hits:
            self._set_status('')
            self._show_no_results(
                True, get_lang_text('gatherWindow.noServersFound')
            )
            return
        self._set_status('')
        self._show_no_results(False)
        self._start_render(self._render_token)

    def _refresh_online_counter(self) -> None:
        if self._online_counter is None or not self._online_counter.exists():
            return
        color = (
            (1.0, 0.3, 0.3)
            if self._friends_mode == 'blacklist'
            else (0.3, 1.0, 0.4)
        )
        bui.textwidget(
            edit=self._online_counter,
            text=str(self._online_count),
            color=color,
        )

    def _show_loading_spinner(self, visible: bool) -> None:
        if self._spinner is not None and self._spinner.exists():
            spinner_set_visible(self._spinner, visible)

    def _show_no_results(self, visible: bool, text: str = '') -> None:
        if self._no_results_text is None or not self._no_results_text.exists():
            return
        pos = (
            (self._c_width * 0.5, self._c_height * 0.5)
            if visible
            else (0, -_OFFSCREEN)
        )
        bui.textwidget(
            edit=self._no_results_text,
            position=pos,
            text=text if visible else '',
        )

    def _set_status(self, text: str) -> None:
        if self._status.exists():
            bui.textwidget(edit=self._status, text=text)

    def _total_servers_text(self) -> str:
        return get_lang_text('PlayerFinder.totalServers').format(
            count=self._total_servers
        )

    def _clear_rows(self) -> None:
        self._render_token += 1
        self._render_gen = None
        for w in self._rows:
            if w.exists():
                w.delete()
        self._rows.clear()

    def _clear_pagination(self) -> None:
        for w in self._pagination_widgets:
            if w.exists():
                w.delete()
        self._pagination_widgets.clear()

    def _start_render(self, token: int) -> None:
        if self._mode == self.MODE_SERVERS:
            gen = self._iter_server_rows()
        elif self._mode == self.MODE_FAVORITES:
            gen = self._iter_favorite_rows()
        elif self._mode == self.MODE_RECENTS:
            gen = self._iter_recent_rows()
        else:
            gen = self._iter_player_rows()
        self._render_gen = gen
        self._pump_render(token)

    def _pump_render(self, token: int) -> None:
        gen = self._render_gen
        if gen is None or token != self._render_token:
            return
        if not self._column.exists():
            self._render_gen = None
            return
        try:
            for _ in range(_ROW_BATCH):
                next(gen)
        except StopIteration:
            self._render_gen = None
            return
        except Exception as exc:
            self._render_gen = None
            print(f'[LParty:Gather] render chunk FAILED: {exc}')
            return
        babase.apptimer(
            0.001, bui.WeakCallStrict(self._pump_render, token)
        )

    def _iter_server_rows(self):
        header_h = 44
        player_h = 18
        gap = 21
        pad = 0.0
        status_h = 5
        body_h = sum(
            header_h + len(s.get('players', [])) * player_h + gap
            for s in self._hits
        )
        total_h = pad + status_h + body_h
        bui.containerwidget(edit=self._column, size=(self._col_w, total_h))
        bui.textwidget(
            edit=self._status,
            position=(self._col_w * 0.5, total_h - pad - 20),
            text='',
        )
        secondary = _global_theme.get_color('COLOR_SECONDARY')
        y = total_h - pad - status_h - 6

        for hit_index, hit in enumerate(self._hits):
            players = [
                p for p in hit.get('players', [])
                if _v2_name(p).strip()
            ]
            block_h = header_h + len(players) * player_h
            y -= block_h

            row = bui.containerwidget(
                parent=self._column,
                position=(0, y),
                size=(self._col_w, block_h),
                background=False,
            )
            self._rows.append(row)

            server_name = hit.get('server_name', '?')[:30]
            address = hit.get('address', '')
            port = hit.get('port', 0)
            pcount = len(players)

            bui.textwidget(
                parent=row,
                position=(10, block_h - 16),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=server_name,
                scale=1.0,
                color=(1.0, 1.0, 1.0),
                maxwidth=350,
            )
            bui.textwidget(
                parent=row,
                position=(10, block_h - 37),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=f'{address}:{port}  ({pcount})',
                scale=0.55,
                color=secondary,
                maxwidth=170,
            )

            peek_btn = bui.buttonwidget(
                parent=row,
                position=(self._col_w - 182, block_h - header_h + 3),
                size=(38, 38),
                label='',
                texture=bui.gettexture('usersButton'),
                color=(1, 1, 1),
                enable_sound=True,
                on_activate_call=bui.WeakCallStrict(
                    self._peek_server, hit, _widget_ref(row)
                ),
            )
            self._rows.append(peek_btn)

            if not self._is_hit_blocked(hit):
                block_btn = bui.buttonwidget(
                    parent=row,
                    position=(self._col_w - 138, block_h - header_h + 3),
                    size=(38, 38),
                    label='',
                    texture=bui.gettexture('lock'),
                    color=(0.8, 0.25, 0.25),
                    enable_sound=True,
                    on_activate_call=bui.WeakCallStrict(
                        self._confirm_block_server, hit
                    ),
                )
                self._rows.append(block_btn)

            join_btn = bui.buttonwidget(
                parent=row,
                position=(self._col_w - 90, block_h - header_h + 3),
                size=(80, 38),
                label=get_lang_text('RecentServers.join'),
                text_scale=0.72,
                autoselect=True,
                id=self._next_id(),
                color=(0.2, 0.8, 0.2),
                textcolor=(1, 1, 1),
                enable_sound=True,
                on_activate_call=bui.WeakCallStrict(self._join_server, hit),
            )
            self._rows.append(join_btn)

            if _DEBUG:
                targets = self._target_names()
                if targets:
                    matched = [
                        self._normalize_name(_v2_name(p))
                        for p in players
                        if self._normalize_name(_v2_name(p)) in targets
                    ]
                    if matched:
                        print(
                            f'[gather] server_rows '
                            f'{address}:{port} {server_name!r} '
                            f'matched={matched}'
                        )

            py = block_h - header_h - 23
            for entry in players:
                v2_name = _v2_name(entry)
                name_widget = bui.textwidget(
                    parent=row,
                    position=(20, py),
                    size=(150, player_h),
                    h_align='left',
                    v_align='center',
                    text=_player_label(v2_name, _profile_name(entry)),
                    scale=0.6,
                    color=self._row_name_color(v2_name),
                    maxwidth=150,
                    selectable=True,
                    click_activate=True,
                    autoselect=True,
                    id=self._next_id(),
                )
                bui.textwidget(
                    edit=name_widget,
                    on_activate_call=bui.WeakCallStrict(
                        self._show_player_actions, v2_name, _widget_ref(name_widget)
                    ),
                )
                self._rows.append(name_widget)
                py -= player_h

            if hit_index < len(self._hits) - 1:
                divider = bui.imagewidget(
                    parent=self._column,
                    size=(self._col_w - 40, 1),
                    position=(20, y - 16),
                    texture=bui.gettexture('white'),
                    color=_global_theme.get_color('COLOR_ACCENT'),
                )
                self._rows.append(divider)

            y -= gap
            yield

    def _iter_favorite_rows(self):
        row_h = 42
        gap = 2
        pad = 10.0
        sw = self._sub_scroll_width
        body_h = len(self._hits) * (row_h + gap)
        total_h = body_h + pad
        bui.containerwidget(edit=self._column, size=(sw, total_h))
        bui.textwidget(
            edit=self._status,
            position=(sw * 0.5, total_h - pad + 10),
            text='',
        )
        secondary = (0.8, 0.8, 0.8)
        dim = (0.5, 0.5, 0.5)
        y = total_h - 6 - pad

        for hit_index, hit in enumerate(self._hits):
            y -= row_h + gap
            row = bui.containerwidget(
                parent=self._column,
                position=(0, y),
                size=(sw, row_h),
                background=False,
            )
            self._rows.append(row)

            name = hit.get('server_name', '?')[:30]
            is_online = hit.get('online', True)
            name_color = (1.0, 1.0, 1.0) if is_online else dim
            text_y = row_h * 0.5
            name_widget = bui.textwidget(
                parent=row,
                position=(35, text_y),
                size=(sw * 0.46 + 70, 20),
                h_align='left',
                v_align='center',
                text=name,
                scale=1.1,
                color=name_color,
                maxwidth=sw * 0.45 + 70,
                selectable=is_online,
                click_activate=is_online,
                autoselect=is_online,
            )
            if is_online:
                bui.textwidget(
                    edit=name_widget,
                    on_activate_call=bui.WeakCallStrict(self._join_server, hit),
                )
            self._rows.append(name_widget)

            peek_btn = bui.buttonwidget(
                parent=row,
                position=(sw - 60, text_y - 11),
                size=(36, 36),
                label='',
                texture=bui.gettexture('usersButton'),
                color=(1, 1, 1),
                enable_sound=True,
                on_activate_call=bui.WeakCallStrict(
                    self._peek_server, hit, _widget_ref(row)
                ),
            )
            self._rows.append(peek_btn)

            if hit_index < len(self._hits) - 1:
                bui.imagewidget(
                    parent=row,
                    size=(sw - 40, 1),
                    position=(20, 4),
                    texture=bui.gettexture('white'),
                    color=_global_theme.get_color('COLOR_ACCENT'),
                )
            yield

    def _iter_recent_rows(self):
        def _relative_time(ts: float) -> str:
            return format_relative_time(ts, prefix='RecentServers', fallback='')

        row_h = 42
        gap = 2
        pad = 10.0
        sw = self._sub_scroll_width
        body_h = len(self._hits) * (row_h + gap)
        total_h = body_h + pad
        bui.containerwidget(edit=self._column, size=(sw, total_h))
        bui.textwidget(
            edit=self._status,
            position=(sw * 0.5, total_h - pad + 10),
            text='',
        )
        secondary = (0.8, 0.8, 0.8)
        dim = (0.5, 0.5, 0.5)
        y = total_h - 6 - pad

        for hit_index, hit in enumerate(self._hits):
            y -= row_h + gap
            row = bui.containerwidget(
                parent=self._column,
                position=(0, y),
                size=(sw, row_h),
                background=False,
            )
            self._rows.append(row)

            name = hit.get('server_name', '?')[:30]
            is_online = hit.get('online', True)
            name_color = (1.0, 1.0, 1.0) if is_online else dim
            time_str = _relative_time(hit.get('timestamp', 0))
            name_w = sw * 0.30 + 70
            time_w = sw * 0.22
            text_y = row_h * 0.5

            name_widget = bui.textwidget(
                parent=row,
                position=(35, text_y),
                size=(name_w, 20),
                h_align='left',
                v_align='center',
                text=name,
                scale=1.05,
                color=name_color,
                maxwidth=name_w,
                selectable=is_online,
                click_activate=is_online,
                autoselect=is_online,
            )
            if is_online:
                bui.textwidget(
                    edit=name_widget,
                    on_activate_call=bui.WeakCallStrict(self._join_server, hit),
                )
            self._rows.append(name_widget)

            if time_str:
                bui.textwidget(
                    parent=row,
                    position=(30 + name_w, text_y),
                    size=(time_w, 20),
                    h_align='left',
                    v_align='center',
                    text=time_str,
                    scale=0.55,
                    color=(0.55, 0.55, 0.55),
                    maxwidth=time_w,
                )

            peek_btn = bui.buttonwidget(
                parent=row,
                position=(sw - 60, row_h * 0.5 - 11),
                size=(36, 36),
                label='',
                texture=bui.gettexture('usersButton'),
                color=(1, 1, 1),
                enable_sound=True,
                on_activate_call=bui.WeakCallStrict(
                    self._peek_server, hit, _widget_ref(row)
                ),
            )
            self._rows.append(peek_btn)

            if hit_index < len(self._hits) - 1:
                bui.imagewidget(
                    parent=row,
                    size=(sw - 40, 1),
                    position=(20, 4),
                    texture=bui.gettexture('white'),
                    color=_global_theme.get_color('COLOR_ACCENT'),
                )
            yield

    def _iter_player_rows(self):
        row_h = 72
        gap = 4
        pad = 70.0
        total_h = len(self._hits) * (row_h + gap) + pad
        bui.containerwidget(edit=self._column, size=(self._col_w, total_h))
        y = total_h - 6 - pad
        primary = _global_theme.get_color('COLOR_PRIMARY')
        secondary = _global_theme.get_color('COLOR_SECONDARY')

        for hit_index, hit in enumerate(self._hits):
            row = bui.containerwidget(
                parent=self._column,
                position=(0, y),
                size=(self._col_w, row_h),
                background=False,
            )
            self._rows.append(row)

            if hit_index < len(self._hits) - 1:
                bui.imagewidget(
                    parent=row,
                    size=(self._col_w - 40, 1),
                    position=(20, 4),
                    texture=bui.gettexture('white'),
                    color=_global_theme.get_color('COLOR_ACCENT'),
                )

            pname = hit.get('player_name', '?')
            display_name = hit.get('player_profile') or pname
            icon_btn = bui.buttonwidget(
                parent=row,
                position=(8, (row_h - 40) / 2),
                size=(40, 40),
                label='',
                texture=bui.gettexture('cuteSpaz'),
                color=(1, 1, 1),
                autoselect=True,
                id=self._next_id(),
            )
            bui.buttonwidget(
                edit=icon_btn,
                on_activate_call=bui.WeakCallStrict(
                    self._show_player_actions, pname, _widget_ref(icon_btn)
                ),
            )
            self._rows.append(icon_btn)

            bui.textwidget(
                parent=row,
                position=(56, row_h - 14),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=_player_label(pname, display_name),
                scale=0.8,
                color=self._row_name_color(pname),
                maxwidth=380,
            )
            bui.textwidget(
                parent=row,
                position=(56, row_h - 36),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=hit.get('server_name', '?')[:30],
                scale=0.62,
                color=primary,
                maxwidth=380,
            )
            addr = (
                f'{hit.get("address", "")}:{hit.get("port", "")}  '
                f'({hit.get("player_count", 0)}/{hit.get("players_max", 0)})'
            )
            bui.textwidget(
                parent=row,
                position=(56, row_h - 54),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=addr,
                scale=0.55,
                color=secondary,
                maxwidth=380,
            )

            peek_btn = bui.buttonwidget(
                parent=row,
                position=(self._col_w - 182, (row_h - 38) / 2 + 3),
                size=(38, 38),
                label='',
                texture=bui.gettexture('usersButton'),
                color=(1, 1, 1),
                on_activate_call=bui.WeakCallStrict(self._peek_server, hit, _widget_ref(row)),
            )
            self._rows.append(peek_btn)

            if not self._is_hit_blocked(hit):
                block_btn = bui.buttonwidget(
                    parent=row,
                    position=(self._col_w - 138, (row_h - 38) / 2 + 3),
                    size=(38, 38),
                    label='',
                    texture=bui.gettexture('lock'),
                    color=(0.8, 0.25, 0.25),
                    on_activate_call=bui.WeakCallStrict(
                        self._confirm_block_server, hit
                    ),
                )
                self._rows.append(block_btn)

            join_btn = bui.buttonwidget(
                parent=row,
                position=(self._col_w - 90, (row_h - 38) / 2 + 3),
                size=(80, 38),
                label=get_lang_text('RecentServers.join'),
                text_scale=0.72,
                autoselect=True,
                id=self._next_id(),
                color=(0.2, 0.8, 0.2),
                textcolor=(1, 1, 1),
                on_activate_call=bui.WeakCallStrict(self._join_server, hit),
            )
            self._rows.append(join_btn)

            y -= row_h + gap
            yield

    def _peek_server(self, hit: dict, source_row) -> None:
        from ._filter import ServerViewOverlay
        source_widget = _resolve_widget(source_row)
        if source_widget is None or not source_widget.exists():
            return
        ServerViewOverlay(
            address=hit.get('address', ''),
            port=int(hit.get('port', 43210)),
            source_widget=source_widget,
            name=hit.get('server_name', ''),
            on_blocked_call=bui.WeakCallStrict(self._on_server_blocked),
        )

    def _on_server_blocked(self) -> None:
        if self._mode == self.MODE_SERVERS:
            self._apply_server_filter()
        elif self._mode == self.MODE_FAVORITES:
            self._apply_favorites_filter()
        elif self._mode == self.MODE_RECENTS:
            self._apply_recents_filter()
        else:
            self._rebuild_hits()
        self._update_ui()

    def _join_server(self, hit: dict) -> None:
        from ._friends import _open_invite_queue
        _open_invite_queue(
            hit.get('address', ''),
            int(hit.get('port', 43210)),
        )

    def _is_hit_blocked(self, hit: dict) -> bool:
        key = f"{hit.get('address', '')}:{int(hit.get('port', 0) or 0)}"
        return key in self._lookup_blocked

    def _confirm_block_server(self, hit: dict) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        name = hit.get('server_name', '?')
        text = '\n'.join(
            hard_wrap_text(
                get_lang_text('ServerBlock.blockConfirm').format(name=name),
                55,
            )
        )
        confirm = ConfirmWindow(
            text=text,
            action=bui.WeakCallStrict(self._block_server, hit),
            ok_text=get_lang_text('ServerBlock.block'),
            cancel_text=get_lang_text('gatherFilterCancel'),
        )
        bui.containerwidget(
            edit=confirm.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _block_server(self, hit: dict) -> None:
        from ._servers import block_server as _block_fn
        address = hit.get('address', '')
        port = int(hit.get('port', 43210))
        if not address:
            return
        _block_fn(hit.get('server_name', ''), address, port)
        bui.screenmessage(
            get_lang_text('ServerBlock.blocked'), color=(1.0, 0.5, 0.0)
        )
        bui.getsound('gunCocking').play()
        if self._mode == self.MODE_SERVERS:
            self._apply_server_filter()
        elif self._mode == self.MODE_FAVORITES:
            self._apply_favorites_filter()
        elif self._mode == self.MODE_RECENTS:
            self._apply_recents_filter()
        else:
            self._rebuild_hits()
        self._update_ui()

    def _apply_friends_btn_style(self) -> None:
        if self._friends_btn is None or not self._friends_btn.exists():
            return
        if self._friends_mode == 'blacklist':
            bui.buttonwidget(
                edit=self._friends_btn,
                label=get_lang_text('PlayerFinder.blocked'),
                color=(0.8, 0.2, 0.2),
            )
        else:
            bui.buttonwidget(
                edit=self._friends_btn,
                label=get_lang_text('Button.friends'),
                color=(0.3, 0.5, 0.9),
            )

    def _show_filter_popup(self) -> None:
        self._friend_menu_open = False
        popup = PopupMenuWindow(
            position=self._mode_btn.get_screen_space_center(),
            choices=[self.MODE_PLAYERS, self.MODE_SERVERS],
            choices_display=[
                babase.Lstr(value=get_lang_text('PlayerFinder.filterPlayers')),
                babase.Lstr(value=get_lang_text('PlayerFinder.filterServers')),
            ],
            current_choice=self._mode,
            width=140,
            delegate=self,
        )
        bui.containerwidget(
            edit=popup.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _show_friends_menu(self) -> None:
        self._friend_menu_open = True
        popup = PopupMenuWindow(
            position=self._friends_btn.get_screen_space_center(),
            choices=['friends', 'blacklist'],
            choices_display=[
                babase.Lstr(value=get_lang_text('Button.friends')),
                babase.Lstr(value=get_lang_text('PlayerFinder.blocked')),
            ],
            current_choice=self._friends_mode,
            width=140,
            delegate=self,
        )
        bui.containerwidget(
            edit=popup.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _open_current_list_popup(self) -> None:
        if self._friends_mode == 'blacklist':
            self._show_blacklist_popup()
        else:
            self._show_friends_popup()

    def _close_active_list_popup(self) -> None:
        popup = getattr(self, '_active_list_popup', None)
        if popup is not None:
            try:
                if popup.root_widget.exists():
                    popup.root_widget.delete()
            except Exception:
                pass
        self._active_list_popup = None

    def _show_friends_popup(self) -> None:
        self._close_active_list_popup()
        friends = list(reversed(load_friends()))

        bg = _theme.get_color('COLOR_BUTTON')
        txt_color = _theme.get_color('COLOR_PRIMARY')

        row_h = 28
        icon_size = 20
        width = 140
        pad = 4
        add_h = 26
        max_visible = 3
        height = max_visible * row_h + pad * 2 + add_h

        popup = PopupWindow(
            position=(0, 0),
            size=(width, height),
            bg_color=bg,
            scale=_get_popup_window_scale(),
        )
        self._active_list_popup = popup
        bui.containerwidget(edit=popup.root_widget, color=bg)
        bui.containerwidget(
            edit=popup.root_widget,
            on_outside_click_call=popup.root_widget.delete,
        )

        bui.buttonwidget(
            parent=popup.root_widget,
            position=(pad + 4, height - add_h - 3),
            size=(25, 25),
            label='',
            texture=bui.gettexture('plusButton'),
            color=(1, 1, 1),
            autoselect=True,
            id=self._next_id(),
            on_activate_call=bui.WeakCallStrict(self._prompt_add_entry, 'friends'),
        )

        badge_pos = (width - 36, height - add_h - 5)
        bui.imagewidget(
            parent=popup.root_widget,
            position=badge_pos,
            size=(30, 30),
            texture=bui.gettexture('usersButton'),
            color=(1, 1, 1),
        )
        bui.textwidget(
            parent=popup.root_widget,
            position=(badge_pos[0] - 2, badge_pos[1] - 3),
            size=(32, 32),
            h_align='center',
            v_align='center',
            text=str(len(friends)),
            scale=0.55,
            color=(1, 1, 1),
        )

        if not friends:
            bui.textwidget(
                parent=popup.root_widget,
                position=(pad, pad + 10),
                size=(width - pad * 2, height - pad * 2 - add_h),
                text='\n'.join(hard_wrap_text(get_lang_text('DM.noFriendsYet'), 15)),
                scale=0.85,
                maxwidth=width - pad * 2 - 20,
                color=txt_color,
                h_align='center',
                v_align='center',
            )
            return

        scroll = bui.scrollwidget(
            parent=popup.root_widget,
            position=((pad * 2 + 15) * 0.5, pad + 5),
            size=(width - pad * 2 - 15, height - pad * 2 - add_h - 10),
            color=_theme.get_color('COLOR_ACCENT'),
            capture_arrows=True,
        )
        container_h = len(friends) * row_h
        container = bui.containerwidget(
            parent=scroll,
            size=(width - pad * 2 - 35, container_h),
            background=False,
        )

        y = container_h - row_h - 2

        def _select_friend(friend: dict) -> None:
            name = friend.get('name', '?')
            nick = friend.get('nickname', '')
            display = nick or name.replace(V2_LOGO, '')

            action_h = 34
            action_w = 160
            action_popup = PopupWindow(
                position=(0, 0),
                size=(action_w, action_h * 2 + 8),
                bg_color=bg,
                scale=_get_popup_window_scale(),
            )
            bui.containerwidget(edit=action_popup.root_widget, color=bg)
            bui.containerwidget(
                edit=action_popup.root_widget,
                on_outside_click_call=action_popup.root_widget.delete,
            )

            bui.textwidget(
                parent=action_popup.root_widget,
                position=(-4, action_h + 4),
                size=(action_w - 8, action_h),
                text=get_lang_text('FriendsWindow.viewProfile'),
                scale=0.8,
                maxwidth=action_w - 20,
                color=txt_color,
                h_align='center',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                id=self._next_id(),
                on_activate_call=lambda: (
                    bui.containerwidget(
                        edit=action_popup.root_widget, transition='out_scale'
                    ),
                    self._view_friend_info(friend),
                ),
            )
            bui.textwidget(
                parent=action_popup.root_widget,
                position=(-4, 4),
                size=(action_w - 8, action_h),
                text=get_lang_text('FriendsWindow.deleteFriend'),
                scale=0.8,
                maxwidth=action_w - 20,
                color=txt_color,
                h_align='center',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                id=self._next_id(),
                on_activate_call=lambda: (
                    bui.containerwidget(
                        edit=action_popup.root_widget, transition='out_scale'
                    ),
                    self._confirm_delete_friend(friend, display),
                ),
            )

        for friend in friends:
            name = friend.get('name', '?')
            nick = friend.get('nickname', '')
            display = nick or name.replace(V2_LOGO, '')

            bui.imagewidget(
                parent=container,
                position=(0, y + (row_h - icon_size) // 2),
                size=(icon_size, icon_size),
                texture=bui.gettexture('cuteSpaz'),
            )
            bui.textwidget(
                parent=container,
                position=(icon_size, y),
                size=(width - pad * 2 - 30 - icon_size, row_h),
                text=display,
                scale=0.75,
                maxwidth=width - pad * 2 - 45 - icon_size,
                color=txt_color,
                h_align='left',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                id=self._next_id(),
                on_activate_call=lambda f=friend: _select_friend(f),
            )
            y -= row_h

    def _show_blacklist_popup(self) -> None:
        self._close_active_list_popup()
        blocked = list(reversed(load_blacklist_ordered()))

        bg = _theme.get_color('COLOR_BUTTON')
        txt_color = _theme.get_color('COLOR_PRIMARY')

        row_h = 28
        icon_size = 20
        width = 140
        pad = 4
        add_h = 26
        max_visible = 3
        height = max_visible * row_h + pad * 2 + add_h

        popup = PopupWindow(
            position=(0, 0),
            size=(width, height),
            bg_color=bg,
            scale=_get_popup_window_scale(),
        )
        self._active_list_popup = popup
        bui.containerwidget(edit=popup.root_widget, color=bg)
        bui.containerwidget(
            edit=popup.root_widget,
            on_outside_click_call=popup.root_widget.delete,
        )

        bui.buttonwidget(
            parent=popup.root_widget,
            position=(pad + 4, height - add_h - 3),
            size=(25, 25),
            label='',
            texture=bui.gettexture('plusButton'),
            color=(1, 1, 1),
            autoselect=True,
            id=self._next_id(),
            on_activate_call=bui.WeakCallStrict(self._prompt_add_entry, 'blacklist'),
        )

        badge_pos = (width - 36, height - add_h - 5)
        bui.imagewidget(
            parent=popup.root_widget,
            position=badge_pos,
            size=(30, 30),
            texture=bui.gettexture('usersButton'),
            color=(1, 1, 1),
        )
        bui.textwidget(
            parent=popup.root_widget,
            position=(badge_pos[0] - 2, badge_pos[1] - 3),
            size=(32, 32),
            h_align='center',
            v_align='center',
            text=str(len(blocked)),
            scale=0.55,
            color=(1, 1, 1),
        )

        if not blocked:
            raw = get_lang_text('PlayerFinder.blockedEmpty')
            lines = []
            limit = 15
            i = 0
            while i < len(raw):
                end = min(i + limit, len(raw))
                chunk = raw[i:end]
                if end < len(raw) and len(chunk) == limit:
                    if raw[end - 1] != ' ' and raw[end] != ' ':
                        chunk = chunk[:-1] + '-'
                        end = i + len(chunk)
                lines.append(chunk)
                i = end
            bui.textwidget(
                parent=popup.root_widget,
                position=(pad, pad + 10),
                size=(width - pad * 2, height - pad * 2 - add_h),
                text='\n'.join(lines),
                scale=0.85,
                maxwidth=width - pad * 2 - 20,
                color=txt_color,
                h_align='center',
                v_align='center',
            )
            return

        scroll = bui.scrollwidget(
            parent=popup.root_widget,
            position=((pad * 2 + 15) * 0.5, pad + 5),
            size=(width - pad * 2 - 15, height - pad * 2 - add_h - 10),
            color=_theme.get_color('COLOR_ACCENT'),
            capture_arrows=True,
        )
        container_h = len(blocked) * row_h
        container = bui.containerwidget(
            parent=scroll,
            size=(width - pad * 2 - 35, container_h),
            background=False,
        )

        y = container_h - row_h - 2

        def _select_blocked(account: str) -> None:
            display = account.replace(V2_LOGO, '')

            action_h = 34
            action_w = 160
            action_popup = PopupWindow(
                position=(0, 0),
                size=(action_w, action_h * 2 + 8),
                bg_color=bg,
                scale=_get_popup_window_scale(),
            )
            bui.containerwidget(edit=action_popup.root_widget, color=bg)
            bui.containerwidget(
                edit=action_popup.root_widget,
                on_outside_click_call=action_popup.root_widget.delete,
            )

            bui.textwidget(
                parent=action_popup.root_widget,
                position=(-4, action_h + 4),
                size=(action_w - 8, action_h),
                text=get_lang_text('FriendsWindow.viewProfile'),
                scale=0.8,
                maxwidth=action_w - 20,
                color=txt_color,
                h_align='center',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                id=self._next_id(),
                on_activate_call=lambda: (
                    bui.containerwidget(
                        edit=action_popup.root_widget, transition='out_scale'
                    ),
                    self._view_blocked_info(account),
                ),
            )
            bui.textwidget(
                parent=action_popup.root_widget,
                position=(-4, 4),
                size=(action_w - 8, action_h),
                text=get_lang_text('PartyWindow.unblockUser'),
                scale=0.8,
                maxwidth=action_w - 20,
                color=txt_color,
                h_align='center',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                id=self._next_id(),
                on_activate_call=lambda: (
                    bui.containerwidget(
                        edit=action_popup.root_widget, transition='out_scale'
                    ),
                    self._confirm_unblock(account, display),
                ),
            )

        for account in blocked:
            display = account.replace(V2_LOGO, '')

            bui.imagewidget(
                parent=container,
                position=(0, y + (row_h - icon_size) // 2),
                size=(icon_size, icon_size),
                texture=bui.gettexture('cuteSpaz'),
            )
            bui.textwidget(
                parent=container,
                position=(icon_size, y),
                size=(width - pad * 2 - 30 - icon_size, row_h),
                text=display,
                scale=0.75,
                maxwidth=width - pad * 2 - 45 - icon_size,
                color=txt_color,
                h_align='left',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                id=self._next_id(),
                on_activate_call=lambda a=account: _select_blocked(a),
            )
            y -= row_h

    def _view_blocked_info(self, account: str) -> None:
        clean_name = account.replace(V2_LOGO, '')
        if not clean_name:
            return
        from ._profile import ProfileSearchWindow
        ProfileSearchWindow(self._tab._container, v2=clean_name)

    def _confirm_unblock(self, account: str, display: str) -> None:
        confirm = ConfirmWindow(
            text=get_lang_text('FriendMenu.removeConfirm').format(nick=display),
            action=bui.WeakCallStrict(self._unblock_account, account),
            ok_text=get_lang_text('PartyWindow.unblockUser'),
            cancel_text=get_lang_text('gatherFilterCancel'),
        )
        bui.containerwidget(
            edit=confirm.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _unblock_account(self, account: str) -> None:
        set_blocked(account, False)
        self._show_blacklist_popup()

    def _view_friend_info(self, friend: dict) -> None:
        clean_name = friend.get('name', '').replace(V2_LOGO, '')
        if not clean_name:
            return
        from ._profile import ProfileSearchWindow
        ProfileSearchWindow(self._tab._container, v2=clean_name)

    def _confirm_delete_friend(self, friend: dict, display: str) -> None:
        confirm = ConfirmWindow(
            text=get_lang_text('FriendMenu.removeConfirm').format(nick=display),
            action=bui.WeakCallStrict(self._delete_friend, friend),
            ok_text=get_lang_text('FriendMenu.removeFriend'),
            cancel_text=get_lang_text('gatherFilterCancel'),
        )
        bui.containerwidget(
            edit=confirm.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _delete_friend(self, friend: dict) -> None:
        fid = friend.get('id', '')
        if fid:
            remove_friend(fid)
        self._show_friends_popup()

    def _prompt_add_entry(self, mode: str) -> None:
        self._add_entry_mode = mode
        title = (
            get_lang_text('AddFriend.title')
            if mode == 'friends'
            else get_lang_text('PlayerFinder.blockAddTitle')
        )
        self._add_entry_root = bui.containerwidget(
            parent=bui.get_special_widget('overlay_stack'),
            size=(280, 120),
            scale=(
                2.0 if bui.app.ui_v1.uiscale is babase.UIScale.SMALL else
                1.5 if bui.app.ui_v1.uiscale is babase.UIScale.MEDIUM else 1.1
            ),
            color=_theme.get_color('COLOR_BACKGROUND'),
            on_outside_click_call=self._cancel_add_entry,
        )
        bui.textwidget(
            parent=self._add_entry_root,
            position=(140, 95),
            size=(0, 0),
            text=title,
            h_align='center',
            v_align='center',
            scale=0.8,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=260,
        )
        self._add_entry_field = bui.textwidget(
            parent=self._add_entry_root,
            position=(20, 52),
            size=(240, 30),
            text='',
            editable=True,
            maxwidth=220,
            h_align='left',
            v_align='center',
            color=_theme.get_color('COLOR_PRIMARY'),
            on_submit_call=self._do_add_entry,
        )
        bui.buttonwidget(
            parent=self._add_entry_root,
            position=(30, 10),
            size=(100, 30),
            label=(
                get_lang_text('PartyWindow.addFriend')
                if mode == 'friends'
                else get_lang_text('PartyWindow.addBlacklist')
            ),
            color=(0.2, 0.5, 0.2) if mode == 'friends' else (0.8, 0.2, 0.2),
            textcolor=(1, 1, 1),
            text_scale=0.65,
            on_activate_call=self._do_add_entry,
        )
        bui.buttonwidget(
            parent=self._add_entry_root,
            position=(150, 10),
            size=(100, 30),
            label=get_lang_text('gatherFilterCancel'),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.65,
            on_activate_call=self._cancel_add_entry,
        )

    def _do_add_entry(self) -> None:
        if not (
            hasattr(self, '_add_entry_field')
            and self._add_entry_field.exists()
        ):
            return
        text = bui.textwidget(query=self._add_entry_field).strip()
        if not text:
            bui.screenmessage(
                get_lang_text('AddFriend.enterField'), color=(1, 0.5, 0)
            )
            bui.getsound('error').play()
            return
        mode = getattr(self, '_add_entry_mode', 'friends')
        if mode == 'friends':
            self._add_local_friend(text)
        else:
            self._add_account_blocked(text)
        self._cancel_add_entry()
        if mode == 'friends':
            self._show_friends_popup()
        else:
            self._show_blacklist_popup()

    def _cancel_add_entry(self) -> None:
        if hasattr(self, '_add_entry_root') and self._add_entry_root.exists():
            self._add_entry_root.delete()

    def popup_menu_selected_choice(self, popup_window, choice: str) -> None:
        if self._action_popup_open:
            self._action_popup_open = False
            name = self._action_player
            self._action_player = None
            self._handle_player_action(choice, name)
            return
        if self._friend_menu_open:
            self._friend_menu_open = False
            self._friends_mode = choice
            bui.app.ui_v1.window_states[
                ('GatherPlayerSearch', 'friends_mode')
            ] = choice
            update_lparty_config(CFG_NAME_PLAYER_FINDER_MODE, choice)
            self._apply_friends_btn_style()
            self._auto_scan()
            return
        self._mode = choice
        bui.app.ui_v1.window_states[('GatherPlayerSearch', 'mode')] = choice
        label = (
            get_lang_text('PlayerFinder.filterPlayers')
            if choice == self.MODE_PLAYERS
            else get_lang_text('PlayerFinder.filterServers')
        )
        bui.buttonwidget(edit=self._mode_btn, label=label)
        self._auto_scan()

    def popup_menu_closing(self, popup_window) -> None:
        self._friend_menu_open = False
        self._action_popup_open = False

    def _show_player_actions(self, name: str, source_widget) -> None:
        clean = name.replace(V2_LOGO, '').strip()
        if not clean:
            return
        source_widget = _resolve_widget(source_widget)
        if source_widget is None or not source_widget.exists():
            return
        self._action_popup_open = True
        self._action_player = clean

        friend_entry = find_friend_entry_by_name(clean)
        blocked = is_blocked(clean)

        block_choice = 'remove_blacklist' if blocked else 'add_blacklist'
        block_label = get_lang_text(
            'PartyWindow.unblockUser' if blocked else 'PartyWindow.addBlacklist'
        )
        friend_choice = 'remove_friend' if friend_entry else 'add_friend'
        friend_label = get_lang_text(
            'PartyWindow.removeFriend' if friend_entry else 'PartyWindow.addFriend'
        )

        popup = PopupMenuWindow(
            position=source_widget.get_screen_space_center(),
            choices=['view_profile', friend_choice, block_choice],
            choices_display=[
                babase.Lstr(value=get_lang_text('FriendsWindow.viewProfile')),
                babase.Lstr(value=friend_label),
                babase.Lstr(value=block_label),
            ],
            current_choice='view_profile',
            width=160,
            delegate=self,
        )
        bui.containerwidget(
            edit=popup.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _handle_player_action(self, choice: str, name: str) -> None:
        if choice == 'view_profile':
            self._view_player_profile(name)
        elif choice == 'add_friend':
            self._add_local_friend(name)
            if is_blocked(name):
                set_blocked(name, False)
                bui.screenmessage(
                    get_lang_text('Global.removedSuccessfully'),
                    color=(0, 1, 0),
                )
                bui.getsound('ding').play()
            self._auto_scan()
        elif choice == 'remove_friend':
            entry = find_friend_entry_by_name(name)
            if entry:
                remove_friend(str(entry.get('id', '')))
                bui.screenmessage(
                    get_lang_text('Global.removedSuccessfully'),
                    color=(0, 1, 0),
                )
                bui.getsound('ding').play()
                self._auto_scan()
        elif choice == 'add_blacklist':
            self._add_account_blocked(name)
            friend_entry = find_friend_entry_by_name(name)
            if friend_entry:
                remove_friend(str(friend_entry.get('id', '')))
                bui.screenmessage(
                    get_lang_text('Global.removedSuccessfully'),
                    color=(0, 1, 0),
                )
                bui.getsound('ding').play()
            self._auto_scan()
        elif choice == 'remove_blacklist':
            set_blocked(name, False)
            bui.screenmessage(
                get_lang_text('Global.removedSuccessfully'),
                color=(0, 1, 0),
            )
            bui.getsound('ding').play()
            self._auto_scan()

    def _view_player_profile(self, name: str) -> None:
        clean = name.replace(V2_LOGO, '')
        if not clean:
            return
        from ._profile import ProfileSearchWindow
        ProfileSearchWindow(self._tab._container, v2=clean)

    def _add_local_friend(self, name: str) -> None:
        clean = name.replace(V2_LOGO, '')
        prefixed = clean if clean.startswith(V2_LOGO) else f'{V2_LOGO}{clean}'
        friends = load_friends()
        for f in friends:
            if f.get('name', '') == prefixed:
                bui.screenmessage(
                    get_lang_text('Global.alreadyInFriendsList'),
                    color=(1, 0.5, 0),
                )
                bui.getsound('error').play()
                return
        existing_ids = [
            int(f['id']) for f in friends
            if str(f.get('id', '')).isdigit()
        ]
        new_id = str(max(existing_ids) + 1 if existing_ids else 0).zfill(2)
        add_friend(name=prefixed, friend_id=new_id)
        bui.screenmessage(
            get_lang_text('Global.addedToFriendsList'),
            color=(0, 1, 0),
        )
        bui.getsound('ding').play()

    def _add_account_blocked(self, name: str) -> None:
        clean = name.replace(V2_LOGO, '')
        if not clean:
            return
        if is_blocked(clean):
            bui.screenmessage(
                get_lang_text('Global.alreadyInList'),
                color=(1, 0.5, 0),
            )
            bui.getsound('error').play()
            return
        set_blocked(clean, True)
        bui.screenmessage(
            get_lang_text('PlayerFinder.blockAdded'),
            color=(0, 1, 0),
        )
        bui.getsound('ding').play()


class GatherModified(GatherWindow):
    """GatherWindow opened from the party window buttons"""

    _patched: bool = False
    _join_tab_switch_time: float = 0.0
    _join_tab_switch_cooldown: float = 0.25
    _filter_frozen: bool = False
    _filter_hide_full: bool = False
    _filter_hide_empty: bool = False
    _filter_only_empty: bool = False
    _filter_ffa: bool = False
    _filter_teams: bool = False
    _active_custom_filters: set = set()

    # Saved originals
    _orig_clear: object = None
    _orig_update: object = None
    _orig_build_join: object = None
    _orig_build_host: object = None
    _orig_update_lists: object = None
    _orig_save_state: object = None
    _orig_restore_state: object = None
    _orig_on_query_result: object = None

    def __init__(
        self,
        transition: str | None = 'in_right',
        origin_widget: bui.Widget | None = None,
        from_party: bool = False,
    ) -> None:
        if not GatherModified._patched:
            GatherModified._patched = True
            self._patch_public_tab()

        super().__init__(transition=transition, origin_widget=origin_widget)

        if from_party:
            uiscale = bui.app.ui_v1.uiscale
            if uiscale is bui.UIScale.SMALL:
                bui.containerwidget(
                    edit=self._root_widget,
                    on_cancel_call=self._on_back,
                )
            elif self._back_button is not None and self._back_button.exists():
                bui.buttonwidget(
                    edit=self._back_button,
                    on_activate_call=self._on_back,
                )

    @staticmethod
    def _patch_public_tab() -> None:
        """PublicGatherTab and UIRow"""
        from bauiv1lib.gather.publictab import PublicGatherTab, UIRow
        from ._filter import ServerViewOverlay, FilterWindow

        _orig_clear = UIRow._clear
        _orig_update = UIRow.update
        GatherModified._orig_clear = _orig_clear
        GatherModified._orig_update = _orig_update

        def _peek_open(address: str, port: int, name: str, btn) -> None:
            target = _resolve_widget(btn)
            if target is None or not target.exists():
                return
            ServerViewOverlay(
                address=address, port=port,
                source_widget=target, name=name,
            )

        def patched_clear(self_row: UIRow) -> None:
            _orig_clear(self_row)
            w = getattr(self_row, '_peek_button', None)
            if w is not None and w.exists():
                w.delete()
            self_row._peek_button = None
            w = getattr(self_row, '_divider_widget', None)
            if w is not None and w.exists():
                w.delete()
            self_row._divider_widget = None

        def patched_update(
            self_row: UIRow,
            index: int,
            party,
            sub_scroll_width: float,
            sub_scroll_height: float,
            lineheight: float,
            columnwidget: bui.Widget,
            join_text: bui.Widget,
            filter_text: bui.Widget,
            existing_selection,
            tab: PublicGatherTab,
        ) -> None:
            needs_update = party.clean_display_index != index
            _orig_update(
                self_row, index, party, sub_scroll_width, sub_scroll_height,
                lineheight, columnwidget, join_text, filter_text,
                existing_selection, tab,
            )
            if not needs_update:
                return

            stats_btn = getattr(self_row, '_stats_button', None)
            if stats_btn is not None and stats_btn.exists():
                bui.buttonwidget(
                    edit=stats_btn,
                    label=bui.Lstr(value=get_lang_text('Menu.stats')),
                    color=_global_theme.get_color('COLOR_BUTTON'),
                )

            uiscale = bui.app.ui_v1.uiscale
            mw = (250 if uiscale is bui.UIScale.SMALL
                  else 300 if uiscale is bui.UIScale.MEDIUM else 350)
            name_w = getattr(self_row, '_name_widget', None)
            if name_w is not None and name_w.exists():
                bui.textwidget(edit=name_w, maxwidth=mw)

            vpos = sub_scroll_height - lineheight * index - 50

            peek_x = sub_scroll_width - 340.0 if party.stats_addr else sub_scroll_width - 227.0
            peek_btn = bui.buttonwidget(
                color=(1.0, 1.0, 1.0),
                label='',
                texture=bui.gettexture('usersButton'),
                parent=columnwidget,
                autoselect=True,
                id=f'lparty|peek|{party.address}:{party.port}|{next(_WIDGET_ID_SEQ)}',
                size=(40, 40),
                position=(peek_x, 1 + vpos),
                scale=0.9,
            )
            bui.buttonwidget(
                edit=peek_btn,
                on_activate_call=bui.CallStrict(
                    _peek_open, party.address, party.port, party.name, _widget_ref(peek_btn)
                ),
            )
            bui.widget(edit=peek_btn, allow_preserve_selection=False)
            self_row._peek_button = peek_btn

            displayed = getattr(tab, '_parties_displayed', None)
            is_last = displayed is not None and index >= len(displayed) - 1
            if not is_last:
                divider = bui.imagewidget(
                    parent=columnwidget,
                    size=(sub_scroll_width - 40, 1),
                    position=(20, vpos - 3),
                    texture=bui.gettexture('white'),
                    color=_global_theme.get_color('COLOR_ACCENT'),
                )
                self_row._divider_widget = divider

        UIRow._clear = patched_clear
        UIRow.update = patched_update

        _orig_build_join = PublicGatherTab._build_join_tab
        GatherModified._orig_build_join = _orig_build_join

        def _clear_server_list(self_tab: PublicGatherTab) -> None:
            try:
                rows = getattr(self_tab, '_ui_rows', None)
                if rows:
                    for row in rows:
                        row._clear()
                        for attr in (
                            '_name_widget',
                            '_size_widget',
                            '_ping_widget',
                            '_stats_button',
                            '_peek_button',
                            '_divider_widget',
                        ):
                            if getattr(row, attr, None) is not None:
                                setattr(row, attr, None)
                col = getattr(self_tab, '_join_list_column', None)
                if col is not None and col.exists():
                    for w in list(col.get_children()):
                        if w.exists():
                            w.delete()
                nt = getattr(self_tab, '_no_servers_found_text', None)
                if nt is not None and nt.exists():
                    bui.textwidget(edit=nt, text='')
            except Exception as e:
                print(f'[LParty:Gather] _clear_server_list FAILED: {e}')

        def _restore_server_list(self_tab: PublicGatherTab) -> None:
            try:
                parties = getattr(self_tab, '_parties', None)
                if parties:
                    for party in parties.values():
                        party.clean_display_index = None
                self_tab._ui_rows = []
                self_tab._refresh_ui_row = 0
                self_tab._party_lists_dirty = True
            except Exception as e:
                print(f'[LParty:Gather] _restore_server_list FAILED: {e}')

        def patched_build_join_tab(
            self_tab: PublicGatherTab,
            region_width: float,
            region_height: float,
        ) -> None:
            label_resources = {
                'filterText': 'gatherWindow.filter',
                'nameText': 'gatherWindow.name',
                'gatherWindow.partySizeText': 'gatherWindow.partySize',
                'gatherWindow.pingText': 'gatherWindow.ping',
            }
            label_widgets: dict[str, bui.Widget] = {}
            try:
                from bauiv1 import _commonassets as _ca
                from bauiv1 import _classicassets as _cla
                _filter_txt = _ca.strings.actions.filter
                _name_txt = _ca.strings.values.name
                _gs_txt = _cla.strings.gather
                _size_txt = _gs_txt.party_size
                _ping_txt = _gs_txt.ping
            except Exception:
                _filter_txt = _name_txt = _size_txt = _ping_txt = None

            def _match_langstr(text: object, ref: object) -> bool:
                if text is None or ref is None:
                    return False
                if text is ref:
                    return True
                try:
                    return bool(text == ref)
                except Exception:
                    return False

            _orig_tw = bui.textwidget

            def _intercept_tw(*a, **kw):
                w = _orig_tw(*a, **kw)
                text = kw.get('text')
                if isinstance(text, babase.Lstr):
                    res = text.args.get('r')
                    if res in label_resources:
                        label_widgets[res] = w
                    return w
                if _match_langstr(text, _filter_txt):
                    label_widgets.setdefault('filterText', w)
                elif _match_langstr(text, _name_txt):
                    label_widgets.setdefault('nameText', w)
                elif _match_langstr(text, _size_txt):
                    label_widgets.setdefault(
                        'gatherWindow.partySizeText', w
                    )
                elif _match_langstr(text, _ping_txt):
                    label_widgets.setdefault(
                        'gatherWindow.pingText', w
                    )
                return w

            bui.textwidget = _intercept_tw
            try:
                _orig_build_join(self_tab, region_width, region_height)
            except Exception as e:
                print(f'[LParty:Gather] _build_join_tab FAILED: {e}')
                raise
            finally:
                bui.textwidget = _orig_tw

            for res, w in label_widgets.items():
                if w.exists():
                    bui.textwidget(
                        edit=w,
                        text=bui.Lstr(value=get_lang_text(label_resources[res])),
                    )
                    if res in (
                        'gatherWindow.partySizeText',
                        'nameText',
                        'gatherWindow.pingText',
                    ):
                        sub_scroll_width = min(1200, region_width - 80)
                        v = (region_height - 20) - 95
                        if res == 'gatherWindow.partySizeText':
                            x = region_width * 0.5 + sub_scroll_width * 0.5 - 110
                        elif res == 'nameText':
                            x = (region_width - sub_scroll_width) * 0.5 + 50
                        else:
                            x = region_width * 0.5 + sub_scroll_width * 0.5 - 30
                        bui.textwidget(edit=w, position=(x, v - 60))

            join_text = self_tab._join_text
            if join_text is not None and join_text.exists():
                bui.textwidget(
                    edit=join_text,
                    text=bui.Lstr(value=get_lang_text('gatherWindow.joinPublicParty')),
                )
            host_text = self_tab._host_text
            if host_text is not None and host_text.exists():
                bui.textwidget(
                    edit=host_text,
                    text=bui.Lstr(value=get_lang_text('gatherWindow.hostPublicParty')),
                )
            scroll = self_tab._host_scrollwidget
            if scroll is not None and scroll.exists():
                sub_scroll_width = min(1200, region_width - 80)
                sub_scroll_height = (region_height - 20) - 125
                bui.scrollwidget(
                    edit=scroll,
            size=(sub_scroll_width, sub_scroll_height - 50),
                )
                bui.scrollwidget(
                    edit=scroll,
                    color=_global_theme.get_color('COLOR_BACKGROUND'),
                )
            c_width = region_width
            c_height = region_height - 20
            v = c_height - 95
            bui.buttonwidget(
                parent=self_tab._container,
                label='',
                size=(40, 40),
                position=(region_width * 0.5 + 210, v - 8),
                texture=bui.gettexture('chTitleChar3'),
                on_activate_call=lambda: FilterWindow(self_tab),
                autoselect=True,
                id=f'lparty|gather|filter|{next(_WIDGET_ID_SEQ)}',
                color=(1, 1, 1),
            )

            sub_scroll_width = min(1200, region_width - 80)
            _meta_candidates = [
                (
                    label_widgets.get('filterText'),
                    'filterText',
                    (c_width * 0.5 - 170, v + 13),
                ),
                (
                    label_widgets.get('nameText'),
                    'nameText',
                    ((c_width - sub_scroll_width) * 0.5 + 50, v - 60),
                ),
                (
                    label_widgets.get('gatherWindow.partySizeText'),
                    'partySizeText',
                    (
                        c_width * 0.5 + sub_scroll_width * 0.5 - 110,
                        v - 60,
                    ),
                ),
                (
                    label_widgets.get('gatherWindow.pingText'),
                    'pingText',
                    (
                        c_width * 0.5 + sub_scroll_width * 0.5 - 30,
                        v - 60,
                    ),
                ),
            ]
            self_tab._join_header_meta = [
                (w, res, pos)
                for w, res, pos in _meta_candidates
                if w is not None
            ]
            self_tab._join_list_column = getattr(
                self_tab, '_join_list_column', None
            )
            self_tab._join_scroll_pos = (
                (c_width - sub_scroll_width) * 0.5,
                7.0,
            )
            self_tab._join_search_ui = _GatherPlayerSearch(
                self_tab, region_width, region_height
            )
            self_tab._join_search_ui.set_active(False)

            tab_w = 600.0
            self_tab._join_tab_row = TabRow(
                self_tab._container,
                [
                    (
                        _JoinMode.SERVERS,
                        bui.Lstr(value=get_lang_text('gatherWindow.tabServers')),
                    ),
                    (
                        _JoinMode.SEARCH,
                        bui.Lstr(
                            value=get_lang_text('gatherWindow.tabSearchPlayers')
                        ),
                    ),
                    (
                        _JoinMode.FAVORITES,
                        bui.Lstr(
                            value=get_lang_text('gatherWindow.tabFavorites')
                        ),
                    ),
                    (
                        _JoinMode.RECENTS,
                        bui.Lstr(value=get_lang_text('gatherWindow.tabRecents')),
                    ),
                ],
                size=(tab_w, 50),
                pos=(region_width * 0.5 - tab_w * 0.5, v - 80),
                on_select_call=bui.CallPartial(_on_join_tab_select, self_tab),
            )
            prev_mode = getattr(self_tab, '_join_mode', _JoinMode.SERVERS)
            self_tab._join_tab_row.update_appearance(prev_mode)
            self_tab._join_mode = None
            _on_join_tab_select(self_tab, prev_mode)

        PublicGatherTab._build_join_tab = patched_build_join_tab

        def _on_join_tab_select(
            self_tab: PublicGatherTab, mode: _JoinMode
        ) -> None:
            try:
                _on_join_tab_select_inner(self_tab, mode)
            except Exception as e:
                print(f'[LParty:Gather] _on_join_tab_select FAILED: {e}')

        def _on_join_tab_select_inner(
            self_tab: PublicGatherTab, mode: _JoinMode
        ) -> None:
            if getattr(self_tab, '_join_mode', None) == mode:
                return

            now = time.time()
            if (
                now - GatherModified._join_tab_switch_time
                < GatherModified._join_tab_switch_cooldown
            ):
                return
            GatherModified._join_tab_switch_time = now

            search_ui = getattr(self_tab, '_join_search_ui', None)
            if search_ui is not None:
                search_ui._request_seq += 1

            filter_input = getattr(self_tab, '_filter_text', None)

            def _filter_state_key(m: _JoinMode) -> tuple:
                return ('PublicGatherTab', 'filter', m.value)

            old_mode = getattr(self_tab, '_join_mode', None)
            if old_mode is not None and filter_input is not None and filter_input.exists():
                bui.app.ui_v1.window_states[_filter_state_key(old_mode)] = bui.textwidget(query=filter_input)

            self_tab._join_mode = mode
            bui.app.ui_v1.window_states[('PublicGatherTab', 'join_mode')] = mode

            restored_filter = bui.app.ui_v1.window_states.get(_filter_state_key(mode), '')
            if filter_input is not None and filter_input.exists():
                bui.textwidget(edit=filter_input, text=restored_filter)
            self_tab._filter_value = restored_filter
            if search_ui is not None:
                search_ui._query = restored_filter

            tab_row = getattr(self_tab, '_join_tab_row', None)
            if tab_row is not None:
                tab_row.update_appearance(mode)
            search_ui = getattr(self_tab, '_join_search_ui', None)
            metas = getattr(self_tab, '_join_header_meta', [])

            def _set_text(w, pos) -> None:
                if w is not None and w.exists():
                    bui.textwidget(edit=w, position=pos)

            def _setup_filter(desc: babase.Lstr, on_return) -> None:
                if filter_input is None or not filter_input.exists():
                    return
                bui.textwidget(
                    edit=filter_input,
                    editable=True,
                    selectable=True,
                    on_submit_call=on_return,
                )
                bui.textwidget(
                    edit=filter_input,
                    description=desc,
                )
                bui.containerwidget(
                    edit=self_tab._container, selected_child=filter_input
                )

            if mode is _JoinMode.SERVERS:
                if search_ui is not None:
                    search_ui.set_active(False)
                    search_ui.clear_content()
                for w, _res, pos in metas:
                    _set_text(w, pos)
                srv_scroll = getattr(self_tab, '_host_scrollwidget', None)
                if srv_scroll is not None and srv_scroll.exists():
                    bui.scrollwidget(
                        edit=srv_scroll,
                        position=getattr(
                            self_tab, '_join_scroll_pos', (0, 7.0)
                        ),
                    )
                _restore_server_list(self_tab)
                _setup_filter(bui.Lstr(resource='filterText'), None)
                now = time.time()
                last_update = getattr(
                    self_tab, '_last_party_list_update', 0
                )
                if now - last_update >= 2.0:
                    self_tab._last_party_list_update = now
                    self_tab._update_party_lists()
            elif mode is _JoinMode.FAVORITES:
                _clear_server_list(self_tab)
                srv_scroll = getattr(self_tab, '_host_scrollwidget', None)
                if srv_scroll is not None and srv_scroll.exists():
                    bui.scrollwidget(
                        edit=srv_scroll, position=(0, -_OFFSCREEN)
                    )
                if search_ui is not None:
                    if search_ui._mode not in (
                        _GatherPlayerSearch.MODE_FAVORITES,
                        _GatherPlayerSearch.MODE_RECENTS,
                    ):
                        search_ui._last_search_mode = search_ui._mode
                    search_ui._mode = _GatherPlayerSearch.MODE_FAVORITES
                    search_ui.set_active(True)
                    search_ui._auto_scan()
                    search_ui._refresh_with_filters()
                for w, res, pos in metas:
                    if res in ('partySizeText', 'pingText'):
                        _set_text(w, (0, -_OFFSCREEN))
                    else:
                        _set_text(w, pos)
                _setup_filter(bui.Lstr(resource='filterText'), None)
            elif mode is _JoinMode.RECENTS:
                _clear_server_list(self_tab)
                srv_scroll = getattr(self_tab, '_host_scrollwidget', None)
                if srv_scroll is not None and srv_scroll.exists():
                    bui.scrollwidget(
                        edit=srv_scroll, position=(0, -_OFFSCREEN)
                    )
                if search_ui is not None:
                    if search_ui._mode not in (
                        _GatherPlayerSearch.MODE_FAVORITES,
                        _GatherPlayerSearch.MODE_RECENTS,
                    ):
                        search_ui._last_search_mode = search_ui._mode
                    search_ui._mode = _GatherPlayerSearch.MODE_RECENTS
                    search_ui.set_active(True)
                    search_ui._auto_scan()
                    search_ui._refresh_with_filters()
                for w, res, pos in metas:
                    if res in ('partySizeText', 'pingText'):
                        _set_text(w, (0, -_OFFSCREEN))
                    else:
                        _set_text(w, pos)
                _setup_filter(bui.Lstr(resource='filterText'), None)
            else:
                _clear_server_list(self_tab)
                srv_scroll = getattr(self_tab, '_host_scrollwidget', None)
                if srv_scroll is not None and srv_scroll.exists():
                    bui.scrollwidget(
                        edit=srv_scroll, position=(0, -_OFFSCREEN)
                    )
                if search_ui is not None:
                    search_ui._mode = search_ui._last_search_mode
                    search_ui.set_active(True)
                    search_ui._auto_scan()
                    search_ui._refresh_with_filters()
                    label = (
                        get_lang_text('PlayerFinder.filterPlayers')
                        if search_ui._mode
                        == _GatherPlayerSearch.MODE_PLAYERS
                        else get_lang_text('PlayerFinder.filterServers')
                    )
                    bui.buttonwidget(
                        edit=search_ui._mode_btn, label=label
                    )
                for w, res, pos in metas:
                    if res == 'filterText':
                        _set_text(w, pos)
                    else:
                        _set_text(w, (pos[0], pos[1] - _OFFSCREEN))
                if search_ui is not None:
                    _setup_filter(
                        bui.Lstr(
                            value=get_lang_text(
                                'gatherWindow.searchPlaceholder'
                            )
                        ),
                        bui.WeakCallStrict(search_ui._on_search),
                    )

        _orig_update_party_rows = PublicGatherTab._update_party_rows

        def patched_update_party_rows(
            self_tab: PublicGatherTab,
        ) -> None:
            try:
                mode = getattr(self_tab, '_join_mode', None)
                if mode in (
                    _JoinMode.SEARCH, _JoinMode.FAVORITES, _JoinMode.RECENTS
                ):
                    col = getattr(self_tab, '_join_list_column', None)
                    if col is not None and col.exists():
                        for w in list(col.get_children()):
                            if w.exists():
                                w.delete()
                    nt = getattr(self_tab, '_no_servers_found_text', None)
                    if nt is not None and nt.exists():
                        bui.textwidget(edit=nt, text='')
                    return
                _orig_update_party_rows(self_tab)
                nt = getattr(self_tab, '_no_servers_found_text', None)
                if nt is not None and nt.exists():
                    if (
                        getattr(self_tab, '_have_server_list_response', False)
                        and not getattr(self_tab, '_have_valid_server_list', False)
                    ):
                        st = getattr(self_tab, '_join_status_text', None)
                        sp = getattr(self_tab, '_join_status_spinner', None)
                        if st is not None and st.exists():
                            bui.textwidget(
                                edit=st,
                                text=bui.Lstr(resource='errorText'),
                            )
                        if sp is not None and sp.exists():
                            bui.spinnerwidget(edit=sp, visible=False)
                    elif (
                        getattr(self_tab, '_have_valid_server_list', False)
                        and not getattr(self_tab, '_parties_displayed', {})
                    ):
                        bui.textwidget(
                            edit=nt,
                            text=bui.Lstr(
                                value=get_lang_text('gatherWindow.noServersFound')
                            ),
                        )
            except Exception as e:
                print(f'[LParty:Gather] _update_party_rows FAILED: {e}')

        PublicGatherTab._update_party_rows = patched_update_party_rows

        _orig_build_host = PublicGatherTab._build_host_tab
        GatherModified._orig_build_host = _orig_build_host

        def patched_build_host_tab(
            self_tab: PublicGatherTab,
            region_width: float,
            region_height: float,
        ) -> None:
            label_resources = {
                'gatherWindow.partyNameText': (
                    'gatherWindow.partyName',
                    'editGameListWindow.nameText',
                ),
                'maxPartySizeText': (
                    'gatherWindow.maxPartySize',
                    'maxConnectionsText',
                ),
            }
            label_widgets: dict[str, bui.Widget] = {}
            try:
                from bauiv1 import _classicassets as _cla_host
                _party_name_txt = _cla_host.strings.gather.party_name
                _max_size_txt = _cla_host.strings.gather.max_party_size
            except Exception:
                _party_name_txt = _max_size_txt = None

            def _match_host(text: object, ref: object) -> bool:
                if text is None or ref is None:
                    return False
                if text is ref:
                    return True
                try:
                    return bool(text == ref)
                except Exception:
                    return False

            _orig_tw = bui.textwidget

            def _intercept_tw(*a, **kw):
                w = _orig_tw(*a, **kw)
                text = kw.get('text')
                if isinstance(text, babase.Lstr):
                    res = text.args.get('r')
                    if res is not None:
                        for game_res, (our_key, fallback_res) in label_resources.items():
                            if res == game_res or (
                                fallback_res and res == fallback_res
                            ):
                                label_widgets[game_res] = w
                                break
                    return w
                if _match_host(text, _party_name_txt):
                    label_widgets.setdefault(
                        'gatherWindow.partyNameText', w
                    )
                elif _match_host(text, _max_size_txt):
                    label_widgets.setdefault('maxPartySizeText', w)
                return w

            bui.textwidget = _intercept_tw
            try:
                _orig_build_host(self_tab, region_width, region_height)
            finally:
                bui.textwidget = _orig_tw

            for game_res, w in label_widgets.items():
                if w.exists():
                    bui.textwidget(
                        edit=w,
                        text=bui.Lstr(
                            value=get_lang_text(label_resources[game_res][0])
                        ),
                    )

        PublicGatherTab._build_host_tab = patched_build_host_tab

        _orig_update_lists = PublicGatherTab._update_party_lists
        GatherModified._orig_update_lists = _orig_update_lists

        def patched_update_lists(self_tab: PublicGatherTab) -> None:
            if GatherModified._filter_frozen:
                return
            try:
                _orig_update_lists(self_tab)
            except Exception as e:
                print(f'[LParty:Gather] _update_party_lists FAILED: {e}')
            from ._servers import _blocked_keys_set as _blocked_keys
            blocked = _blocked_keys()
            if blocked:
                self_tab._parties_displayed = {
                    k: v for k, v in self_tab._parties_displayed.items()
                    if f'{v.address}:{v.port}' not in blocked
                }
            if GatherModified._filter_hide_full:
                self_tab._parties_displayed = {
                    k: v for k, v in self_tab._parties_displayed.items()
                    if v.size < v.size_max
                }
            if GatherModified._filter_hide_empty:
                self_tab._parties_displayed = {
                    k: v for k, v in self_tab._parties_displayed.items()
                    if v.size > 0
                }
            if GatherModified._filter_only_empty:
                self_tab._parties_displayed = {
                    k: v for k, v in self_tab._parties_displayed.items()
                    if v.size == 0
                }
            if GatherModified._filter_ffa:
                self_tab._parties_displayed = {
                    k: v for k, v in self_tab._parties_displayed.items()
                    if 'ffa' in v.name.lower()
                }
            if GatherModified._filter_teams:
                self_tab._parties_displayed = {
                    k: v for k, v in self_tab._parties_displayed.items()
                    if 'team' in v.name.lower()
                }
            for kw in GatherModified._active_custom_filters:
                kw_lower = str(kw).lower()
                self_tab._parties_displayed = {
                    k: v for k, v in self_tab._parties_displayed.items()
                    if kw_lower in v.name.lower()
                }

        PublicGatherTab._update_party_lists = patched_update_lists

        _orig_save_state = PublicGatherTab.save_state
        _orig_restore_state = PublicGatherTab.restore_state
        GatherModified._orig_save_state = _orig_save_state
        GatherModified._orig_restore_state = _orig_restore_state

        def patched_save_state(self_tab: PublicGatherTab) -> None:
            _orig_save_state(self_tab)
            mode = getattr(self_tab, '_join_mode', None)
            if mode is None:
                mode = _JoinMode.SERVERS
            bui.app.ui_v1.window_states[('PublicGatherTab', 'join_mode')] = mode
            filter_input = getattr(self_tab, '_filter_text', None)
            if filter_input is not None and filter_input.exists():
                bui.app.ui_v1.window_states[
                    ('PublicGatherTab', 'filter', mode.value)
                ] = bui.textwidget(query=filter_input)

        def patched_restore_state(self_tab: PublicGatherTab) -> None:
            _orig_restore_state(self_tab)
            self_tab._join_mode = bui.app.ui_v1.window_states.get(
                ('PublicGatherTab', 'join_mode'), _JoinMode.SERVERS
            )

        PublicGatherTab.save_state = patched_save_state
        PublicGatherTab.restore_state = patched_restore_state

        _orig_on_query_result = PublicGatherTab._on_public_party_query_result
        GatherModified._orig_on_query_result = _orig_on_query_result

        def patched_on_query_result(
            self_tab: PublicGatherTab, result: dict | None
        ) -> None:
            if result is None:
                self_tab._have_server_list_response = False
                self_tab._have_valid_server_list = False
                self_tab._last_server_list_query_time = None
                st = getattr(self_tab, '_join_status_text', None)
                sp = getattr(self_tab, '_join_status_spinner', None)
                if st is not None and st.exists():
                    bui.textwidget(edit=st, text='')
                if sp is not None and sp.exists():
                    bui.spinnerwidget(edit=sp, visible=False)
                return
            _orig_on_query_result(self_tab, result)

        PublicGatherTab._on_public_party_query_result = patched_on_query_result

    @staticmethod
    def _unpatch_public_tab() -> None:
        """Restore original PublicGatherTab and UIRow methods."""
        if not GatherModified._patched:
            return
        from bauiv1lib.gather.publictab import PublicGatherTab, UIRow
        if GatherModified._orig_clear is not None:
            UIRow._clear = GatherModified._orig_clear
        if GatherModified._orig_update is not None:
            UIRow.update = GatherModified._orig_update
        if GatherModified._orig_build_join is not None:
            PublicGatherTab._build_join_tab = GatherModified._orig_build_join
        if GatherModified._orig_build_host is not None:
            PublicGatherTab._build_host_tab = GatherModified._orig_build_host
        if GatherModified._orig_update_lists is not None:
            PublicGatherTab._update_party_lists = GatherModified._orig_update_lists
        if GatherModified._orig_save_state is not None:
            PublicGatherTab.save_state = GatherModified._orig_save_state
        if GatherModified._orig_restore_state is not None:
            PublicGatherTab.restore_state = GatherModified._orig_restore_state
        if GatherModified._orig_on_query_result is not None:
            PublicGatherTab._on_public_party_query_result = GatherModified._orig_on_query_result
        GatherModified._patched = False

    def _on_back(self) -> None:
        # Restore original GatherWindow and patches
        if not lparty_config.get(CFG_NAME_GLOBAL_GATHER, True):
            global _orig_gather_window
            import bauiv1lib.gather as _gather_mod
            if _orig_gather_window is not None:
                _gather_mod.GatherWindow = _orig_gather_window
            GatherModified._unpatch_public_tab()
        self._save_state()
        try:
            bui.containerwidget(
                edit=self._root_widget,
                transition=self._main_window_transition_out,
            )
            root = self.get_root_widget()
            if root is not None:
                babase.apptimer(0.5, root.delete)
        except Exception:
            try:
                self.main_window_back()
            except Exception:
                pass


_orig_gather_window = None


def set_global_gather_modified(enabled: bool) -> None:
    """Replace or restore bauiv1lib.gather.GatherWindow globally"""
    global _orig_gather_window
    import bauiv1lib.gather as _gather_mod

    if enabled:
        if _orig_gather_window is None:
            _orig_gather_window = _gather_mod.GatherWindow
        _gather_mod.GatherWindow = GatherModified
    else:
        if _orig_gather_window is not None:
            _gather_mod.GatherWindow = _orig_gather_window
        GatherModified._unpatch_public_tab()


def _apply_global_gather() -> None:
    if lparty_config.get(CFG_NAME_GLOBAL_GATHER, True):
        set_global_gather_modified(True)


babase.apptimer(0.6, _apply_global_gather)
