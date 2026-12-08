# Released under the MIT License. See LICENSE for details.
# pylint: disable=too-many-lines,line-too-long,attribute-defined-outside-init
# pylint: disable=too-many-locals,too-many-branches,too-many-statements
# pylint: disable=too-many-positional-arguments,protected-access
# pylint: disable=global-statement,no-else-return

from __future__ import annotations

from datetime import datetime
from enum import Enum
import logging
import random
import threading
import time
from typing import (
    Callable, Optional, cast
)

import _babase
import babase
import bauiv1 as bui
from bauiv1lib.popup import PopupMenuWindow

from . import _assets
from ._constants import (
    special_char,
    MEDIA_DIRECTORY,
    REMOTE_REPLAYS_DIRECTORY,
    AUTO_REPLAYS_DIRECTORY,
    CFG_NAME_IMAGE_RESOLUTION,
    CFG_NAME_CHAT_COLOR_INTENSITY,
    CFG_NAME_DM_GLOBAL_MUTED,
    sanitize_replay_name,
    DISCORD_INVITE_URL,
)
from ._chatcolors import (
    ChatColorTracker, DIM_CHAT_COLOR, resolve_chat_color,
)
from ._storage import (
    get_lang_text, lparty_config, get_save_chat_text,
    get_saved_chat_text, set_saved_chat_text, clear_saved_chat_text,
    update_lparty_config,
)
from ._misc import (
    account_name_depiction, short_account_name,
    error_display, wrap_text, ThemedPopupMenu as _ThemedPopupMenu,
    simple_popup_container, popup_container_widget, back_button, selectable_chat_text,
    spinner, spinner_set_visible, spinner_set_fade,
)
from ._bauiv1x import DynamicIsland
from ._wordsensoring import (
    is_enabled as is_word_censor_enabled,
    set_enabled as set_word_censor_enabled,
    ensure_default_dictionaries as ensure_word_censor_defaults,
    censor_text as word_censor_text,
    WordCensorManagerPopup,
)
from ._misc import chat_empty_state, render_list_empty_state
from ._theme import _theme
from ._network import (
    is_logged_in, get_session, api, api_upload, api_download, _parse_ppm_for_ui,
    ensure_friends_session, ensure_global_session, get_friends_session, get_global_session, get_conversation_msgs,
    append_dm_message, append_replay_message,
    set_dm_window_open, set_active_dm_chat,
    add_unread_dm_listener, remove_unread_dm_listener,
    clear_unread_dm_count, get_all_unread_dm_counts,
    set_dm_chat_target, get_dm_chat_target,
    get_active_dm_window,
    add_pending_request_listener, remove_pending_request_listener,
    get_pending_request_count,
    get_global_unread_count, clear_global_unread,
    add_global_unread_listener, remove_global_unread_listener,
    set_pending_request_count, add_online_status_listener,
    remove_online_status_listener, get_online_friend_ids,
    set_server_online,
    sync_my_role, set_active_dm_window_ref,
    get_accounts_list, get_friend_icon_data, fetch_friend_icon_data,
    get_friend_v2, fetch_friend_v2,
    add_friend_list_change_listener, remove_friend_list_change_listener,
    add_dm_delivery_listener, remove_dm_delivery_listener,
    refresh_friends, _rate_limit_minutes, is_invite_blocked, is_global_chat_muted, is_locally_muted,
    local_mute_remaining, _format_mute_remaining, _should_announce_mute,
    is_locally_banned, local_ban_remaining, local_ban_permanent, last_ban_data,
    show_banned_screenmessage,
    get_global_chat_status, get_friends_status, refresh_local_ban_from_server,
    add_global_chat_status_listener, remove_global_chat_status_listener,
    is_global_chat_user_muted, is_global_chat_user_blocked, is_global_chat_user_filtered,
    add_global_chat_mute, remove_global_chat_mute, add_global_chat_block, remove_global_chat_block,
    get_global_chat_muted, get_global_chat_blocked,
    get_global_chat_mode, _set_global_chat_mode,
    add_global_chat_mode_listener, remove_global_chat_mode_listener,
)
from ._accounts import AccountsActionSheet, AccountWindow, party_parent_widget
from ._misc import fmt_ban_msg as _fmt_ban_msg
from ._roles import (
    ROLE_COLORS as _ROLE_COLORS, is_staff_role, is_admin_role,
    can_sanitize, can_change_role,
)
from ._admin import AdminBanPopup, AdminChangeRolePopup, AdminUsersWindow
from ._report import ReportPopup
from ._filepicker import FileSendSelectorPopup, ImagePickerPopup, ModPickerPopup, ReplayPickerPopup
from ._friends import (
    AddFriendPopup, FriendMenuPopup, PendingRequestsPopup,
    _open_invite_queue,
)

_LOG = logging.getLogger(__name__)

_g_skip_accounts_popup = False
_MAX_CHAT_MESSAGES = 60
_CHAT_ICON_SIZE = 13.0
_CHAT_ICON_TEXT_OFFSET = 16.0


def _global_chat_icon_spec(msg: dict) -> dict:
    raw_character = msg.get('character')
    if not raw_character:
        return {}
    try:
        from ._constants import extract_account_icon_data
        return extract_account_icon_data({
            'active_character': raw_character,
            'active_color': msg.get('color'),
            'active_highlight': msg.get('highlight'),
        })
    except Exception:
        return {}


def _make_chat_icon(parent, spec: dict, x: float = 2.0, y: float = 2.0):
    icon = bui.imagewidget(
        parent=parent,
        position=(x, y),
        size=(_CHAT_ICON_SIZE, _CHAT_ICON_SIZE),
        texture=bui.gettexture(f"{spec['char_key']}Icon"),
        tint_texture=bui.gettexture(f"{spec['char_key']}IconColorMask"),
        mask_texture=bui.gettexture('characterIconMask'),
        tint_color=spec.get('color', (1, 1, 1)),
        tint2_color=spec.get('highlight', (1, 1, 1)),
        opacity=1.0,
    )
    return icon
_CHAT_LOAD_BATCH_SIZE = 5
_FRIENDS_LOAD_TIMEOUT = 8.0
_FRIENDS_EMPTY_TEXT_DELAY = 0.45


class _ChatTab(Enum):
    GLOBAL = 'global'


_ACCOUNT_STATUS_COLORS = {
    'ready': (0.2, 0.85, 0.2),
    'connecting': (1.0, 0.65, 0.0),
    'disconnected': (0.35, 0.35, 0.35),
}
_ACCOUNT_NAME_COLOR = (0.6, 0.95, 0.6)


_global_chat_color_tracker = ChatColorTracker()


def is_global_censor_enabled() -> bool:
    return is_word_censor_enabled()


