# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from datetime import datetime
import threading
from typing import (
    Callable, Optional
)

import babase
import bauiv1 as bui
from ._constants import special_char
from bauiv1lib.popup import PopupMenuWindow

from ._storage import get_lang_text, format_ban_remaining
from ._misc import spinner, _get_popup_window_scale, popup_container_widget, ThemedPopupMenu as _ThemedPopupMenu, back_button
from ._theme import _theme
from ._network import (
    get_session, api,
)
from ._roles import (
    ROLE_COLORS, is_staff_role, is_admin_role,
    can_sanitize, can_delete, can_change_role, assignable_roles,
)

_DEFAULT_PAGE_SIZE = 10


def _caller_id() -> 'int | None':
    return get_session().get('user', {}).get('id')


def _caller_role() -> str:
    return get_session().get('user', {}).get('role', 'USER')


class AdminUsersWindow:

    def __init__(self, on_close: Optional[Callable[[], None]] = None) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._on_close = on_close
        self._width = 420
        self._height = 445
        self._all_users: list[dict] = []
        self._bans_map: dict[int, dict] = {}
        self._filtered: list[dict] = []
        self._current_page = 0
        self._page_size = _DEFAULT_PAGE_SIZE
        self._countdown_widgets: list[tuple[bui.Widget, dict]] = []
        self._countdown_timer: Optional[babase.AppTimer] = None
        self._role_filter: str = 'ALL'

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=(
                1.44 if uiscale is babase.UIScale.SMALL else
                1.3 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 26),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('Admin.title'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        scroll_w = self._width - 30
        field_y = self._height - 78
        field_h = 32
        btn_h = 28

        bui.buttonwidget(
            parent=self._root_widget,
            position=(15, field_y - 5),
            size=(30, btn_h),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._close,
        )

        filter_btn_w = 56
        filter_gap = 6
        field_w = scroll_w - 50 - 8 - 52 - 15 - filter_gap - filter_btn_w - 5
        self._search_field = bui.textwidget(
            parent=self._root_widget,
            position=(53, field_y - 13),
            size=(field_w, field_h + 7),
            text='',
            h_align='left',
            v_align='center',
            editable=True,
            max_chars=40,
            maxwidth=field_w - 10,
            color=(0.9, 0.9, 0.9, 1.0),
            padding=5,
            description=get_lang_text('Global.search'),
            on_submit_call=self._on_search,
        )
        search_btn_x = 35 + field_w + 8 + 5 + 15 + 4
        bui.buttonwidget(
            parent=self._root_widget,
            position=(search_btn_x, field_y - 5),
            size=(50, btn_h),
            label=get_lang_text('Global.search'),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.68,
            enable_sound=True,
            on_activate_call=self._on_search,
        )
        self._filter_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(search_btn_x + 50 + filter_gap + 10, field_y - 5),
            size=(filter_btn_w, btn_h),
            label=self._role_filter,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.65,
            enable_sound=True,
            on_activate_call=self._show_role_filter_popup,
        )

        filter_btn_x = search_btn_x + 50 + filter_gap + 10
        bui.buttonwidget(
            parent=self._root_widget,
            position=(filter_btn_x, field_y + 30),
            size=(filter_btn_w, 20),
            label=get_lang_text('Admin.logsButton'),
            color=(0.12, 0.25, 0.45),
            textcolor=(0.45, 0.75, 1.0),
            text_scale=0.58,
            enable_sound=True,
            on_activate_call=self._open_logs,
        )

        self._scroll_h = self._height - 78 - 6 - 44 - 10
        self._scroll: Optional[bui.Widget] = None

        self._pagination_widget = bui.containerwidget(
            parent=self._root_widget,
            size=(self._width - 20, 34),
            position=(10, 5),
            background=False,
        )
        self._list_container: Optional[bui.Widget] = None

        self._loading_spinner: Optional[bui.Widget] = None
        try:
            self._loading_spinner = spinner(
                parent=self._root_widget,
                position=(self._width * 0.5 - 25, self._height * 0.5 - 25),
                size=(50, 50),
                color=(1, 1, 1),
                visible=True,
            )
        except Exception as e:
            print(f'Error creating spinner: {e}')

        threading.Thread(target=self._fetch_users, daemon=True).start()

    def _fetch_users(self) -> None:
        (users_body, users_status), (bans_body, bans_status) = (
            api('admin_users'),
            api('admin_bans'),
        )

        def _apply() -> None:
            if not self._root_widget.exists():
                return
            if self._loading_spinner and self._loading_spinner.exists():
                self._loading_spinner.delete()

            if users_status != 200 or not isinstance(users_body, dict):
                bui.textwidget(
                    parent=self._root_widget,
                    position=(self._width * 0.5, self._height * 0.5),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text=get_lang_text('Admin.noUsers'),
                    scale=0.85,
                    color=(0.7, 0.4, 0.4),
                )
                return

            users_list = users_body.get('users', [])
            self._page_size = int(users_body.get('pageSize', _DEFAULT_PAGE_SIZE))

            if bans_status == 200 and isinstance(bans_body, list):
                self._bans_map = {b['user_id']: b for b in bans_body if 'user_id' in b}

            self._all_users = users_list
            self._filtered = users_list
            self._current_page = 0
            self._show_page(0)

        babase.pushcall(_apply, from_other_thread=True)

    def _reload(self) -> None:
        """Re-fetches users and bans after a ban/unban action."""
        threading.Thread(target=self._fetch_users, daemon=True).start()

    def _on_search(self) -> None:
        self._apply_filters()

    def _apply_filters(self) -> None:
        query = (bui.textwidget(query=self._search_field) or '').strip().lower()
        result = self._all_users
        if self._role_filter != 'ALL':
            result = [u for u in result if u.get('role', 'USER') == self._role_filter]
        if query:
            result = [
                u for u in result
                if query in str(u.get('id', '')).lower()
                or query in (u.get('name', '') or '').lower()
                or query in (u.get('nickname', '') or '').lower()
            ]
        self._filtered = result
        self._show_page(0)

    def _show_role_filter_popup(self) -> None:
        choices = ['ALL', 'USER', 'MANAGER', 'ADMIN', 'OWNER']
        _ThemedPopupMenu(
            position=self._filter_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=choices,
            choices_display=[bui.Lstr(value=c) for c in choices],
            current_choice=self._role_filter,
            delegate=self,
            width=150.0,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
        )

    def popup_menu_selected_choice(self, _: 'PopupMenuWindow', choice: str) -> None:
        self._role_filter = choice
        bui.buttonwidget(edit=self._filter_btn, label=choice)
        self._apply_filters()

    def popup_menu_closing(self, _: 'PopupMenuWindow') -> None:
        pass

    def _show_page(self, page: int) -> None:
        if not self._root_widget.exists():
            return
        self._current_page = page

        # stop previous countdown timer
        if self._countdown_timer is not None:
            self._countdown_timer = None
        self._countdown_widgets = []

        if self._list_container and self._list_container.exists():
            self._list_container.delete()

        scroll_w = self._width - 30
        if self._scroll and self._scroll.exists():
            self._scroll.delete()

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(15, 44),
            size=(scroll_w, self._scroll_h),
            simple_culling_v=50,
            color=_theme.get_color('COLOR_ACCENT'),
        )

        start = page * self._page_size
        page_users = self._filtered[start:start + self._page_size]

        row_h = 46
        content_h = max(row_h, len(page_users) * row_h + 6)
        self._list_container = bui.containerwidget(
            parent=self._scroll,
            size=(scroll_w - 10, content_h),
            background=False,
        )

        if not page_users:
            bui.textwidget(
                parent=self._list_container,
                position=((scroll_w - 10) * 0.5, content_h * 0.5),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text=get_lang_text('Admin.noUsers'),
                scale=0.78,
                color=(0.5, 0.5, 0.5),
            )
        else:
            my_id = _caller_id()
            caller_role = _caller_role()
            role_colors = dict(ROLE_COLORS)
            role_colors['USER'] = (0.6, 0.6, 0.6)
            total = len(page_users)
            for i, user in enumerate(page_users):
                y = (total - 1 - i) * row_h + 3
                uid = user.get('id')
                raw_nick = user.get('nickname', '?')
                nick = raw_nick[:12] + '...' if len(raw_nick) > 12 else raw_nick
                name = user.get('name', '?')
                role = user.get('role', 'USER')
                role_color = role_colors.get(role, (0.6, 0.6, 0.6))
                ban = self._bans_map.get(uid) if uid is not None else None
                is_self = uid == my_id

                row = bui.containerwidget(
                    parent=self._list_container,
                    size=(scroll_w - 14, row_h - 4),
                    position=(0, y),
                    background=False,
                )
                rw = scroll_w - 14

                nick_color = (1.0, 0.35, 0.35) if ban else (0.9, 0.9, 0.9)
                bui.textwidget(
                    parent=row,
                    position=(4, (row_h - 4) * 0.5 + 5),
                    size=(0, 0),
                    h_align='left',
                    v_align='center',
                    text=nick,
                    scale=0.76,
                    color=nick_color,
                    maxwidth=140,
                )

                sub_y = (row_h - 4) * 0.5 - 9
                if ban:
                    countdown_widget = bui.textwidget(
                        parent=row,
                        position=(4, sub_y),
                        size=(0, 0),
                        h_align='left',
                        v_align='center',
                        text=format_ban_remaining(ban),
                        scale=0.55,
                        color=(1.0, 0.45, 0.45),
                        maxwidth=140,
                    )
                    if ban.get('ban_type') != 'permanent':
                        self._countdown_widgets.append((countdown_widget, ban))
                else:
                    bui.textwidget(
                        parent=row,
                        position=(4, sub_y),
                        size=(0, 0),
                        h_align='left',
                        v_align='center',
                        text=f'@{name}',
                        scale=0.58,
                        color=(0.5, 0.5, 0.5),
                        maxwidth=130,
                    )

                bui.textwidget(
                    parent=row,
                    position=(rw * 0.5 - 7, (row_h - 4) * 0.5 + 1),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text=role,
                    scale=0.63,
                    color=role_color,
                )

                can_act = (
                    not is_self
                    and is_staff_role(caller_role)
                    and can_sanitize(caller_role, role)
                )
                if can_act and uid is not None:
                    user_dict = {
                        'id': uid,
                        'uid': user.get('uid'),
                        'nickname': nick,
                        'name': name,
                        'v2': user.get('v2') or '',
                        'description': user.get('description') or '',
                        'role': user.get('role', 'USER'),
                    }
                    bui.buttonwidget(
                        parent=row,
                        position=(rw - 80, (row_h - 4) * 0.5 - 13),
                        size=(50, 24),
                        label='...',
                        color=_theme.get_color('COLOR_BUTTON'),
                        textcolor=_theme.get_color('COLOR_PRIMARY'),
                        text_scale=0.7,
                        enable_sound=True,
                        on_activate_call=babase.CallPartial(
                            self._open_actions, user_dict, ban,
                        ),
                    )

        if self._countdown_widgets:
            self._countdown_timer = babase.AppTimer(
                1.0, babase.CallStrict(self._update_countdowns), repeat=True,
            )

        self._build_pagination()

    def _update_countdowns(self) -> None:
        if not self._root_widget.exists():
            self._countdown_timer = None
            return
        for widget, ban in self._countdown_widgets:
            if widget.exists():
                bui.textwidget(edit=widget, text=format_ban_remaining(ban))

    def _build_pagination(self) -> None:
        if self._pagination_widget and self._pagination_widget.exists():
            self._pagination_widget.delete()

        total_pages = max(1, (len(self._filtered) + self._page_size - 1) // self._page_size)
        pw = self._width - 20
        self._pagination_widget = bui.containerwidget(
            parent=self._root_widget,
            size=(pw, 34),
            position=(10, 10),
            background=False,
        )

        nav_w = 32
        gap = 8
        label_w = 60
        total_w = nav_w + gap + label_w + gap + nav_w
        cx = (pw - total_w) / 2

        prev_page = max(0, self._current_page - 1)
        next_page = min(total_pages - 1, self._current_page + 1)

        bui.buttonwidget(
            parent=self._pagination_widget,
            position=(cx, 4), size=(nav_w, 26),
            label='<',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            autoselect=True, scale=0.85,
            on_activate_call=babase.CallPartial(self._show_page, prev_page),
        )

        bui.textwidget(
            parent=self._pagination_widget,
            position=(cx + nav_w + gap + label_w * 0.5, 17),
            size=(0, 0),
            h_align='center', v_align='center',
            text=f'({self._current_page + 1}/{total_pages})',
            scale=0.72,
            color=_theme.get_color('COLOR_SECONDARY'),
        )

        bui.buttonwidget(
            parent=self._pagination_widget,
            position=(cx + nav_w + gap + label_w + gap, 4), size=(nav_w, 26),
            label='>',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            autoselect=True, scale=0.85,
            on_activate_call=babase.CallPartial(self._show_page, next_page),
        )

    def _open_actions(self, user: dict, ban: Optional[dict]) -> None:
        AdminActionsPopup(user=user, ban=ban, on_done=self._reload)

    def _open_logs(self) -> None:
        LogsWindow()

    def _close(self) -> None:
        self._countdown_timer = None
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
        if self._on_close is not None:
            self._on_close()


class LogsWindow:
    """Admin activity log viewer. Shows GAME_JOIN/LEAVE, account events, and auth events."""

    _ACTION_STYLES: dict = {
        'GAME_JOIN':       ('JOIN',    (0.10, 0.38, 0.10), (0.35, 1.0,  0.35)),
        'GAME_LEAVE':      ('LEAVE',   (0.42, 0.25, 0.05), (1.0,  0.72, 0.22)),
        'ACCOUNT_CREATED': ('CREATED', (0.08, 0.22, 0.50), (0.42, 0.72, 1.0 )),
        'ACCOUNT_DELETED': ('DELETED', (0.48, 0.07, 0.07), (1.0,  0.32, 0.32)),
        'USER_LOGIN':      ('LOGIN',   (0.07, 0.38, 0.28), (0.28, 0.88, 0.62)),
        'USER_LOGOUT':     ('LOGOUT',  (0.22, 0.22, 0.22), (0.62, 0.62, 0.62)),
    }

    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 420
        self._height = 445
        self._action_filter: str = 'ALL'
        self._current_page = 0
        self._page_size = 15
        self._total_pages = 1

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=(
                1.44 if uiscale is babase.UIScale.SMALL else
                1.3 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )

        title_y = self._height - 58 + 14
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, title_y),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('Admin.logsTitle'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=160,
        )

        field_y = self._height - 58
        btn_h = 28
        filter_btn_w = 80

        bui.buttonwidget(
            parent=self._root_widget,
            position=(15, field_y - 5),
            size=(30, btn_h),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._close,
        )

        self._filter_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(self._width - 15 - filter_btn_w, field_y - 5),
            size=(filter_btn_w, btn_h),
            label='ALL',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.6,
            enable_sound=True,
            on_activate_call=self._show_filter_popup,
        )

        self._scroll_h = self._height - 58 - 6 - 44 - 10
        self._scroll: Optional[bui.Widget] = None
        self._list_container: Optional[bui.Widget] = None

        self._pagination_widget = bui.containerwidget(
            parent=self._root_widget,
            size=(self._width - 20, 34),
            position=(10, 5),
            background=False,
        )

        self._loading_spinner: Optional[bui.Widget] = None
        try:
            self._loading_spinner = spinner(
                parent=self._root_widget,
                position=(self._width * 0.5 - 25, self._height * 0.5 - 25),
                size=(50, 50),
                color=(1, 1, 1),
                visible=True,
            )
        except Exception as e:
            print(f'Error creating spinner: {e}')

        threading.Thread(target=lambda: self._fetch_logs(0), daemon=True).start()

    def _fetch_logs(self, page: int) -> None:
        params = {'page': str(page + 1), 'pageSize': str(self._page_size)}
        if self._action_filter != 'ALL':
            params['action'] = self._action_filter
        body, status = api('admin_logs', params)

        def _apply() -> None:
            if not self._root_widget.exists():
                return
            if self._loading_spinner and self._loading_spinner.exists():
                self._loading_spinner.delete()
                self._loading_spinner = None

            if status != 200 or not isinstance(body, dict):
                if self._scroll and self._scroll.exists():
                    self._scroll.delete()
                bui.textwidget(
                    parent=self._root_widget,
                    position=(self._width * 0.5, self._height * 0.5),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text=get_lang_text('Admin.noLogs'),
                    scale=0.85,
                    color=(0.7, 0.4, 0.4),
                )
                return

            logs = body.get('logs', [])
            total = body.get('total', 0)
            self._total_pages = max(1, (total + self._page_size - 1) // self._page_size)
            self._current_page = page
            self._show_page(logs)

        babase.pushcall(_apply, from_other_thread=True)

    def _show_filter_popup(self) -> None:
        from .party import _ThemedPopupMenu
        choices = ['ALL', 'GAME_JOIN', 'GAME_LEAVE', 'ACCOUNT_CREATED', 'ACCOUNT_DELETED', 'USER_LOGIN', 'USER_LOGOUT']
        _ThemedPopupMenu(
            position=self._filter_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=choices,
            choices_display=[bui.Lstr(value=c) for c in choices],
            current_choice=self._action_filter,
            delegate=self,
            width=170.0,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
        )

    def popup_menu_selected_choice(self, _: 'PopupMenuWindow', choice: str) -> None:
        self._action_filter = choice
        style = self._ACTION_STYLES.get(choice)
        label = style[0] if style else choice
        bui.buttonwidget(edit=self._filter_btn, label=label)
        self._current_page = 0
        self._show_loading()
        threading.Thread(target=lambda: self._fetch_logs(0), daemon=True).start()

    def popup_menu_closing(self, _: 'PopupMenuWindow') -> None:
        pass

    def _show_loading(self) -> None:
        if self._scroll and self._scroll.exists():
            self._scroll.delete()
        try:
            self._loading_spinner = spinner(
                parent=self._root_widget,
                position=(self._width * 0.5 - 25, self._height * 0.5 - 25),
                size=(50, 50),
                color=(1, 1, 1),
                visible=True,
            )
        except Exception:
            pass

    def _show_page(self, logs: list) -> None:
        if not self._root_widget.exists():
            return

        if self._list_container and self._list_container.exists():
            self._list_container.delete()

        scroll_w = self._width - 40
        if self._scroll and self._scroll.exists():
            self._scroll.delete()

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(20, 44),
            size=(scroll_w, self._scroll_h),
            simple_culling_v=50,
            color=_theme.get_color('COLOR_ACCENT'),
        )

        row_h = 42
        content_h = max(row_h, len(logs) * row_h + 6)
        self._list_container = bui.containerwidget(
            parent=self._scroll,
            size=(scroll_w - 10, content_h),
            background=False,
        )

        if not logs:
            bui.textwidget(
                parent=self._list_container,
                position=((scroll_w - 10) * 0.5, content_h * 0.5),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text=get_lang_text('Admin.noLogs'),
                scale=0.78,
                color=(0.5, 0.5, 0.5),
            )
        else:
            role_colors = dict(ROLE_COLORS)
            role_colors['USER'] = (0.6, 0.6, 0.6)
            total = len(logs)
            for i, log in enumerate(logs):
                y = (total - 1 - i) * row_h + 3
                action = log.get('action', '')
                name = log.get('name', '?')
                role = log.get('role', 'USER')
                ts_raw = log.get('created_at', '')

                style = self._ACTION_STYLES.get(action, (action, (0.28, 0.28, 0.28), (0.75, 0.75, 0.75)))
                badge_label, badge_bg, badge_fg = style

                try:
                    dt = datetime.fromisoformat(ts_raw.replace('Z', '+00:00'))
                    ts = dt.astimezone().strftime('%m/%d %H:%M')
                except Exception:
                    ts = ts_raw[:16] if ts_raw else ''

                rw = scroll_w - 14
                row = bui.containerwidget(
                    parent=self._list_container,
                    size=(rw, row_h - 4),
                    position=(0, y),
                    background=False,
                )

                badge_w = 58
                bui.textwidget(
                    parent=row,
                    position=(badge_w * 0.5 + 2, (row_h - 4) * 0.5 + 1),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text=badge_label,
                    scale=0.52,
                    color=badge_fg,
                    maxwidth=badge_w - 4,
                )

                role_color = role_colors.get(role, (0.6, 0.6, 0.6))
                bui.textwidget(
                    parent=row,
                    position=(badge_w + 8, (row_h - 4) * 0.5 + 5),
                    size=(0, 0),
                    h_align='left',
                    v_align='center',
                    text=name,
                    scale=0.72,
                    color=(0.9, 0.9, 0.9),
                    maxwidth=115,
                )
                bui.textwidget(
                    parent=row,
                    position=(badge_w + 8, (row_h - 4) * 0.5 - 9),
                    size=(0, 0),
                    h_align='left',
                    v_align='center',
                    text=role,
                    scale=0.50,
                    color=role_color,
                    maxwidth=80,
                )

                bui.textwidget(
                    parent=row,
                    position=(rw - 15, (row_h - 4) * 0.5),
                    size=(0, 0),
                    h_align='right',
                    v_align='center',
                    text=ts,
                    scale=0.58,
                    color=(0.6, 0.6, 0.72),
                    maxwidth=92,
                )

        self._build_pagination()

    def _build_pagination(self) -> None:
        if self._pagination_widget and self._pagination_widget.exists():
            self._pagination_widget.delete()

        pw = self._width - 20
        self._pagination_widget = bui.containerwidget(
            parent=self._root_widget,
            size=(pw, 34),
            position=(10, 10),
            background=False,
        )

        nav_w = 32
        gap = 8
        label_w = 60
        total_w = nav_w + gap + label_w + gap + nav_w
        cx = (pw - total_w) / 2

        prev_page = max(0, self._current_page - 1)
        next_page = min(self._total_pages - 1, self._current_page + 1)

        bui.buttonwidget(
            parent=self._pagination_widget,
            position=(cx, 4), size=(nav_w, 26),
            label='<',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            autoselect=True, scale=0.85,
            on_activate_call=babase.CallPartial(self._go_to_page, prev_page),
        )

        bui.textwidget(
            parent=self._pagination_widget,
            position=(cx + nav_w + gap + label_w * 0.5, 17),
            size=(0, 0),
            h_align='center', v_align='center',
            text=f'({self._current_page + 1}/{self._total_pages})',
            scale=0.72,
            color=_theme.get_color('COLOR_SECONDARY'),
        )

        bui.buttonwidget(
            parent=self._pagination_widget,
            position=(cx + nav_w + gap + label_w + gap, 4), size=(nav_w, 26),
            label='>',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            autoselect=True, scale=0.85,
            on_activate_call=babase.CallPartial(self._go_to_page, next_page),
        )

    def _go_to_page(self, page: int) -> None:
        self._show_loading()
        threading.Thread(target=lambda: self._fetch_logs(page), daemon=True).start()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class AdminActionsPopup:
    """Popup with view/edit/role/ban options for a user"""

    def __init__(
        self,
        user: dict,
        ban: Optional[dict] = None,
        on_done: Optional[Callable] = None,
    ) -> None:
        self._user = user
        self._ban = ban
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 240
        caller_role = _caller_role()
        target_role = user.get('role', 'USER')
        is_banned = ban is not None
        show_edit = is_admin_role(caller_role) and target_role != 'OWNER'
        show_change_role = is_admin_role(caller_role) and can_change_role(caller_role, target_role)
        show_ban = is_banned or can_sanitize(caller_role, target_role)
        show_delete = is_admin_role(caller_role) and can_delete(caller_role, target_role)
        rows = 1 + int(show_edit) + int(show_change_role) + int(show_ban) + int(show_delete)
        self._height = int((60 + rows * 46) * 1.15)

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        nick = user.get('nickname', '?')
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 31),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=nick,
            scale=0.9,
            color=(1, 1, 1),
            maxwidth=self._width * 0.4,
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(15, self._height - 44),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        fw = self._width - 28
        y = self._height - 105
        self._unban_btn: Optional[bui.Widget] = None
        self._unban_timer: Optional[babase.AppTimer] = None

        bui.buttonwidget(
            parent=self._root_widget,
            position=(14, y),
            size=(fw, 36),
            label=get_lang_text('FriendMenu.viewAccount'),
            color=(0.2, 0.28, 0.4),
            textcolor=(0.6, 0.7, 1.0),
            enable_sound=True,
            on_activate_call=self._view_account,
        )
        y -= 46

        if show_edit:
            bui.buttonwidget(
                parent=self._root_widget,
                position=(14, y),
                size=(fw, 36),
                label=get_lang_text('Admin.editProfile'),
                color=(0.25, 0.25, 0.4),
                textcolor=(0.7, 0.7, 1.0),
                enable_sound=True,
                on_activate_call=lambda: AdminEditProfilePopup(user=user, on_done=on_done),
            )
            y -= 46

        if show_change_role:
            bui.buttonwidget(
                parent=self._root_widget,
                position=(14, y),
                size=(fw, 36),
                label=get_lang_text('Admin.changeRole'),
                color=(0.25, 0.35, 0.5),
                textcolor=(0.6, 0.7, 1.0),
                enable_sound=True,
                on_activate_call=lambda: AdminChangeRolePopup(user=user, on_done=on_done),
            )
            y -= 46

        if show_ban:
            if is_banned:
                ban_txt = format_ban_remaining(ban)
                label = f'Unban ({ban_txt})' if ban_txt else 'Unban'
                self._unban_btn = bui.buttonwidget(
                    parent=self._root_widget,
                    position=(14, y),
                    size=(fw, 36),
                    label=label,
                    color=(0.2, 0.5, 0.2),
                    textcolor=(0.7, 1.0, 0.7),
                    enable_sound=True,
                    on_activate_call=self._confirm_unban,
                )
                if ban.get('ban_type') != 'permanent':
                    self._unban_timer = babase.AppTimer(
                        1.0, babase.CallStrict(self._update_unban_label), repeat=True,
                    )
            else:
                bui.buttonwidget(
                    parent=self._root_widget,
                    position=(14, y),
                    size=(fw, 36),
                    label=get_lang_text('Admin.banUser'),
                    color=(0.55, 0.15, 0.15),
                    textcolor=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=lambda: AdminBanPopup(user=user, on_done=on_done),
                )
            y -= 46

        if show_delete:
            bui.buttonwidget(
                parent=self._root_widget,
                position=(14, y),
                size=(fw, 36),
                label=get_lang_text('Admin.deleteAccount'),
                color=(0.5, 0.1, 0.1),
                textcolor=(1, 0.6, 0.6),
                enable_sound=True,
                on_activate_call=self._confirm_delete,
            )

    def _update_unban_label(self) -> None:
        if self._unban_btn is None or not self._unban_btn.exists():
            self._unban_timer = None
            return
        ban_txt = format_ban_remaining(self._ban)
        label = f'Unban ({ban_txt})' if ban_txt else 'Unban'
        bui.buttonwidget(edit=self._unban_btn, label=label)

    def _view_account(self) -> None:
        uid = self._user.get('uid') or ''
        nick = self._user.get('nickname', '?')
        from ._accounts import AccountWindow
        AccountWindow(
            uid=uid,
            nickname=nick,
            source_widget=getattr(self, '_root_widget', None),
            is_self=False,
            is_friend=False,
        )

    def _confirm_unban(self) -> None:
        nick = self._user.get('nickname', '?')
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=f'Unban {nick}?',
            action=self._do_unban,
            ok_text='Unban',
            cancel_text=bui.Lstr(resource='cancelText'),
            color=(0.7, 1.0, 0.7),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_unban(self) -> None:
        uid = self._user.get('uid') or ''
        nick = self._user.get('nickname', '?')
        if not uid:
            return
        on_done = self._on_done

        def _run() -> None:
            _, status = api('admin_ban_remove', {'uid': str(uid)})

            def _apply() -> None:
                if status in (200, 204):
                    bui.screenmessage(
                        get_lang_text('Admin.unbanned').format(nick=nick),
                        color=(0.5, 1, 0.5),
                    )
                    bui.getsound('cashRegister').play()
                    if on_done:
                        on_done()
                else:
                    bui.screenmessage(f'Error ({status})', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()
        self._close()

    def _confirm_delete(self) -> None:
        nick = self._user.get('nickname', '?')
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('Admin.deleteAccountConfirm').format(nick=nick),
            action=self._do_delete,
            ok_text=get_lang_text('Admin.deleteAccount'),
            cancel_text=bui.Lstr(resource='cancelText'),
            color=(1.0, 0.5, 0.5),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_delete(self) -> None:
        uid = self._user.get('uid') or ''
        nick = self._user.get('nickname', '?')
        if not uid:
            return
        on_done = self._on_done

        def _run() -> None:
            _, status = api('admin_user_delete', {'uid': str(uid)})

            def _apply() -> None:
                if status in (200, 204):
                    bui.screenmessage(
                        get_lang_text('Admin.accountDeleted').format(nick=nick),
                        color=(1, 0.5, 0.5),
                    )
                    bui.getsound('shieldDown').play()
                    if on_done:
                        on_done()
                else:
                    bui.screenmessage(f'Error ({status})', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()
        self._close()

    def _close(self) -> None:
        self._unban_timer = None
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class AdminBanPopup:
    """Popup to ban a user"""

    _CFG_BAN_TYPE = '_bampui_admin_ban_type'
    _CFG_BAN_DURATION = '_bampui_admin_ban_duration'
    _DURATION_CHOICES = ['5', '10', '20', '30', '45', '60', '120', '300']
    _TYPE_CHOICES = ['hours', 'days', 'permanent']

    def __init__(self, user: dict, on_done: Optional[Callable] = None) -> None:
        self._user = user
        self._on_done = on_done
        self._active_popup: str = ''

        cfg = babase.app.config
        self._ban_type: str = cfg.get(self._CFG_BAN_TYPE, 'hours')
        self._ban_duration: str = cfg.get(self._CFG_BAN_DURATION, '24')

        uiscale = bui.app.ui_v1.uiscale
        self._width = 360
        self._height = 348

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        nick = user.get('nickname', '?')
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 29),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('Admin.confirmBan').format(nick=nick),
            scale=0.88,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width * 0.65,
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(15, self._height - 44),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        clr_label = _theme.get_color('COLOR_SECONDARY')
        fw = self._width - 28
        btn_w = int(self._width * 0.4)
        y = self._height - 62 - 17

        # ban type selector
        bui.textwidget(
            parent=self._root_widget,
            position=(14, y),
            size=(0, 0),
            h_align='left', v_align='center',
            text=get_lang_text('Admin.selectBanType'),
            scale=0.68, color=clr_label,
        )
        y -= 32 + 10
        self._type_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(14, y),
            size=(btn_w, 30),
            label=self._type_label(self._ban_type),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.72,
            enable_sound=True,
            on_activate_call=self._open_type_popup,
        )
        y -= 38 - 7

        # duration selector
        bui.textwidget(
            parent=self._root_widget,
            position=(14, y),
            size=(0, 0),
            h_align='left', v_align='center',
            text=get_lang_text('Admin.duration'),
            scale=0.68, color=clr_label,
        )
        y -= 32 + 10
        self._duration_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(14, y),
            size=(btn_w, 30),
            label=self._ban_duration,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.72,
            enable_sound=True,
            on_activate_call=self._open_duration_popup,
        )
        if self._ban_type == 'permanent':
            bui.buttonwidget(edit=self._duration_btn, color=(0.2, 0.2, 0.2),
                             textcolor=(0.4, 0.4, 0.4))
        y -= 38 - 7

        # reason field
        bui.textwidget(
            parent=self._root_widget,
            position=(14, y),
            size=(0, 0),
            h_align='left', v_align='center',
            text=get_lang_text('Admin.reason'),
            scale=0.68, color=clr_label,
        )
        y -= 7 + 35 + 10
        self._reason_field = bui.textwidget(
            parent=self._root_widget,
            position=(14, y),
            size=(fw, 42),
            text='',
            h_align='left', v_align='center',
            editable=True, max_chars=100,
            maxwidth=fw - 10,
            color=(0.9, 0.9, 0.9, 1.0), padding=6,
        )

        ban_btn_w = int(self._width * 0.85)
        bui.buttonwidget(
            parent=self._root_widget,
            position=((self._width - ban_btn_w) // 2, 12),
            size=(ban_btn_w, 38),
            label=get_lang_text('Admin.ban'),
            color=(0.65, 0.1, 0.1),
            textcolor=(1, 1, 1),
            enable_sound=True,
            on_activate_call=self._confirm_ban,
        )

    def _type_label(self, ban_type: str) -> str:
        return {
            'hours': get_lang_text('Admin.hours'),
            'days': get_lang_text('Admin.days'),
            'permanent': get_lang_text('Admin.permanent'),
        }.get(ban_type, ban_type)

    def _open_type_popup(self) -> None:
        self._active_popup = 'type'
        _ThemedPopupMenu(
            position=self._type_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=self._TYPE_CHOICES,
            choices_display=bui.Lstr(value='') if False else [
                bui.Lstr(value=self._type_label(c)) for c in self._TYPE_CHOICES
            ],
            current_choice=self._ban_type,
            delegate=self,
            width=190.0,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
        )

    def _open_duration_popup(self) -> None:
        if self._ban_type == 'permanent':
            return
        self._active_popup = 'duration'
        _ThemedPopupMenu(
            position=self._duration_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=self._DURATION_CHOICES,
            current_choice=self._ban_duration if self._ban_duration in self._DURATION_CHOICES else self._DURATION_CHOICES[0],
            delegate=self,
            width=190.0,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
        )

    def popup_menu_selected_choice(self, _: 'PopupMenuWindow', choice: str) -> None:
        if self._active_popup == 'type':
            self._ban_type = choice
            babase.app.config[self._CFG_BAN_TYPE] = choice
            babase.app.config.apply_and_commit()
            bui.buttonwidget(edit=self._type_btn, label=self._type_label(choice))
            is_perm = choice == 'permanent'
            bui.buttonwidget(
                edit=self._duration_btn,
                color=(0.2, 0.2, 0.2) if is_perm else _theme.get_color('COLOR_BUTTON'),
                textcolor=(0.4, 0.4, 0.4) if is_perm else _theme.get_color('COLOR_PRIMARY'),
            )
        elif self._active_popup == 'duration':
            self._ban_duration = choice
            babase.app.config[self._CFG_BAN_DURATION] = choice
            babase.app.config.apply_and_commit()
            bui.buttonwidget(edit=self._duration_btn, label=choice)

    def popup_menu_closing(self, _: 'PopupMenuWindow') -> None:
        self._active_popup = ''

    def _confirm_ban(self) -> None:
        nick = self._user.get('nickname', '?')
        if self._ban_type == 'permanent':
            duration_str = get_lang_text('Admin.permanent')
        else:
            duration_str = f'{self._ban_duration} {self._type_label(self._ban_type)}'
        text = get_lang_text('Admin.confirmBan').format(nick=nick) + f'\n{duration_str}'
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=text,
            action=self._do_ban,
            ok_text=get_lang_text('Admin.ban'),
            cancel_text=bui.Lstr(resource='cancelText'),
            color=(1.0, 0.6, 0.6),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_ban(self) -> None:
        uid = self._user.get('uid')
        nick = self._user.get('nickname', '?')
        if uid is None:
            return
        on_done = self._on_done

        ban_type = self._ban_type
        reason = (bui.textwidget(query=self._reason_field) or '').strip()
        payload: dict = {'uid': uid, 'banType': ban_type}
        if reason:
            payload['reason'] = reason

        if ban_type != 'permanent':
            try:
                duration = max(1, int(self._ban_duration))
            except ValueError:
                duration = 24
            payload['duration'] = duration

        def _run() -> None:
            body, status = api('admin_ban_create', {}, payload)
            print(f'[BAN] status={status} body={body} payload={payload}')

            def _apply() -> None:
                if status == 201:
                    bui.screenmessage(
                        get_lang_text('Admin.banned').format(nick=nick),
                        color=(1, 0.4, 0.4),
                    )
                    bui.getsound('shieldDown').play()
                    if on_done:
                        on_done()
                else:
                    error_text = body.get('error') if isinstance(body, dict) else str(body)
                    bui.screenmessage(f'Error ({status}): {error_text}', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()
        self._close()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class AdminChangeRolePopup:
    """Popup to change a user's role."""

    def __init__(self, user: dict, on_done: Optional[Callable] = None) -> None:
        self._user = user
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 240
        caller_role = _caller_role()
        roles = assignable_roles(caller_role)

        self._height = int((60 + len(roles) * 46) * 1.2)

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        nick = user.get('nickname', '?')
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 29),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=f'{get_lang_text("Admin.changeRole")}: {nick}',
            scale=0.78,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width * 0.5,
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(10, self._height - 44),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        fw = self._width - 28
        y = self._height - 74 - 30
        role_colors = {
            'USER': ((0.25, 0.3, 0.25), (0.7, 1.0, 0.7)),
            'MANAGER': ((0.3, 0.3, 0.15), (1.0, 0.9, 0.4)),
            'ADMIN': ((0.4, 0.15, 0.15), (1.0, 0.5, 0.5)),
        }
        for role in roles:
            bg, txt = role_colors.get(role, ((0.25, 0.25, 0.25), (0.8, 0.8, 0.8)))
            bui.buttonwidget(
                parent=self._root_widget,
                position=(14, y),
                size=(fw, 36),
                label=role,
                color=bg,
                textcolor=txt,
                enable_sound=True,
                on_activate_call=babase.CallPartial(self._set_role, role),
            )
            y -= 46

    def _set_role(self, role: str) -> None:
        uid = self._user.get('uid') or ''
        nick = self._user.get('nickname', '?')
        current_role = self._user.get('role', 'USER')
        if not uid:
            return

        if role == current_role:
            bui.screenmessage(
                get_lang_text('Admin.roleAlreadySet').format(nick=nick, role=role),
                color=(1, 0.8, 0.3),
            )
            bui.getsound('error').play()
            return

        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('Admin.roleConfirm').format(nick=nick, role=role),
            action=babase.CallPartial(self._do_set_role, role),
            ok_text=get_lang_text('Admin.confirm'),
            cancel_text=bui.Lstr(resource='cancelText'),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_set_role(self, role: str) -> None:
        uid = self._user.get('uid') or ''
        nick = self._user.get('nickname', '?')
        if not uid:
            return
        on_done = self._on_done

        def _run() -> None:
            _, status = api('admin_user_role', {'uid': str(uid)}, {'role': role})

            def _apply() -> None:
                if status == 200:
                    bui.screenmessage(
                        f'{nick}: {get_lang_text("Admin.roleChanged")} → {role}',
                        color=(0.5, 0.9, 1.0),
                    )
                    bui.getsound('cashRegister').play()
                    self._close()
                    if on_done:
                        on_done()
                elif status == 403:
                    bui.screenmessage('Forbidden', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()
                else:
                    bui.screenmessage(f'Error ({status})', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class AdminEditProfilePopup:
    """Popup for ADMIN to change name, nickname, password, description or v2 of another user."""

    def __init__(self, user: dict, on_done: Optional[Callable] = None) -> None:
        self._user = user
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 500
        field_h = 51
        lbl_gap = 62
        field_gap = 7
        n_fields = 5
        self._height = 68 + n_fields * (lbl_gap + field_gap) + field_h + 56 - 40

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=(
                1.0 if uiscale is babase.UIScale.SMALL else
                0.85 if uiscale is babase.UIScale.MEDIUM else 0.75
            ),
        )

        nick = user.get('nickname', '?')
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 24),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=f'{get_lang_text("Admin.editProfile")}: {nick}',
            scale=0.78,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width * 0.8,
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(32, self._height - 44),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        clr_label = _theme.get_color('COLOR_SECONDARY')
        clr_field = (0.9, 0.9, 0.9, 1.0)
        fw = int(self._width * 0.9)
        fx = (self._width - fw) // 2
        y = self._height - 68

        def _label(text: str) -> None:
            nonlocal y
            bui.textwidget(
                parent=self._root_widget,
                position=(fx, y), size=(0, 0),
                h_align='left', v_align='center',
                text=text, scale=0.78, color=clr_label,
            )
            y -= lbl_gap

        def _field(
            max_chars: int,
            initial: str = '',
            on_return: Optional[Callable] = None,
        ) -> bui.Widget:
            nonlocal y
            w = bui.textwidget(
                parent=self._root_widget,
                position=(fx, y), size=(fw, field_h),
                text=initial, h_align='left', v_align='center',
                editable=True, max_chars=max_chars,
                maxwidth=fw - 10, color=clr_field, padding=6,
                on_submit_call=on_return,
            )
            y -= field_gap
            return w

        _label(get_lang_text('ProfileSearchWindow.name'))
        self._name_field = _field(25, initial=user.get('name', ''))

        _label(get_lang_text('ManageAccount.nickname'))
        self._nick_field = _field(35, initial=user.get('nickname', ''))

        _label('v2 account')
        self._v2_field = _field(25, initial=user.get('v2', ''))

        _label(get_lang_text('ManageAccount.description'))
        self._desc_field = _field(150, initial=user.get('description', ''))

        _label(get_lang_text('ManageAccount.newPassword'))
        self._pwd_field = _field(128, on_return=self._save)

        save_w = int(self._width * 0.6)
        bui.buttonwidget(
            parent=self._root_widget,
            position=((self._width - save_w) // 2, 12), size=(save_w, 36),
            label=get_lang_text('Admin.confirm'),
            color=(0.25, 0.4, 0.25),
            textcolor=(0.7, 1.0, 0.7),
            enable_sound=True,
            on_activate_call=self._save,
        )

    def _save(self) -> None:
        uid = self._user.get('uid') or ''
        if not uid:
            return

        nick = (bui.textwidget(query=self._nick_field) or '').strip()
        name = (bui.textwidget(query=self._name_field) or '').strip()
        pwd = (bui.textwidget(query=self._pwd_field) or '').strip()
        desc = (bui.textwidget(query=self._desc_field) or '').strip()
        v2 = (bui.textwidget(query=self._v2_field) or '').strip()

        old_nick = self._user.get('nickname') or ''
        old_name = self._user.get('name') or ''
        old_desc = self._user.get('description') or ''
        old_v2 = self._user.get('v2') or ''

        changes: list[str] = []
        payload: dict = {}

        if name and name != old_name:
            changes.append(f'name: {old_name} -> {name}')
            payload['name'] = name
        if nick and nick != old_nick:
            changes.append(f'nickname: {old_nick} -> {nick}')
            payload['nickname'] = nick
        if v2 and v2 != old_v2:
            changes.append(f'v2: {old_v2} -> {v2}')
            payload['v2'] = v2
        if desc and desc != old_desc:
            changes.append(f'description: {old_desc} -> {desc}')
            payload['description'] = desc
        if pwd:
            changes.append('password: *** -> [changed]')
            payload['password'] = pwd

        if not changes:
            bui.screenmessage(get_lang_text('Admin.noChanges'), color=(1, 0.8, 0.3))
            bui.getsound('error').play()
            return

        self._pending_payload = payload
        confirm_text = get_lang_text('Admin.thisWillChange') + '\n' + '\n'.join(changes)
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=confirm_text,
            action=self._do_save,
            ok_text=get_lang_text('Admin.confirm'),
            cancel_text=bui.Lstr(resource='cancelText'),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_save(self) -> None:
        uid = self._user.get('uid') or ''
        payload = getattr(self, '_pending_payload', {})
        if not uid or not payload:
            return
        on_done = self._on_done

        def _run() -> None:
            body, status = api('admin_user_profile', {'uid': str(uid)}, payload)

            def _apply() -> None:
                if status == 200:
                    bui.screenmessage(
                        get_lang_text('Admin.profileSaved'),
                        color=(0.5, 1, 0.5),
                    )
                    bui.getsound('cashRegister').play()
                    # update user dict
                    if isinstance(body, dict):
                        if 'name' in body:
                            self._user['name'] = body['name']
                        if 'nickname' in body:
                            self._user['nickname'] = body['nickname']
                        if 'v2' in body:
                            self._user['v2'] = body.get('v2') or ''
                        if 'description' in body:
                            self._user['description'] = body.get('description') or ''
                    if on_done:
                        on_done()
                elif status in (400, 409):
                    bui.screenmessage(
                        get_lang_text('ManageAccount.nameTaken') if status == 409 else 'Validation error',
                        color=(1, 0.5, 0),
                    )
                    bui.getsound('error').play()
                else:
                    bui.screenmessage(f'Error ({status})', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()