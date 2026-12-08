# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import re
import time
from typing import (
    Any, Callable
)

import babase
import bauiv1 as bui
from bauiv1lib.popup import PopupWindow

from ._constants import (
    special_char,
    CHATS_JSON_FILE, CFG_NAME_TRANSLATE_SOURCE_OTHER, CFG_NAME_TRANSLATE_DESTINATION_OTHER,
    CFG_NAME_TRANSLATE_PREFERRED_MACHINE, V2_LOGO,
)
from ._storage import get_lang_text, lparty_config, format_relative_time
from ._info import (
    update_player, get_all_players,
)
from ._theme import _theme
from ._misc import (
    ThemedOverlayWindow, ThemedPopupMenu as _ThemedPopupMenu,
)
from ._network import (
    translate_text, translate_widget_text, get_active_party_window,
)
from ._monitor import load_server_chat_log, get_server_chat_log_last_ts

class RecentPlayersWindow(ThemedOverlayWindow):

    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def __init__(self) -> None:
        width, height = 570, 520
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.225 if uiscale is babase.UIScale.SMALL else
            1.25 if uiscale is babase.UIScale.MEDIUM else 0.9
        )

        super().__init__(width=width, height=height, scale=scale, close_call=self.close)
        self._current_page = 0
        self._all_players: list[tuple[str, dict[str, Any]]] = []
        self._filtered: list[tuple[str, dict[str, Any]]] = []

        # Title
        bui.textwidget(
            parent=self._root_widget,
            position=(width / 2, height - 26),
            size=(0, 0),
            text=get_lang_text('RecentPlayers.title'),
            scale=0.85,
            color=self._text_color,
            h_align='center',
            v_align='center',
            maxwidth=width - 80,
        )

        # Search row
        row_h = 34
        back_w = 36
        search_btn_w = 68
        row_gap = 6
        search_y = height - 76
        cursor_x = 29

        bui.buttonwidget(
            parent=self._root_widget,
            position=(cursor_x, search_y - 6),
            size=(back_w, row_h),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=self._btn_color,
            textcolor=self._text_color,
            enable_sound=False,
            on_activate_call=self.close,
        )
        cursor_x += back_w + row_gap + 2

        field_w = width - cursor_x - row_gap - search_btn_w - 15 - 14

        self._search_input = bui.textwidget(
            parent=self._root_widget,
            position=(cursor_x + 4, search_y - 8),
            size=(field_w, row_h),
            text='',
            editable=True,
            description=get_lang_text('Global.search'),
            maxwidth=field_w - 8,
            h_align='left',
            v_align='center',
            color=self._text_color,
            on_submit_call=bui.WeakCallStrict(self._on_search),
        )
        cursor_x += field_w + row_gap

        bui.buttonwidget(
            parent=self._root_widget,
            position=(width - search_btn_w - 20, search_y - 6),
            size=(search_btn_w, row_h),
            label=get_lang_text('Global.search'),
            color=self._btn_color,
            textcolor=self._text_color,
            on_activate_call=bui.WeakCallStrict(self._on_search),
        )

        scroll_top = search_y - row_gap
        # Scroll
        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(25, 55),
            size=(width - 35, scroll_top - 55 - 10),
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )

        # Pagination
        self._pagination_widget = bui.containerwidget(
            parent=self._root_widget,
            size=(width - 20, 34),
            position=(10, 5),
            background=False,
        )

        self._list_container: bui.Widget | None = None
        self._page_indicator: bui.Widget | None = None

        # Load and show
        players = get_all_players()
        self._all_players = sorted(
            players.items(),
            key=lambda kv: kv[1].get('last_met_ts') or 0,
            reverse=True,
        )
        self._filtered = list(self._all_players)
        self._show_page(0)

    def _refresh(self) -> None:
        players = get_all_players()
        self._all_players = sorted(
            players.items(),
            key=lambda kv: kv[1].get('last_met_ts') or 0,
            reverse=True,
        )
        query = bui.textwidget(query=self._search_input).strip().lower()
        if query:
            self._filtered = [
                (n, d) for n, d in self._all_players
                if query in n.lower()
                or query in (d.get('nickname') or '').lower()
                or any(query in p.lower() for p in (d.get('profile_name') or []))
            ]
        else:
            self._filtered = list(self._all_players)
        self._show_page(self._current_page)

    def _on_search(self) -> None:
        query = bui.textwidget(query=self._search_input).strip().lower()
        if query:
            self._filtered = [
                (name, data) for name, data in self._all_players
                if query in name.lower()
                or query in (data.get('nickname') or '').lower()
                or any(query in p.lower() for p in (data.get('profile_name') or []))
            ]
        else:
            self._filtered = list(self._all_players)
        self._show_page(0)

    def _show_page(self, page: int) -> None:
        self._current_page = page

        if self._list_container and self._list_container.exists():
            self._list_container.delete()

        start = page * _PAGE_SIZE
        page_items = self._filtered[start:start + _PAGE_SIZE]

        row_h, gap = 64, 4
        content_h = max(60, len(page_items) * (row_h + gap) + 10)
        self._list_container = bui.containerwidget(
            parent=self._scroll,
            size=(self._width - 36, content_h),
            background=False,
        )

        if not page_items:
            bui.textwidget(
                parent=self._list_container,
                position=((self._width - 36) / 2, 30),
                size=(0, 0),
                text=get_lang_text('RecentPlayers.noPlayers'),
                scale=0.72,
                color=(0.5, 0.5, 0.5),
                h_align='center',
                v_align='center',
            )
        else:
            total = len(page_items)
            for i, (name, data) in enumerate(page_items):
                y = (total - 1 - i) * (row_h + gap) + 6
                self._build_row(name, data, y, row_h)

        self._build_pagination()

    def _build_row(
        self,
        name: str,
        data: dict[str, Any],
        y: float,
        row_h: float,
    ) -> None:
        profiles: list[str] = data.get('profile_name') or []
        profile_str = profiles[0] if profiles else ''
        nickname = data.get('nickname') or ''
        ts = data.get('last_met_ts')
        time_str = format_relative_time(ts)

        display_name = f'{name} ({nickname})' if nickname else name
        card_w = self._width - 42

        card = bui.buttonwidget(
            parent=self._list_container,
            position=(-7, y),
            size=(card_w, row_h),
            label='',
            color=self._btn_color,
            enable_sound=True,
            autoselect=True,
            on_activate_call=lambda n=name: PlayerInfoPopup(
                n, on_close=bui.WeakCallStrict(self._refresh)
            ),
        )

        icon_size = 52
        icon_x = 10
        icon_y = y + (row_h - icon_size) / 2
        bui.imagewidget(
            parent=self._list_container,
            draw_controller=card,
            position=(icon_x, icon_y),
            size=(icon_size, icon_size),
            texture=bui.gettexture('cuteSpaz'),
        )

        text_x = icon_x + icon_size + 12

        # Name
        bui.textwidget(
            parent=self._list_container,
            draw_controller=card,
            position=(text_x, y + row_h * 0.72),
            size=(0, 0),
            text=babase.Lstr(value=display_name),
            scale=0.78,
            color=self._text_color,
            h_align='left',
            v_align='center',
            maxwidth=card_w * 0.52,
        )
        # Profile name
        if profile_str:
            bui.textwidget(
                parent=self._list_container,
                draw_controller=card,
                position=(text_x, y + row_h * 0.40),
                size=(0, 0),
                text=babase.Lstr(value=profile_str),
                scale=0.60,
                color=(0.6, 0.7, 0.9),
                h_align='left',
                v_align='center',
                maxwidth=card_w * 0.48,
            )
        # Time
        if time_str:
            bui.textwidget(
                parent=self._list_container,
                draw_controller=card,
                position=(card_w - 40, y + row_h * 0.5),
                size=(0, 0),
                text=babase.Lstr(value=time_str),
                scale=0.78,
                color=self._text_color,
                h_align='right',
                v_align='center',
                maxwidth=card_w * 0.32,
            )

    def _build_pagination(self) -> None:
        if self._pagination_widget.exists():
            self._pagination_widget.delete()
        if self._page_indicator and self._page_indicator.exists():
            self._page_indicator.delete()
        self._page_indicator = None

        total_pages = max(1, (len(self._filtered) + _PAGE_SIZE - 1) // _PAGE_SIZE)
        self._pagination_widget = bui.containerwidget(
            parent=self._root_widget,
            size=(self._width - 20, 34),
            position=(10, 5),
            background=False,
        )

        if total_pages <= 1:
            return

        MAX_VISIBLE = 10
        btn_w = 27
        gap = 9
        nav_w = 28

        if total_pages <= MAX_VISIBLE:
            total_btn_w = total_pages * (btn_w + gap)
            start_x = max(0, (self._width - 20 - total_btn_w) / 2) + 8
            for p in range(total_pages):
                x = start_x + p * (btn_w + gap)
                bui.buttonwidget(
                    parent=self._pagination_widget,
                    position=(x, 16),
                    size=(btn_w, 28),
                    label=str(p + 1),
                    color=(_theme.get_color('COLOR_ACCENT') if p == self._current_page
                           else self._btn_color),
                    textcolor=self._text_color,
                    autoselect=True,
                    scale=0.81,
                    on_activate_call=bui.WeakCallStrict(self._show_page, p),
                )
        else:
            group = self._current_page // MAX_VISIBLE
            group_start = group * MAX_VISIBLE
            group_end = min(total_pages, group_start + MAX_VISIBLE)
            visible = group_end - group_start
            total_btn_w = nav_w + gap + visible * (btn_w + gap) + nav_w + gap
            start_x = max(0, (self._width - 20 - total_btn_w) / 2) + 8
            x = start_x

            # back button
            bui.buttonwidget(
                parent=self._pagination_widget,
                position=(x, 16), size=(nav_w, 28),
                label='<', color=self._btn_color, textcolor=self._text_color,
                autoselect=True, scale=0.85,
                on_activate_call=bui.WeakCallStrict(
                    self._show_page, max(0, group_start - MAX_VISIBLE)),
            )
            x += nav_w + gap

            for p in range(group_start, group_end):
                bui.buttonwidget(
                    parent=self._pagination_widget,
                    position=(x, 16), size=(btn_w, 28),
                    label=str(p + 1),
                    color=(_theme.get_color('COLOR_ACCENT') if p == self._current_page
                           else self._btn_color),
                    textcolor=self._text_color,
                    autoselect=True, scale=0.81,
                    on_activate_call=bui.WeakCallStrict(self._show_page, p),
                )
                x += btn_w + gap

            # next button
            bui.buttonwidget(
                parent=self._pagination_widget,
                position=(x, 16), size=(nav_w, 28),
                label='>',color=self._btn_color, textcolor=self._text_color,
                autoselect=True, scale=0.85,
                on_activate_call=bui.WeakCallStrict(
                    self._show_page, min(total_pages - 1, group_end)),
            )
            x += nav_w + gap

            # page indicator centered below buttons
            self._page_indicator = bui.textwidget(
                parent=self._root_widget,
                position=(self._width / 2, 3),
                size=(0, 0),
                text=f'({self._current_page + 1}/{total_pages})',
                scale=0.7,
                h_align='center',
                v_align='center',
                color=_theme.get_color('COLOR_SECONDARY'),
            )


_MSGS_PER_PAGE = 25
_PAGE_SIZE = 10


def _load_player_chat_messages(real_name: str) -> list[str]:
    import json as _json
    try:
        import os
        if not os.path.exists(CHATS_JSON_FILE):
            return []
        with open(CHATS_JSON_FILE, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            data: dict = _json.loads(content) if content else {}
        return list(reversed(data.get(real_name) or []))
    except Exception:
        return []


_SERVER_CHAT_LINE_RE = re.compile(
    r'^\[\d{2}-\d{2}-\d{4} \| \d{2}:\d{2}:\d{2}\] \[(.*?)\] >> (.*)$'
)


def _format_server_chat_line(line: str) -> str:
    """Strip timestamp from a ChatLog.txt line: '[date] [sender] >> msg' -> 'sender: msg'."""
    match = _SERVER_CHAT_LINE_RE.match(line)
    if match:
        return f'{match.group(1)}: {match.group(2)}'
    return line


def _extract_server_chat_sender(full_text: str) -> str:
    """Return the account part of a formatted server chat line."""
    if '|' in full_text:
        return full_text.split('|', 1)[0].strip()
    if ': ' in full_text:
        return full_text.split(': ', 1)[0].strip()
    return full_text.strip()


class PlayerInfoPopup(PopupWindow):
    """Shows detailed info for a player from playerinfo"""

    def __init__(
        self,
        real_name: str = '',
        on_close: Any = None,
        server_name: str | None = None,
    ) -> None:
        self._server_name = server_name
        self._is_server_mode = server_name is not None
        self.real_name = server_name if self._is_server_mode else real_name
        self._data: dict[str, Any] = (
            {} if self._is_server_mode else get_all_players().get(real_name, {})
        )
        self._transitioning_out = False
        self._on_close = on_close

        if self._is_server_mode:
            self._messages: list[str] = load_server_chat_log(server_name)
        else:
            self._messages = _load_player_chat_messages(real_name)
        has_msgs = bool(self._messages)
        self._msgs_per_page = _MSGS_PER_PAGE
        self._total_msg_pages = max(1, (len(self._messages) + _MSGS_PER_PAGE - 1) // _MSGS_PER_PAGE)
        self._msg_page = 0

        if has_msgs or self._is_server_mode:
            self._width = 950
            self._height = 625
            self._start_gap = 475.0 if self._is_server_mode else 370.0
            self._spacing = 32.5
        else:
            self._width = 750
            self._height = 380
            self._start_gap = 75.0
            self._spacing = 35.0
        self._info_scale = 1.0

        bg_color = _theme.get_color('COLOR_BACKGROUND')
        self._btn_color = _theme.get_color('COLOR_BUTTON')
        self._text_color = _theme.get_color('COLOR_PRIMARY')

        uiscale = bui.app.ui_v1.uiscale
        if has_msgs or self._is_server_mode:
            scale = (
                1.35 if uiscale is babase.UIScale.SMALL else
                1.4 if uiscale is babase.UIScale.MEDIUM else 1.0
            )
        else:
            scale = (
                1.5 if uiscale is babase.UIScale.SMALL else
                1.4 if uiscale is babase.UIScale.MEDIUM else 1.0
            )

        super().__init__(
            position=(0.0, 0.0),
            size=(self._width, self._height),
            scale=scale,
            bg_color=bg_color,
        )

        # Title
        title_text = (
            get_lang_text('RecentPlayers.infoServerTitle')
            if self._is_server_mode
            else get_lang_text('RecentPlayers.infoTitle')
        )
        bui.textwidget(
            parent=self.root_widget,
            position=(self._width * 0.5, self._height - 25),
            size=(0, 0),
            h_align='center',
            v_align='center',
            scale=1.5,
            color=bui.app.ui_v1.title_color,
            text=title_text,
            maxwidth=self._width - 120,
        )

        # Back button
        bui.buttonwidget(
            parent=self.root_widget,
            position=(40, self._height - 58),
            size=(28, 38),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=self._btn_color,
            textcolor=self._text_color,
            enable_sound=False,
            on_activate_call=bui.WeakCallStrict(self._on_cancel_press),
        )

        nav_anchor_x = self._width * 0.78 - 30
        nav_anchor_y = self._height * 0.025 + 35

        if not self._is_server_mode:
            # Mutual servers button
            mutual = self._data.get('mutual_server') or []
            if isinstance(mutual, str):
                mutual = [mutual]
            if mutual:
                bui.buttonwidget(
                    parent=self.root_widget,
                    position=(nav_anchor_x - 34, nav_anchor_y),
                    size=(40, 40),
                    label='',
                    on_activate_call=bui.WeakCallStrict(self._show_mutual_servers),
                    color=self._btn_color,
                    autoselect=False,
                    icon=bui.gettexture('achievementFreeLoader'),
                    iconscale=1.2,
                )

            label_x = self._width * 0.1 - 45
            value_x = self._width * 0.38 - 45

            profiles: list[str] = self._data.get('profile_name') or []
            profile_str = ', '.join(profiles) if profiles else 'N/A'
            nickname_val = self._data.get('nickname') or ''
            client_id = str(self._data.get('client_id', 'N/A'))
            pb_id = str(self._data.get('pb_id') or 'N/A')
            ts = self._data.get('last_met_ts')
            last_met_str = format_relative_time(ts) or 'N/A'

            rows = [
                (get_lang_text('RecentPlayers.labelName'), real_name, False),
                (get_lang_text('RecentPlayers.labelProfile'), profile_str, False),
                (get_lang_text('RecentPlayers.labelNickname'), nickname_val if nickname_val else 'N/A', True),
                (get_lang_text('RecentPlayers.labelClientId'), client_id, False),
                (get_lang_text('RecentPlayers.labelPbId'), pb_id, False),
                (get_lang_text('RecentPlayers.labelLastMet'), last_met_str, False),
            ]

            for idx, (label, value, editable) in enumerate(rows):
                pos_y = self._height - self._start_gap - self._spacing * (idx + 1)
                button_action = bui.WeakCallStrict(self._on_name_click) if idx == 0 else None
                self._create_row(label, value, pos_y, label_x, value_x, editable, button_action)
        else:
            label_x = self._width * 0.1 - 45
            value_x = self._width * 0.38 - 45

            last_ts = get_server_chat_log_last_ts(server_name)
            last_connection_str = format_relative_time(last_ts) or 'N/A'

            rows = [
                (get_lang_text('RecentPlayers.labelName'), server_name, False),
                (get_lang_text('RecentPlayers.labelLastConnection'), last_connection_str, False),
            ]

            for idx, (label, value, editable) in enumerate(rows):
                pos_y = self._height - self._start_gap - self._spacing * (idx + 1)
                self._create_row(label, value, pos_y, label_x, value_x, editable, None)

        self._page_label: bui.Widget | None = None
        if has_msgs:
            self._scroll_widget: bui.Widget | None = None
            self._col_widget: bui.Widget | None = None
            if self._total_msg_pages > 1:
                nav_x = nav_anchor_x + 40 + 8
                bui.buttonwidget(
                    parent=self.root_widget,
                    position=(nav_x - 23, nav_anchor_y + 4),
                    size=(32, 32),
                    label='<',
                    color=self._btn_color,
                    textcolor=self._text_color,
                    autoselect=True,
                    on_activate_call=bui.WeakCallStrict(self._prev_msg_page),
                )
                bui.buttonwidget(
                    parent=self.root_widget,
                    position=(nav_x + 27, nav_anchor_y + 4),
                    size=(32, 32),
                    label='>',
                    color=self._btn_color,
                    textcolor=self._text_color,
                    autoselect=True,
                    on_activate_call=bui.WeakCallStrict(self._next_msg_page),
                )
                self._page_label = bui.textwidget(
                    parent=self.root_widget,
                    position=(nav_x + 70, nav_anchor_y + 20),
                    size=(0, 0),
                    h_align='left',
                    v_align='center',
                    scale=0.75,
                    color=self._text_color,
                    text=f'(1/{self._total_msg_pages})',
                )
            self._setup_msg_scroll()

    def _setup_msg_scroll(self, focus_last: bool = False) -> None:
        if self._scroll_widget and self._scroll_widget.exists():
            self._scroll_widget.delete()

        scroll_w = self._width - 70
        if self._is_server_mode:
            scroll_h = self._height - 210
        else:
            scroll_h = self._height - 310
        scroll_x = int((self._width - scroll_w) / 2)
        scroll_y = self._height - 64 - scroll_h
        self._scroll_widget = bui.scrollwidget(
            parent=self.root_widget,
            position=(scroll_x, scroll_y),
            size=(scroll_w, scroll_h),
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._col_widget = bui.columnwidget(
            parent=self._scroll_widget,
            border=2,
            left_border=-130,
            margin=0,
        )

        start = self._msg_page * self._msgs_per_page
        page_msgs = self._messages[start:start + self._msgs_per_page]

        last_widget = None
        for entry in page_msgs:
            if self._is_server_mode:
                full_text = _format_server_chat_line(entry)
                text = full_text
            elif ' >> ' in entry:
                profile, _, text = entry.partition(' >> ')
                full_text = f'{profile}: {text}'
            else:
                profile, text = '', entry
                full_text = f'{profile}: {text}'
            w = bui.textwidget(
                parent=self._col_widget,
                position=(0, 0),
                size=(scroll_w + 40, 22),
                text=full_text,
                maxwidth=scroll_w * 0.97,
                scale=0.72,
                h_align='left',
                v_align='center',
                color=self._text_color,
                selectable=True,
                always_highlight=True,
                autoselect=False,
            )
            bui.textwidget(
                edit=w,
                on_select_call=bui.WeakCallStrict(
                    self._on_msg_press, full_text, text, w
                ),
            )
            last_widget = w

        if focus_last and last_widget and last_widget.exists():
            bui.containerwidget(
                edit=self._scroll_widget,
                visible_child=last_widget,
            )

        if self._page_label and self._page_label.exists():
            bui.textwidget(
                edit=self._page_label,
                text=f'({self._msg_page + 1}/{self._total_msg_pages})',
            )

    def _prev_msg_page(self) -> None:
        if self._msg_page > 0:
            self._msg_page -= 1
            self._setup_msg_scroll()

    def _next_msg_page(self) -> None:
        if self._msg_page < self._total_msg_pages - 1:
            self._msg_page += 1
            self._setup_msg_scroll()

    def _create_row(
        self,
        label: str,
        value: str,
        pos_y: float,
        label_x: float,
        value_x: float,
        editable: bool = False,
        button_action: Callable[[], None] | None = None,
    ) -> None:
        bui.textwidget(
            parent=self.root_widget,
            position=(label_x, pos_y),
            size=(0, 0),
            scale=self._info_scale,
            h_align='left',
            v_align='center',
            text=label,
            color=_theme.get_color('COLOR_PRIMARY'),
        )
        if editable:
            self._nickname_widget = bui.textwidget(
                parent=self.root_widget,
                position=(value_x + 4, pos_y - 15),
                size=(150, 35),
                maxwidth=150,
                scale=self._info_scale,
                h_align='left',
                v_align='center',
                text=value if value != 'N/A' else '',
                selectable=True,
                editable=True,
                autoselect=True,
                max_chars=25,
                on_submit_call=bui.WeakCallStrict(self._save_nickname),
                color=bui.app.ui_v1.title_color,
                description='nickname',
            )
            bui.buttonwidget(
                parent=self.root_widget,
                position=(value_x + 4 + 150 + 10, pos_y - 12),
                size=(75, 35),
                label='OK',
                scale=0.8,
                on_activate_call=bui.WeakCallStrict(self._save_nickname),
                color=self._btn_color,
                autoselect=False,
            )
        else:
            if button_action is not None:
                bui.buttonwidget(
                    parent=self.root_widget,
                    position=(value_x - 3, pos_y - 18),
                    size=(38, 38),
                    label='',
                    texture=bui.gettexture('cuteSpaz'),
                    color=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=button_action,
                )
            widget = bui.textwidget(
                parent=self.root_widget,
                position=(value_x + 39 if button_action is not None else value_x, pos_y),
                size=(0, 0),
                scale=self._info_scale,
                h_align='left',
                v_align='center',
                text=value,
                selectable=True,
                click_activate=True,
                autoselect=False,
                color=bui.app.ui_v1.title_color,
            )
            if button_action is None:
                bui.textwidget(
                    edit=widget,
                    on_activate_call=lambda: self._copy(value),
                )

    def _on_name_click(self) -> None:
        from ._profile import ProfileSearchWindow
        clean_v2 = self.real_name.replace(V2_LOGO, '')
        ProfileSearchWindow(self.root_widget, v2=clean_v2)

    def _save_nickname(self) -> None:
        text = bui.textwidget(query=self._nickname_widget)
        nickname = text.strip() if text else ''
        update_player(self.real_name, 'nickname', nickname)
        bui.screenmessage(
            get_lang_text('RecentPlayers.nicknameSaved'),
            color=(0, 1, 0),
        )
        bui.getsound('ding').play()
        bui.containerwidget(edit=self.root_widget, selected_child=None)
        pw = get_active_party_window()
        if pw is not None:
            pw.refresh_after_nickname_change()

    def _copy(self, value: str) -> None:
        if value and value != 'N/A':
            babase.clipboard_set_text(value)
            bui.screenmessage(
                get_lang_text('Global.copiedToClipboard'),
                color=(0, 1, 0),
            )

    def _show_mutual_servers(self) -> None:
        mutual = self._data.get('mutual_server') or []
        if isinstance(mutual, str):
            mutual = [mutual]
        servers = []
        for entry in mutual:
            if isinstance(entry, dict):
                servers.append(entry)
            elif isinstance(entry, str):
                servers.append({'name': entry, 'address': '', 'port': 0, 'timestamp': 0})
        if not servers:
            bui.screenmessage(get_lang_text('RecentPlayers.servers') + ' ' + get_lang_text('RecentServers.noServers'))
            return
        from ._servers import LastServersWindow
        LastServersWindow(servers=servers, title=get_lang_text('RecentPlayers.servers'))

    def _on_msg_press(
        self, full_text: str, msg_only: str, widget: bui.Widget | None
    ) -> None:
        self._pressed_msg_full = full_text
        self._pressed_msg_only = msg_only
        self._pressed_msg_widget = widget
        self._pressed_msg_sender = (
            _extract_server_chat_sender(full_text) if self._is_server_mode else ''
        )

        pos = (
            widget.get_screen_space_center()
            if widget and widget.exists()
            else (400.0, 300.0)
        )
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            2.0 if uiscale is babase.UIScale.SMALL else
            1.5 if uiscale is babase.UIScale.MEDIUM else 1.2
        )
        choices = ['msg_copy', 'msg_copy_text', 'msg_insert', 'msg_translate']
        choices_display = [
            babase.Lstr(value=get_lang_text('ChatPopup.copyText')),
            babase.Lstr(value=get_lang_text('ChatPopup.copyMessage')),
            babase.Lstr(value=get_lang_text('ChatPopup.insertText')),
            babase.Lstr(value=get_lang_text('ChatPopup.translateText')),
        ]
        if self._is_server_mode:
            choices += ['view_account', 'player_info']
            choices_display += [
                babase.Lstr(value=get_lang_text('PartyWindow.viewAccount')),
                babase.Lstr(value=get_lang_text('ChatPopup.playerInfo')),
            ]
        bg = _theme.get_color('COLOR_BACKGROUND')
        txt = _theme.get_color('COLOR_PRIMARY')
        from .party import _ThemedPopupMenu
        _ThemedPopupMenu(
            position=pos,
            scale=scale,
            choices=choices,
            choices_display=choices_display,
            current_choice=choices[0],
            delegate=self,
            bg_color=bg,
            text_color=txt,
        )

    def popup_menu_selected_choice(
        self, popup_window: Any, choice: str
    ) -> None:
        if choice == 'msg_copy':
            self._copy(self._pressed_msg_full)
        elif choice == 'msg_copy_text':
            self._copy(self._pressed_msg_only)
        elif choice == 'msg_insert':
            from .party import get_active_party_window as _gapw
            pw = _gapw()
            if pw is not None and hasattr(pw, '_text_field') and pw._text_field and pw._text_field.exists():
                bui.textwidget(edit=pw._text_field, text=self._pressed_msg_full)
        elif choice == 'msg_translate':
            full = getattr(self, '_pressed_msg_full', '')
            only = self._pressed_msg_only
            prefix = full[: len(full) - len(only)] if only and full.endswith(only) else ''
            self._translate_message(
                only,
                getattr(self, '_pressed_msg_widget', None),
                prefix=prefix,
            )
        elif choice == 'view_account':
            sender = getattr(self, '_pressed_msg_sender', '')
            clean = sender.replace(V2_LOGO, '').strip()
            if clean:
                from ._profile import ProfileSearchWindow
                ProfileSearchWindow(self.root_widget, v2=clean)
        elif choice == 'player_info':
            sender = getattr(self, '_pressed_msg_sender', '')
            if sender:
                PlayerInfoPopup(sender)

    def popup_menu_closing(self, popup_window: Any) -> None:
        pass

    def _translate_message(self, text: str, widget: bui.Widget | None, prefix: str = '') -> None:
        translate_widget_text(text, widget, prefix=prefix)

    def _on_cancel_press(self) -> None:
        if self._transitioning_out:
            return
        self._transitioning_out = True
        bui.getsound('swish').play()
        if self.root_widget.exists():
            self.root_widget.delete()
        if self._on_close is not None:
            try:
                self._on_close()
            except Exception:
                pass

    def on_popup_cancel(self) -> None:
        self._on_cancel_press()