class GlobalChatMenuPopup:
    def __init__(self, on_done=None) -> None:
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        caller_role = get_session().get('user', {}).get('role', 'USER')
        self._is_staff = is_staff_role(caller_role)
        self._width = 325
        self._height = 345 if self._is_staff else 295

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=(
                1.0 if uiscale is babase.UIScale.SMALL else
                1.15 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 35),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('DM.globalChat'),
            scale=1.2,
            color=(1, 1, 1),
            maxwidth=self._width - 125,
        )

        fw = self._width - 28 - 15 - 40
        fx = (self._width - fw) / 2

        is_muted = is_global_chat_muted()
        censor_on = is_global_censor_enabled()
        top = 245 if self._is_staff else 195

        bui.buttonwidget(
            parent=self._root_widget,
            position=(fx, top),
            size=(fw, 38),
            label=get_lang_text(
                'GlobalChatMenu.unmuteChat' if is_muted else 'GlobalChatMenu.muteChat'
            ),
            color=(0.4, 0.25, 0.35),
            textcolor=(1.0, 0.85, 0.95),
            enable_sound=True,
            on_activate_call=self._toggle_mute,
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(fx, top - 50),
            size=(fw, 38),
            label=get_lang_text(
                'GlobalChatMenu.censorOff' if censor_on else 'GlobalChatMenu.censorOn'
            ),
            color=(0.25, 0.3, 0.45),
            textcolor=(0.6, 0.6, 0.9),
            enable_sound=True,
            on_activate_call=self._toggle_censor,
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(fx, top - 100),
            size=(fw, 38),
            label=get_lang_text('GlobalChatMenu.blocked'),
            color=(0.45, 0.2, 0.2),
            textcolor=(1.0, 0.8, 0.8),
            enable_sound=True,
            on_activate_call=self._open_blocked,
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(fx, top - 150),
            size=(fw, 38),
            label=get_lang_text('GlobalChatMenu.muted'),
            color=(0.3, 0.3, 0.4),
            textcolor=(0.8, 0.8, 0.95),
            enable_sound=True,
            on_activate_call=self._open_muted,
        )

        if self._is_staff:
            mode = get_global_chat_mode()
            mode_key = {
                'normal': 'GlobalChatMenu.normalMode',
                'muted': 'GlobalChatMenu.muteAll',
                'staff_only': 'GlobalChatMenu.staffOnly',
            }.get(mode, 'GlobalChatMenu.normalMode')
            bui.buttonwidget(
                parent=self._root_widget,
                position=(fx, top - 200),
                size=(fw, 38),
                label=get_lang_text('GlobalChatMenu.chatMode').format(mode=get_lang_text(mode_key)),
                color=(0.2, 0.35, 0.25),
                textcolor=(0.85, 1.0, 0.85),
                enable_sound=True,
                on_activate_call=self._open_mode,
            )

    def _open_blocked(self) -> None:
        if not get_global_chat_blocked():
            bui.screenmessage(get_lang_text('GlobalChatMenu.emptyBlocked'), color=(1.0, 0.6, 0.2))
            bui.getsound('error').play()
            return
        GlobalChatFilterListPopup(kind='blocked')

    def _open_muted(self) -> None:
        if not get_global_chat_muted():
            bui.screenmessage(get_lang_text('GlobalChatMenu.emptyMuted'), color=(1.0, 0.6, 0.2))
            bui.getsound('error').play()
            return
        GlobalChatFilterListPopup(kind='muted')

    def _toggle_mute(self) -> None:
        new_val = not is_global_chat_muted()
        update_lparty_config(CFG_NAME_DM_GLOBAL_MUTED, new_val)
        bui.getsound('swish').play()
        self._close()
        if self._on_done:
            self._on_done()

    def _toggle_censor(self) -> None:
        new_val = not is_word_censor_enabled()
        set_word_censor_enabled(new_val)
        bui.getsound('ding').play()
        dm = get_active_dm_window()
        if dm is not None and getattr(dm, '_root_widget', None) is not None and dm._root_widget.exists():
            dm._refresh_global_chat_after_filter()
        if new_val:
            self._close()
            if dm is not None and getattr(dm, '_root_widget', None) is not None and dm._root_widget.exists():
                dm._start_censor_download_flow()
        else:
            bui.screenmessage(
                get_lang_text('GlobalChatMenu.censorDisabled'),
                color=(0.6, 0.6, 0.6),
            )
            self._close()
        if self._on_done:
            self._on_done()

    def _open_mode(self) -> None:
        self._close()
        GlobalChatModePopup()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class GlobalChatModePopup:
    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 345
        self._height = 250
        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=(
                1.0 if uiscale is babase.UIScale.SMALL else
                1.15 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 35),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('GlobalChatMenu.chatModeTitle'),
            scale=1.2,
            color=(1, 1, 1),
            maxwidth=self._width - 60,
        )
        fw = self._width - 28 - 15 - 40
        fx = (self._width - fw) / 2
        current = get_global_chat_mode()
        entries = [
            ('normal', 'GlobalChatMenu.normalMode'),
            ('muted', 'GlobalChatMenu.muteAll'),
            ('staff_only', 'GlobalChatMenu.staffOnly'),
        ]
        y = 145
        for mode, key in entries:
            selected = mode == current
            bui.buttonwidget(
                parent=self._root_widget,
                position=(fx, y),
                size=(fw, 38),
                label=get_lang_text(key),
                color=(0.2, 0.5, 0.25) if selected else (0.3, 0.3, 0.4),
                textcolor=(1.0, 1.0, 1.0),
                enable_sound=True,
                on_activate_call=bui.CallPartial(self._set, mode),
            )
            y -= 50

    def _set(self, mode: str) -> None:
        def _run() -> None:
            try:
                body, status = api('global_chat_mode_set', {}, {'mode': mode})
            except Exception:
                body, status = None, 0

            def _apply() -> None:
                if status == 200 and isinstance(body, dict):
                    _set_global_chat_mode(body.get('mode', mode))
                    bui.screenmessage(
                        get_lang_text('GlobalChatMenu.chatModeChanged'),
                        color=(0.5, 1.0, 0.5),
                    )
                else:
                    bui.screenmessage(get_lang_text('DM.sendFailed'), color=(1, 0.3, 0.3))

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()
        self._close()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class GlobalChatFilterListPopup:
    def __init__(self, kind: str) -> None:
        self._kind = kind
        uiscale = bui.app.ui_v1.uiscale
        self._width = 430
        self._height = 340
        self._column: Optional[bui.Widget] = None

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=(
                1.0 if uiscale is babase.UIScale.SMALL else
                1.15 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(28, self._height - 45),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        title_key = 'GlobalChatMenu.blockedTitle' if kind == 'blocked' else 'GlobalChatMenu.mutedTitle'
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 32),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text(title_key),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width - 170,
        )

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 50),
            size=(self._width - 60, self._height - 110),
            highlight=False,
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._rebuild()

    def _rebuild(self) -> None:
        if self._column is not None and self._column.exists():
            self._column.delete()
        self._column = bui.columnwidget(
            parent=self._scroll,
            border=2,
            left_border=-20,
            margin=4,
        )
        entries = (
            get_global_chat_blocked() if self._kind == 'blocked'
            else get_global_chat_muted()
        )
        if not entries:
            empty_key = (
                'GlobalChatMenu.emptyBlocked' if self._kind == 'blocked'
                else 'GlobalChatMenu.emptyMuted'
            )
            bui.textwidget(
                parent=self._column,
                text=get_lang_text(empty_key),
                h_align='center',
                v_align='center',
                scale=0.7,
                color=(0.5, 0.5, 0.5),
            )
            return
        row_w = self._width - 40 - 20
        btn_w = 96
        name_w = row_w - btn_w - 8
        action_key = (
            'GlobalChatMenu.unblockBtn' if self._kind == 'blocked'
            else 'GlobalChatMenu.unmuteBtn'
        )
        for entry in entries:
            row = bui.containerwidget(
                parent=self._column,
                size=(row_w, 30),
                background=False,
            )
            name = entry.get('name', '?')
            _uid = entry.get('uid', '')
            bui.textwidget(
                parent=row,
                position=(0, 0),
                size=(name_w, 28),
                text=name,
                h_align='left',
                v_align='center',
                scale=0.78,
                color=_theme.get_color('COLOR_PRIMARY'),
                maxwidth=name_w - 20,
                selectable=True,
                click_activate=True,
                glow_type='uniform',
                on_activate_call=bui.CallPartial(self._view_account, entry),
            )
            bui.buttonwidget(
                parent=row,
                position=(name_w - 7, 0),
                size=(btn_w, 28),
                label=get_lang_text(action_key),
                color=(0.45, 0.15, 0.15),
                textcolor=(1, 1, 1),
                text_scale=0.65,
                enable_sound=True,
                on_activate_call=bui.CallPartial(self._do_action, entry),
            )

    def _view_account(self, entry: dict) -> None:
        uid = entry.get('uid', '')
        name = entry.get('name', '?')
        if not uid:
            return
        AccountWindow(
            uid=str(uid),
            nickname=name,
            source_widget=getattr(self, '_root_widget', None),
            is_self=False,
            is_friend=False,
        )

    def _do_action(self, entry: dict) -> None:
        uid = entry.get('uid', '')
        name = entry.get('name', '?')
        if not uid:
            return
        if self._kind == 'blocked':
            remove_global_chat_block(uid)
            bui.screenmessage(get_lang_text('GlobalChat.userUnblocked').format(nick=name), color=(0.5, 1.0, 0.5))
        else:
            remove_global_chat_mute(uid)
            bui.screenmessage(get_lang_text('GlobalChat.userUnmuted').format(nick=name), color=(0.5, 1.0, 0.5))
        bui.getsound('shieldDown').play()
        dm = get_active_dm_window()
        if dm is not None and getattr(dm, '_root_widget', None) is not None and dm._root_widget.exists():
            dm._refresh_global_chat_after_filter()
        remaining = (
            get_global_chat_blocked() if self._kind == 'blocked'
            else get_global_chat_muted()
        )
        if remaining:
            self._rebuild()
        else:
            self._close()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class DMWindow(bui.Window):

    _open_windows: list = []

    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 700
        self._height = 435 if uiscale is babase.UIScale.SMALL else 480
        self._friends: list[dict] = []
        self._friend_rows: dict[int, dict] = {}
        self._last_friends_signature: str = ''
        self._friends_empty_root: Optional[bui.Widget] = None
        self._friends_scroll_rect: tuple[float, float, float, float] = (30, 75, 223, 336)
        self._chat_column: Optional[bui.Widget] = None
        self._chat_texts: list = []
        self._chat_color_meta: list = []
        self._selected_msg = ''
        self._selected_msg_widget: Optional[bui.Widget] = None
        self._chat_friend: Optional[dict] = None
        self._msg_select_seq = 0
        self._msg_load_generation = 0
        self._target_restored = False
        self._empty_state_widget: Optional[bui.Widget] = None
        self._friends_spinner: Optional[bui.Widget] = None
        self._friends_spinner_shown_id: Optional[int] = None
        self._friends_loaded = False
        self._friends_waiting = False
        self._pending_dm_messages: dict[str, dict] = {}
        self._closed = False
        self._acct_dot: Optional[bui.Widget] = None
        self._acct_name: Optional[bui.Widget] = None
        self._last_account_status: Optional[str] = None
        self._notice_widgets: list = []
        self._notice_kind: str | None = None
        self._mute_overlay: Optional[bui.Widget] = None
        self._mute_timer = None
        self._chat_status_dot: Optional[bui.Widget] = None
        self._send_island: DynamicIsland | None = None

        scale = (
            1.44 if uiscale is babase.UIScale.SMALL else
            1.1 if uiscale is babase.UIScale.MEDIUM else 1.1
        )
        self._scale = scale

        _dm_bg = _theme.get_color('COLOR_BACKGROUND')

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                color=_dm_bg,
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=bui.WeakCallStrict(self._close),
                scale=scale,
            )
        )

        self._title_text = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 13),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('DMWindow.title'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        close_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(30, self._height - 59),
            size=(28, 28),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            enable_sound=False,
            on_activate_call=bui.WeakCallStrict(self._close),
        )
        self._close_btn = close_btn
        bui.containerwidget(edit=self._root_widget, cancel_button=close_btn)

        self._checking_txt = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height * 0.5),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text='Checking connection...',
            scale=0.7,
            color=(0.5, 0.5, 0.5),
        )

        def _ping() -> None:
            online = False
            blocked = False
            rate_minutes = 0
            try:
                _, status = api('health')
                online = status == 200
                # 403/429 here mean the server is reachable but refusing us
                blocked = status == 403
                if status == 429:
                    rate_minutes = _rate_limit_minutes()
            except Exception:
                pass

            set_server_online(online)
            babase.pushcall(
                bui.WeakCallPartial(
                    self._on_ping_result, online, blocked, rate_minutes
                ),
                from_other_thread=True,
            )

        threading.Thread(target=_ping, daemon=True).start()

        DMWindow._open_windows.append(self)
        bui.apptimer(1.0, bui.WeakCallStrict(self._keepalive_tick))

    def _keepalive_tick(self) -> None:
        root = self._root_widget
        if root is not None and root.exists():
            bui.apptimer(1.0, bui.WeakCallStrict(self._keepalive_tick))
            return
        try:
            DMWindow._open_windows.remove(self)
        except ValueError:
            pass

    def _on_ping_result(self, online: bool, blocked: bool = False,
                        rate_minutes: int = 0) -> None:
        if not self._root_widget.exists():
            return

        self._checking_txt.delete()

        if blocked:
            self._build_blocked_ui()
            return

        if rate_minutes:
            self._build_rate_limited_ui(rate_minutes)
            return

        if not online:
            self._build_offline_ui()
            return

        set_active_dm_window_ref(self)
        set_dm_window_open(True)

        if not is_logged_in():
            global _g_skip_accounts_popup
            if get_accounts_list() and not _g_skip_accounts_popup:
                _g_skip_accounts_popup = False
                self._close()
                def _on_logout():
                    if get_accounts_list():
                        AccountsActionSheet(
                            popup_widget=party_parent_widget(),
                            on_logout=_on_logout,
                            on_switch=None,
                        )
                    else:
                        babase.apptimer(0.3, DMWindow)

                AccountsActionSheet(
                    popup_widget=party_parent_widget(),
                    on_logout=_on_logout,
                    on_switch=None,
                )
            else:
                _g_skip_accounts_popup = False
                self._build_not_signed_in_ui()
            return

        self._build_ui()
        self._apply_global_mute_ui()
        self._load_friends_fast()

        if self._chat_friend is None:
            self._msg_load_generation += 1
            clear_global_unread()
            session = ensure_global_session()
            session.add_listener(self._on_realtime_message)
            if not is_locally_banned():
                refresh_local_ban_from_server()
            self._update_chat_status()
            msgs = session.get_cache()[-_MAX_CHAT_MESSAGES:]
            self._load_messages_batch(msgs, self._msg_load_generation)

            if not msgs:
                bui.apptimer(
                    1.5, bui.WeakCallPartial(self._retry_global_load, 1)
                )

        ensure_friends_session().add_server_invite_listener(self._on_server_invite)
        add_online_status_listener(self._on_online_status_change)
        add_global_chat_status_listener(self._on_global_chat_status)
        add_global_chat_mode_listener(self._on_global_chat_status)
        add_pending_request_listener(self._update_pending_badge)
        add_global_unread_listener(self._update_global_badge)
        add_unread_dm_listener(self._update_unread_badges)
        add_friend_list_change_listener(self._load_friends)
        add_dm_delivery_listener(self._on_dm_delivered)
        threading.Thread(target=self._fetch_initial_pending, daemon=True).start()
        threading.Thread(target=sync_my_role, daemon=True).start()

    def _retry_global_load(self, attempt: int = 1) -> None:
        if self._closed or attempt > 3:
            return
        gs = get_global_session()
        if gs is None:
            return
        cached = gs.get_cache()[-_MAX_CHAT_MESSAGES:]
        if cached:
            self._msg_load_generation += 1
            self._load_messages_batch(cached, self._msg_load_generation)
        else:
            bui.apptimer(
                1.5, bui.WeakCallPartial(self._retry_global_load, attempt + 1)
            )

    def _shift_title_down(self) -> None:
        try:
            bui.textwidget(edit=self._title_text,
                           position=(self._width * 0.5, self._height - 13 - 25))
        except Exception:
            pass

    def _build_offline_ui(self) -> None:
        from ._login import _build_status_link

        self._shift_title_down()
        w, h = self._width, self._height
        is_small = bui.app.ui_v1.uiscale is babase.UIScale.SMALL
        err_offset = 5.0 if is_small else 0.0
        error_display(
            parent=self._root_widget,
            position=(w * 0.5 - 90, h * 0.5 - 90 - err_offset),
            size=(180, 200),
            error_text=get_lang_text('DMWindow.connectionError'),
            icon_texture=_assets.gtt('error_404_ic').get(),
            icon_size=(255, 215),
            text_color=(1.0, 0.4, 0.4),
        )
        status_offset = 5.0 if is_small else 0.0
        _build_status_link(
            parent=self._root_widget,
            cx=w * 0.5,
            y=h - 371 + status_offset,
        )

    def _build_blocked_ui(self) -> None:
        self._show_ip_blocked()

    def _build_not_signed_in_ui(self) -> None:
        from ._login import _open_sign_in, build_not_signed_in

        if self._title_text.exists():
            bui.textwidget(
                edit=self._title_text,
                text=get_lang_text('DMWindow.accountTitle'),
                position=(self._width * 0.5, self._height - 37),
            )
        if self._close_btn.exists():
            bui.buttonwidget(
                edit=self._close_btn,
                position=(37, self._height - 59),
            )
        build_not_signed_in(
            parent=self._root_widget,
            width=self._width,
            height=self._height,
            on_sign_in=bui.CallStrict(_open_sign_in),
        )

    def _build_ui(self) -> None:
        user = get_session().get('user', {})
        _name = (user.get('nickname') or '').strip()
        nick = _name if _name else user.get('name', '')
        role = user.get('role', 'USER')

        def _show_accounts_or_reopen():
            if get_accounts_list():
                AccountsActionSheet(
                    popup_widget=party_parent_widget(),
                    on_logout=_show_accounts_or_reopen,
                    on_switch=None,
                )
            else:
                babase.apptimer(1.5, DMWindow)

        acct_icon_data = self._get_account_icon_data(user)
        acct_char_key = acct_icon_data.get('char_key', 'neoSpaz')
        acct_color = acct_icon_data.get('color', (1, 1, 1))
        acct_highlight = acct_icon_data.get('highlight', (1, 1, 1))

        acct_container_w = 103
        acct_container_h = 62
        acct_container_x = 30
        acct_container_y = 23

        self._acct_container = bui.containerwidget(
            parent=self._root_widget,
            position=(acct_container_x, acct_container_y),
            size=(acct_container_w, acct_container_h),
            background=False,
        )

        acct_name_dep = account_name_depiction(
            '', color=_ACCOUNT_STATUS_COLORS[get_friends_status()],
            blank_text=True,
        )
        self._acct_btn = bui.buttonwidget(
            parent=self._acct_container,
            position=(0, 0),
            size=(acct_container_w, acct_container_h),
            label='' if acct_name_dep else nick,
            texture=bui.gettexture('empty'),
            color=(1, 1, 1),
            enable_sound=True,
            on_activate_call=lambda: AccountWindow(
                is_self=True,
                source_widget=self._acct_btn,
                on_logout=lambda: (
                    self._close(),
                    _show_accounts_or_reopen(),
                ),
                on_switch=self._close,
                on_profile_updated=self._on_profile_updated,
            ),
        )
        dep_h = 29.0
        dep_y = (acct_container_h - dep_h) * 0.5
        self._acct_dep_img = bui.imagewidget(
            parent=self._acct_container,
            position=(1, dep_y),
            size=(acct_container_w, dep_h),
            depiction=acct_name_dep,
            depiction_h_align='left',
            draw_controller=self._acct_btn,
        )
        self._acct_name = bui.textwidget(
            parent=self._acct_container,
            position=(acct_container_w * 0.5 + 5, dep_y + dep_h * 0.5),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=short_account_name(nick),
            scale=0.82,
            color=_ACCOUNT_STATUS_COLORS[get_friends_status()],
            maxwidth=37,
            draw_controller=self._acct_btn,
        )

        acct_icon_size = 22
        acct_icon_x = 11
        acct_icon_y = 20
        self._acct_icon = bui.imagewidget(
            parent=self._acct_container,
            position=(acct_icon_x, acct_icon_y),
            size=(acct_icon_size, acct_icon_size),
            texture=bui.gettexture(f'{acct_char_key}Icon'),
            tint_texture=bui.gettexture(f'{acct_char_key}IconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=acct_color,
            tint2_color=acct_highlight,
            draw_controller=self._acct_btn,
        )

        acct_dot_size = 6
        acct_dot_cx = acct_icon_x + acct_icon_size - 4
        acct_dot_cy = acct_icon_y + 5
        self._acct_dot = bui.imagewidget(
            parent=self._acct_container,
            position=(acct_dot_cx - acct_dot_size // 2, acct_dot_cy - acct_dot_size // 2),
            size=(acct_dot_size, acct_dot_size),
            texture=bui.gettexture('circle'),
            color=_ACCOUNT_STATUS_COLORS[get_friends_status()],
            draw_controller=self._acct_btn,
        )

        if is_admin_role(role):
            admin_container_w = 97
            admin_container_h = 25
            admin_container_x = 149
            admin_container_y = 41

            self._admin_container = bui.containerwidget(
                parent=self._root_widget,
                position=(admin_container_x, admin_container_y),
                size=(admin_container_w, admin_container_h),
                background=False,
            )

            admin_icon_size = 25
            admin_icon_x = 2
            admin_icon_y = 0
            self._admin_icon = bui.imagewidget(
                parent=self._admin_container,
                position=(admin_icon_x, admin_icon_y),
                size=(admin_icon_size, admin_icon_size),
                texture=bui.gettexture('chestIcon'),
            )

            def _on_admin_pressed() -> None:
                if self._admin_icon.exists():
                    bui.imagewidget(
                        edit=self._admin_icon,
                        texture=bui.gettexture('chestOpenIcon'),
                    )

                def _reset_icon() -> None:
                    if self._admin_icon.exists():
                        bui.imagewidget(
                            edit=self._admin_icon,
                            texture=bui.gettexture('chestIcon'),
                        )

                self._open_admin_users(on_close=_reset_icon)

            self._admin_label_text = bui.textwidget(
                parent=self._admin_container,
                position=(admin_icon_x + admin_icon_size + 4, admin_container_h * 0.5),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=get_lang_text('Admin.viewAllUsers'),
                scale=0.65,
                color=(1.0, 0.5, 0.5),
                maxwidth=45,
            )

            self._admin_btn = bui.buttonwidget(
                parent=self._admin_container,
                position=(0, 0),
                size=(admin_container_w, admin_container_h),
                label='',
                button_type='square',
                color=(0.35, 0.15, 0.15),
                enable_sound=True,
                on_activate_call=_on_admin_pressed,
            )

        self._role_badge = bui.textwidget(
            parent=self._root_widget,
            position=(self._width - 39, self._height - 49),
            size=(0, 0),
            h_align='right',
            v_align='top',
            text='',
            scale=0.62,
            color=(1.0, 1.0, 1.0),
        )
        self._last_role = role
        self._render_role_badge(role)
        self._build_friends_panel()
        self._build_chat_panel()

        if get_save_chat_text():
            saved = get_saved_chat_text('dm')
            if saved and hasattr(self, '_chat_input') and self._chat_input.exists():
                bui.textwidget(edit=self._chat_input, text=saved)

        self._schedule_restriction_tick()
        self._schedule_account_status_tick()
        self._tick_restriction_overlay()

    def _schedule_restriction_tick(self) -> None:
        bui.apptimer(1.0, bui.WeakCallStrict(self._restriction_tick))

    def _restriction_tick(self) -> None:
        if self._closed:
            return
        if not self._root_widget.exists():
            self._detach_dead_window()
            return
        self._tick_restriction_overlay()
        bui.apptimer(1.0, bui.WeakCallStrict(self._restriction_tick))

    def _schedule_account_status_tick(self) -> None:
        self._update_account_status_dot()
        bui.apptimer(1.0, bui.WeakCallStrict(self._account_status_tick))

    def _account_status_tick(self) -> None:
        if self._closed:
            return
        if not self._root_widget.exists():
            return
        self._update_account_status_dot()
        self._refresh_role_badge()
        bui.apptimer(1.0, bui.WeakCallStrict(self._account_status_tick))

    def _update_account_status_dot(self) -> None:
        status = get_friends_status()
        if self._last_account_status == status:
            return
        self._last_account_status = status
        dot = self._acct_dot
        if dot is not None and dot.exists():
            bui.imagewidget(edit=dot, color=_ACCOUNT_STATUS_COLORS[status])
        img = getattr(self, '_acct_dep_img', None)
        if img is not None and img.exists():
            bui.imagewidget(
                edit=img,
                depiction=account_name_depiction(
                    '', color=_ACCOUNT_STATUS_COLORS[status],
                    blank_text=True,
                ),
            )
        name_w = getattr(self, '_acct_name', None)
        if name_w is not None and name_w.exists():
            bui.textwidget(
                edit=name_w, color=_ACCOUNT_STATUS_COLORS[status],
            )

    def _render_role_badge(self, role: str) -> None:
        badge = getattr(self, '_role_badge', None)
        if badge is None or not badge.exists():
            return
        color = _ROLE_COLORS.get(role)
        if color is None:
            bui.textwidget(edit=badge, text='')
            return
        bui.textwidget(
            edit=badge,
            text=f'[ {role} ]',
            color=color,
            position=(self._width - 39, self._height - 49),
        )

    def _refresh_role_badge(self) -> None:
        role = get_session().get('user', {}).get('role', 'USER')
        if role != getattr(self, '_last_role', None):
            self._last_role = role
            self._render_role_badge(role)

    def _remove_all_listeners(self) -> None:
        remove_online_status_listener(self._on_online_status_change)
        remove_global_chat_status_listener(self._on_global_chat_status)
        remove_global_chat_mode_listener(self._on_global_chat_status)
        remove_pending_request_listener(self._update_pending_badge)
        remove_global_unread_listener(self._update_global_badge)
        remove_unread_dm_listener(self._update_unread_badges)
        remove_friend_list_change_listener(self._load_friends)
        remove_dm_delivery_listener(self._on_dm_delivered)
        try:
            gs = get_global_session()
            if gs is not None:
                gs.remove_listener(self._on_realtime_message)
            fs = get_friends_session()
            if fs is not None:
                fs.remove_server_invite_listener(self._on_server_invite)
                if self._chat_friend is not None:
                    fid = self._chat_friend.get('friend_uid')
                    if fid is not None:
                        fs.remove_dm_listener(fid, self._on_dm_message)
        except Exception:
            pass
        self._msg_load_generation += 1

    def _detach_dead_window(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            DMWindow._open_windows.remove(self)
        except ValueError:
            pass
        self._remove_all_listeners()
        if get_active_dm_window() is self:
            set_active_dm_window_ref(None)
            set_dm_window_open(False)
            set_active_dm_chat(None)

    @staticmethod
    def _format_mute_clock(seconds: int) -> str:
        seconds = max(0, seconds)
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        if h > 0:
            return f'{h}:{m:02d}:{s:02d}'
        return f'{m}:{s:02d}'

    def _tick_restriction_overlay(self) -> None:
        if self._closed or not self._root_widget.exists():
            self._mute_timer = None
            return
        self._update_chat_status()
        try:
            text = None
            color = (0.6, 0.6, 0.6)
            if is_locally_banned():
                if local_ban_permanent():
                    text = get_lang_text('Admin.permanent')
                else:
                    text = self._format_mute_clock(int(local_ban_remaining()))
                color = (1.0, 0.3, 0.3)
            elif is_locally_muted():
                text = self._format_mute_clock(local_mute_remaining())
            if text is None:
                if self._mute_overlay is not None:
                    try:
                        if self._mute_overlay.exists():
                            self._mute_overlay.delete()
                    except Exception:
                        pass
                    self._mute_overlay = None
                return
            if self._mute_overlay is None or not self._mute_overlay.exists():
                self._mute_overlay = bui.textwidget(
                    parent=self._root_widget,
                    position=(self._tf_x - 2 - 70, 21),
                    size=(self._tf_w, self._tf_height),
                    text=text,
                    h_align='center',
                    v_align='center',
                    scale=1.0,
                    maxwidth=self._tf_w - 20,
                    color=color,
                )
            else:
                bui.textwidget(edit=self._mute_overlay, text=text, color=color)
        except Exception:
            pass

    def _on_profile_updated(self, fields: dict) -> None:
        if not self._root_widget.exists() or not self._acct_btn.exists():
            return
        if 'name' in fields or 'nickname' in fields:
            user = get_session().get('user', {})
            _name = (user.get('nickname') or '').strip()
            label = _name if _name else user.get('name', '')
            acct_name_dep = account_name_depiction(
                '', color=_ACCOUNT_STATUS_COLORS[get_friends_status()],
                blank_text=True,
            )
            if hasattr(self, '_acct_dep_img') and self._acct_dep_img.exists():
                bui.imagewidget(edit=self._acct_dep_img, depiction=acct_name_dep)
            if hasattr(self, '_acct_name') and self._acct_name.exists():
                bui.textwidget(edit=self._acct_name, text=short_account_name(label))
            if hasattr(self, '_acct_btn') and self._acct_btn.exists():
                bui.buttonwidget(edit=self._acct_btn, label='')

        self._build_friends_panel()
        self._build_chat_panel()

    def _build_friends_panel(self) -> None:
        _, h = self._width, self._height
        px, pw = 10, 243
        self._friend_rows = {}
        self._last_friends_signature = ''

        bui.textwidget(
            parent=self._root_widget,
            position=(px + pw / 2, h - 48),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('DM.friends'),
            scale=0.74,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        btn_x = px + pw - 63
        btn_y = h - 62

        self._add_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(btn_x, btn_y),
            size=(25, 25),
            label='',
            texture=bui.gettexture('plusButton'),
            color=(1, 1, 1),
            enable_sound=True,
            on_activate_call=bui.WeakCallStrict(self._open_add_friend),
        )

        btn_x2 = btn_x + 30
        self._requests_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(btn_x2, btn_y),
            size=(25, 25),
            label='',
            texture=bui.gettexture('achievementFreeLoader'),
            color=(1, 1, 1),
            enable_sound=True,
            on_activate_call=bui.WeakCallStrict(self._open_pending),
        )
        badge_size = 18
        badge_cx = btn_x2 + 25
        badge_cy = btn_y + 25
        self._pending_badge_img = bui.imagewidget(
            parent=self._root_widget,
            position=(badge_cx - badge_size // 2, badge_cy - badge_size // 2),
            size=(badge_size, badge_size),
            texture=bui.gettexture('circle'),
            color=(0.9, 0.1, 0.1),
            opacity=0.0,
        )
        self._pending_badge_num = bui.textwidget(
            parent=self._root_widget,
            position=(badge_cx, badge_cy),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text='',
            scale=0.5,
            color=(1.0, 1.0, 1.0),
        )

        self._friends_scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(px + 20, 75),
            size=(pw - 20, h - 144),
            background=False,
            highlight=False,
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._friends_scroll_rect = (px + 20, 75.0, float(pw - 20), float(h - 144))

        self._friends_container = bui.containerwidget(
            parent=self._friends_scroll,
            size=(pw - 20 - 20, 20),
            background=False,
            selection_loops_to_parent=True,
        )

        sx = px + 20
        sy = 75
        sw = pw - 20
        sh = h - 144
        self._friends_spinner = spinner(
            parent=self._root_widget,
            position=(sx + sw * 0.5 - 25, sy + sh * 0.5 - 25),
            size=(50, 50),
            color=(1, 1, 1),
            visible=False,
            fade=False,
        )

        if self._friends:
            self._rebuild_friends()
        else:
            if self._friends_waiting:
                self._show_friends_spinner()
            if not self._friends_loaded:
                bui.apptimer(
                _FRIENDS_LOAD_TIMEOUT,
                bui.WeakCallStrict(self._on_friends_timeout),
            )

    def _show_friends_spinner(self) -> None:
        if self._friends_loaded or self._closed or not self._root_widget.exists():
            return
        widget = self._friends_spinner
        if widget is None or not widget.exists():
            return
        if self._friends_spinner_shown_id == id(widget):
            return
        self._friends_waiting = True
        self._friends_spinner_shown_id = id(widget)
        spinner_set_fade(widget, False)
        spinner_set_visible(widget, True)

    def _hide_friends_spinner(self) -> bool:
        if self._friends_loaded:
            return False
        self._friends_loaded = True
        self._friends_waiting = False
        self._friends_spinner_shown_id = None
        widget = self._friends_spinner
        if widget is None or not widget.exists():
            return False
        spinner_set_fade(widget, True)
        spinner_set_visible(widget, False)
        return True

    def _on_friends_timeout(self) -> None:
        if self._friends_loaded or self._closed or not self._root_widget.exists():
            return
        self._rebuild_friends()

    def _build_chat_panel(self) -> None:
        w, h = self._width, self._height
        cx = 264
        cw = w - cx - 8
        self._chat_cx = cx
        self._chat_cw = cw

        self._destroy_chat_tab()
        self._replay_btn: bui.Widget | None = None

        self._chat_title_widget = bui.textwidget(
            parent=self._root_widget,
            position=(cx + cw * 0.45 - 90, h - 48 - 15),
            size=(180, 30),
            h_align='center',
            v_align='center',
            text=get_lang_text('DM.globalChat'),
            scale=0.74,
            color=_theme.get_color('COLOR_PRIMARY'),
            selectable=True,
            click_activate=True,
            glow_type='uniform',
            on_activate_call=bui.WeakCallStrict(self._on_chat_title_press),
        )

        if self._chat_status_dot is not None:
            try:
                if self._chat_status_dot.exists():
                    self._chat_status_dot.delete()
            except Exception:
                pass
            self._chat_status_dot = None
        self._chat_status_dot = bui.imagewidget(
            parent=self._root_widget,
            position=(cx + cw * 0.45 - 70, h - 54),
            size=(12, 12),
            texture=bui.gettexture('circle'),
            color=(0.35, 0.35, 0.35),
        )
        self._update_chat_status()

        send_w = 40
        tf_w_full = cw - send_w - 8
        self._send_btn_base_x = cx + tf_w_full - 22
        tf_x = cx + 9
        self._tf_x = tf_x
        self._tf_w = tf_w_full + 104
        self._tf_maxwidth = tf_w_full + 68
        self._tf_height = 60

        self._send_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(cx + tf_w_full - 22, 33),
            size=(send_w, send_w),
            label='',
            texture=bui.gettexture('rightButton'),
            color=(1, 1, 1),
            enable_sound=False,
            on_activate_call=bui.WeakCallStrict(self._send_message),
        )

        self._chat_input = bui.textwidget(
            parent=self._root_widget,
            position=(self._tf_x - 2, 31),
            size=(self._tf_w, self._tf_height),
            text='',
            h_align='left',
            v_align='center',
            editable=True,
            max_chars=500,
            maxwidth=self._tf_maxwidth - 27,
            color=(0.9, 0.9, 0.9, 1.0),
            shadow=0.3,
            flatness=1.0,
            corner_scale=0.7,
            description='Message...',
            on_submit_call=self._send_btn.activate,
        )

        self._chat_scroll_width = cw
        self._chat_scroll_size = (cw - 30, h - 144)
        self._chat_scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(cx, 76),
            size=self._chat_scroll_size,
            background=False,
            highlight=False,
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )

        self._reset_chat_column()

        self._empty_state_widget = chat_empty_state(
            parent=self._root_widget,
            position=(cx + (cw - 30 - 180) * 0.5, 76 + (h - 144 - 250) * 0.5 + 20),
            size=(180, 250),
            on_pick=self._on_starter_pick,
            visible=False,
        )

        self._global_muted_widget = bui.textwidget(
            parent=self._root_widget,
            position=(cx + (cw - 30) * 0.5, 76 + (h - 144) * 0.5 + 20),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('PartyWindow.chatMuted'),
            scale=0.85,
            color=(0, 0, 0, 0),
        )

        if getattr(self, '_chat_friend', None) is not None:
            bui.textwidget(
                edit=self._chat_title_widget,
                text=self._chat_friend.get('friend_nickname', '?'),
            )
            self._build_chat_tab()

    def _reset_chat_column(self) -> None:
        if self._chat_column is not None and self._chat_column.exists():
            self._chat_column.delete()
        self._chat_texts.clear()
        self._chat_color_meta.clear()
        self._chat_column = bui.columnwidget(
            parent=self._chat_scroll,
            border=2,
            left_border=-150,
            margin=0,
        )

    def _show_empty_state(self) -> None:
        if self._empty_state_widget is None or not self._empty_state_widget.exists():
            return
        chat_empty_state(edit=self._empty_state_widget, visible=True)

    def _hide_empty_state(self) -> None:
        if self._empty_state_widget is None or not self._empty_state_widget.exists():
            return
        chat_empty_state(edit=self._empty_state_widget, visible=False)

    def _on_chat_title_press(self) -> None:
        if not self._root_widget.exists():
            return
        if self._chat_friend is not None:
            FriendMenuPopup(friend=self._chat_friend, on_done=self._load_friends)
        else:
            GlobalChatMenuPopup(on_done=self._apply_global_mute)

    def _apply_global_mute(self) -> None:
        if self._chat_friend is None and is_global_chat_muted():
            self._msg_load_generation += 1
            self._reset_chat_column()
        self._apply_global_mute_ui()

    def _refresh_global_chat_after_filter(self) -> None:
        if self._chat_friend is not None or not self._root_widget.exists():
            return
        self._msg_load_generation += 1
        self._reset_chat_column()
        msgs = ensure_global_session().get_cache()[-_MAX_CHAT_MESSAGES:]
        self._load_messages_batch(msgs, self._msg_load_generation)

    def _show_censor_island(self, title: str, subtitle: str,
                            accent_color: tuple = (0.15, 0.55, 1.0)) -> None:
        self._dismiss_censor_island()
        if not self._root_widget.exists():
            return
        virt = bui.get_virtual_screen_size()
        scale_adj = -23.0 if bui.app.ui_v1.uiscale is babase.UIScale.SMALL else 0.0
        top = (
            virt[1] / 2.0 - 65.0 + self._height * self._scale / 2.0
            - 10.0 + scale_adj
        ) / self._scale
        self._censor_island = DynamicIsland(
            parent=self._root_widget,
            title=title,
            subtitle=subtitle,
            action_label=get_lang_text('Notification.dismiss'),
            duration=10.0,
            color=(0.05, 0.05, 0.05),
            accent_color=accent_color,
            on_action_call=None,
            anchor=(self._width * 0.5, top),
            expand_lift=60.0,
        )
        bui.getsound('revUp').play()

    def _dismiss_censor_island(self) -> None:
        island = getattr(self, '_censor_island', None)
        if island is not None:
            try:
                island.delete()
            except Exception:
                pass
            self._censor_island = None

    def _start_censor_download_flow(self) -> None:
        self._show_censor_island(
            get_lang_text('WordCensor.downloadingTitle'),
            get_lang_text('WordCensor.downloadingDefault'),
        )

        def _run() -> None:
            ensure_word_censor_defaults()

            def _open_manager() -> None:
                if self._closed or not self._root_widget.exists():
                    return
                self._dismiss_censor_island()
                self._refresh_global_chat_after_filter()
                WordCensorManagerPopup()

            babase.pushcall(_open_manager, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _apply_global_mute_ui(self) -> None:
        if self._chat_friend is not None:
            return
        muted = is_global_chat_muted()
        if self._send_btn is not None and self._send_btn.exists():
            bui.buttonwidget(edit=self._send_btn, color=(0.4, 0.4, 0.4) if muted else (1, 1, 1))
        w = getattr(self, '_global_muted_widget', None)
        if w is None or not w.exists():
            return
        if muted:
            bui.textwidget(edit=w, color=(0.6, 0.6, 0.6))
            self._hide_empty_state()
        else:
            bui.textwidget(edit=w, color=(0, 0, 0, 0))
            if not self._chat_texts:
                self._show_empty_state()

    def _on_starter_pick(self, text: str) -> None:
        if not self._root_widget.exists():
            return
        bui.textwidget(edit=self._chat_input, text=text)
        bui.getsound('click01').play()

    def _friends_signature(self) -> str:
        parts = []
        for f in self._friends:
            fid = f.get('friend_uid')
            nick = (f.get('friend_nickname') or f.get('friend_name', '?'))
            blocked = '1' if is_invite_blocked(nick) else '0'
            parts.append(f'{fid}:{nick}:{blocked}')
        return '|'.join(parts)

    def _update_friend_status_widgets(self) -> None:
        if not self._friend_rows:
            return
        online_ids = get_online_friend_ids()
        all_unread = get_all_unread_dm_counts()
        for fid, widgets in self._friend_rows.items():
            is_online = fid in online_ids
            dot_color = (0.2, 0.85, 0.2) if is_online else (0.35, 0.35, 0.35)
            bui.imagewidget(edit=widgets['dot'], color=dot_color)
            unread = all_unread.get(str(fid), 0)
            if unread > 0:
                bui.imagewidget(edit=widgets['badge_img'], opacity=1.0)
                bui.textwidget(
                    edit=widgets['badge_num'],
                    text=str(unread) if unread < 100 else '99+',
                )
            else:
                bui.imagewidget(edit=widgets['badge_img'], opacity=0.0)
                bui.textwidget(edit=widgets['badge_num'], text='')

    def _clear_empty_friends(self) -> None:
        if self._friends_empty_root is not None and self._friends_empty_root.exists():
            self._friends_empty_root.delete()
        self._friends_empty_root = None

    def _show_empty_friends_message(self, spinner_was_showing: bool) -> None:
        sx, sy, sw, sh = self._friends_scroll_rect

        def _render() -> None:
            if self._closed or not self._root_widget.exists() or self._friends:
                return
            self._clear_empty_friends()
            self._friends_empty_root = bui.containerwidget(
                parent=self._root_widget,
                position=(sx, sy),
                size=(sw, sh),
                background=False,
                selection_loops_to_parent=True,
            )
            render_list_empty_state(
                self._friends_empty_root,
                sw,
                sh,
                text=get_lang_text('DM.noFriendsYet'),
                button_label=get_lang_text('PartyWindow.addFriend'),
                on_pick=self._open_add_friend,
                x_ratio=0.5,
            )

        if spinner_was_showing:
            bui.apptimer(_FRIENDS_EMPTY_TEXT_DELAY, _render)
        else:
            _render()

    def _rebuild_friends(self) -> None:
        if not self._root_widget.exists():
            return

        spinner_was_showing = self._hide_friends_spinner()

        btn_color = _theme.get_color('COLOR_BUTTON')
        new_sig = self._friends_signature()
        if new_sig == self._last_friends_signature and self._friend_rows:
            self._update_friend_status_widgets()
            return
        self._last_friends_signature = new_sig
        self._friend_rows = {}

        pw = 243
        row_h = 36
        container_w = pw - 20
        if self._friends:
            total_h = max(len(self._friends) * row_h + 8, 20)
        else:
            total_h = 20

        self._friends_container.delete()
        self._friends_container = bui.containerwidget(
            parent=self._friends_scroll,
            size=(container_w, total_h),
            background=False,
            selection_loops_to_parent=True,
        )

        if not self._friends:
            self._show_empty_friends_message(spinner_was_showing)
            return

        self._clear_empty_friends()

        row_x = 2
        row_w = container_w - 29
        menu_btn_w = 26
        btn_color = _theme.get_color('COLOR_BUTTON')
        online_ids = get_online_friend_ids()

        all_unread = get_all_unread_dm_counts()

        y = total_h - row_h
        for friend in self._friends:
            raw_nick = (friend.get('friend_nickname') or '').strip()
            raw = raw_nick if raw_nick not in ('', '?') else friend.get('friend_name', '?')
            display = raw[:8] + '...' if len(raw) > 8 else raw
            fid = friend.get('friend_uid')
            is_online = fid in online_ids
            unread = all_unread.get(fid, 0) if fid is not None else 0
            is_blocked = is_invite_blocked(raw)

            row_btn = bui.buttonwidget(
                parent=self._friends_container,
                position=(row_x, y),
                size=(row_w, row_h),
                label='',
                color=btn_color,
                enable_sound=True,
                on_activate_call=lambda f=friend: self._switch_to_friend(f),
            )

            icon_size = 30
            icon_x = 7
            icon_y = y + (row_h - icon_size) // 2 - 1

            icon_widget = bui.imagewidget(
                parent=self._friends_container,
                position=(row_x + icon_x, icon_y),
                size=(icon_size, icon_size),
                texture=bui.gettexture('neoSpazIcon'),
                tint_texture=bui.gettexture('neoSpazIconColorMask'),
                mask_texture=bui.gettexture('characterIconMask'),
                tint_color=_theme.get_color('COLOR_PRIMARY'),
                tint2_color=_theme.get_color('COLOR_SECONDARY'),
                draw_controller=row_btn,
            )
            if friend is not None:
                self._build_friend_icon(friend, icon_widget)

            dot_size = 10
            dot_cx = row_x + icon_x + icon_size - 8
            dot_cy = icon_y + 7
            dot_widget = bui.imagewidget(
                parent=self._friends_container,
                position=(dot_cx - dot_size // 2, dot_cy - dot_size // 2),
                size=(dot_size, dot_size),
                texture=bui.gettexture('circle'),
                color=(0.2, 0.85, 0.2) if is_online else (0.35, 0.35, 0.35),
                draw_controller=row_btn,
            )

            bui.textwidget(
                parent=self._friends_container,
                position=(row_x + icon_x + icon_size + 5, y + row_h / 2),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=display,
                scale=0.75,
                color=(0.9, 0.35, 0.35) if is_blocked else (0.85, 0.85, 0.9),
                maxwidth=row_w - (icon_x + icon_size + 9) - menu_btn_w - 10,
                draw_controller=row_btn,
            )

            # unread messages badge
            badge_size = 22
            badge_cx = row_x + row_w - menu_btn_w + 20
            badge_cy = y + row_h / 2 - 10
            badge_img = bui.imagewidget(
                parent=self._friends_container,
                position=(badge_cx - badge_size // 2, badge_cy - badge_size // 2),
                size=(badge_size, badge_size),
                texture=bui.gettexture('circle'),
                color=(0.9, 0.1, 0.1),
                opacity=1.0 if unread > 0 else 0.0,
                draw_controller=row_btn,
            )
            badge_num = bui.textwidget(
                parent=self._friends_container,
                position=(badge_cx, badge_cy),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text=str(unread) if 0 < unread < 100 else ('99+' if unread > 0 else ''),
                scale=0.55,
                color=(1.0, 1.0, 1.0),
                draw_controller=row_btn,
            )

            if fid is not None:
                self._friend_rows[fid] = {
                    'dot': dot_widget,
                    'badge_img': badge_img,
                    'badge_num': badge_num,
                }

            bui.buttonwidget(
                parent=self._friends_container,
                position=(row_x + row_w - menu_btn_w - 16, y + (row_h - menu_btn_w) // 2),
                size=(menu_btn_w, menu_btn_w),
                label='',
                texture=bui.gettexture('menuIcon'),
                color=_theme.get_color('COLOR_PRIMARY'),
                icon_color=_theme.get_color('COLOR_PRIMARY'),
                enable_sound=True,
                on_activate_call=lambda f=friend: self._open_friend_menu(f),
            )

            y -= row_h

        if not self._target_restored:
            self._target_restored = True
            self._restore_chat_target()

    def _build_friend_icon(self, friend: dict, icon_widget: bui.Widget) -> None:
        friend_uid = friend.get('friend_uid', '')
        if get_friend_v2(friend_uid) is None:
            fetch_friend_v2(friend_uid)
        data = get_friend_icon_data(friend_uid)
        if data is not None:
            self._apply_friend_icon(icon_widget, data)
            return

        def _on_data(data: dict) -> None:
            if self._closed or not self._root_widget.exists():
                return
            if icon_widget.exists():
                self._apply_friend_icon(icon_widget, data)

        fetch_friend_icon_data(friend_uid, _on_data)

    def _apply_friend_icon(self, icon_widget: bui.Widget, data: dict) -> None:
        if self._closed or not icon_widget.exists():
            return
        char_key = data.get('char_key', 'neoSpaz')
        color = data.get('color', (1, 1, 1))
        highlight = data.get('highlight', (1, 1, 1))
        try:
            bui.imagewidget(
                edit=icon_widget,
                texture=bui.gettexture(f'{char_key}Icon'),
                tint_texture=bui.gettexture(f'{char_key}IconColorMask'),
                mask_texture=bui.gettexture('characterIconMask'),
                tint_color=color,
                tint2_color=highlight,
            )
        except Exception:
            pass

    def _get_account_icon_data(self, user: dict) -> dict:
        from ._constants import extract_account_icon_data
        return extract_account_icon_data(user)

    def _restore_chat_target(self) -> None:
        target = get_dm_chat_target()
        if target is None or target.get('type') == 'global':
            return
        if target.get('type') == 'friend':
            fid = target.get('friend_uid')
            for f in self._friends:
                if f.get('friend_uid') == fid:
                    self._switch_to_friend(f)
                    return
            set_dm_chat_target({'type': 'global'})

    def _add_chat_message(self, msg: dict, scroll_to: bool = True) -> None:
        if not self._root_widget.exists():
            return

        if self._chat_friend is None and is_global_chat_user_filtered(msg.get('sender_uid') or msg.get('uid')):
            return

        if msg.get('sender_uid') is None and self._chat_friend is None:
            msg = dict(msg)
            msg['sender_uid'] = msg.get('uid')

        self._hide_empty_state()
        display_name = msg.get('nickname') or msg.get('name', '?')
        content = msg.get('content', '')
        if self._chat_friend is None and content and is_word_censor_enabled():
            content = word_censor_text(content)
        role = msg.get('role', 'USER')

        my_id = get_session().get('user', {}).get('uid')
        sender_uid = msg.get('sender_uid')
        is_mine = sender_uid is not None and sender_uid == my_id

        if role in ('ADMIN', 'MANAGER', 'OWNER'):
            text = f'[{role}] {display_name}: {content}'
        else:
            text = f'{display_name}: {content}'
        color = self._resolve_chat_color(msg, display_name, is_mine)

        icon_spec = _global_chat_icon_spec(msg) if self._chat_friend is None else {}
        row_height = 14.0
        row_width = int(self._chat_scroll_width * 0.94)
        offset = _CHAT_ICON_TEXT_OFFSET if icon_spec else 0.0

        row = bui.containerwidget(
            parent=self._chat_column,
            size=(row_width, row_height),
            background=False,
        )
        scroll_size = getattr(self, '_chat_scroll_size', None)
        scroll_width = scroll_size[0] if scroll_size else self._chat_scroll_width
        extra_reduction = 20 if self._chat_friend is None else 10
        text_maxwidth = scroll_width - 30 - extra_reduction
        txt = selectable_chat_text(
            parent=row,
            text=text,
            color=color,
            scale=0.65,
            size=(900, row_height),
            maxwidth=text_maxwidth,
        )
        if offset:
            bui.textwidget(edit=txt, position=(offset, 0.0))
        bui.textwidget(
            edit=txt,
            on_activate_call=bui.CallPartial(self._on_msg_select, text, txt, msg),
        )
        if icon_spec:
            try:
                _make_chat_icon(row, icon_spec, x=153.0, y=1.0)
            except Exception:
                pass

        track = row

        self._chat_texts.append(track)
        self._chat_color_meta.append([txt, msg, display_name, is_mine, row])
        if len(self._chat_texts) > _MAX_CHAT_MESSAGES:
            evicted = self._chat_texts.pop(0)
            evicted.delete()
            self._chat_color_meta[:] = [
                entry for entry in self._chat_color_meta if entry[4] is not evicted
            ]

        if scroll_to:
            bui.containerwidget(edit=self._chat_column, visible_child=track)

    def _resolve_chat_color(
        self,
        msg: dict,
        display_name: str,
        is_mine: bool,
    ) -> tuple[float, float, float]:
        role = msg.get('role', 'USER')
        if role == 'MANAGER':
            return (1.0, 0.65, 0.1)
        if role in _ROLE_COLORS:
            return _ROLE_COLORS[role]

        fallback = (1.0, 1.0, 1.0) if is_mine else DIM_CHAT_COLOR
        if self._chat_friend is not None:
            return fallback

        char_color = msg.get('color')
        if isinstance(char_color, (list, tuple)) and len(char_color) == 3:
            try:
                c = [float(v) for v in char_color]
                highlight = msg.get('highlight')
                if isinstance(highlight, (list, tuple)) and len(highlight) == 3:
                    h = [float(v) for v in highlight]
                    lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
                    if lum < 0.35:
                        c = [min(1.0, c[i] * 0.5 + h[i] * 0.5 + 0.25) for i in range(3)]
                return (c[0], c[1], c[2])
            except Exception:
                pass

        intensity = str(lparty_config.get(CFG_NAME_CHAT_COLOR_INTENSITY, 'strong'))
        key = str(msg.get('sender_uid') or display_name)
        return resolve_chat_color(_global_chat_color_tracker, key, intensity, fallback)

    def refresh_chat_colors(self) -> None:
        if not self._root_widget.exists():
            return
        for entry in list(self._chat_color_meta):
            widget, msg, display_name, is_mine = entry[0], entry[1], entry[2], entry[3]
            if not widget.exists():
                continue
            bui.textwidget(
                edit=widget,
                color=self._resolve_chat_color(msg, display_name, is_mine),
            )


    def _add_message_from_data(self, msg: dict) -> None:
        msg_type = msg.get('type')
        my_id = get_session().get('user', {}).get('uid')
        sender_uid = msg.get('sender_uid')
        is_mine = sender_uid is not None and sender_uid == my_id
        if msg_type == 'replay':
            self._add_replay_widget(
                msg.get('replay_name', 'replay.brp'),
                msg.get('transfer_id', 0),
                msg.get('is_mine', is_mine),
                local_path=msg.get('local_path'),
                scroll_to=False,
            )
        elif msg_type == 'invite':
            self._add_invite_widget(
                msg.get('nickname', '?'),
                msg.get('server_name', '?'),
                msg.get('server_ip', ''),
                msg.get('server_port', '0'),
                is_mine=is_mine,
                scroll_to=False,
            )
        else:
            self._add_chat_message({
                'nickname': msg.get('nickname', '?'),
                'content': msg.get('content', ''),
                'sender_uid': sender_uid,
                'role': msg.get('role', 'USER'),
                'uid': msg.get('uid'),
                'character': msg.get('character'),
                'color': msg.get('color'),
                'highlight': msg.get('highlight'),
            }, scroll_to=False)

    def _load_messages_batch(self, messages: list[dict], generation: int) -> None:
        if self._closed or generation != self._msg_load_generation or not self._root_widget.exists():
            return
        if not messages:
            self._finish_message_load()
            return
        if self._chat_friend is None and is_global_chat_muted():
            self._finish_message_load()
            return
        batch = messages[:_CHAT_LOAD_BATCH_SIZE]
        rest = messages[_CHAT_LOAD_BATCH_SIZE:]
        for msg in batch:
            self._add_message_from_data(msg)
        if rest:
            bui.apptimer(0.05, lambda r=rest: self._load_messages_batch(r, generation))
        else:
            self._finish_message_load()

    def _finish_message_load(self) -> None:
        if not self._root_widget.exists():
            return
        if self._chat_texts:
            bui.containerwidget(edit=self._chat_column, visible_child=self._chat_texts[-1])
            self._hide_empty_state()
        elif self._chat_friend is None and is_global_chat_muted():
            self._apply_global_mute_ui()
        else:
            self._show_empty_state()

    def _on_msg_select(self, text: str, widget: bui.Widget, msg: dict) -> None:
        self._selected_msg = text
        self._selected_msg_data = msg
        self._selected_msg_widget = widget
        self._msg_select_seq += 1
        seq = self._msg_select_seq

        try:
            pos = widget.get_screen_space_center() if widget.exists() else (400.0, 300.0)
        except Exception:
            pos = (400.0, 300.0)

        session_user = get_session().get('user', {})
        my_id = session_user.get('uid')
        caller_role = session_user.get('role', 'USER')
        sender_uid = msg.get('sender_uid')
        is_other = (
            self._chat_friend is None
            and sender_uid is not None
            and sender_uid != my_id
        )
        choices = ['copy', 'translate']
        labels = [
            get_lang_text('GlobalChat.copy'),
            get_lang_text('GlobalChat.translate'),
        ]
        if is_other:
            sender_role = msg.get('role', 'USER')
            choices.append('profile')
            labels.append(get_lang_text('GlobalChat.viewAccount'))
            if sender_role != 'OWNER':
                choices.append('mute')
                labels.append(get_lang_text(
                    'GlobalChat.unmute' if is_global_chat_user_muted(sender_uid)
                    else 'GlobalChat.mute'
                ))
                choices.append('block')
                labels.append(get_lang_text(
                    'GlobalChat.unblock' if is_global_chat_user_blocked(sender_uid)
                    else 'GlobalChat.block'
                ))
                choices.append('report')
                labels.append(get_lang_text('GlobalChat.report'))
            if is_staff_role(caller_role):
                if can_sanitize(caller_role, sender_role):
                    choices.append('ban')
                    labels.append(get_lang_text('Admin.banUser'))
                if can_change_role(caller_role, sender_role):
                    choices.append('changeRole')
                    labels.append(get_lang_text('Admin.changeRole'))

        def _open_popup() -> None:
            from ._misc import _get_popup_window_scale, _creat_Lstr_list
            from .party import _ThemedPopupMenu

            if self._closed or seq != self._msg_select_seq:
                return
            if not self._root_widget.exists():
                return
            self._msg_popup = _ThemedPopupMenu(
                position=(pos[0] * 1.05, pos[1]),
                scale=_get_popup_window_scale(),
                choices=choices,
                choices_display=_creat_Lstr_list(labels),
                current_choice='copy',
                delegate=self,
                bg_color=_theme.get_color('COLOR_BACKGROUND'),
                text_color=_theme.get_color('COLOR_PRIMARY'),
            )

        babase.apptimer(0.15, _open_popup)

    def popup_menu_selected_choice(self, _: PopupMenuWindow, choice: str) -> None:
        if choice == 'copy':
            try:
                bui.clipboard_set_text(self._selected_msg)
                bui.screenmessage('Copied!', color=(0.5, 1, 0.5))
            except Exception:
                bui.screenmessage(self._selected_msg, color=(0.8, 0.8, 0.8))
        elif choice == 'translate':
            msg_data = getattr(self, '_selected_msg_data', {})
            content = msg_data.get('content', '')
            widget = getattr(self, '_selected_msg_widget', None)
            if content and widget:
                display_name = msg_data.get('nickname') or msg_data.get('name', '')
                prefix = f'{display_name}: ' if display_name else ''
                from ._network import translate_widget_text
                translate_widget_text(content, widget, prefix=prefix)
        elif choice == 'profile':
            msg = getattr(self, '_selected_msg_data', {})
            uid = msg.get('uid', '')
            display = msg.get('nickname') or msg.get('name', '?')
            if uid:
                is_friend = uid in {f.get('friend_uid') for f in self._friends if f.get('friend_uid')}
                on_pending = self._open_pending

                def _check_and_open(uid=uid, display=display, is_friend=is_friend):
                    if is_friend:
                        pending_status = 'none'
                    else:
                        check_body, check_http = api('friends_check', {'friendUid': str(uid)})
                        pending_status = (
                            check_body.get('status', 'none')
                            if check_http == 200 and isinstance(check_body, dict) else 'none'
                        )
                    babase.pushcall(
                        lambda: AccountWindow(
                            uid=uid,
                            nickname=display,
                            source_widget=self._root_widget,
                            is_self=False,
                            is_friend=is_friend,
                            pending_status=pending_status,
                            on_pending_click=on_pending,
                            global_chat=True,
                        ),
                        from_other_thread=True,
                    )

                threading.Thread(target=_check_and_open, daemon=True).start()
        elif choice == 'mute':
            msg = getattr(self, '_selected_msg_data', {})
            uid = msg.get('uid')
            display = msg.get('nickname') or msg.get('name', '?')
            if uid:
                if is_global_chat_user_muted(uid):
                    remove_global_chat_mute(uid)
                    bui.screenmessage(get_lang_text('GlobalChat.userUnmuted').format(nick=display), color=(0.5, 1.0, 0.5))
                    bui.getsound('shieldDown').play()
                else:
                    add_global_chat_mute(uid, display)
                    bui.screenmessage(get_lang_text('GlobalChat.userMuted').format(nick=display), color=(1.0, 0.7, 0.3))
                    bui.getsound('ding').play()
                self._refresh_global_chat_after_filter()
        elif choice == 'block':
            msg = getattr(self, '_selected_msg_data', {})
            uid = msg.get('uid')
            display = msg.get('nickname') or msg.get('name', '?')
            if uid:
                if is_global_chat_user_blocked(uid):
                    remove_global_chat_block(uid)
                    bui.screenmessage(get_lang_text('GlobalChat.userUnblocked').format(nick=display), color=(0.5, 1.0, 0.5))
                    bui.getsound('shieldDown').play()
                else:
                    add_global_chat_block(uid, display)
                    bui.screenmessage(get_lang_text('GlobalChat.userBlocked').format(nick=display), color=(1.0, 0.6, 0.3))
                    bui.getsound('ding').play()
                self._refresh_global_chat_after_filter()
        elif choice == 'report':
            msg = getattr(self, '_selected_msg_data', {})
            uid_str = msg.get('uid')
            display = msg.get('nickname') or msg.get('name', '?')
            if uid_str:
                ReportPopup(
                    reported_uid=str(uid_str),
                    reported_display=display,
                    context=msg.get('content', ''),
                )
        elif choice == 'ban':
            msg = getattr(self, '_selected_msg_data', {})
            uid_str = msg.get('uid')
            display = msg.get('nickname') or msg.get('name', '?')
            if uid_str:
                AdminBanPopup(user={'uid': uid_str, 'nickname': display})
        elif choice == 'changeRole':
            msg = getattr(self, '_selected_msg_data', {})
            uid_str = msg.get('uid')
            display = msg.get('nickname') or msg.get('name', '?')
            if uid_str:
                AdminChangeRolePopup(user={'uid': uid_str, 'nickname': display})

    def popup_menu_closing(self, _: PopupMenuWindow) -> None:
        pass

    def _open_discord_support(self) -> None:
        bui.open_url(DISCORD_INVITE_URL)

    def _clear_notice(self) -> None:
        for w in self._notice_widgets:
            try:
                if w.exists():
                    w.delete()
            except Exception:
                pass
        self._notice_widgets = []
        self._notice_kind = None

    def _show_ip_blocked(self) -> None:
        if self._closed or not self._root_widget.exists():
            return
        self._hide_friends_spinner()
        self._shift_title_down()
        self._notice_widgets = [w for w in self._notice_widgets if w.exists()]
        if self._notice_kind == 'blocked' and self._notice_widgets:
            return
        self._clear_notice()
        self._notice_kind = 'blocked'
        w, h = self._width, self._height
        panel = error_display(
            parent=self._root_widget,
            position=(w * 0.5 - 90, h * 0.5 - 60),
            size=(180, 200),
            error_text=get_lang_text('DMWindow.ipBlocked'),
            icon_texture='cuteSpaz',
            text_color=(1.0, 0.4, 0.4),
        )
        self._notice_widgets.append(panel)
        link = bui.textwidget(
            parent=self._root_widget,
            position=(w * 0.5 - 200, h * 0.5 - 100),
            size=(400, 30),
            text=get_lang_text('DMWindow.contactSupport'),
            color=(1.0, 0.85, 0.2),
            scale=0.8,
            h_align='center',
            v_align='center',
            maxwidth=400,
            selectable=True,
            click_activate=True,
            glow_type='uniform',
            on_activate_call=bui.WeakCallStrict(self._open_discord_support),
        )
        self._notice_widgets.append(link)

    def _show_rate_limited(self, minutes: int) -> None:
        if self._closed or not self._root_widget.exists():
            return
        self._hide_friends_spinner()
        self._shift_title_down()
        self._notice_widgets = [w for w in self._notice_widgets if w.exists()]
        if self._notice_widgets:
            return
        self._notice_kind = 'rate'
        w, h = self._width, self._height
        panel = error_display(
            parent=self._root_widget,
            position=(w * 0.5 - 90, h * 0.5 - 60),
            size=(180, 200),
            error_text=get_lang_text('DMWindow.rateLimited').format(minutes=minutes),
            icon_texture='cuteSpaz',
            text_color=(1.0, 0.4, 0.4),
        )
        self._notice_widgets.append(panel)

    def _build_rate_limited_ui(self, minutes: int) -> None:
        self._show_rate_limited(minutes)

    def _load_friends_fast(self) -> None:
        def _on_cache(friends: list[dict]) -> None:
            if self._closed or not self._root_widget.exists():
                return
            if friends:
                self._friends = friends
                self._rebuild_friends()
            else:
                self._show_friends_spinner()

        def _on_refresh(friends: list[dict]) -> None:
            if self._closed or not self._root_widget.exists():
                return
            self._friends = friends
            self._rebuild_friends()
            self._ensure_current_chat_is_friend()

        refresh_friends(on_cache=_on_cache, on_refresh=_on_refresh,
                        on_blocked=lambda _status, _err: self._show_ip_blocked(),
                        on_rate_limited=self._show_rate_limited)

    def _load_friends(self) -> None:
        def _on_refresh(friends: list[dict]) -> None:
            if self._closed or not self._root_widget.exists():
                return
            self._friends = friends
            self._rebuild_friends()
            self._ensure_current_chat_is_friend()

        refresh_friends(on_cache=None, on_refresh=_on_refresh,
                        on_blocked=lambda _status, _err: self._show_ip_blocked(),
                        on_rate_limited=self._show_rate_limited)

    def _ensure_current_chat_is_friend(self) -> None:
        if self._closed or self._chat_friend is None:
            return
        fid = self._chat_friend.get('friend_uid')
        if fid is None:
            return
        for f in self._friends:
            if f.get('friend_uid') == fid:
                return
        if self._root_widget.exists():
            self._switch_to_global()

    def _on_realtime_message(self, msg: dict) -> None:
        if self._chat_friend is None and is_global_chat_muted():
            return
        if self._root_widget.exists():
            self._add_chat_message(msg)

    def _update_replay_btn(self) -> None:
        if not hasattr(self, '_chat_cx'):
            return
        cx = self._chat_cx
        replay_w = 33
        gap = 5

        should_show = (
            self._chat_friend is not None
            and self._chat_friend.get('friend_uid') in get_online_friend_ids()
        )
        btn_exists = self._replay_btn is not None and self._replay_btn.exists()

        if should_show and not btn_exists:
            tf_w = self._tf_w - replay_w - gap - 5 - 20
            self._replay_btn = bui.buttonwidget(
                parent=self._root_widget,
                position=(cx + 2, 36),
                size=(replay_w, replay_w),
                label='',
                texture=bui.gettexture('achievementStayinAlive'),
                color=(1, 1, 1),
                enable_sound=True,
                on_activate_call=bui.WeakCallStrict(self._pick_replay),
            )
            bui.textwidget(
                edit=self._chat_input,
                position=(cx + replay_w + gap + 13, 31),
                size=(tf_w, self._tf_height),
                maxwidth=tf_w - 35,
            )
            bui.buttonwidget(
                edit=self._send_btn,
                position=(self._send_btn_base_x, 33),
            )
        elif not should_show and btn_exists:
            self._replay_btn.delete()
            self._replay_btn = None
            bui.textwidget(
                edit=self._chat_input,
                position=(self._tf_x, 31),
                size=(self._tf_w, self._tf_height),
                maxwidth=self._tf_maxwidth,
            )
            bui.buttonwidget(
                edit=self._send_btn,
                position=(self._send_btn_base_x, 33),
            )

    def _on_global_chat_status(self) -> None:
        if self._closed:
            return
        if not self._root_widget.exists():
            self._close()
            return
        if bui.in_logic_thread():
            self._update_chat_status()
        else:
            babase.pushcall(self._update_chat_status, from_other_thread=True)

    def _update_chat_status(self) -> None:
        if self._closed or not self._root_widget.exists():
            return
        if self._chat_friend is not None:
            if self._chat_status_dot is not None and self._chat_status_dot.exists():
                bui.imagewidget(edit=self._chat_status_dot, opacity=0.0)
            self._last_chat_status = 'friend'
            return
        status = get_global_chat_status()
        mode = get_global_chat_mode()
        role = get_session().get('user', {}).get('role', 'USER')
        if mode == 'muted':
            status = 'muted'
        elif mode == 'staff_only' and not is_staff_role(role):
            status = 'staff_only'
        if getattr(self, '_last_chat_status', None) == status:
            return
        self._last_chat_status = status
        colors = {
            'restricted': (1.0, 0.3, 0.3),
            'connecting': (1.0, 0.65, 0.0),
            'disconnected': (0.35, 0.35, 0.35),
            'ready': (0.2, 0.85, 0.2),
            'muted': (0.35, 0.35, 0.35),
            'staff_only': (1.0, 0.65, 0.0),
        }
        if self._chat_status_dot is not None and self._chat_status_dot.exists():
            bui.imagewidget(
                edit=self._chat_status_dot,
                color=colors.get(status, (0.35, 0.35, 0.35)),
                opacity=1.0,
            )
        if hasattr(self, '_send_btn') and self._send_btn is not None and self._send_btn.exists():
            bui.buttonwidget(
                edit=self._send_btn,
                color=(1, 1, 1) if status == 'ready' else (0.4, 0.4, 0.4),
            )

    def _pick_replay(self) -> None:
        if self._chat_friend is None:
            bui.screenmessage('Select a friend first.', color=(1, 0.5, 0))
            return
        raw = self._replay_btn.get_screen_space_center()
        pos = (raw[0] + 25, raw[1] + 20)
        FileSendSelectorPopup(
            position=pos,
            on_replay=lambda: ReplayPickerPopup(on_done=self._on_replay_picked),
            on_mod=lambda: ModPickerPopup(on_done=self._on_replay_picked),
            on_image=lambda: ImagePickerPopup(on_done=self._on_replay_picked),
        )

    def _on_replay_picked(self, file_path: str) -> None:
        content = cast(str, bui.textwidget(query=self._chat_input))
        if content and content.strip():
            self._send_message()
        self._send_replay_file(file_path)

    def _show_send_island(self, title: str, subtitle: str,
                            accent_color: tuple = (0.15, 0.55, 1.0)) -> None:
        self._dismiss_send_island()
        if not self._root_widget.exists():
            return
        virt = bui.get_virtual_screen_size()
        scale_adj = -23.0 if bui.app.ui_v1.uiscale is babase.UIScale.SMALL else 0.0
        top = (
            virt[1] / 2.0 - 65.0 + self._height * self._scale / 2.0
            - 10.0 + scale_adj
        ) / self._scale
        self._send_island = DynamicIsland(
            parent=self._root_widget,
            title=title,
            subtitle=subtitle,
            action_label=get_lang_text('Notification.dismiss'),
            duration=10.0,
            color=(0.05, 0.05, 0.05),
            accent_color=accent_color,
            on_action_call=None,
            anchor=(self._width * 0.5, top),
            expand_lift=60.0,
        )
        bui.getsound('revUp').play()

    def _dismiss_send_island(self) -> None:
        island = self._send_island
        self._send_island = None
        if island is not None and island.exists():
            island.dismiss()

    def _send_replay_file(self, file_path: str) -> None:
        import os
        if self._chat_friend is None:
            return
        friend = self._chat_friend
        friend_uid = friend.get('friend_uid', '')
        fnick = friend.get('friend_nickname', '?')
        replay_name = os.path.basename(file_path)
        lower_name = replay_name.lower()
        if lower_name.endswith('.py'):
            mods_root = _babase.env().get('python_directory_user', '')
            replay_path = os.path.join(mods_root, replay_name)
        elif lower_name.endswith('.ppm'):
            if os.path.isabs(file_path) or os.path.exists(file_path):
                replay_path = file_path
            else:
                replay_path = os.path.join(MEDIA_DIRECTORY, replay_name)
        else:
            replay_path = file_path
        user = get_session().get('user', {})
        my_id = user.get('uid', '')
        my_nick = user.get('nickname', '?')
        _is_mod_send = lower_name.endswith('.py')
        _is_image_send = lower_name.endswith('.ppm')
        _file_type_label = 'Mod' if _is_mod_send else ('Image' if _is_image_send else 'Replay')

        sending_key = (
            'FileSend.sendingMod' if _is_mod_send else
            'FileSend.sendingImage' if _is_image_send else
            'FileSend.sendingReplay'
        )
        accent_color = (
            (0.6, 0.3, 1.0) if _is_mod_send else
            (0.1, 0.8, 0.4) if _is_image_send else
            (0.15, 0.55, 1.0)
        )
        self._show_send_island(get_lang_text(sending_key), replay_name, accent_color)

        def _run() -> None:
            if _is_mod_send:
                endpoint_key = 'mod_send'
                field_name = 'mod'
            elif _is_image_send:
                endpoint_key = 'image_send'
                field_name = 'image'
            else:
                endpoint_key = 'replay_send'
                field_name = 'replay'
            if os.path.exists(replay_path):
                with open(replay_path, 'rb') as _f:
                    _header = _f.read(32)
            body, status = api_upload(
                endpoint_key, {'friendUid': str(friend_uid)}, replay_path, field_name
            )
            def _apply() -> None:
                if _is_mod_send:
                    fallback_sound = 'aww'
                    sent_key = 'FileSend.modSent'
                elif _is_image_send:
                    fallback_sound = random.choice([
                        'cymbal', 'ding', 'explosion01',
                        'fanfare', 'cashRegister',
                    ])
                    sent_key = 'FileSend.imageSent'
                else:
                    fallback_sound = 'yeah'
                    sent_key = 'FileSend.replaySent'
                if status == 201 and isinstance(body, dict):
                    self._dismiss_send_island()
                    _assets.play('file_sent_success', fallback_sound)
                    if not self._root_widget.exists():
                        bui.screenmessage(
                            get_lang_text(sent_key).format(name=replay_name, nick=fnick),
                            color=(0.4, 1, 0.4),
                        )
                        return
                    append_replay_message(
                        friend_uid, fnick, my_id, my_nick, 0,
                        replay_name, is_mine=True,
                    )
                    self._add_replay_widget(
                        replay_name, 0, is_mine=True, local_path=replay_path
                    )
                    return
                else:
                    if not self._root_widget.exists():
                        return
                    self._dismiss_send_island()
                    err = body.get('error', '') if isinstance(body, dict) else ''
                    if status == 429 and 'rate' in err.lower() and 'friend' in err.lower():
                        bui.screenmessage(get_lang_text('FileSend.friendRateLimit'), color=(1, 0.3, 0.3))
                    elif status == 429 and 'pending' in err.lower():
                        bui.screenmessage(get_lang_text('FileSend.tooManyPending'), color=(1, 0.3, 0.3))
                    elif status == 429:
                        bui.screenmessage(get_lang_text('FileSend.rateLimit'), color=(1, 0.3, 0.3))
                    elif status == 400 and 'invalid' in err.lower():
                        bui.screenmessage(get_lang_text('FileSend.invalidFile').format(type=_file_type_label), color=(1, 0.3, 0.3))
                    elif status == 404:
                        bui.screenmessage(get_lang_text('FileSend.fileNotFound').format(type=_file_type_label), color=(1, 0.3, 0.3))
                    elif status == 413:
                        bui.screenmessage(get_lang_text('FileSend.tooLarge').format(type=_file_type_label), color=(1, 0.3, 0.3))
                    elif status == 400 and 'friend' in err.lower():
                        bui.screenmessage(get_lang_text('DM.notFriends'), color=(1, 0.3, 0.3))
                    else:
                        bui.screenmessage(get_lang_text('FileSend.failed').format(type=_file_type_label, code=status), color=(1, 0.3, 0.3))
                    bui.getsound('error').play()
            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _add_replay_widget(self, replay_name: str, transfer_id: int, is_mine: bool,
                           local_path: str | None = None,
                           scroll_to: bool = True) -> None:
        self._hide_empty_state()
        import os
        if replay_name.lower().endswith('.ppm'):
            self._add_image_widget(replay_name, transfer_id, is_mine)
            return
        is_mod = replay_name.lower().endswith('.py')
        icon = '⬡' if is_mod else '▶'
        if is_mine:
            label = f'{icon} {replay_name}  ✓'
            color = (0.3, 0.2, 0.05) if is_mod else (0.15, 0.3, 0.15)
            textcolor = (1.0, 0.75, 0.3) if is_mod else (0.5, 0.85, 0.5)
        else:
            label = f'{icon} {replay_name}'
            color = (0.25, 0.15, 0.35) if is_mod else (0.1, 0.25, 0.45)
            textcolor = (0.85, 0.55, 1.0) if is_mod else (0.5, 0.8, 1.0)

        if is_mine:
            if not local_path:
                if is_mod:
                    mods_dir = _babase.env().get('python_directory_user', '')
                    less_mods_dir = os.path.join(mods_dir, 'LessPartyWindow', 'mods')
                    os.makedirs(less_mods_dir, exist_ok=True)
                    local_path = os.path.join(less_mods_dir, replay_name)
                else:
                    local_path = os.path.join(REMOTE_REPLAYS_DIRECTORY, replay_name)
            on_activate = bui.CallPartial(self._open_own_replay, local_path, replay_name)
        elif is_mod:
            on_activate = bui.CallPartial(self._confirm_install_mod, transfer_id, replay_name)
        else:
            on_activate = bui.CallPartial(
                self._confirm_download_replay, transfer_id, replay_name, local_path
            )

        user = get_session().get('user', {})
        nick = (
            (user.get('nickname') or user.get('name', '?'))
            if is_mine else
            (self._chat_friend.get('friend_nickname', '?') if self._chat_friend else '?')
        )

        nick_color = (1.0, 1.0, 1.0) if is_mine else (0.85, 0.85, 0.85)

        row = bui.containerwidget(
            parent=self._chat_column,
            size=(500, 59),
            background=False,
        )
        bui.textwidget(
            parent=row,
            position=(158, 49),
            size=(0, 0),
            h_align='left', v_align='center',
            text=f'{nick}:',
            scale=0.6,
            color=nick_color,
            maxwidth=200,
        )
        bui.buttonwidget(
            parent=row,
            position=(153, 7),
            size=(220, 28),
            label=label,
            button_type='square',
            color=color,
            textcolor=textcolor,
            text_scale=0.62,
            enable_sound=True,
            on_activate_call=on_activate,
        )

        self._chat_texts.append(row)
        if len(self._chat_texts) > _MAX_CHAT_MESSAGES:
            self._chat_texts.pop(0).delete()
        if scroll_to:
            bui.containerwidget(edit=self._chat_column, visible_child=row)

    def _find_local_replay(self, replay_name: str, known_path: str | None) -> str:
        import os
        game_dir = _babase.get_replays_dir()
        auto_dir = AUTO_REPLAYS_DIRECTORY
        remote_dir = REMOTE_REPLAYS_DIRECTORY
        if known_path and os.path.exists(known_path):
            return known_path
        for search_dir in (game_dir, auto_dir, remote_dir):
            candidate = os.path.join(search_dir, replay_name)
            if os.path.exists(candidate):
                return candidate
        base_name = os.path.splitext(replay_name)[0]
        for search_dir in (game_dir, auto_dir, remote_dir):
            try:
                for f in os.listdir(search_dir):
                    if f.lower().endswith('.brp') and os.path.splitext(f)[0] == base_name:
                        return os.path.join(search_dir, f)
            except Exception:
                continue
        return os.path.join(remote_dir, replay_name)

    def _open_own_replay(self, path: str, replay_name: str) -> None:
        import os
        if not os.path.exists(path) and not replay_name.lower().endswith('.py'):
            path = self._find_local_replay(replay_name, path)
        if not os.path.exists(path):
            bui.screenmessage(get_lang_text('Replay.deletedOrMissing'), color=(1, 0.3, 0.3))
            return
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 300, 150
        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)
        is_mod = replay_name.lower().endswith('.py')
        confirm_text = get_lang_text('Mod.confirmInstall') if is_mod else get_lang_text('Replay.confirmOpen')
        action_label = get_lang_text('Mod.install') if is_mod else get_lang_text('Replay.open')
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 35),
            size=(0, 0),
            h_align='center', v_align='center',
            text=confirm_text,
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 62),
            size=(0, 0),
            h_align='center', v_align='center',
            text=replay_name,
            scale=0.62,
            color=(0.7, 0.7, 0.7),
            maxwidth=cw - 20,
        )

        def _yes() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            if is_mod:
                self._show_mod_options_popup(path, replay_name)
            else:
                self._play_downloaded_replay(path)

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(16, 16), size=(120, 42),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_no,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 136, 16), size=(120, 42),
            label=action_label,
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            on_activate_call=_yes,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _wrap_warning_text(self, text: str, width: int = 40) -> str:
        return '\n'.join(wrap_text(text, width))

    def _show_mod_options_popup(self, _save_path: str, mod_name: str) -> None:
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 320, 180

        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)

        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 28),
            size=(0, 0),
            h_align='center', v_align='center',
            text=mod_name[:24] + ('...' if len(mod_name) > 24 else ''),
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )

        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 79),
            size=(0, 0),
            h_align='center', v_align='center',
            text=self._wrap_warning_text(get_lang_text('Mod.warning')),
            scale=0.58,
            color=(0.9, 0.65, 0.2),
            maxwidth=cw - 24,
        )

        def _close() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(16, 19), size=(130, 36),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            text_scale=0.75,
            on_activate_call=_close,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 146, 19), size=(130, 36),
            label=get_lang_text('Mod.confirm'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            text_scale=0.75,
            on_activate_call=_close,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _add_image_widget(self, image_name: str, transfer_id: int, is_mine: bool) -> None:
        user = get_session().get('user', {})
        nick = (
            (user.get('nickname') or user.get('name', '?'))
            if is_mine else
            (self._chat_friend.get('friend_nickname', '?') if self._chat_friend else '?')
        )
        nick_color = (1.0, 1.0, 1.0) if is_mine else (0.85, 0.85, 0.85)

        row = bui.containerwidget(
            parent=self._chat_column,
            size=(500, 59),
            background=False,
        )

        nick_lbl = bui.textwidget(
            parent=row,
            position=(158, 49),
            size=(0, 0),
            h_align='left', v_align='center',
            text=f'{nick}:',
            scale=0.6,
            color=nick_color,
            maxwidth=200,
        )

        display_name = image_name if len(image_name) <= 22 else image_name[:20] + '...'
        btn_holder: list = [None]

        def _on_reveal() -> None:
            if btn_holder[0] is not None and btn_holder[0].exists():
                btn_holder[0].delete()
            self._load_image_into(row, nick_lbl, image_name, transfer_id)

        btn_holder[0] = bui.buttonwidget(
            parent=row,
            position=(153, 2),
            size=(220, 36),
            label=display_name,
            button_type='square',
            color=(0.1, 0.25, 0.15),
            textcolor=(0.4, 1.0, 0.6),
            text_scale=0.68,
            enable_sound=True,
            on_activate_call=_on_reveal,
        )

        self._chat_texts.append(row)
        if len(self._chat_texts) > 60:
            self._chat_texts.pop(0).delete()
        bui.containerwidget(edit=self._chat_column, visible_child=row)

    def _load_image_into(self, row: bui.Widget, nick_lbl: bui.Widget,
                         image_name: str, transfer_id: int) -> None:
        import os
        _res = str(lparty_config.get(CFG_NAME_IMAGE_RESOLUTION, '35'))
        grid = int(_res) if _res in ('10', '35', '50', '80', '120', '200') else 35
        cell_w = 350.0 / grid
        cell_h = 250.0 / grid
        _scale_map = {'10': 2.0, '35': 0.72, '50': 0.52, '80': 0.32, '120': 0.21, '200': 0.13}
        _scale = _scale_map.get(_res, 0.72)
        img_w = 350
        img_h = 250

        bui.containerwidget(edit=row, size=(500, img_h + 27))
        bui.textwidget(edit=nick_lbl, position=(158, img_h + 20))

        img_cnt = bui.containerwidget(
            parent=row,
            position=(158, 4),
            size=(img_w, img_h),
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        loading_txt = bui.textwidget(
            parent=img_cnt,
            position=(img_w * 0.5, img_h * 0.5),
            size=(0, 0),
            h_align='center', v_align='center',
            text='...',
            scale=0.65,
            color=(0.4, 0.4, 0.4),
        )

        def _load() -> None:
            file_path = os.path.join(MEDIA_DIRECTORY, image_name)
            if not os.path.exists(file_path) and transfer_id > 0:
                data, status = api_download('replay_download', {'transfer_id': str(transfer_id)})
                if status == 200 and data:
                    try:
                        os.makedirs(MEDIA_DIRECTORY, exist_ok=True)
                        with open(file_path, 'wb') as ff:
                            ff.write(data)
                    except Exception:
                        pass

            pixels = _parse_ppm_for_ui(file_path, grid) if os.path.exists(file_path) else None

            def _render() -> None:
                if not img_cnt.exists():
                    return
                loading_txt.delete()
                if not pixels:
                    bui.textwidget(
                        parent=img_cnt,
                        position=(img_w * 0.5, img_h * 0.5),
                        size=(0, 0),
                        h_align='center', v_align='center',
                        text=get_lang_text('Image.unavailable'),
                        scale=0.55,
                        color=(1, 0.4, 0.4),
                    )
                    return
                for i, (r, g, b) in enumerate(pixels):
                    tx_i = i % grid
                    ty_i = grid - 1 - (i // grid)
                    bui.textwidget(
                        parent=img_cnt,
                        position=(tx_i * cell_w + cell_w / 2, ty_i * cell_h + cell_h / 2),
                        size=(0, 0),
                        text='■',
                        scale=_scale,
                        h_align='center',
                        v_align='center',
                        flatness=1.0,
                        shadow=0.0,
                        color=(r, g, b),
                    )

            babase.pushcall(_render, from_other_thread=True)

        threading.Thread(target=_load, daemon=True).start()

    def _confirm_install_mod(self, transfer_id: int, mod_name: str) -> None:
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 320, 180
        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)

        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 28),
            size=(0, 0),
            h_align='center', v_align='center',
            text=mod_name[:24] + ('...' if len(mod_name) > 24 else ''),
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )

        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 79),
            size=(0, 0),
            h_align='center', v_align='center',
            text=self._wrap_warning_text(get_lang_text('Mod.warning')),
            scale=0.58,
            color=(0.9, 0.65, 0.2),
            maxwidth=cw - 24,
        )

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        def _yes() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            threading.Thread(
                target=self._install_received_mod,
                args=(transfer_id, mod_name),
                daemon=True,
            ).start()

        no_btn = bui.buttonwidget(
            parent=cnt, position=(16, 19), size=(130, 36),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            text_scale=0.75,
            on_activate_call=_no,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 146, 19), size=(130, 36),
            label=get_lang_text('Mod.confirm'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            text_scale=0.75,
            on_activate_call=_yes,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _install_received_mod(self, transfer_id: int, mod_name: str) -> None:
        import os
        import shutil
        mods_root = _babase.env().get('python_directory_user', bui.get_replays_dir())
        less_mods_dir = os.path.join(mods_root, 'LessPartyWindow', 'mods')
        staged_path = os.path.join(less_mods_dir, mod_name)
        target_path = os.path.join(mods_root, mod_name)

        if not os.path.exists(staged_path):
            os.makedirs(less_mods_dir, exist_ok=True)
            data, status = api_download('replay_download', {'transfer_id': str(transfer_id)})
            if status != 200 or data is None:
                babase.pushcall(
                    lambda s=status: bui.screenmessage(
                        f'Mod download failed ({s})' if s != 404 else 'Mod not found',
                        color=(1, 0.3, 0.3),
                    ),
                    from_other_thread=True,
                )
                return
            try:
                with open(staged_path, 'wb') as f:
                    f.write(data)
            except Exception as exc:
                babase.pushcall(
                    lambda: bui.screenmessage(f'Could not save file: {exc}', color=(1, 0.3, 0.3)),
                    from_other_thread=True,
                )
                return

        try:
            os.makedirs(mods_root, exist_ok=True)
            shutil.move(staged_path, target_path)
        except Exception as exc:
            babase.pushcall(
                lambda: bui.screenmessage(f'Could not install mod: {exc}', color=(1, 0.3, 0.3)),
                from_other_thread=True,
            )
            return
        babase.pushcall(
            lambda: bui.screenmessage(get_lang_text('Mod.installed'), color=(0.5, 1.0, 0.5)),
            from_other_thread=True,
        )

    def _confirm_download_replay(
        self, transfer_id: int, replay_name: str, local_path: str | None = None
    ) -> None:
        import os
        has_local = local_path is not None and os.path.exists(local_path)
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 300, 150
        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 35),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Replay.receivedTitle'),
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 62),
            size=(0, 0),
            h_align='center', v_align='center',
            text=replay_name,
            scale=0.62,
            color=(0.7, 0.7, 0.7),
            maxwidth=cw - 20,
        )

        def _play() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            if has_local:
                self._play_downloaded_replay(local_path)
            else:
                self._download_and_play_replay(transfer_id, replay_name)

        def _download() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            if has_local:
                self._copy_replay_to_game(local_path)
            else:
                self._download_and_copy_replay(transfer_id, replay_name)

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(16, 16), size=(120, 42),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_no,
        )
        bui.buttonwidget(
            parent=cnt, position=(cw - 136, 16), size=(120, 42),
            label=get_lang_text('AutoReplays.download'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            icon=bui.gettexture('downButton'),
            iconscale=0.9,
            on_activate_call=_download,
        )
        play_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 52, ch - 52), size=(40, 40),
            label='',
            texture=bui.gettexture('startButton'),
            color=(1, 1, 1),
            on_activate_call=_play,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=play_btn)

    def _download_and_play_replay(self, transfer_id: int, replay_name: str) -> None:
        import os
        bui.screenmessage(get_lang_text('Replay.downloading'), color=(0.5, 0.8, 1.0))

        def _run() -> None:
            lower_rn = replay_name.lower()
            _file_type = 'Mod' if lower_rn.endswith('.py') else ('Image' if lower_rn.endswith('.ppm') else 'Replay')
            data, status = api_download('replay_download', {'transfer_id': str(transfer_id)})

            if status != 200 or data is None:
                babase.pushcall(
                    lambda s=status, ft=_file_type: bui.screenmessage(
                        f'{ft} download failed ({s})' if s != 404 else f'{ft} not found',
                        color=(1, 0.3, 0.3),
                    ),
                    from_other_thread=True,
                )
                return

            is_mod = lower_rn.endswith('.py')
            is_ppm = lower_rn.endswith('.ppm')
            if is_mod:
                save_dir = _babase.env().get('python_directory_user', bui.get_replays_dir())
                less_save_dir = os.path.join(save_dir, 'LessPartyWindow', 'mods')
                os.makedirs(less_save_dir, exist_ok=True)
                save_path = os.path.join(less_save_dir, replay_name)
            elif is_ppm:
                os.makedirs(MEDIA_DIRECTORY, exist_ok=True)
                save_path = os.path.join(MEDIA_DIRECTORY, replay_name)
            else:
                replays_dir = REMOTE_REPLAYS_DIRECTORY
                os.makedirs(replays_dir, exist_ok=True)
                base = sanitize_replay_name(os.path.splitext(replay_name)[0]) or 'Replay'
                suffix = datetime.now().strftime('%d_%m_%y_%H_%M')
                save_path = os.path.join(replays_dir, f'{base}-{suffix}.brp')
                if os.path.exists(save_path):
                    counter = 2
                    while os.path.exists(save_path):
                        save_path = os.path.join(
                            replays_dir, f'{base}-{counter:02d}-{suffix}.brp'
                        )
                        counter += 1
            try:
                with open(save_path, 'wb') as f:
                    f.write(data)
            except Exception as exc:
                babase.pushcall(
                    lambda: bui.screenmessage(f'Could not save file: {exc}', color=(1, 0.3, 0.3)),
                    from_other_thread=True,
                )
                return

            if is_mod:
                babase.pushcall(
                    lambda sp=save_path, rn=replay_name: self._show_mod_options_popup(sp, rn),
                    from_other_thread=True,
                )
            elif is_ppm:
                pass
            else:
                babase.pushcall(
                    lambda: self._play_downloaded_replay(save_path),
                    from_other_thread=True,
                )

        threading.Thread(target=_run, daemon=True).start()

    def _download_and_copy_replay(self, transfer_id: int, replay_name: str) -> None:
        import os
        bui.screenmessage(get_lang_text('Replay.downloading'), color=(0.5, 0.8, 1.0))

        def _run() -> None:
            data, status = api_download('replay_download', {'transfer_id': str(transfer_id)})
            if status != 200 or data is None:
                babase.pushcall(
                    lambda s=status: bui.screenmessage(
                        f'Replay download failed ({s})' if s != 404 else 'Replay not found',
                        color=(1, 0.3, 0.3),
                    ),
                    from_other_thread=True,
                )
                return
            replays_dir = REMOTE_REPLAYS_DIRECTORY
            os.makedirs(replays_dir, exist_ok=True)
            base = sanitize_replay_name(os.path.splitext(replay_name)[0]) or 'Replay'
            suffix = datetime.now().strftime('%d_%m_%y_%H_%M')
            save_path = os.path.join(replays_dir, f'{base}-{suffix}.brp')
            if os.path.exists(save_path):
                counter = 2
                while os.path.exists(save_path):
                    save_path = os.path.join(
                        replays_dir, f'{base}-{counter:02d}-{suffix}.brp'
                    )
                    counter += 1
            try:
                with open(save_path, 'wb') as f:
                    f.write(data)
            except Exception as exc:
                babase.pushcall(
                    lambda: bui.screenmessage(f'Could not save file: {exc}', color=(1, 0.3, 0.3)),
                    from_other_thread=True,
                )
                return
            babase.pushcall(lambda p=save_path: self._copy_replay_to_game(p), from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _copy_replay_to_game(self, remote_path: str) -> None:
        import os
        import shutil
        try:
            replay_dir = _babase.get_replays_dir()
            os.makedirs(replay_dir, exist_ok=True)
            dest = os.path.join(replay_dir, os.path.basename(remote_path))
            if os.path.exists(dest):
                root, ext = os.path.splitext(dest)
                counter = 2
                while os.path.exists(dest):
                    dest = f'{root}-{counter:02d}{ext}'
                    counter += 1
            shutil.copy2(remote_path, dest)
            bui.screenmessage(
                get_lang_text('AutoReplays.downloaded').format(name=os.path.basename(dest)),
                color=(0.0, 1.0, 0.5),
            )
            bui.getsound('gunCocking').play()
        except Exception as exc:
            _LOG.exception('[dm] copy replay to game failed: %s', exc)
            bui.screenmessage(get_lang_text('AutoReplays.downloadFailed'), color=(1.0, 0.3, 0.3))
            bui.getsound('error').play()

    def _play_downloaded_replay(self, path: str) -> None:
        import bascenev1 as bs
        if bui.app.classic is not None:
            bui.app.classic.save_ui_state()

        def do_it() -> None:
            try:
                bs.set_replay_speed_exponent(0)
                bui.fade_screen(True)
                bs.new_replay_session(path)
            except Exception:
                from bascenev1lib import mainmenu
                bs.new_host_session(mainmenu.MainMenuSession)

        self._close()
        bui.fade_screen(False, endcall=bui.CallStrict(bui.pushcall, do_it))

    def _split_message(self, text: str) -> list[str]:
        limit = 50 if self._chat_friend is None else 64
        chunk_body = limit - 1
        chunks: list[str] = []
        while len(text) > limit:
            chunks.append(text[:chunk_body] + '-')
            text = text[chunk_body:]
        chunks.append(text)
        return chunks

    def _send_message(self) -> None:
        content = bui.textwidget(query=self._chat_input)
        if not content or not content.strip():
            bui.getsound('hiss').play()
            bui.screenmessage(get_lang_text('dmEmptyMessage'), color=(1, 0.3, 0.3))
            return

        if self._chat_friend is None and is_global_chat_muted():
            bui.screenmessage(get_lang_text('PartyWindow.chatMuted'), color=(0.6, 0.6, 0.6))
            bui.getsound('error').play()
            return

        if self._chat_friend is None:
            mode = get_global_chat_mode()
            if mode == 'muted':
                bui.screenmessage(get_lang_text('GlobalChat.chatMuted'), color=(1, 0.3, 0.3))
                bui.getsound('error').play()
                return
            if mode == 'staff_only':
                role = get_session().get('user', {}).get('role', 'USER')
                if not is_staff_role(role):
                    bui.screenmessage(get_lang_text('GlobalChat.staffOnly'), color=(1, 0.5, 0))
                    bui.getsound('error').play()
                    return

        if self._chat_friend is None:
            chat_status = get_global_chat_status()
            if chat_status != 'ready':
                if chat_status == 'restricted':
                    if is_locally_banned():
                        if _should_announce_mute():
                            show_banned_screenmessage(last_ban_data())
                    elif is_locally_muted():
                        if _should_announce_mute():
                            bui.screenmessage(
                                get_lang_text('MuteNotification.muted').format(
                                    time=_format_mute_remaining(None, local_mute_remaining())),
                                color=(1, 0.5, 0.0))
                else:
                    bui.screenmessage(get_lang_text('DMWindow.connectionError'), color=(0.6, 0.6, 0.6))
                bui.getsound('error').play()
                return

        if self._chat_friend is not None:
            if self._chat_friend.get('friend_uid') not in get_online_friend_ids():
                bui.screenmessage('Friend is offline.', color=(0.6, 0.6, 0.6))
                bui.getsound('error').play()
                return

        bui.textwidget(edit=self._chat_input, text='')
        try:
            if get_save_chat_text():
                clear_saved_chat_text('dm')
        except Exception:
            pass
        bui.buttonwidget(edit=self._send_btn, color=(0.5, 0.5, 0.5))

        chunks = self._split_message(content.strip())
        friend = self._chat_friend

        if friend is None:
            def _run_global() -> None:
                ok = all(ensure_global_session().send(chunk) for chunk in chunks)

                def _apply() -> None:
                    if not self._root_widget.exists():
                        return
                    bui.buttonwidget(edit=self._send_btn, color=(1, 1, 1))
                    if not ok:
                        if is_locally_banned():
                            if _should_announce_mute():
                                show_banned_screenmessage(last_ban_data())
                        elif is_locally_muted():
                            if _should_announce_mute():
                                bui.screenmessage(
                                    get_lang_text('MuteNotification.muted').format(
                                        time=_format_mute_remaining(None, local_mute_remaining())),
                                    color=(1, 0.5, 0.0))
                        else:
                            bui.screenmessage(get_lang_text('DM.sendFailed'), color=(1, 0.3, 0.3))
                    else:
                        _assets.play('message_sent', 'swish')

                babase.pushcall(_apply, from_other_thread=True)

            threading.Thread(target=_run_global, daemon=True).start()
        else:
            receiver_uid = friend.get('friend_uid', '')
            user = get_session().get('user', {})
            my_name = user.get('name', '?')
            my_nick = (user.get('nickname') or '').strip() or my_name
            my_id = user.get('uid', '')
            fnick = friend.get('friend_nickname', '?')

            def _run_dm() -> None:
                failed = False
                for i, chunk in enumerate(chunks):
                    msg_id = f'dm_{int(time.time() * 1000)}_{i}'
                    self._pending_dm_messages[msg_id] = {
                        'name': my_name,
                        'nickname': my_nick,
                        'content': chunk,
                        'sender_uid': my_id,
                        'receiver_uid': receiver_uid,
                        'friend_nickname': fnick,
                    }
                    if not ensure_friends_session().send_dm(receiver_uid, chunk, msg_id):
                        self._pending_dm_messages.pop(msg_id, None)
                        failed = True
                        break

                def _apply() -> None:
                    if not self._root_widget.exists():
                        return
                    bui.buttonwidget(edit=self._send_btn, color=(1, 1, 1))
                    if failed:
                        if is_locally_muted():
                            if _should_announce_mute():
                                bui.screenmessage(
                                    get_lang_text('MuteNotification.muted').format(
                                        time=_format_mute_remaining(None, local_mute_remaining())),
                                    color=(1, 0.5, 0.0))
                                bui.getsound('shieldDown').play()
                        else:
                            bui.screenmessage(get_lang_text('DM.sendFailed'), color=(1, 0.3, 0.3))
                            bui.getsound('error').play()
                    else:
                        _assets.play('message_sent', 'swish')

                babase.pushcall(_apply, from_other_thread=True)

            threading.Thread(target=_run_dm, daemon=True).start()

    def _switch_to_friend(self, friend: dict) -> None:
        self._chat_friend = friend
        nick = friend.get('friend_nickname', '?')
        fid = friend.get('friend_uid')
        set_dm_chat_target({'type': 'friend', 'friend_uid': fid, 'friend_nickname': nick})
        set_active_dm_chat(fid)
        if fid is not None:
            clear_unread_dm_count(fid)

        is_online = fid in get_online_friend_ids()
        bui.buttonwidget(edit=self._send_btn, color=(1, 1, 1) if is_online else (0.4, 0.4, 0.4))
        self._update_replay_btn()
        self._update_chat_status()
        bui.textwidget(edit=self._chat_title_widget, text=nick)
        self._build_chat_tab()

        self._msg_load_generation += 1
        self._reset_chat_column()
        self._hide_empty_state()

        if fid is not None:
            msgs = get_conversation_msgs(fid)[-_MAX_CHAT_MESSAGES:]
            self._load_messages_batch(msgs, self._msg_load_generation)
        else:
            self._finish_message_load()

        def _cancel_load_popup() -> None:
            if self._closed:
                return
            self._msg_select_seq += 1
        babase.apptimer(0.05, _cancel_load_popup)

        ensure_global_session().remove_listener(self._on_realtime_message)
        if fid is not None:
            ensure_friends_session().add_dm_listener(fid, self._on_dm_message)

    def _switch_to_global(self) -> None:
        set_dm_chat_target({'type': 'global'})
        set_active_dm_chat(None)
        clear_global_unread()
        if self._chat_friend is not None:
            fid = self._chat_friend.get('friend_uid')
            if fid is not None:
                ensure_friends_session().remove_dm_listener(fid, self._on_dm_message)
            self._chat_friend = None

        bui.buttonwidget(edit=self._send_btn, color=(1, 1, 1))
        self._update_replay_btn()
        if not is_locally_banned():
            refresh_local_ban_from_server()
        self._update_chat_status()
        bui.textwidget(edit=self._chat_title_widget, text=get_lang_text('DM.globalChat'))
        self._destroy_chat_tab()

        self._msg_load_generation += 1
        self._reset_chat_column()
        self._hide_empty_state()
        self._apply_global_mute_ui()

        session = ensure_global_session()
        session.add_listener(self._on_realtime_message)
        msgs = session.get_cache()[-_MAX_CHAT_MESSAGES:]
        self._load_messages_batch(msgs, self._msg_load_generation)

        def _cancel_load_popup() -> None:
            if self._closed:
                return
            self._msg_select_seq += 1
        babase.apptimer(0.05, _cancel_load_popup)

    def _build_chat_tab(self) -> None:
        from bauiv1lib.tabs import TabRow

        self._destroy_chat_tab()
        self._chat_tab_row = TabRow(
            self._root_widget,
            [(_ChatTab.GLOBAL, bui.Lstr(value=get_lang_text('DM.globalChat')))],
            idprefix='dm_chat',
            size=(95, 36),
            pos=(268, self._height - 72),
            on_select_call=bui.WeakCallPartial(self._on_chat_tab),
        )
        tab_w = 95.0
        for tab in self._chat_tab_row.tabs.values():
            tab_w = tab.size[0]
            bui.buttonwidget(edit=tab.button, size=(tab.size[0], 40))
        self._chat_tab_row.update_appearance(_ChatTab.GLOBAL)
        self._update_chat_tab_colors()
        self._build_global_badge(268 + tab_w, self._height - 32)

    def _build_global_badge(self, cx: float, cy: float) -> None:
        badge_size = 22
        self._global_badge_img = bui.imagewidget(
            parent=self._root_widget,
            position=(cx - badge_size // 2, cy - badge_size // 2),
            size=(badge_size, badge_size),
            texture=bui.gettexture('circle'),
            color=(0.62, 0.3, 0.95),
            opacity=0.0,
        )
        self._global_badge_num = bui.textwidget(
            parent=self._root_widget,
            position=(cx, cy),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text='',
            scale=0.55,
            color=(1.0, 1.0, 1.0),
        )
        self._update_global_badge()

    def _update_global_badge(self) -> None:
        if not bui.in_logic_thread():
            babase.pushcall(self._update_global_badge, from_other_thread=True)
            return
        img = getattr(self, '_global_badge_img', None)
        num = getattr(self, '_global_badge_num', None)
        if not (
            self._root_widget.exists()
            and img is not None
            and img.exists()
            and num is not None
            and num.exists()
        ):
            return
        count = get_global_unread_count()
        visible = count > 0
        bui.imagewidget(edit=img, opacity=1.0 if visible else 0.0)
        bui.textwidget(
            edit=num,
            text=(str(count) if count < 100 else '99+') if visible else '',
        )

    def _destroy_global_badge(self) -> None:
        for attr in ('_global_badge_img', '_global_badge_num'):
            widget = getattr(self, attr, None)
            if widget is not None:
                try:
                    if widget.exists():
                        widget.delete()
                except Exception:
                    pass
                setattr(self, attr, None)

    def _destroy_chat_tab(self) -> None:
        row = getattr(self, '_chat_tab_row', None)
        if row is not None:
            for tab in row.tabs.values():
                try:
                    if tab.button.exists():
                        tab.button.delete()
                except Exception:
                    pass
        self._chat_tab_row = None
        self._destroy_global_badge()

    def _on_chat_tab(self, tab_id: _ChatTab) -> None:
        if tab_id == _ChatTab.GLOBAL:
            self._switch_to_global()

    def _update_chat_tab_colors(self) -> None:
        row = self._chat_tab_row
        if row is None:
            return
        button = _theme.get_color('COLOR_BUTTON')
        primary = _theme.get_color('COLOR_PRIMARY')
        for tab in row.tabs.values():
            bui.buttonwidget(edit=tab.button, color=button, textcolor=primary)

    def _on_server_invite(self, invite: dict) -> None:
        pass

    def _add_invite_widget(self, sender_nick: str, server_name: str,
                           server_ip: str, server_port: str,
                           is_mine: bool = False,
                           scroll_to: bool = True) -> None:
        self._hide_empty_state()
        cw, ch = 240, 90
        nick_color = (1.0, 1.0, 1.0) if is_mine else (0.85, 0.85, 0.85)

        row = bui.containerwidget(
            parent=self._chat_column,
            size=(500, ch + 25),
            background=False,
        )

        bui.textwidget(
            parent=row,
            position=(158, ch + 13),
            size=(0, 0),
            h_align='left', v_align='center',
            text=f'{sender_nick}:',
            scale=0.6,
            color=nick_color,
            maxwidth=200,
        )

        cnt = bui.containerwidget(
            parent=row,
            position=(158, 4),
            size=(cw, ch),
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 16),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Invite.serverInvite'),
            scale=0.55,
            color=(0.6, 0.6, 0.6),
            maxwidth=cw - 10,
        )
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 38),
            size=(0, 0),
            h_align='center', v_align='center',
            text=server_name,
            scale=0.72,
            color=(1.0, 1.0, 1.0),
            maxwidth=cw - 10,
        )
        bui.buttonwidget(
            parent=cnt,
            position=(cw * 0.5 - 45, 6),
            size=(90, 26),
            label=get_lang_text('Invite.join'),
            button_type='square',
            color=(0.2, 0.55, 0.2),
            textcolor=(0.5, 1.0, 0.5),
            text_scale=0.75,
            enable_sound=True,
            on_activate_call=bui.CallPartial(
                _open_invite_queue, server_ip, int(server_port)
            ),
        )

        self._chat_texts.append(row)
        if len(self._chat_texts) > _MAX_CHAT_MESSAGES:
            self._chat_texts.pop(0).delete()
        if scroll_to:
            bui.containerwidget(edit=self._chat_column, visible_child=row)

    def _on_dm_delivered(self, delivery: dict) -> None:
        if not self._root_widget.exists():
            return
        status = delivery.get('status')
        message_id = delivery.get('messageId')
        if status == 'delivered' and message_id in self._pending_dm_messages:
            pending = self._pending_dm_messages.pop(message_id)
            try:
                append_dm_message(
                    pending.get('receiver_uid'),
                    pending.get('friend_nickname', '?'),
                    pending.get('sender_uid'),
                    pending.get('nickname', '?'),
                    pending.get('content', ''),
                )
            except Exception:
                pass
            self._add_chat_message({
                'name': pending.get('name', '?'),
                'nickname': pending.get('nickname', '?'),
                'content': pending.get('content', ''),
                'sender_uid': pending.get('sender_uid'),
            })
        elif status == 'failed':
            self._pending_dm_messages.pop(message_id, None)
            reason = delivery.get('reason', '')
            if reason == 'rate_limited':
                bui.screenmessage(get_lang_text('Chat.rateLimited').format(seconds=delivery.get('retryAfter', 10)), color=(1, 0.5, 0.0))
                bui.getsound('error').play()
            elif reason not in ('MUTED', 'BANNED'):
                bui.screenmessage(get_lang_text('GlobalChat.loadError'), color=(1, 0.3, 0.3))
                bui.getsound('error').play()

    def _on_dm_message(self, msg: dict) -> None:
        raw_nick = (msg.get('senderNickname') or '').strip()
        display_name = raw_nick if raw_nick not in ('', '?') else (msg.get('senderName') or '?')
        if is_invite_blocked(display_name):
            return
        bui.getsound('tap').play()
        if self._root_widget.exists():
            self._add_chat_message({
                'name': display_name,
                'nickname': display_name,
                'content': msg.get('content', ''),
                'sender_uid': msg.get('senderUid'),
            })

    def _open_add_friend(self) -> None:
        AddFriendPopup(on_done=self._load_friends)

    def _open_pending(self, initial_tab: str = 'received') -> None:
        PendingRequestsPopup(on_done=self._load_friends, initial_tab=initial_tab)

    def _open_friend_menu(self, friend: dict) -> None:
        FriendMenuPopup(
            friend=friend,
            on_done=self._load_friends,
        )

    def _fetch_initial_pending(self) -> None:
        body, status = api('friends_pending')
        count = len(body) if status == 200 and isinstance(body, list) else 0
        set_pending_request_count(count)
        babase.pushcall(self._update_pending_badge, from_other_thread=True)

    def _update_pending_badge(self) -> None:
        if not (self._root_widget.exists() and hasattr(self, '_pending_badge_img')):
            return
        count = get_pending_request_count()
        visible = count > 0
        bui.imagewidget(edit=self._pending_badge_img, opacity=1.0 if visible else 0.0)
        bui.textwidget(edit=self._pending_badge_num, text=str(count) if visible else '')

    def _update_unread_badges(self) -> None:
        if not self._root_widget.exists():
            return
        self._rebuild_friends()

    def _on_online_status_change(self) -> None:
        if not (self._root_widget.exists() and hasattr(self, '_friends_scroll')):
            return
        self._rebuild_friends()
        if self._chat_friend is not None and hasattr(self, '_send_btn'):
            fid = self._chat_friend.get('friend_uid')
            is_online = fid in get_online_friend_ids()
            bui.buttonwidget(edit=self._send_btn, color=(1, 1, 1) if is_online else (0.4, 0.4, 0.4))
        self._update_replay_btn()

    def _open_admin_users(self, on_close: Optional[Callable[[], None]] = None) -> None:
        AdminUsersWindow(on_close=on_close)

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            DMWindow._open_windows.remove(self)
        except ValueError:
            pass
        if get_save_chat_text():
            if hasattr(self, '_chat_input') and self._chat_input.exists():
                text = bui.textwidget(query=self._chat_input) or ''
                try:
                    set_saved_chat_text('dm', text)
                except Exception:
                    pass
        set_active_dm_window_ref(None)
        set_dm_window_open(False)
        set_active_dm_chat(None)
        self._remove_all_listeners()
        self._friends.clear()
        self._friend_rows.clear()
        self._chat_texts.clear()
        self._chat_color_meta.clear()
        self._pending_dm_messages.clear()
        self._chat_friend = None
        if self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
