# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import math
from functools import partial
import socket
import threading
from threading import Thread
import time
from typing import (
    Any, Sequence
)

import babase
import bascenev1 as bs
import bauiv1 as bui
from bauiv1lib.confirm import ConfirmWindow
from bauiv1lib.popup import PopupMenuWindow, PopupWindow
import bauiv1lib.party as _original_party

try:
    import bacommon.hostui as _hostui
    import bacommon.docui.routes.classichost as _hroutes
    from bacommon.hostui import HOST_UI_MIN_BUILD
    from bacommon.langstr import LangStrSpecValue
    from bauiv1lib.hostdocui import show_host_docui_window
except Exception:
    _hostui = None
    _hroutes = None
    HOST_UI_MIN_BUILD = 1 << 30
    LangStrSpecValue = None
    show_host_docui_window = None

from . import _assets
from ._constants import (
    special_char,
    V2_LOGO, CFG_NAME_COLOR_BACKGROUND, CFG_NAME_PING_MSG_FORMAT,
    CFG_NAME_DM_MSG_FORMAT, DM_MSG_FORMAT_DEFAULT,
    CFG_NAME_PING_ALL_COMMAND, PING_ALL_COMMAND_DEFAULT,
    CFG_NAME_AUTO_REPLAY_ENABLED, CFG_NAME_CHAT_COLOR_INTENSITY,
    CFG_NAME_CHAT_VIEWER_TYPE, CFG_NAME_CHAT_VIEWER_SHOW_CID,
    CFG_NAME_ROSTER_HIDDEN, CFG_NAME_TRANSLATE_SOURCE_TEXT_FIELD,
    CFG_NAME_TRANSLATE_DESTINATION_TEXT_FIELD, CFG_NAME_TRANSLATE_SOURCE_OTHER,
    CFG_NAME_TRANSLATE_DESTINATION_OTHER,
    CFG_NAME_TRANSLATE_PREFERRED_MACHINE, CFG_NAME_SERVER_MANAGER_ENABLED,
    CFG_NAME_MAX_VISIBLE_CHAT_MESSAGES, CFG_NAME_USE_AUTORESPONDER,
    CFG_NAME_ROSTER_ACCOUNT_BUTTON,
    CFG_NAME_SHOW_PING_BUTTON, CFG_NAME_SHOW_IP_BUTTON,
    CFG_NAME_SHOW_CHAT_VIEW_BUTTON, CFG_NAME_SHOW_PROFILE_BUTTON,
    CFG_NAME_SHOW_GATHER_BUTTON,
    CFG_NAME_SHOW_SEARCH_BUTTON, CFG_NAME_SHOW_CHATS_BUTTON,
    CFG_NAME_SHOW_FRIENDS_BUTTON, CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON,
    CFG_NAME_SHOW_CAMERA_BUTTON,
    CFG_NAME_SHOW_TRANSLATE_BUTTON, CFG_NAME_SHOW_NAV_MESSAGES,
    CHAT_VIEW_TYPE_PROFILE, CHAT_VIEW_TYPE_ACCOUNT,
    CHAT_VIEW_TYPE_MULTI, LUX_WEB_URL,
)
from ._chatcolors import (
    ChatColorTracker, DEFAULT_CHAT_COLOR, resolve_chat_color,
)
from ._notifications import notify_party_chat
from ._misc import (
    get_active_party_window, set_active_party_window,
    clear_active_party_window,
)
from ._info import (
    load_blacklist, is_blocked, set_blocked, load_playerinfo,
    get_all_players, _normalize_identifier, _loose_identifier,
    _roster_name_candidates,
    aliases_from_roster_entry,
    _format_sender_global, _format_sender, _fmt_nickname,
    _normalize_account_name, _SPECIAL_CHARS, _is_sender_blocked_global,
    _is_sender_filtered, _aliases_from_text, _resolve_sender_aliases,
    _get_entry_category_for_entry, find_friend_entry_by_name,
    _get_playerinfo_match,
)
from ._misc import (
    log_uiscale, _uiscale_subscribe, _uiscale_unsubscribe,
)
from ._storage import (
    lparty_config, load_lparty_config,
    save_lparty_config, load_friends, add_friend,
    remove_friend, get_lang_text,
    load_cached_v2_index,
    get_save_chat_text, get_saved_chat_text,
    set_saved_chat_text, clear_saved_chat_text,
)
from ._misc import (
    TIP, _get_popup_window_scale, _creat_Lstr_list, load_quick_responds,
    save_quick_responds, account_name_depiction, short_account_name,
    ThemedPopupMenu as _ThemedPopupMenu, right_arrow_button, selectable_chat_text,
)
from ._theme import (
    ReactiveTheme, ReactiveLanguage, _global_language,
    _global_theme, _global_visibility,
)
from ._network import (
    set_server_online, is_server_online,
    get_online_friend_ids, add_online_status_listener, remove_online_status_listener,
    add_unread_dm_listener, remove_unread_dm_listener,
    add_global_unread_listener, remove_global_unread_listener,
    get_global_unread_count,
    add_friend_list_change_listener, remove_friend_list_change_listener,
    get_all_unread_dm_counts, get_active_dm_window,
    get_session, set_dm_chat_target,
    is_logged_in, api, translate_widget_text,
    ensure_online_presence, ensure_friends_session,
    append_invite_message, append_dm_message,
    get_cached_friends, log_active_accounts,
    get_friend_icon_data,
    _start_health_check_loop,
    register_shutdown_disconnect,
)
from ._camera import (
    CameraOverlay, CameraPositionsWindow, TintWindow, _load_camera_positions,
)
from ._dm import DMWindow
from ._wordsensoring import (
    is_enabled as is_word_censor_enabled,
    set_enabled as set_word_censor_enabled,
    censor_text as word_censor_text,
)
from ._profile import ProfileSearch
from ._accounts import AccountWindow
from ._gather import GatherModified
from ._misc import MuteUsersWindow, ReplayNameSavingPopup, CreditsWindow
from ._roles import is_staff_role
from ._players import PlayerInfoPopup, RecentPlayersWindow
from ._finder import FinderPopup
from ._monitor import has_server_chat_log, get_current_server_name
from ._settings import SettingsWindow, TranslationSettings
from ._replays import AutoReplaysWindow
from ._sort import SortMessagesList
from ._autoresponder import AutoResponderWindow, _init_ar_defaults
from ._changelog import ChangelogWindow
from ._servermanager import ServerManagerWindow


_chat_color_tracker = ChatColorTracker()

# Special accounts always shown in a vivid yellow (name in the roster).
_SPECIAL_YELLOW = (1.0, 0.85, 0.1)
_SPECIAL_YELLOW_NAMES = frozenset({'less'})


def _sender_chat_color(sender: str | None) -> tuple[float, float, float]:
    if not sender:
        return DEFAULT_CHAT_COLOR
    intensity = lparty_config.get(CFG_NAME_CHAT_COLOR_INTENSITY, 'strong')
    return resolve_chat_color(_chat_color_tracker, sender, str(intensity))


def _strip_logo_chars(text: str) -> str:
    return ''.join(ch for ch in text if not ('\ue000' <= ch <= '\uf8ff')).strip()


def _split_icons(name: str) -> tuple[list[str], str]:
    """Split a name into its PUA icon chars and the plain text."""
    icons = [ch for ch in name or '' if '\ue000' <= ch <= '\uf8ff']
    text = ''.join(ch for ch in name or '' if not ('\ue000' <= ch <= '\uf8ff'))
    return icons, text


_CHAT_ICON_SIZE = 13.0


def _chat_row_metrics(spec: dict | None) -> tuple[float, float]:
    """Return (icon_size, text_offset) for a chat row with the given icon."""
    if not spec:
        return 0.0, 0.0
    return _CHAT_ICON_SIZE, 20.0


def _chat_icon_position(row_width: float, row_height: float) -> tuple[float, float]:
    """Return the tuned icon position for a chat row."""
    x = (
        row_width - 258.0
        if bui.app.ui_v1.uiscale is bui.UIScale.SMALL
        else row_width - 211.0
    )
    y = 2.1 if bui.app.ui_v1.uiscale is bui.UIScale.SMALL else 2.0
    return (x, y)


def _create_chat_icon_widget(
    parent: bui.Widget,
    position: tuple[float, float],
    spec: dict,
) -> bui.Widget:
    """Create a chat row icon widget for the given spec."""
    kwargs: dict[str, object] = dict(
        parent=parent,
        position=position,
        size=(_CHAT_ICON_SIZE, _CHAT_ICON_SIZE),
    )
    char_key = spec.get('char_key')
    if char_key:
        kwargs.update(
            texture=bui.gettexture(f'{char_key}Icon'),
            tint_texture=bui.gettexture(f'{char_key}IconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=spec.get('color', (1, 1, 1)),
            tint2_color=spec.get('highlight', (1, 1, 1)),
        )
    else:
        kwargs['texture'] = bui.gettexture(spec.get('texture'))
    return bui.imagewidget(**kwargs)


def _edit_chat_icon_widget(widget: bui.Widget, spec: dict) -> None:
    """Apply an icon spec to an existing image widget."""
    char_key = spec.get('char_key')
    if char_key:
        bui.imagewidget(
            edit=widget,
            texture=bui.gettexture(f'{char_key}Icon'),
            tint_texture=bui.gettexture(f'{char_key}IconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=spec.get('color', (1, 1, 1)),
            tint2_color=spec.get('highlight', (1, 1, 1)),
        )
    else:
        bui.imagewidget(edit=widget, texture=bui.gettexture(spec.get('texture')))


def _ping_and_log() -> None:
    import threading

    def _run(attempt: int = 1) -> None:
        online = False
        try:
            _, status = api('health')
            online = status == 200
        except Exception:
            pass

        set_server_online(online)
        if getattr(babase.app, '_party_startup_welcome_done', False):
            return
        if online:
            setattr(babase.app, '_party_startup_welcome_done', True)
            babase.pushcall(log_active_accounts, from_other_thread=True)
        elif attempt < 5:
            threading.Timer(
                2.0 * attempt,
                lambda: _run(attempt + 1),
            ).start()

    threading.Thread(target=_run, daemon=True).start()


babase.apptimer(1.5, _ping_and_log)
babase.apptimer(6.0, _start_health_check_loop)

_hud_chat_snapshot: list[str] = []
_hud_chat_timer: Any = None


def _new_chat_messages(previous: list[str], current: list[str]) -> list[str]:
    if not current or current == previous:
        return []
    max_overlap = min(len(previous), len(current))
    for overlap in range(max_overlap, -1, -1):
        if overlap == 0 or previous[-overlap:] == current[:overlap]:
            return current[overlap:]
    return []


def _get_local_aliases() -> set[str]:
    aliases: set[str] = set()
    try:
        plus = babase.app.plus
        if plus is not None:
            raw = plus.get_v1_account_display_string()
            if raw:
                aliases.update(_aliases_from_text(raw))
    except Exception:
        pass

    local_entry: dict[str, Any] | None = None
    for entry in bs.get_game_roster() or []:
        if entry.get('client_id') == -1:
            local_entry = entry
            break

    if local_entry is None:
        try:
            plus = babase.app.plus
            if plus is not None:
                raw = plus.get_v1_account_display_string()
                if raw:
                    norm = _normalize_identifier(raw)
                    for entry in bs.get_game_roster() or []:
                        if _normalize_identifier(entry.get('display_string', '')) == norm:
                            local_entry = entry
                            break
        except Exception:
            pass

    if local_entry is not None:
        aliases.update(aliases_from_roster_entry(local_entry))

    return aliases


def _hud_chat_tick() -> None:
    global _hud_chat_snapshot

    pw = get_active_party_window()
    window_open = False
    if pw is not None:
        try:
            window_open = pw._root_widget.exists() and not pw._root_widget.transitioning_out
        except Exception:
            window_open = False

    try:
        current = list(bs.get_chat_messages())
    except Exception:
        return

    if window_open:
        _hud_chat_snapshot = current
        return

    new_msgs = _new_chat_messages(_hud_chat_snapshot, current)
    _hud_chat_snapshot = current

    if bui.app.config.get(_CFG_CHAT_MUTED, False):
        return

    server_info = bs.get_connection_to_host_info_2()
    roster = bs.get_game_roster() or []
    local_aliases = _get_local_aliases()
    for msg in new_msgs:
        if ': ' not in msg:
            continue
        sender, _, body = msg.partition(': ')
        if _aliases_from_text(sender) & local_aliases:
            continue
        if _is_sender_blocked_global(sender, roster):
            continue
        if _is_sender_filtered(sender, roster, server_info):
            continue

        color = _sender_chat_color(sender)

        display_sender = _format_sender_global(sender)
        sender_account_id = None
        for entry in bs.get_game_roster() or []:
            entry_aliases = aliases_from_roster_entry(entry)
            if _normalize_identifier(sender) in entry_aliases:
                sender_account_id = entry.get('account_id')
                break
        notify_party_chat(display_sender, body, color=color, sender_uid=sender_account_id)


def _start_hud_chat_monitor() -> None:
    global _hud_chat_timer
    if _hud_chat_timer is not None:
        return
    _hud_chat_timer = babase.AppTimer(0.1, babase.CallStrict(_hud_chat_tick), repeat=True)


def _install_chat_screenmessage_interceptor() -> None:
    import logging

    try:
        orig = babase.screenmessage

        def _interceptor(msg: str, *args, **kwargs) -> None:
            if not isinstance(msg, str):
                text = msg.evaluate() if hasattr(msg, 'evaluate') else str(msg)
            else:
                text = msg
            if not args and 'color' not in kwargs and ': ' in text:
                return

            orig(msg, *args, **kwargs)

        babase.screenmessage = _interceptor
        if babase.screenmessage is _interceptor:
            logging.info('[LParty] babase.screenmessage interceptor installed OK')
        else:
            logging.warning('[LParty] babase.screenmessage interceptor NOT installed (read-only?)')
    except Exception as e:
        logging.warning(f'[LParty] babase.screenmessage patch failed: {e}')

    # Also patch bui.screenmessage — the engine may use this path
    try:
        orig_bui = bui.screenmessage

        def _bui_interceptor(msg, *args, **kwargs) -> None:
            if not args and 'color' not in kwargs:
                msg_str = msg.evaluate() if hasattr(msg, 'evaluate') else str(msg)
                if ': ' in msg_str:
                    return

            orig_bui(msg, *args, **kwargs)

        bui.screenmessage = _bui_interceptor
        if bui.screenmessage is _bui_interceptor:
            logging.info('[LParty] bui.screenmessage interceptor installed OK')
        else:
            logging.warning('[LParty] bui.screenmessage interceptor NOT installed (read-only?)')
    except Exception as e:
        logging.warning(f'[LParty] bui.screenmessage patch failed: {e}')


def _ping_color(ms: float) -> tuple[float, float, float]:
    if ms < 100:
        return (0.0, 1.0, 0.0)
    if ms < 900:
        return (1.0, 1.0, 0.0)
    return (1.0, 0.0, 0.0)


def _apply_host_page_theme(window: Any) -> None:
    try:
        root = window.get_root_widget()
        if root is not None and root.exists():
            bui.containerwidget(
                edit=root,
                color=_global_theme.get_color('COLOR_BACKGROUND'),
            )
        title = getattr(window, '_title', None)
        if title is not None and title.exists():
            bui.textwidget(
                edit=title,
                color=_global_theme.get_color('COLOR_PRIMARY'),
            )
        back = getattr(window, '_back_button', None)
        if back is not None and back.exists():
            bui.buttonwidget(
                edit=back,
                color=_global_theme.get_color('COLOR_BUTTON'),
            )
    except Exception:
        pass


CFG_NAME_ROSTER_HIDDEN = 'lparty.roster_hidden'
_CFG_CHAT_MUTED = 'lparty.chat_muted'


def _ping_all_unavailable() -> None:
    bui.screenmessage(
        get_lang_text('Ping.allUnavailable'), color=(1.0, 0.6, 0.0)
    )
    bui.getsound('error').play()


def _is_ping_value(value: object) -> bool:
    text = str(value).strip().lower().replace('ms', '').strip()
    return bool(text) and text.isdigit()


def _split_ping_entries(entries: list[str]) -> list[str]:
    chunks: list[str] = []
    current = ''
    for entry in entries:
        candidate = entry if not current else f'{current}, {entry}'
        if len(candidate) <= 64:
            current = candidate
            continue
        if current:
            chunks.append(current)
        while len(entry) > 64:
            chunks.append(entry[:63] + '-')
            entry = entry[63:]
        current = entry
    if current:
        chunks.append(current)
    return chunks


def _ping_all_not_in_server() -> None:
    bui.screenmessage(
        get_lang_text('Ping.notInServer'), color=(1.0, 1.0, 1.0)
    )
    bui.getsound('error').play()


def _ping_all_empty_server() -> None:
    bui.screenmessage(
        get_lang_text('Ping.emptyServer'), color=(1.0, 1.0, 1.0)
    )
    bui.getsound('error').play()


def _ping_all_page(command: str, response: object) -> None:
    """Send everyone's ping to chat (stats page callback)."""
    if not (bs.get_game_roster() or []):
        _ping_all_not_in_server()
        return
    if response is None:
        _ping_all_unavailable()
        return
    from . import _stats

    try:
        columns, players = _stats.parse_stats_table(response)
    except Exception:
        columns, players = [], []
    if not columns or not players:
        _ping_all_empty_server()
        return
    ping_col: str | None = None
    for column in columns[1:]:
        lower = column.lower()
        if 'ping' in lower or 'ms' in lower:
            ping_col = column
            break
    if ping_col is None:
        for column in reversed(columns[1:]):
            values = [
                player.get(column)
                for player in players
                if player.get(column) not in (None, '-')
            ]
            if values and all(_is_ping_value(v) for v in values):
                ping_col = column
                break
    if ping_col is None:
        _ping_all_unavailable()
        return
    entries: list[str] = []
    for player in players:
        ping = player.get(ping_col)
        if ping is None:
            continue
        digits = ''.join(ch for ch in str(ping) if ch.isdigit())
        if not digits:
            continue
        name: object = None
        if len(columns) > 1:
            account = player.get(columns[-1])
            if (
                isinstance(account, str)
                and account
                and not account.replace(' ', '').isdigit()
            ):
                name = account
        if not name:
            name = player.get(columns[0])
        if not isinstance(name, str) or not name.strip():
            continue
        clean = name.strip()
        if V2_LOGO not in clean:
            clean = f'{V2_LOGO}{clean}'
        entries.append(f'{clean}: {digits}ms')
    if not entries:
        _ping_all_unavailable()
        return
    bs.chatmessage(command)
    for chunk in _split_ping_entries(entries):
        bs.chatmessage(chunk)


class LessPartyWindow(bui.Window):

    def __init__(self, origin: Sequence[float] = (0, 0)) -> None:
        log_uiscale('party_window_open')
        self._roster_show_account: bool = False
        self._chat_raw_msgs: list[str] = []
        self._chat_senders: list[str | None] = []
        self._in_game: bool = False
        self._roster_hidden: bool = False
        self._last_recorded_server: str = ''

        self._uiopenstate = bui.UIOpenState('classicparty')
        self._r = 'partyWindow'
        self._popup_type: str | None = None
        self._popup_party_member_client_id: int | None = None
        self._popup_party_member_is_host: bool | None = None
        self._popup_kick_request: Any | None = None
        self._server_manager_window: ServerManagerWindow | None = None
        assert bui.app.classic is not None
        uiscale = bui.app.ui_v1.uiscale
        self._width = 550 if uiscale is bui.UIScale.SMALL else 500
        self._height = (
            365
            if uiscale is bui.UIScale.SMALL
            else 480 if uiscale is bui.UIScale.MEDIUM else 630
        )
        self._idprefix = bui.app.ui_v1.new_id_prefix('party')
        self._display_old_msgs = True

        self._roster_snapshot: list[dict[str, Any]] = []
        self._roster_signature: tuple[Any, ...] = ()
        self._roster_index: dict[str, int] = {}
        self._roster_aliases: dict[int, set[str]] = {}
        self._roster_category: dict[int, int] = {}
        self._roster_display_name: dict[int, str] = {}
        self._friend_names_cache: set[str] | None = None
        self._all_players_cache: dict[str, dict[str, Any]] | None = None
        self._local_aliases_cache: set[str] | None = None
        self._hidden_senders_cache: set[str] | None = None
        self._sender_aliases_cache: dict[str, set[str]] = {}
        self._sender_match_cache: dict[str, dict[str, Any] | None] = {}
        self._dm_friend_uids: set[str] = set()
        self._dm_friend_names: set[str] = set()
        self._dm_friend_name_uids: dict[str, str] = {}
        self._dm_friends_ready: bool = False
        self._v2_index_cache: dict[str, str] | None = None
        self._old_msg_load_timer: bui.AppTimer | None = None
        self._old_msg_load_queue: list[str] = []
        self._old_msg_load_index: int = 0
        self._old_msg_load_generation: int = 0
        self._friend_names_cache_id: int | None = None
        self._data_preloaded: bool = False
        self._pending_first_update: bool = True
        self._roster_layout_dirty: bool = True

        _theme_obj = _global_theme
        load_lparty_config()
        _init_ar_defaults()
        self._update_available = False
        self._start_update_check()
        _theme_obj.refresh_from_config()
        self.bg_color = _theme_obj.get_color('COLOR_SECONDARY')
        self.title_color = _theme_obj.get_color('COLOR_PRIMARY')
        self.subtitle_color = _theme_obj.get_color('COLOR_SECONDARY')
        self.text_color = _theme_obj.get_color('COLOR_TERTIARY')
        self.background_color = _theme_obj.get_color('COLOR_BACKGROUND')
        self.button_color = _theme_obj.get_color('COLOR_BUTTON')

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                transition='in_scale',
                color=self.background_color,
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self.close_with_sound,
                scale_origin_stack_offset=origin,
                scale=(
                    1.8
                    if uiscale is bui.UIScale.SMALL
                    else 1.3 if uiscale is bui.UIScale.MEDIUM else 0.9
                ),
                stack_offset=(
                    (200, -10)
                    if uiscale is bui.UIScale.SMALL
                    else (
                        (260, 0) if uiscale is bui.UIScale.MEDIUM else (370, 60)
                    )
                ),
                darken_behind=True,
            ),
            prevent_main_window_auto_recreate=False,
        )

        self._close_button: bui.Widget | None = None
        self._menu_button: bui.Widget | None = None
        bui.containerwidget(
            edit=self._root_widget, on_cancel_call=self.close_with_sound
        )
        self._menu_popup: PopupMenuWindow | None = None
        self._menu_flash_timer: bui.AppTimer | None = None
        self._menu_flashing: bool = False

        self._title_text = bui.textwidget(
            parent=self._root_widget,
            scale=0.9,
            color=self.title_color,
            text='',
            size=(0, 0),
            position=(self._width * 0.5, self._height - 29),
            maxwidth=self._width * 0.7,
            h_align='center',
            v_align='center',
        )

        self._empty_str = bui.textwidget(
            parent=self._root_widget,
            scale=0.6,
            size=(0, 0),
            shadow=0.3,
            position=(self._width * 0.5, self._height - 57),
            maxwidth=self._width * 0.85,
            h_align='center',
            v_align='center',
        )
        self._empty_str_2 = bui.textwidget(
            parent=self._root_widget,
            scale=0.5,
            size=(0, 0),
            color=self.text_color,
            shadow=0.1,
            position=(self._width * 0.5, self._height - 75),
            maxwidth=self._width * 0.85,
            h_align='center',
            v_align='center',
        )

        self._scroll_width = self._width - 60
        self._scrollwidget = bui.scrollwidget(
            parent=self._root_widget,
            id=f'{self._idprefix}|scroll',
            size=(self._scroll_width, self._height - 200),
            position=(30, 80),
            color=_theme_obj.get_color('COLOR_ACCENT'),
            border_opacity=0.6,
        )
        self._columnwidget = bui.columnwidget(
            parent=self._scrollwidget,
            id=f'{self._idprefix}|column',
            border=2,
            left_border=-200,
            margin=0,
        )

        self._muted_text = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height * 0.5),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=bui.Lstr(resource='chatMutedText'),
        )
        self._chat_texts: list[bui.Widget] = []
        self._chat_rows: list[bui.Widget] = []
        self._chat_icons: dict[int, bui.Widget] = {}

        self._text_field = txt = bui.textwidget(
            parent=self._root_widget,
            id=f'{self._idprefix}|messagetext',
            editable=True,
            size=(600, 40),
            position=(44, 39),
            text='',
            maxwidth=600,
            shadow=0.3,
            flatness=1.0,
            description=bui.Lstr(resource=f'{self._r}.chatMessageText'),
            autoselect=True,
            v_align='center',
            corner_scale=0.7,
        )

        bui.widget(
            edit=self._scrollwidget,
            autoselect=True,
            down_widget=self._text_field,
        )
        bui.widget(
            edit=self._columnwidget,
            autoselect=True,
            down_widget=self._text_field,
        )
        bui.containerwidget(edit=self._root_widget, selected_child=txt)

        self._send_button = right_arrow_button(
            parent=self._root_widget,
            position=(
                self._width - 65,
                29 if uiscale is bui.UIScale.SMALL else 29,
            ),
            on_activate_call=self._send_chat_message,
        )

        bui.textwidget(edit=txt, on_submit_call=self._send_button.activate)
        bui.widget(edit=txt, down_widget=self._send_button)
        self._name_widgets: list[bui.Widget] = []
        self._roster: list[dict[str, Any]] | None = None
        self._ping_button: bui.Widget | None = None
        self._icon_button: bui.Widget | None = None
        self._gather_button: bui.Widget | None = None
        self._ip_button: bui.Widget | None = None
        self._profile_button: bui.Widget | None = None
        self._server_manager_btn: bui.Widget | None = None
        self._center_icons: dict[str, bui.Widget] = {}
        self._profile_icon_tex: str = 'achievementSharingIsCaring'
        self._own_roster_btn: bui.Widget | None = None
        self._own_roster_bg: bui.Widget | None = None
        self._own_roster_name: bui.Widget | None = None
        self._own_roster_icon: bui.Widget | None = None
        self._own_roster_client: int | None = None
        self._own_roster_is_host: bool = False
        self._own_roster_idx: int = -1
        self._special_roster_btns: dict[int, bui.Widget] = {}
        self._special_roster_bgs: dict[int, bui.Widget] = {}
        self._special_roster_names: dict[int, bui.Widget] = {}
        self._special_roster_icons: dict[int, bui.Widget] = {}
        self._special_roster_meta: dict[int, tuple] = {}
        self._ping_ms: float = 0.0
        self._ping_running: bool = False
        self._window_open: bool = True

        # Restore roster hidden state
        server_info = bs.get_connection_to_host_info_2()
        if server_info and server_info.address:
            key = f'{server_info.address}:{server_info.port}'
            self._last_recorded_server = key
            cfg = bui.app.config.get(CFG_NAME_ROSTER_HIDDEN, {})
            self._roster_hidden = (
                cfg.get('hidden', False) if cfg.get('server') == key else False
            )

        self._update_timer = bui.AppTimer(
            1.0, bui.WeakCallStrict(self._update), repeat=True
        )

        self._mention_selector_root: bui.Widget | None = None
        self._mention_selector_buttons: list[bui.Widget] = []
        self._mention_last_text = ''
        self._mention_check_timer = bui.AppTimer(
            0.1, bui.WeakCallStrict(self._check_mention_selector), repeat=True
        )

        # Keep game chat muted so C++ routes messages through our monitor/on_chat_message
        cfg = babase.app.config
        if not cfg.get('Chat Muted', False):
            cfg['Chat Muted'] = True
            cfg.apply_and_commit()

        if bui.app.ui_v1.uiscale is babase.UIScale.SMALL:
            bui.textwidget(edit=self._text_field, size=(615, 60), maxwidth=579, position=(44, 29))
        elif bui.app.ui_v1.uiscale is babase.UIScale.MEDIUM:
            bui.textwidget(edit=self._text_field, size=(545, 60), position=(49, 29))
        else:
            bui.textwidget(edit=self._text_field, size=(545, 60), position=(44, 29))

        if get_save_chat_text():
            saved = get_saved_chat_text('party')
            if saved:
                babase.apptimer(0.2, lambda s=saved: (
                    bui.textwidget(edit=self._text_field, text=s)
                    if self._text_field.exists() else None
                ))

        set_active_party_window(self)

        # Pre-load disk-backed data on a background thread so the window open
        # frame is not blocked by file I/O
        def _preload_data() -> None:
            try:
                load_friends()
                load_blacklist()
                load_playerinfo()
            except Exception:
                pass
            babase.pushcall(self._on_data_preloaded, from_other_thread=True)

        threading.Thread(target=_preload_data, daemon=True).start()

        theme = _global_theme
        language = _global_language
        is_small = bui.app.ui_v1.uiscale is bui.UIScale.SMALL

        bui.textwidget(
            edit=self._title_text,
            color=self.title_color,
            text=language.get_text('PartyWindow.title'),
        )

        bui.textwidget(edit=self._muted_text, color=(0, 0, 0, 0))

        is_muted = babase.app.config.get(_CFG_CHAT_MUTED, False)
        self._lparty_muted_text = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height * 0.5),
            size=(0, 0),
            h_align='center',
            v_align='center',
            color=theme.get_color('COLOR_SECONDARY') if is_muted else (0, 0, 0, 0),
            text=language.get_text('PartyWindow.chatMuted'),
        )
        bui.textwidget(
            edit=self._empty_str,
            color=self.subtitle_color,
            text=language.get_text('PartyWindow.emptyStr'),
        )
        bui.textwidget(
            edit=self._empty_str_2,
            color=self.text_color,
            text=language.get_text('PartyWindow.emptyStr2'),
        )

        if is_small:
            bui.textwidget(edit=self._title_text, scale=0.75,
                           position=(self._width * 0.5, self._height - 11))
            bui.textwidget(edit=self._empty_str,
                           position=(self._width * 0.5, self._height - 35))
            bui.textwidget(edit=self._empty_str_2,
                           position=(self._width * 0.5, self._height - 53))
        else:
            bui.textwidget(edit=self._title_text, scale=1.05,
                           position=(self._width * 0.5, self._height - 24))
            bui.textwidget(edit=self._empty_str,
                           position=(self._width * 0.5, self._height - 52))
            bui.textwidget(edit=self._empty_str_2,
                           position=(self._width * 0.5, self._height - 70))

        assert bui.app.classic is not None
        self.uiscale = bui.app.ui_v1.uiscale

        bui.containerwidget(
            edit=self._root_widget,
            scale=(
                1.8 if self.uiscale is bui.UIScale.SMALL else
                1.3 if self.uiscale is bui.UIScale.MEDIUM else 1.0
            ),
            stack_offset=(
                (0.0, -12.5) if self.uiscale is bui.UIScale.SMALL else
                (210, -7.5) if self.uiscale is bui.UIScale.MEDIUM else
                (295, -10)
            ),
        )

        _uiscale_subscribe(self._on_uiscale_change)

        is_small = self.uiscale is bui.UIScale.SMALL
        is_medium = self.uiscale is bui.UIScale.MEDIUM
        btn_scale = 0.65 if is_small else (0.84 if is_medium else 1.2)
        self._btn_scale = btn_scale
        btn_spacing = 25 if is_small else (32 if is_medium else 45)
        self._btn_spacing = btn_spacing
        btn_x_offset = 8 if is_small else 10
        self._btn_x_offset = btn_x_offset
        0.55 if is_small else (0.6 if is_medium else 0.7)
        icon_btn_size = (30, 30)
        trans_scale = 1.0 if is_small else btn_scale
        trans_x = self._width - btn_x_offset
        trans_y = 33 if is_small else (35 if is_medium else 33)

        button_start_y = self._height // 2 + btn_spacing * 2
        self._button_start_y = button_start_y

        self._close_button = bui.buttonwidget(
            parent=self._root_widget,
            size=(35, 35),
            scale=btn_scale,
            label=special_char(bui.SpecialChar.CLOSE),
            button_type='square',
            color=self.button_color,
            textcolor=(1, 1, 1),
            position=(
                35 if is_small else (31 if is_medium else 35),
                self._height - 30 if is_small else self._height - 47,
            ),
            on_activate_call=self.close_with_sound,
        )
        bui.containerwidget(
            edit=self._root_widget, cancel_button=self._close_button
        )
        bui.widget(
            edit=self._scrollwidget,
            left_widget=self._close_button,
            up_widget=self._close_button,
        )
        bui.widget(edit=self._columnwidget, up_widget=self._close_button)

        self._menu_button = bui.buttonwidget(
            parent=self._root_widget,
            size=(40, 40),
            scale=btn_scale,
            label='',
            texture=bui.gettexture('menuButton'),
            color=(1, 1, 1),
            position=(
                self._width - 34 if is_small else (self._width - 47 if is_medium else self._width - 54),
                self._height - 36 if is_small else self._height - 49,
            ),
            on_activate_call=bui.WeakCallStrict(self._on_menu_button_press),
        )
        bui.widget(edit=self._menu_button, down_widget=self._columnwidget)

        self._server_manager_btn: bui.Widget | None = None
        self._chat_view_button: bui.Widget | None = None

        _is_small = self.uiscale is babase.UIScale.SMALL
        _is_medium = self.uiscale is babase.UIScale.MEDIUM

        _show_search = bool(lparty_config.get(CFG_NAME_SHOW_SEARCH_BUTTON, True))
        _show_chats = bool(lparty_config.get(CFG_NAME_SHOW_CHATS_BUTTON, True))
        _show_friends = bool(lparty_config.get(CFG_NAME_SHOW_FRIENDS_BUTTON, True))
        _show_achievements = bool(lparty_config.get(CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON, True))
        _show_camera = bool(lparty_config.get(CFG_NAME_SHOW_CAMERA_BUTTON, True))
        _show_ping = bool(lparty_config.get(CFG_NAME_SHOW_PING_BUTTON, True))
        _show_ip = bool(lparty_config.get(CFG_NAME_SHOW_IP_BUTTON, True))
        _show_profile = bool(lparty_config.get(CFG_NAME_SHOW_PROFILE_BUTTON, True))
        _show_gather = bool(lparty_config.get(CFG_NAME_SHOW_GATHER_BUTTON, True))
        _show_server_manager = bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_ENABLED, False))

        _visible_right = []
        if _show_search:
            _visible_right.append('search')
        if _show_chats:
            _visible_right.append('chats')
        if _show_friends:
            _visible_right.append('friends')
        if _show_camera:
            _visible_right.append('camera')
        if _show_achievements:
            _visible_right.append('achievements')

        _num_right = len(_visible_right)
        _right_start_y = self._height // 2 + (btn_spacing * (_num_right - 1)) // 2

        self._search = None
        self._chats = None
        self._dm_badge_img = None
        self._dm_badge_num = None
        self._gchat_badge_img = None
        self._gchat_badge_num = None
        self._dm_label = None
        self._friends = None
        self._online_badge_img = None
        self._online_badge_num = None
        self._icons_button = None
        self._chat_view_button = None
        self._camera = None

        if _show_search:
            _idx = _visible_right.index('search')
            _pos_y = _right_start_y - btn_spacing * _idx
            icon_btn_size = (32, 32)
            self._search = bui.buttonwidget(
                parent=self._root_widget,
                size=icon_btn_size,
                scale=btn_scale,
                label='',
                button_type='square',
                color=self.button_color,
                position=(self._width - btn_x_offset, _pos_y),
                on_activate_call=lambda: ProfileSearch(self._root_widget),
            )
            self._center_icon('search', self._search, _assets.gtt('search_ic').get(), _pos_y, width_delta=-2.0)

        if _show_chats:
            _idx = _visible_right.index('chats')
            _pos_y = _right_start_y - btn_spacing * _idx
            icon_btn_size = (32, 32)
            self._chats = bui.buttonwidget(
                parent=self._root_widget,
                size=icon_btn_size,
                scale=btn_scale,
                label='',
                button_type='square',
                color=self.button_color,
                position=(self._width - btn_x_offset, _pos_y),
                on_activate_call=lambda: DMWindow(),
            )
            self._center_icon('chats', self._chats, 'quoteBubble', _pos_y)
            _btn2_x = self._width - btn_x_offset
            _dm_label_x = _btn2_x + icon_btn_size[0] * btn_scale / 2 - 2 + (1 if _is_small else 0) + (1 if _is_medium else 0)
            _dm_label_y = _pos_y + icon_btn_size[1] * btn_scale / 2
            self._dm_label = bui.textwidget(
                parent=self._root_widget,
                position=(_dm_label_x, _dm_label_y),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text='DM',
                scale=0.45 * btn_scale,
                color=(0.0, 0.0, 0.0),
            )
            _btn2_x = self._width - btn_x_offset
            _dm_badge_size = (int(24 * 0.5) + 5) if _is_small else (int(24 * 0.7) if _is_medium else 24)
            _dm_badge_cx = (_btn2_x + 54 - 30) if _is_small else ((_btn2_x + 46 - 13) if _is_medium else (_btn2_x + 46))
            _dm_badge_cy = (_pos_y + 35 + 10 - 27) if _is_small else ((_pos_y + 35 - 10) if _is_medium else (_pos_y + 35))
            self._dm_badge_img = bui.imagewidget(
                parent=self._root_widget,
                position=(_dm_badge_cx - _dm_badge_size // 2, _dm_badge_cy - _dm_badge_size // 2),
                size=(_dm_badge_size, _dm_badge_size),
                texture=bui.gettexture('circle'),
                color=(0.9, 0.1, 0.1),
                opacity=0.0,
            )
            self._dm_badge_num = bui.textwidget(
                parent=self._root_widget,
                position=(_dm_badge_cx, _dm_badge_cy),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text='',
                scale=0.65 * 0.5 if _is_small else (0.55 * 0.7 if _is_medium else 0.55),
                color=(1.0, 1.0, 1.0),
            )
            add_unread_dm_listener(self._update_dm_badge)
            self._update_dm_badge()
            _gchat_badge_size = _dm_badge_size - 2
            _gchat_badge_cx = _dm_badge_cx
            _gchat_badge_cy = _pos_y + 32 * btn_scale - (_dm_badge_cy - _pos_y) + 3
            
            # self._gchat_badge_img = bui.imagewidget(
            #     parent=self._root_widget,
            #     position=(_gchat_badge_cx - _gchat_badge_size // 2, _gchat_badge_cy - _gchat_badge_size // 2),
            #     size=(_gchat_badge_size, _gchat_badge_size),
            #     texture=bui.gettexture('circleZigZag'),
            #     color=(0.62, 0.3, 0.95),
            #     opacity=0.0,
            # )
            self._gchat_badge_num = bui.textwidget(
                parent=self._root_widget,
                position=(_gchat_badge_cx, _gchat_badge_cy),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text='',
                scale=0.65 * 0.5 if _is_small else (0.55 * 0.7 if _is_medium else 0.55),
                color=(1.0, 1.0, 1.0),
            )
            add_global_unread_listener(self._update_gchat_badge)
            self._update_gchat_badge()

        add_friend_list_change_listener(self._refresh_roster_display)
        self._friend_change_listener_registered = True

        if _show_friends:
            _idx = _visible_right.index('friends')
            _pos_y = _right_start_y - btn_spacing * _idx
            icon_btn_size = (32, 32)
            self._friends = bui.buttonwidget(
                parent=self._root_widget,
                size=icon_btn_size,
                scale=btn_scale,
                label='',
                button_type='square',
                color=self.button_color,
                position=(self._width - btn_x_offset, _pos_y),
                on_activate_call=self._show_friends_popup,
            )
            self._center_icon('friends', self._friends, _assets.gtt('friends_ic').get(), _pos_y, fudge=0.0, y_offset=1.0)
            _btn3_x = self._width - btn_x_offset
            _online_badge_size = (int(24 * 0.5) + 5) if _is_small else (int(24 * 0.7) if _is_medium else 24)
            _online_badge_cx = (_btn3_x + 54 - 30) if _is_small else ((_btn3_x + 46 - 13) if _is_medium else (_btn3_x + 46))
            _online_badge_cy = (_pos_y + 35 + 10 - 27) if _is_small else ((_pos_y + 35 - 10) if _is_medium else (_pos_y + 35))
            self._online_badge_img = bui.imagewidget(
                parent=self._root_widget,
                position=(_online_badge_cx - _online_badge_size // 2, _online_badge_cy - _online_badge_size // 2),
                size=(_online_badge_size, _online_badge_size),
                texture=bui.gettexture('circle'),
                color=(0.08, 0.75, 0.2),
                opacity=0.0,
            )
            self._online_badge_num = bui.textwidget(
                parent=self._root_widget,
                position=(_online_badge_cx, _online_badge_cy),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text='',
                scale=0.65 * 0.5 if _is_small else (0.55 * 0.7 if _is_medium else 0.55),
                color=(0.0, 0.0, 0.0),
            )
            add_online_status_listener(self._update_online_badge)
            self._update_online_badge()
        else:
            self._friends = None
            self._online_badge_img = None
            self._online_badge_num = None

        if _show_camera:
            _idx = _visible_right.index('camera')
            _pos_y = _right_start_y - btn_spacing * _idx
            icon_btn_size = (32, 32)
            self._camera = bui.buttonwidget(
                parent=self._root_widget,
                size=icon_btn_size,
                scale=btn_scale,
                label='',
                button_type='square',
                color=self.button_color,
                position=(self._width - btn_x_offset, _pos_y),
                on_activate_call=self._show_camera_popup
            )
            self._center_icon('camera', self._camera, _assets.gtt('camera_ic').get(), _pos_y, fudge=0.0, height_delta=-3.0, y_offset=1.0)

        if _show_achievements:
            _idx = _visible_right.index('achievements')
            _pos_y = _right_start_y - btn_spacing * _idx
            icon_btn_size = (32, 32)
            self._icons_button = bui.buttonwidget(
                parent=self._root_widget,
                size=icon_btn_size,
                scale=btn_scale,
                label='',
                button_type='square',
                color=self.button_color,
                position=(self._width - btn_x_offset, _pos_y),
                on_activate_call=self._show_icons_popup
            )
            self._center_icon('achievements', self._icons_button, 'achievementsIcon', _pos_y)

        self._translate_button: bui.Widget | None = None
        if bool(lparty_config.get(CFG_NAME_SHOW_TRANSLATE_BUTTON, True)):
            self._translate_button = bui.buttonwidget(
                parent=self._root_widget,
                size=(60, 30),
                scale=trans_scale,
                label=get_lang_text('Button.trans'),
                button_type='square',
                color=self.button_color,
                textcolor=self.text_color,
                position=(trans_x, trans_y),
                on_activate_call=self._on_translate_button_press
            )
        self._translate_button_armed: bool = False
        self._refreshing_chat: bool = False
        self._nav_idx: int = -1
        self._nav_prev_idx: int = -1
        self._nav_prev_widget: bui.Widget | None = None

        settings_y = self._height - 55 if is_small else (self._height - 74 if is_medium else self._height - 85)
        self._settings_button = bui.buttonwidget(
            parent=self._root_widget,
            size=icon_btn_size,
            scale=btn_scale,
            label='',
            button_type='square',
            autoselect=True,
            color=self.button_color,
            position=(self._width - 10, settings_y),
            on_activate_call=lambda: SettingsWindow(),
        )
        self._center_icon(
            'settings', self._settings_button, 'settingsIcon',
            settings_y, self._width - 10,
        )

        chat_nav_x = -11 if is_small else -7
        _show_nav = bool(lparty_config.get(CFG_NAME_SHOW_NAV_MESSAGES, True))
        self._next_button: bui.Widget | None = None
        self._previous_button: bui.Widget | None = None
        self._nav_clear_button: bui.Widget | None = None

        if _show_nav:
            self._next_button = bui.buttonwidget(
                parent=self._root_widget,
                position=(chat_nav_x, 16),
                size=(28, 28),
                label=special_char(bui.SpecialChar.DOWN_ARROW),
                button_type='square',
                autoselect=False,
                repeat=True,
                color=self.button_color,
                textcolor=self.title_color,
                scale=1.0,
                on_activate_call=bui.CallStrict(self._next_message),
            )

            previous_btn_y = (
                self._height * 0.0425 * 3 + 8 if is_small else
                self._height * 0.0425 * 2.275 + 8 if is_medium else
                self._height * 0.0425 * 1.85 + 8
            )
            self._previous_button = bui.buttonwidget(
                parent=self._root_widget,
                position=(chat_nav_x, previous_btn_y),
                size=(28, 28),
                label=special_char(bui.SpecialChar.UP_ARROW),
                button_type='square',
                autoselect=False,
                repeat=True,
                color=self.button_color,
                textcolor=self.title_color,
                scale=1.0,
                on_activate_call=bui.CallStrict(self._previous_message),
            )

            nav_clear_y = (
                self._height * 0.075 + 8.5 if is_small else
                self._height * 0.0575 + 8.5 if is_medium else
                self._height * 0.055 + 8.5
            )
            self._nav_clear_button = bui.buttonwidget(
                parent=self._root_widget,
                position=(chat_nav_x - 45, nav_clear_y),
                size=(28, 28),
                scale=1.0,
                label='',
                color=self.button_color,
                textcolor=self.title_color,
                on_activate_call=bui.CallStrict(self._on_nav_clear),
                autoselect=False,
            )
            self._center_icon(
                'nav_clear', self._nav_clear_button, 'replayIcon',
                nav_clear_y, chat_nav_x - 45, size=28.0, scale=1.0,
                icon_scale=1.1, fudge=0.0,
            )

        self._subscribe_to_theme_changes(theme)
        self._subscribe_to_language_changes(language)
        self._subscribe_to_visibility_changes(_global_visibility)
        _global_visibility.update('chat_view_button', bool(lparty_config.get(CFG_NAME_SHOW_CHAT_VIEW_BUTTON, True)))
        _global_visibility.update(
            'server_manager',
            bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_ENABLED, False)),
        )
        _global_visibility.update('ping_button', bool(lparty_config.get(CFG_NAME_SHOW_PING_BUTTON, True)))
        _global_visibility.update('ip_button', bool(lparty_config.get(CFG_NAME_SHOW_IP_BUTTON, True)))
        _global_visibility.update('profile_button', bool(lparty_config.get(CFG_NAME_SHOW_PROFILE_BUTTON, True)))
        _global_visibility.update('gather_button', bool(lparty_config.get(CFG_NAME_SHOW_GATHER_BUTTON, True)))
        _global_visibility.update('search_button', bool(lparty_config.get(CFG_NAME_SHOW_SEARCH_BUTTON, True)))
        _global_visibility.update('chats_button', bool(lparty_config.get(CFG_NAME_SHOW_CHATS_BUTTON, True)))
        _global_visibility.update('friends_button', bool(lparty_config.get(CFG_NAME_SHOW_FRIENDS_BUTTON, True)))
        _global_visibility.update('achievements_button', bool(lparty_config.get(CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON, True)))
        _global_visibility.update('camera_button', bool(lparty_config.get(CFG_NAME_SHOW_CAMERA_BUTTON, True)))
        _global_visibility.update('translate_button', bool(lparty_config.get(CFG_NAME_SHOW_TRANSLATE_BUTTON, True)))
        _global_visibility.update('nav_messages', bool(lparty_config.get(CFG_NAME_SHOW_NAV_MESSAGES, True)))

        self._party_check_timer = bui.AppTimer(
            1.0, bui.WeakCallStrict(self._check_party_state), repeat=True
        )
        self._check_party_state()

        self._menu_flash_timer = bui.AppTimer(
            0.05, bui.WeakCallStrict(self._update_menu_flash), repeat=True
        )

    def _update_menu_flash(self) -> None:
        button = getattr(self, '_menu_button', None)
        if button is None or not button.exists():
            return
        classic = bui.app.classic
        host_ui = getattr(classic, 'host_ui', None) if classic else None
        if host_ui is None:
            return
        try:
            start, end = host_ui.get_party_menu_flash_times()
        except Exception:
            return
        now = bui.apptime()
        if now < end:
            elapsed = now - start
            freq = 4.0 if elapsed < 1.5 else 1.0
            mult = 1.0 + abs(1.5 * math.sin(freq * math.pi * elapsed))
            self._menu_flashing = True
            color = (mult, mult, mult)
        elif self._menu_flashing:
            self._menu_flashing = False
            color = (1.0, 1.0, 1.0)
        else:
            return
        try:
            bui.buttonwidget(edit=button, color=color)
        except Exception:
            pass

    def _copy_msg(self, msg: str) -> None:
        if bui.clipboard_is_supported():
            content = msg.split(':', 1)[1].strip() if ':' in msg else msg
            bui.clipboard_set_text(content)
            bui.screenmessage(
                bui.Lstr(resource='copyConfirmText'), color=(0, 1, 0)
            )

    def _start_update_check(self) -> None:
        from threading import Thread
        def _check() -> None:
            try:
                from ._updater import check_version_blocking
                info = check_version_blocking()
                self._update_available = info.get('update_available', False)
            except Exception:
                pass
        Thread(target=_check, daemon=True).start()

    def _share_mod(self) -> None:
        if bui.clipboard_is_supported():
            bui.clipboard_set_text(f'{LUX_WEB_URL}/mods/lesspartywindow')
            bui.screenmessage(
                get_lang_text('Menu.shareModCopied'), color=(0, 1, 0)
            )
            bui.getsound('ding').play()
        else:
            bui.screenmessage(
                get_lang_text('Menu.shareModNoClipboard'), color=(1, 0.3, 0.3)
            )
            bui.getsound('error').play()

    def _open_mods_site(self) -> None:
        url = f'{LUX_WEB_URL}/mods'
        if bui.overlay_web_browser_is_supported():
            bui.overlay_web_browser_open_url(url)
        else:
            bui.open_url(url)

    def popup_menu_closing(self, _popup_window: PopupWindow) -> None:
        """Called when the popup is closing"""
        self._menu_popup = None

    def _close_menu_popup(self) -> None:
        """Close the currently open popup menu"""
        if self._menu_popup is not None:
            try:
                self._menu_popup.on_popup_cancel()
            except Exception:
                pass
            self._menu_popup = None

    def _not_in_party_shrink(self) -> int:
        """Small screens save 15px of scroll height outside a party."""
        if (
            bui.app.ui_v1.uiscale is bui.UIScale.SMALL
            and not self._is_in_party()
        ):
            return 15
        return 0

    def _compute_scroll_height(self, count: int | None = None) -> int:
        is_small = bui.app.ui_v1.uiscale is bui.UIScale.SMALL
        shrink = self._not_in_party_shrink()
        cnt = count if count is not None else (len(self._roster) if self._roster else 0)
        if cnt == 0:
            return self._height - (150 if is_small else 170) - shrink
        columns = 1 if cnt == 1 else 2 if cnt == 2 else 3
        c_height_total = 24 * math.ceil(cnt / columns)
        if is_small:
            return max(100, self._height - 110 - c_height_total - shrink)
        return max(100, self._height - 139 - c_height_total)

    def _host_index(self) -> int | None:
        """Roster index of the host, or None when the host is absent."""
        for index, entry in enumerate(self._roster or []):
            if entry.get('client_id') == -1:
                return index
        return None

    def _name_widget_index(self, roster_index: int) -> int:
        """Map a roster index to its name widget, skipping the host tag."""
        host = self._host_index()
        has_host_text = len(self._name_widgets) > len(self._roster or [])
        if host is not None and has_host_text and roster_index > host:
            return roster_index + 1
        return roster_index

    def _compute_roster_signature(
        self, roster: list[dict[str, Any]]
    ) -> tuple[Any, ...]:
        """Return a hashable snapshot of the roster for change detection"""
        parts: list[tuple[Any, ...]] = []
        for entry in roster:
            players = entry.get('players') or []
            player_key = tuple(
                p.get('name_full', '') or p.get('name', '') for p in players
            )
            parts.append(
                (
                    entry.get('client_id'),
                    entry.get('display_string', ''),
                    player_key,
                )
            )
        return tuple(parts)

    def _refresh_roster_cache(self, roster: list[dict[str, Any]]) -> bool:
        if roster is self._roster_snapshot:
            return False
        signature = self._compute_roster_signature(roster)
        if signature == self._roster_signature:
            return False
        self._roster_signature = signature
        self._roster_snapshot = roster
        self._roster_layout_dirty = True
        self._roster_index = {}
        self._roster_aliases = {}
        self._roster_category = {}
        self._roster_display_name = {}

        try:
            plus = babase.app.plus
            raw_local = plus.get_v1_account_display_string() if plus is not None else ''
            local_display = _normalize_account_name(raw_local).strip() if raw_local else ''
        except Exception:
            local_display = ''
        friend_names = self._get_cached_friend_names()
        all_players = self._get_cached_all_players()

        for idx, entry in enumerate(roster):
            aliases = aliases_from_roster_entry(entry)
            self._roster_aliases[idx] = aliases
            self._roster_display_name[idx] = self._compute_roster_display_name(entry)

            display = entry.get('display_string', '')
            if display:
                self._roster_index[_normalize_identifier(display)] = idx
                loose = _loose_identifier(display)
                if loose:
                    self._roster_index[loose] = idx
            for player in entry.get('players', []) or []:
                for key in ('name', 'name_full', 'nameFull'):
                    name = player.get(key, '')
                    if name:
                        self._roster_index[_normalize_identifier(name)] = idx
                        loose = _loose_identifier(name)
                        if loose:
                            self._roster_index[loose] = idx

            if entry.get('client_id') == -1:
                cat = 0
            elif display and _normalize_account_name(display).strip() == local_display:
                cat = 1
            elif display and (display in friend_names or display.replace(V2_LOGO, '') in friend_names):
                cat = 2
            elif display:
                real_name = _normalize_account_name(display)
                player_data = all_players.get(real_name) or all_players.get(display)
                cat = 3 if player_data and (player_data.get('nickname') or '').strip() else 99
            else:
                cat = 99
            self._roster_category[idx] = cat

        self._hidden_senders_cache = None
        self._local_aliases_cache = None
        return True

    def _compute_roster_display_name(self, entry: dict[str, Any]) -> str:
        """Return the visible name for a roster entry"""
        players = entry.get('players', [])
        if players:
            if len(players) == 1:
                name = players[0].get('name_full', '') or players[0].get('name', '')
                return name if name else '???'
            joined = '/'.join(p.get('name', '') for p in players)
            if len(joined) > 25:
                joined = joined[:25] + '...'
            return joined if joined else '???'
        return entry.get('display_string', '') or '???'

    def _get_roster_idx_for_sender(self, sender: str) -> int | None:
        if not sender:
            return None
        idx = self._roster_index.get(_normalize_identifier(sender))
        if idx is None:
            idx = self._roster_index.get(_loose_identifier(sender))
        if idx is None:
            probe = _loose_identifier(sender)
            if len(probe) >= 3:
                best: tuple[int, int] | None = None
                for i, entry in enumerate(self._roster_snapshot):
                    for name in _roster_name_candidates(entry):
                        cand = _loose_identifier(name)
                        if cand and cand.startswith(probe):
                            if best is None or len(cand) < best[0]:
                                best = (len(cand), i)
                if best is not None:
                    idx = best[1]
        return idx

    def _get_cached_friend_names(self) -> set[str]:
        from ._storage import friends_list
        if (
            self._friend_names_cache is None
            or getattr(self, '_friend_names_cache_id', None) != id(friends_list)
        ):
            friends = load_friends()
            names: set[str] = set()
            for f in friends:
                n = f.get('name', '')
                if n:
                    names.add(n)
                    names.add(n.replace(V2_LOGO, ''))
                    names.add(f'{V2_LOGO}{n}')
            self._friend_names_cache = names
            self._friend_names_cache_id = id(friends_list)
        return self._friend_names_cache

    def _get_cached_all_players(self) -> dict[str, dict[str, Any]]:
        if self._all_players_cache is None:
            self._all_players_cache = get_all_players()
        return self._all_players_cache

    def _get_cached_dm_friends(self) -> tuple[set[str], set[str]]:
        """Return (uids, display names) of the locally cached DM friends"""
        if not self._dm_friends_ready:
            uids: set[str] = set()
            names: set[str] = set()
            try:
                for friend in get_cached_friends():
                    f_uid = str(friend.get('friend_uid') or '').strip()
                    if f_uid:
                        uids.add(f_uid)
                    for fkey in ('friend_name', 'friend_nickname'):
                        raw = str(friend.get(fkey) or '').strip()
                        if not raw:
                            continue
                        names.add(raw)
                        names.add(raw.replace(V2_LOGO, ''))
                        if fkey == 'friend_name' and f_uid:
                            self._dm_friend_name_uids[raw] = f_uid
                            self._dm_friend_name_uids[raw.replace(V2_LOGO, '')] = f_uid
            except Exception:
                pass
            self._dm_friend_uids = uids
            self._dm_friend_names = names
            self._dm_friends_ready = True
        return self._dm_friend_uids, self._dm_friend_names

    def _get_cached_v2_index(self) -> dict[str, str]:
        """Return a normalized account -> uid map built from the friends cache"""
        if self._v2_index_cache is None:
            index: dict[str, str] = {}
            try:
                for account, uid in load_cached_v2_index().items():
                    key = _normalize_identifier(account)
                    if key and uid:
                        index[key] = str(uid)
            except Exception:
                pass
            self._v2_index_cache = index
        return self._v2_index_cache

    def _uid_for_account(self, account: str) -> str | None:
        if not account:
            return None
        uid = self._get_cached_v2_index().get(_normalize_identifier(account))
        if uid:
            return uid
        self._get_cached_dm_friends()
        return (
            self._dm_friend_name_uids.get(account)
            or self._dm_friend_name_uids.get(account.replace(V2_LOGO, ''))
        )

    def _sender_account(self, sender: str) -> str:
        """Best effort account for a chat sender (roster first, playerinfo after)"""
        if not sender:
            return ''
        idx = self._get_roster_idx_for_sender(sender)
        if idx is not None:
            entry: dict[str, Any] | None = None
            if idx < len(self._roster_snapshot):
                entry = self._roster_snapshot[idx]
            elif self._roster and idx < len(self._roster):
                entry = self._roster[idx]
            if entry:
                acc = str(entry.get('display_string') or '')
                if acc:
                    return acc
        match = _get_playerinfo_match(sender)
        if match is not None:
            acc = str(match.get('display_string') or '')
            if acc:
                return acc
        return sender

    def _has_nickname(self, account: str, sender: str) -> bool:
        all_players = self._get_cached_all_players()
        for candidate in (account, sender):
            if not candidate:
                continue
            player_data = all_players.get(_normalize_account_name(candidate)) or all_players.get(candidate)
            if player_data and (player_data.get('nickname') or '').strip():
                return True
        return False

    def _is_dm_friend(self, account: str, sender: str) -> bool:
        dm_uids, dm_names = self._get_cached_dm_friends()
        for candidate in (account, sender, account.replace(V2_LOGO, '')):
            if not candidate:
                continue
            if candidate in dm_names or candidate.replace(V2_LOGO, '') in dm_names:
                return True
        if account:
            uid = self._get_cached_v2_index().get(_normalize_identifier(account))
            if uid and uid in dm_uids:
                return True
        return False

    def _is_game_friend(self, account: str, sender: str) -> bool:
        friend_names = self._get_cached_friend_names()
        for candidate in (account, sender):
            if not candidate:
                continue
            if (
                candidate in friend_names
                or candidate.replace(V2_LOGO, '') in friend_names
                or f'{V2_LOGO}{candidate}' in friend_names
            ):
                return True
        return False

    def _row_icon_spec(self, account: str, sender: str) -> dict | None:
        """Icon for a chat row. DM friend (char icon) beats game friend beats nickname"""
        if not account and not sender:
            return None
        if self._is_dm_friend(account, sender):
            return self._dm_friend_icon_spec(account) or {'texture': 'graphicsIcon'}
        if self._is_game_friend(account, sender):
            return {'texture': 'achievementFreeLoader'}
        if self._has_nickname(account, sender):
            return {'texture': 'ouyaYButton'}
        return None

    def _dm_friend_icon_spec(self, account: str) -> dict | None:
        """Return cached character/color data for a DM friend, or None"""
        if not account:
            return None
        uid = self._uid_for_account(account)
        if not uid:
            return None
        try:
            data = get_friend_icon_data(uid)
        except Exception:
            return None
        if not data:
            return None
        return {
            'char_key': str(data.get('char_key') or 'neoSpaz'),
            'color': tuple(data.get('color') or (1, 1, 1)),
            'highlight': tuple(data.get('highlight') or (1, 1, 1)),
        }

    def _is_self_sender(self, account: str, sender: str) -> bool:
        """True if the message is from the local player's own account"""
        try:
            plus = babase.app.plus
            if plus is None:
                return False
            raw_local = plus.get_v1_account_display_string()
            if not raw_local:
                return False
            local_acc = _normalize_account_name(raw_local).strip()
            if account:
                if local_acc == account.strip():
                    return True
            sender_str = sender.strip()
            if sender_str in (local_acc, raw_local.strip()):
                return True
            return bool(_aliases_from_text(sender) & self._get_cached_local_aliases())
        except Exception:
            return False

    def _invalidate_friend_cache(self) -> None:
        """Invalidate caches that depend on friends/playerinfo"""
        self._friend_names_cache = None
        self._friend_names_cache_id = None
        self._all_players_cache = None
        self._hidden_senders_cache = None
        self._local_aliases_cache = None
        self._roster_category = {}
        self._sender_aliases_cache.clear()
        self._sender_match_cache.clear()
        self._dm_friends_ready = False
        self._dm_friend_name_uids = {}
        self._v2_index_cache = None

    def _invalidate_roster_cache(self) -> None:
        """Force roster category recalculation even if player list is unchanged"""
        self._invalidate_friend_cache()
        self._roster_signature = ()
        self._roster_snapshot = []
        self._roster_index = {}
        self._roster_aliases = {}
        self._roster_display_name = {}
        self._roster_layout_dirty = True

    def _refresh_roster_display(self) -> None:
        """Rebuild roster categories and reapply visible layout/chat"""
        if not self._root_widget or not self._root_widget.exists():
            return
        if getattr(self, '_refreshing_roster', False):
            return
        self._refreshing_roster = True
        try:
            self._invalidate_roster_cache()
            self._roster = None
            self._update()
            if self._roster_hidden:
                self._apply_filtered_roster_layout()
            self._reload_chat_messages()
        finally:
            self._refreshing_roster = False

    def _get_cached_local_aliases(self) -> set[str]:
        """Return cached local player aliases"""
        if self._local_aliases_cache is None:
            self._local_aliases_cache = _get_local_aliases()
        return self._local_aliases_cache

    def _get_cached_hidden_senders(self) -> set[str]:
        if self._hidden_senders_cache is None:
            hidden: set[str] = set()
            for idx, entry in enumerate(self._roster_snapshot):
                if self._roster_category.get(idx, 99) == 99:
                    display = entry.get('display_string', '')
                    if display:
                        hidden.add(_normalize_identifier(display))
                    for player in entry.get('players', []) or []:
                        for key in ('name', 'name_full', 'nameFull'):
                            name = player.get(key, '')
                            if name:
                                hidden.add(_normalize_identifier(name))
            self._hidden_senders_cache = hidden
        return self._hidden_senders_cache

    def _is_sender_hidden(self, sender: str) -> bool:
        if not sender or not self._roster_hidden:
            return False
        return _normalize_identifier(sender) in self._get_cached_hidden_senders()

    def _update_base_roster(self) -> None:
        # pylint: disable=too-many-branches
        # pylint: disable=too-many-nested-blocks

        if bui.app.config.get(_CFG_CHAT_MUTED, False):
            bui.textwidget(edit=self._muted_text, color=(1, 1, 1, 0.3))
            if self._chat_texts:
                while self._chat_texts:
                    first = self._chat_texts.pop()
                    if first.exists():
                        first.delete()
                    if self._chat_rows:
                        self._chat_rows.pop().delete()
        else:
            bui.textwidget(edit=self._muted_text, color=(1, 1, 1, 0.0))

        roster = bs.get_game_roster() or []
        self._refresh_roster_cache(roster)
        if roster != self._roster:
            self._roster = roster

            for widget in self._name_widgets:
                widget.delete()
            self._name_widgets = []
            in_party = any(
                entry.get('client_id') != -1
                for entry in self._roster
            )
            if not in_party:
                top_section_height = 60
                bui.textwidget(
                    edit=self._empty_str,
                    text=_global_language.get_text('PartyWindow.emptyStr'),
                )
                bui.textwidget(
                    edit=self._empty_str_2,
                    text=_global_language.get_text('PartyWindow.emptyStr2'),
                )
                bui.scrollwidget(
                    edit=self._scrollwidget,
                    size=(
                        self._width - 50,
                        self._height
                        - top_section_height
                        - 110
                        - self._not_in_party_shrink(),
                    ),
                    position=(30, 80),
                )
            else:
                columns = (
                    1
                    if len(self._roster) == 1
                    else 2 if len(self._roster) == 2 else 3
                )
                rows = int(math.ceil(float(len(self._roster)) / columns))
                c_width = (self._width * 0.9) / max(3, columns)
                c_width_total = c_width * columns
                c_height = 24
                c_height_total = c_height * rows
                for y in range(rows):
                    for x in range(columns):
                        index = y * columns + x
                        if index < len(self._roster):
                            t_scale = 0.65
                            pos = (
                                self._width * 0.5
                                - c_width_total * 0.5
                                + c_width * x
                                + 12,
                                self._height - 65 - c_height * y - 15,
                            )

                            p_str = self._roster_display_name.get(index, '???')

                            widget = bui.textwidget(
                                parent=self._root_widget,
                                position=(pos[0], pos[1]),
                                scale=t_scale,
                                size=(c_width * 0.85, 30),
                                maxwidth=c_width * 0.85,
                                color=(1, 1, 1) if index == 0 else (1, 1, 1),
                                selectable=True,
                                autoselect=True,
                                click_activate=True,
                                text=bui.Lstr(value=p_str),
                                h_align='center',
                                v_align='center',
                            )
                            self._name_widgets.append(widget)

                            is_host = (
                                self._roster[index].get('client_id') == -1
                            )

                            bui.textwidget(
                                edit=widget,
                                on_activate_call=bui.CallStrict(
                                    self._on_party_member_press,
                                    self._roster[index]['client_id'],
                                    is_host,
                                    widget,
                                ),
                            )
                            pos = (
                                self._width * 0.5
                                - c_width_total * 0.5
                                + c_width * x
                                + 12,
                                self._height - 65 - c_height * y,
                            )

                            if is_host:
                                twd = min(
                                    c_width * 0.85,
                                    bui.get_string_width(
                                        p_str, suppress_warning=True
                                    )
                                    * t_scale,
                                )
                                self._name_widgets.append(
                                    bui.textwidget(
                                        parent=self._root_widget,
                                        position=(
                                            pos[0] + twd + 1,
                                            pos[1] - 0.5,
                                        ),
                                        size=(0, 0),
                                        h_align='center',
                                        v_align='center',
                                        maxwidth=c_width * 0.96 - twd,
                                        color=(0.1, 1, 0.1, 0.5),
                                        text=bui.Lstr(
                                            resource=f'{self._r}.hostText'
                                        ),
                                        scale=0.4,
                                        shadow=0.1,
                                        flatness=1.0,
                                    )
                                )
                bui.textwidget(edit=self._empty_str, text='')
                bui.textwidget(edit=self._empty_str_2, text='')
                bui.scrollwidget(
                    edit=self._scrollwidget,
                    size=(
                        self._width - 50,
                        max(100, self._height - 139 - c_height_total),
                    ),
                    position=(30, 80),
                )

    def _is_connected(self) -> bool:
        info = bs.get_connection_to_host_info_2()
        return bool(info is not None and getattr(info, 'address', None))

    def _is_in_party(self) -> bool:
        return any(
            entry.get('client_id') != -1
            for entry in (bs.get_game_roster() or [])
        )

    def _party_ui_active(self) -> bool:
        """Whether the party-only controls should be shown."""
        return self._is_connected() or self._is_in_party()

    def _check_party_state(self) -> None:
        roster = bs.get_game_roster()
        in_game = bool(roster)
        connected = self._is_connected()
        in_party = self._is_in_party()
        party_ui = connected or in_party

        if in_game:
            server_info = bs.get_connection_to_host_info_2()
            game_name = (server_info.name if server_info and server_info.name else 'Party')
            if server_info and server_info.address:
                key = f'{server_info.address}:{server_info.port}'
                if key != self._last_recorded_server:
                    self._last_recorded_server = key
                    self._on_server_changed()
                cfg = bui.app.config.get(CFG_NAME_ROSTER_HIDDEN, {})
                self._roster_hidden = (
                    cfg.get('hidden', False) if cfg.get('server') == key else False
                )

            title_txt = getattr(self, '_title_text', None)
            empty_str = getattr(self, '_empty_str', None)
            empty_str_2 = getattr(self, '_empty_str_2', None)
            if title_txt and title_txt.exists():
                bui.textwidget(edit=title_txt, text=game_name)
            if not self._in_game:
                if empty_str and empty_str.exists():
                    bui.textwidget(
                        edit=empty_str,
                        text=(
                            ''
                            if in_party
                            else _global_language.get_text(
                                'PartyWindow.emptyStr'
                            )
                        ),
                    )
                if empty_str_2 and empty_str_2.exists():
                    bui.textwidget(
                        edit=empty_str_2,
                        text=(
                            ''
                            if in_party
                            else _global_language.get_text(
                                'PartyWindow.emptyStr2'
                            )
                        ),
                    )
                if title_txt and title_txt.exists():
                    is_small = bui.app.ui_v1.uiscale is bui.UIScale.SMALL
                    _t_mw = self._scroll_width - 120
                    if bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_ENABLED, False)):
                        _t_mw -= 35
                    _t_cx = self._width * 0.5
                    _t_cy = self._height - 16 if is_small else self._height - 29
                    bui.textwidget(
                        edit=title_txt,
                        size=(_t_mw, 22),
                        position=(_t_cx - _t_mw * 0.5, _t_cy - 11),
                        maxwidth=_t_mw,
                        h_align='center',
                        selectable=True,
                        click_activate=True,
                        on_activate_call=bui.WeakCallStrict(self._on_title_click),
                    )
            self._in_game = True

            uiscale = bui.app.ui_v1.uiscale
            if uiscale is babase.UIScale.SMALL:
                _bs, _bsz, _gap, _bx, _by = 0.7, (37, 37), 31, -9, 60
            elif uiscale is babase.UIScale.MEDIUM:
                _bs, _bsz, _gap, _bx, _by = 0.8, (39, 39), 37, -19, 90
            else:
                _bs, _bsz, _gap, _bx, _by = 1.0, (45, 45), 53, -34, 105
            _ping_bsz = (round(_bsz[0] * 1.25), round(_bsz[1] * 1.25))
            _other_bsz = (round(_bsz[0] * 0.99), round(_bsz[1] * 0.99))
            _gap += 1

            _show_ping = bool(
                lparty_config.get(CFG_NAME_SHOW_PING_BUTTON, True)
            ) and connected
            _show_profile = bool(
                lparty_config.get(CFG_NAME_SHOW_PROFILE_BUTTON, True)
            ) and party_ui
            _show_ip = bool(
                lparty_config.get(CFG_NAME_SHOW_IP_BUTTON, True)
            ) and connected
            _show_gather = bool(
                lparty_config.get(CFG_NAME_SHOW_GATHER_BUTTON, True)
            ) and party_ui

            if _show_ping:
                if self._ping_button is None or not self._ping_button.exists():
                    self._ping_button = bui.buttonwidget(
                        parent=self._root_widget,
                        position=(_bx + 4, self._height - _by),
                        size=_ping_bsz,
                        label='?',
                        scale=_bs,
                        button_type='square',
                        autoselect=False,
                        color=self.button_color,
                        text_scale=1.4,
                        enable_sound=False,
                        on_activate_call=self._send_ping_chat
                    )

                self._do_ping()
            else:
                if self._ping_button is not None and self._ping_button.exists():
                    self._ping_button.delete()
                self._ping_button = None

            if bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_ENABLED, False)):
                if self._server_manager_btn is None or not self._server_manager_btn.exists():
                    self._server_manager_btn = bui.buttonwidget(
                        parent=self._root_widget,
                        size=(28, 28),
                        scale=self._btn_scale,
                        label='',
                        texture=bui.gettexture('ouyaUButton'),
                        color=(1, 1, 1),
                        position=(
                            self._width - 59 if uiscale is bui.UIScale.SMALL else (self._width - 30 if uiscale is bui.UIScale.MEDIUM else self._width - 47) - 50,
                            self._height - 29 if uiscale is bui.UIScale.SMALL else self._height - 42,
                        ),
                        on_activate_call=self._open_server_manager,
                    )
            else:
                if self._server_manager_btn is not None and self._server_manager_btn.exists():
                    self._server_manager_btn.delete()
                self._server_manager_btn = None

            _visible_left = []
            if _show_profile:
                _visible_left.append('profile')
            if _show_ip:
                _visible_left.append('ip')
            if _show_gather:
                _visible_left.append('gather')

            _num_left = len(_visible_left)
            _left_start_y = self._height // 2 + (_gap * (_num_left - 1)) // 2

            if _show_profile:
                _idx = _visible_left.index('profile')
                _pos_y = _left_start_y - _gap * _idx
                if self._icon_button is None or not self._icon_button.exists():
                    self._icon_button = bui.buttonwidget(
                        parent=self._root_widget,
                        position=(_bx + 6, _pos_y),
                        size=_other_bsz,
                        label='',
                        scale=_bs,
                        button_type='square',
                        autoselect=False,
                        color=self.button_color,
                        enable_sound=False,
                        on_activate_call=self._toggle_name_display
                    )
                else:
                    bui.buttonwidget(edit=self._icon_button, position=(_bx + 6, _pos_y))
                self._center_icon('profile', self._icon_button, self._profile_icon_tex, _pos_y, btn_x=_bx + 6, size=_other_bsz[0], scale=_bs, fudge=0.0)
            else:
                if self._icon_button is not None and self._icon_button.exists():
                    self._icon_button.delete()
                self._icon_button = None
                self._center_icon('profile', None, self._profile_icon_tex, 0)

            if _show_ip:
                _idx = _visible_left.index('ip')
                _pos_y = _left_start_y - _gap * _idx
                if self._ip_button is None or not self._ip_button.exists():
                    self._ip_button = bui.buttonwidget(
                        parent=self._root_widget,
                        position=(_bx + 6, _pos_y),
                        size=_other_bsz,
                        label='IP',
                        scale=_bs,
                        button_type='square',
                        autoselect=False,
                        color=self.button_color,
                        text_scale=1.2,
                        on_activate_call=self._ip_port_msg
                    )
                else:
                    bui.buttonwidget(edit=self._ip_button, position=(_bx + 6, _pos_y))
            else:
                if self._ip_button is not None and self._ip_button.exists():
                    self._ip_button.delete()
                self._ip_button = None

            if _show_gather:
                _idx = _visible_left.index('gather')
                _pos_y = _left_start_y - _gap * _idx
                if self._gather_button is None or not self._gather_button.exists():
                    self._gather_button = bui.buttonwidget(
                        parent=self._root_widget,
                        position=(_bx + 6, _pos_y),
                        size=_other_bsz,
                        label='',
                        scale=_bs,
                        button_type='square',
                        autoselect=False,
                        color=self.button_color,
                        on_activate_call=self._open_gather
                    )
                else:
                    bui.buttonwidget(edit=self._gather_button, position=(_bx + 6, _pos_y))
                self._center_icon('gather', self._gather_button, 'controllerIcon', _pos_y, btn_x=_bx + 6, size=_other_bsz[0], scale=_bs, fudge=0.0)
            else:
                if self._gather_button is not None and self._gather_button.exists():
                    self._gather_button.delete()
                self._gather_button = None
                self._center_icon('gather', None, 'controllerIcon', 0)

            if (
                bool(lparty_config.get(CFG_NAME_SHOW_CHAT_VIEW_BUTTON, True))
                and party_ui
            ):
                if self._chat_view_button is None or not self._chat_view_button.exists():
                    icon_btn_size = (32, 32)
                    self._chat_view_button = bui.buttonwidget(
                        parent=self._root_widget,
                        size=icon_btn_size,
                        scale=self._btn_scale,
                        label='',
                        button_type='square',
                        autoselect=False,
                        color=self.button_color,
                        position=(0, 0),
                        on_activate_call=self._on_chat_view_button_press,
                    )
                    self._center_icon('chat_view', self._chat_view_button, 'inventoryIcon', 0)
                    self._reposition_right_buttons()
            else:
                if self._chat_view_button is not None and self._chat_view_button.exists():
                    self._chat_view_button.delete()
                    self._chat_view_button = None
                    self._reposition_right_buttons()

        else:
            if self._ping_button is not None and self._ping_button.exists():
                self._ping_button.delete()
            self._ping_button = None

            if bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_ENABLED, False)):
                if self._server_manager_btn is None or not self._server_manager_btn.exists():
                    uiscale = bui.app.ui_v1.uiscale
                    self._server_manager_btn = bui.buttonwidget(
                        parent=self._root_widget,
                        size=(28, 28),
                        scale=self._btn_scale,
                        label='',
                        texture=bui.gettexture('ouyaUButton'),
                        color=(1, 1, 1),
                        position=(
                            self._width - 59 if uiscale is bui.UIScale.SMALL else (self._width - 30 if uiscale is bui.UIScale.MEDIUM else self._width - 47) - 50,
                            self._height - 29 if uiscale is bui.UIScale.SMALL else self._height - 42,
                        ),
                        on_activate_call=self._open_server_manager,
                    )
            else:
                if self._server_manager_btn is not None and self._server_manager_btn.exists():
                    self._server_manager_btn.delete()
                self._server_manager_btn = None

            if self._icon_button is not None and self._icon_button.exists():
                self._icon_button.delete()
            self._icon_button = None
            self._center_icon('profile', None, self._profile_icon_tex, 0)

            if self._ip_button is not None and self._ip_button.exists():
                self._ip_button.delete()
            self._ip_button = None

            if self._gather_button is not None and self._gather_button.exists():
                self._gather_button.delete()
            self._gather_button = None
            self._center_icon('gather', None, 'controllerIcon', 0)

            if self._profile_button is not None and self._profile_button.exists():
                self._profile_button.delete()
            self._profile_button = None

            if self._chat_view_button is not None and self._chat_view_button.exists():
                self._chat_view_button.delete()
            self._chat_view_button = None
            self._center_icon('chat_view', None, 'inventoryIcon', 0)

            self._roster_show_account = False

            if self._in_game:
                language = _global_language
                title_txt = getattr(self, '_title_text', None)
                empty_str = getattr(self, '_empty_str', None)
                empty_str_2 = getattr(self, '_empty_str_2', None)
                _small = bui.app.ui_v1.uiscale is bui.UIScale.SMALL
                if title_txt and title_txt.exists():
                    bui.textwidget(
                        edit=title_txt,
                        text=language.get_text('PartyWindow.title'),
                        scale=0.75 if _small else 1.05,
                        size=(0, 0),
                        position=(
                            (self._width * 0.5, self._height - 11) if _small
                            else (self._width * 0.5, self._height - 24)
                        ),
                    )
                if empty_str and empty_str.exists():
                    bui.textwidget(
                        edit=empty_str,
                        text=language.get_text('PartyWindow.emptyStr'),
                        position=(
                            (self._width * 0.5, self._height - 35) if _small
                            else (self._width * 0.5, self._height - 52)
                        ),
                    )
                if empty_str_2 and empty_str_2.exists():
                    bui.textwidget(
                        edit=empty_str_2,
                        text=language.get_text('PartyWindow.emptyStr2'),
                        position=(
                            (self._width * 0.5, self._height - 53) if _small
                            else (self._width * 0.5, self._height - 70)
                        ),
                    )
            self._in_game = False

    def _on_server_changed(self) -> None:
        self._invalidate_roster_cache()
        self._display_old_msgs = True
        self._roster_show_account = False
        self._roster_layout_dirty = True
        self._old_msg_load_generation += 1
        self._old_msg_load_queue = []
        for txt in list(self._chat_texts):
            if txt.exists():
                txt.delete()
        self._chat_texts.clear()
        self._chat_raw_msgs.clear()
        self._chat_senders.clear()
        for row in list(self._chat_rows):
            if row.exists():
                row.delete()
        self._chat_rows.clear()
        self._sender_aliases_cache.clear()
        self._sender_match_cache.clear()

        for w in self._name_widgets:
            if w.exists():
                w.delete()
        self._name_widgets = []

    def _on_data_preloaded(self) -> None:
        if not self._root_widget or not self._root_widget.exists():
            return
        self._data_preloaded = True
        self._invalidate_friend_cache()
        if self._pending_first_update:
            self._pending_first_update = False
            self._update()

    def _start_old_message_load(self) -> None:
        all_msgs = list(bs.get_chat_messages())
        visible_msgs = self._filter_messages_for_hidden_roster(all_msgs)
        max_visible = self._get_max_visible_chat_messages()
        msgs = visible_msgs[-max_visible:]
        self._start_batch_message_load(msgs)

    def _start_batch_message_load(self, messages: list[str]) -> None:
        if not messages:
            return
        self._old_msg_load_generation += 1
        self._old_msg_load_queue = messages
        self._old_msg_load_index = 0
        self._load_messages_batch(self._old_msg_load_generation)

    def _load_messages_batch(self, generation: int) -> None:
        if generation != self._old_msg_load_generation:
            return
        if not self._window_open or not self._root_widget.exists():
            self._old_msg_load_queue = []
            return

        queue = getattr(self, '_old_msg_load_queue', [])
        if not queue:
            return

        # Smaller batches and a longer delay help low-end devices keep a
        # stable frame rate while chat widgets are being created
        batch_size = 2
        end = min(self._old_msg_load_index + batch_size, len(queue))
        is_last_batch = end >= len(queue)
        for i in range(self._old_msg_load_index, end):
            msg = queue[i]
            sender = msg.partition(': ')[0] if ': ' in msg else None
            if sender and self._is_sender_blocked(sender):
                continue
            if self._is_sender_hidden(sender):
                continue
            # Only scroll to the very last message to avoid per-message layout
            self._add_msg(msg, scroll_to=is_last_batch and i == end - 1)

        self._old_msg_load_index = end
        if self._old_msg_load_index < len(queue):
            self._old_msg_load_timer = babase.apptimer(
                0.05, bui.WeakCallStrict(self._load_messages_batch, generation)
            )
        else:
            self._old_msg_load_queue = []

    def _update(self) -> None:
        if not self._root_widget or not self._root_widget.exists():
            return
        if not self._data_preloaded:
            return
        is_muted = bui.app.config.get(_CFG_CHAT_MUTED, False)

        # Swap lists so the base roster pass can't touch our messages
        _t, _r, _s = self._chat_texts, self._chat_raw_msgs, self._chat_senders
        _rows = self._chat_rows
        self._chat_texts, self._chat_raw_msgs, self._chat_senders = [], [], []
        self._chat_rows = []
        self._update_base_roster()
        self._chat_texts, self._chat_raw_msgs, self._chat_senders = _t, _r, _s
        self._chat_rows = _rows

        if self._display_old_msgs and not is_muted:
            self._display_old_msgs = False
            self._start_old_message_load()
        else:
            self._display_old_msgs = False

        if self._muted_text.exists():
            bui.textwidget(edit=self._muted_text, color=(0, 0, 0, 0))
        w = getattr(self, '_lparty_muted_text', None)
        if w and w.exists():
            bui.textwidget(
                edit=w,
                color=_global_theme.get_color('COLOR_SECONDARY') if is_muted else (0, 0, 0, 0),
            )
        send_btn = getattr(self, '_send_button', None)
        if send_btn and send_btn.exists():
            bui.buttonwidget(
                edit=send_btn,
                color=(0.4, 0.4, 0.4) if is_muted else (1, 1, 1),
            )
        host_index = self._host_index()
        if (
            host_index is not None
            and len(self._name_widgets) > len(self._roster)
        ):
            # The host tag sits right after the host's name widget.
            tag_index = host_index + 1
            if tag_index < len(self._name_widgets):
                tag = self._name_widgets[tag_index]
                if tag.exists():
                    tag.delete()
                self._name_widgets.pop(tag_index)
        if self._roster and not self._roster_hidden:
            try:
                plus = babase.app.plus
                if plus is not None:
                    raw = plus.get_v1_account_display_string()
                    if raw:
                        local_display = _normalize_account_name(raw).strip()
                        accent = _global_theme.get_color('COLOR_ACCENT')
                        for idx, entry in enumerate(self._roster):
                            if entry.get('display_string', '').strip() == local_display:
                                w_idx = self._name_widget_index(idx)
                                if (
                                    w_idx < len(self._name_widgets)
                                    and self._name_widgets[w_idx].exists()
                                ):
                                    bui.textwidget(
                                        edit=self._name_widgets[w_idx],
                                        color=accent,
                                    )
                                break
            except Exception:
                pass
        if self._roster and self._name_widgets and not self._roster_hidden:
            friend_names = self._get_cached_friend_names()
            all_players = self._get_cached_all_players()
            show_nickname = not self._roster_show_account
            for idx, entry in enumerate(self._roster):
                if entry.get('client_id') == -1:
                    continue
                acc = entry.get('display_string', '')
                w_idx = self._name_widget_index(idx)
                if w_idx >= len(self._name_widgets):
                    break
                w = self._name_widgets[w_idx]
                if not w.exists():
                    continue
                if acc.replace(V2_LOGO, '').strip().lower() in _SPECIAL_YELLOW_NAMES:
                    bui.textwidget(edit=w, color=_SPECIAL_YELLOW)
                    continue
                nickname = ''
                if show_nickname and acc:
                    players_list = entry.get('players', [])
                    if any(p.get('name_full') for p in players_list):
                        real_name = _normalize_account_name(acc)
                        player_data = all_players.get(real_name) or all_players.get(acc)
                        if player_data:
                            nickname = (player_data.get('nickname') or '').strip()
                entry_aliases = self._roster_aliases.get(idx, set())
                if acc and is_blocked(acc, aliases=entry_aliases):
                    edits: dict = {'color': (1.0, 0.3, 0.3)}
                    if nickname:
                        edits['text'] = _fmt_nickname(nickname)
                    bui.textwidget(edit=w, **edits)
                elif acc and (acc in friend_names or acc.replace(V2_LOGO, '') in friend_names):
                    edits = {'color': (0.3, 1.0, 0.4)}
                    if nickname:
                        edits['text'] = _fmt_nickname(nickname)
                    bui.textwidget(edit=w, **edits)
                elif nickname:
                    bui.textwidget(edit=w, text=_fmt_nickname(nickname), color=(1.0, 0.6, 0.2))

        if bs.get_game_roster() and getattr(self, '_roster_show_account', False):
            self._apply_account_names()
        if self._roster_hidden and self._roster_layout_dirty:
            self._roster_layout_dirty = False
            self._apply_filtered_roster_layout()
        if bui.app.ui_v1.uiscale is bui.UIScale.SMALL and not self._roster_hidden:
            if self._name_widgets and self._roster:
                roster = self._roster
                columns = (
                    1 if len(roster) == 1 else
                    2 if len(roster) == 2 else 3
                )
                c_width = (self._width * 0.9) / max(3, columns)
                c_width_total = c_width * columns
                c_height = 24
                rows = int(math.ceil(len(roster) / columns))
                c_height * rows

                bui.scrollwidget(
                    edit=self._scrollwidget,
                    size=(self._scroll_width, self._compute_scroll_height()),
                    position=(37, 80),
                )

                wi = 0
                for yr in range(rows):
                    for xr in range(columns):
                        idx = yr * columns + xr
                        if idx >= len(roster):
                            break
                        px = (self._width * 0.5
                              - c_width_total * 0.5
                              + c_width * xr
                              + 12)
                        py = self._height - 65 - c_height * yr - 15 + 20
                        if wi < len(self._name_widgets):
                            bui.textwidget(
                                edit=self._name_widgets[wi],
                                position=(px, py),
                                scale=0.55,
                            )
                            wi += 1
            else:
                bui.scrollwidget(
                    edit=self._scrollwidget,
                    size=(self._scroll_width, self._compute_scroll_height()),
                    position=(37, 80),
                )
        elif not self._roster_hidden:
            bui.scrollwidget(
                edit=self._scrollwidget,
                size=(self._scroll_width, self._compute_scroll_height()),
                position=(37, 80),
            )
        self._update_own_roster_button()
        self._update_special_roster_buttons()
        self._refresh_chat_icons()

    def _update_own_roster_button(self) -> None:
        """Wrap our own roster name in the account button"""
        enabled = bool(lparty_config.get(CFG_NAME_ROSTER_ACCOUNT_BUTTON, False))
        idx = -1
        display = ''
        # Our row is the one whose players carry the local account marker
        # (players report account_id '_local' for the local client).
        for i, entry in enumerate(self._roster or []):
            for p in entry.get('players', []) or []:
                if (
                    p.get('account_id') == '_local'
                    or p.get('accountID') == '_local'
                ):
                    idx = i
                    display = entry.get('display_string', '')
                    break
            if idx >= 0:
                break

        if idx < 0:
            try:
                plus = babase.app.plus
                if plus is not None:
                    raw = plus.get_v1_account_display_string()
                    if raw:
                        local = _normalize_account_name(raw).strip()
                        for i, entry in enumerate(self._roster or []):
                            if entry.get('display_string', '').strip() == local:
                                idx = i
                                display = entry.get('display_string', '')
                                break
            except Exception:
                pass

        # The name shown for us in-game is our profile's, not the
        # account's display string. Prefer the profile name.
        if idx >= 0:
            _entry = self._roster[idx]
            _players = _entry.get('players') or []
            if _players:
                _p0 = _players[0]
                display = _p0.get('name_full') or _p0.get('name') or display

        # The profile/account toggle must also drive our nameplate.
        if idx >= 0 and getattr(self, '_roster_show_account', False):
            _acc = self._roster[idx].get('display_string', '')
            if _acc:
                display = _normalize_account_name(_acc)

        w_idx = self._name_widget_index(idx)

        text = display

        own_color = None
        try:
            plus = babase.app.plus
            raw = plus.get_v1_account_display_string() if plus is not None else ''
            if raw and raw.replace(V2_LOGO, '').strip().lower() in _SPECIAL_YELLOW_NAMES:
                own_color = _SPECIAL_YELLOW
        except Exception:
            pass

        btn = self._own_roster_btn
        dep = (
            account_name_depiction(
                '', color=own_color, blank_text=True, blank_len=25,
            )
            if (enabled and idx >= 0 and text)
            else ''
        )
        w = (
            self._name_widgets[w_idx]
            if 0 <= w_idx < len(self._name_widgets)
            else None
        )
        if not dep or w is None or not w.exists():
            self._delete_own_roster_overlay()
            self._own_roster_idx = -1
            if w is not None and w.exists():
                bui.textwidget(edit=w, selectable=True, autoselect=True)
            return
        uiscale = self.uiscale
        rscale = (
            1.8
            if uiscale is babase.UIScale.SMALL
            else 1.3 if uiscale is babase.UIScale.MEDIUM else 1.0
        )
        wc = w.get_screen_space_center()
        rc = self._root_widget.get_screen_space_center()
        cx = self._width * 0.5 + (wc[0] - rc[0]) / rscale
        cy = self._height * 0.5 + (wc[1] - rc[1]) / rscale
        is_small = uiscale is babase.UIScale.SMALL
        size = (
            self._width * 0.30 + 32,
            14.0 if is_small else 22.0,
        )
        name_scale = 0.35 if is_small else 0.65
        name_maxwidth = 43 if is_small else 70
        name_limit = 15
        pos = (cx - size[0] * 0.5, cy - size[1] * 0.5)

        entry = self._roster[idx]
        self._own_roster_idx = idx
        self._own_roster_client = entry.get('client_id')
        self._own_roster_is_host = self._own_roster_client == -1

        if btn is None or not btn.exists():
            self._own_roster_btn = bui.buttonwidget(
                parent=self._root_widget,
                position=pos,
                size=size,
                label='',
                texture=bui.gettexture('empty'),
                color=(1, 1, 1),
                enable_sound=True,
                on_activate_call=lambda: self._on_party_member_press(
                    self._own_roster_client,
                    self._own_roster_is_host,
                    self._own_roster_btn,
                ),
            )
        else:
            bui.buttonwidget(edit=btn, position=pos, size=size)

        bg = self._own_roster_bg
        if bg is None or not bg.exists():
            self._own_roster_bg = bui.imagewidget(
                parent=self._root_widget,
                position=pos,
                size=size,
                depiction=dep,
                depiction_h_align='center',
                draw_controller=self._own_roster_btn,
            )
        else:
            bui.imagewidget(edit=bg, position=pos, size=size, depiction=dep)

        name_w = self._own_roster_name
        if name_w is None or not name_w.exists():
            self._own_roster_name = bui.textwidget(
                parent=self._root_widget,
                position=(cx, cy),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text=short_account_name(text, limit=name_limit),
                scale=name_scale,
                color=_global_theme.get_color('COLOR_ACCENT'),
                maxwidth=name_maxwidth,
                draw_controller=self._own_roster_btn,
            )
        else:
            bui.textwidget(
                edit=name_w, position=(cx, cy),
                text=short_account_name(text, limit=name_limit),
            )

        bui.textwidget(edit=w, color=(1.0, 1.0, 1.0, 0.0), selectable=False, autoselect=False)

    def _delete_own_roster_overlay(self) -> None:
        for attr in (
            '_own_roster_btn', '_own_roster_bg',
            '_own_roster_name', '_own_roster_icon',
        ):
            widget = getattr(self, attr, None)
            if widget is not None and widget.exists():
                widget.delete()
            setattr(self, attr, None)

    def _clear_special_roster_buttons(self) -> None:
        for store in (
            self._special_roster_btns, self._special_roster_bgs,
            self._special_roster_names, self._special_roster_icons,
        ):
            for widget in store.values():
                if widget.exists():
                    widget.delete()
            store.clear()
        self._special_roster_meta.clear()

    def _update_special_roster_buttons(self) -> None:
        """Draw the account-button capsule over special users' rows"""
        if not self._roster:
            self._clear_special_roster_buttons()
            return
        uiscale = self.uiscale
        rscale = (
            1.8
            if uiscale is babase.UIScale.SMALL
            else 1.3 if uiscale is babase.UIScale.MEDIUM else 1.0
        )
        rc = self._root_widget.get_screen_space_center()
        is_small = uiscale is babase.UIScale.SMALL
        size = (
            self._width * 0.30 + 32,
            14.0 if is_small else 22.0,
        )
        name_scale = 0.35 if is_small else 0.65
        name_maxwidth = 43 if is_small else 70
        name_limit = 15
        wanted: set[int] = set()
        for idx, entry in enumerate(self._roster):
            acc = entry.get('display_string', '')
            if acc.replace(V2_LOGO, '').strip().lower() not in _SPECIAL_YELLOW_NAMES:
                continue
            if idx == self._own_roster_idx:
                continue
            w_idx = self._name_widget_index(idx)
            if w_idx >= len(self._name_widgets):
                continue
            w = self._name_widgets[w_idx]
            if not w.exists():
                continue
            players = entry.get('players') or []
            display = (
                (players[0].get('name_full') or players[0].get('name'))
                if players
                else acc
            )
            if getattr(self, '_roster_show_account', False) and acc:
                display = _normalize_account_name(acc)
            text = display
            dep = (
                account_name_depiction(
                    '', color=_SPECIAL_YELLOW, blank_text=True, blank_len=25,
                )
                if text
                else ''
            )
            if not dep:
                continue
            wanted.add(idx)
            wc = w.get_screen_space_center()
            cx = self._width * 0.5 + (wc[0] - rc[0]) / rscale
            cy = self._height * 0.5 + (wc[1] - rc[1]) / rscale
            pos = (cx - size[0] * 0.5, cy - size[1] * 0.5)

            client_id = entry.get('client_id')
            is_host = client_id == -1
            self._special_roster_meta[idx] = (client_id, is_host)

            btn = self._special_roster_btns.get(idx)
            if btn is None or not btn.exists():
                self._special_roster_btns[idx] = bui.buttonwidget(
                    parent=self._root_widget,
                    position=pos,
                    size=size,
                    label='',
                    texture=bui.gettexture('empty'),
                    color=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=lambda i=idx: self._on_party_member_press(
                        *self._special_roster_meta.get(i, (None, False)),
                        self._special_roster_btns.get(i),
                    ),
                )
            else:
                bui.buttonwidget(edit=btn, position=pos, size=size)

            bg = self._special_roster_bgs.get(idx)
            if bg is None or not bg.exists():
                self._special_roster_bgs[idx] = bui.imagewidget(
                    parent=self._root_widget,
                    position=pos,
                    size=size,
                    depiction=dep,
                    depiction_h_align='center',
                    draw_controller=self._special_roster_btns[idx],
                )
            else:
                bui.imagewidget(edit=bg, position=pos, size=size, depiction=dep)

            name_w = self._special_roster_names.get(idx)
            if name_w is None or not name_w.exists():
                self._special_roster_names[idx] = bui.textwidget(
                    parent=self._root_widget,
                    position=(cx, cy),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text=short_account_name(text, limit=name_limit),
                    scale=name_scale,
                    color=_SPECIAL_YELLOW,
                    maxwidth=name_maxwidth,
                    draw_controller=self._special_roster_btns[idx],
                )
            else:
                bui.textwidget(
                    edit=name_w, position=(cx, cy),
                    text=short_account_name(text, limit=name_limit),
                )

            bui.textwidget(
                edit=w, color=(1.0, 1.0, 1.0, 0.0),
                selectable=False, autoselect=False,
            )

        for i in list(self._special_roster_btns):
            if i not in wanted:
                for store in (
                    self._special_roster_btns, self._special_roster_bgs,
                    self._special_roster_names, self._special_roster_icons,
                ):
                    widget = store.pop(i, None)
                    if widget is not None and widget.exists():
                        widget.delete()
                self._special_roster_meta.pop(i, None)

    def _do_ping(self) -> None:
        if not self._window_open or self._ping_running:
            return
        info = bs.get_connection_to_host_info_2()
        if info is None or not info.address or not info.port:
            return
        self._ping_running = True
        Thread(
            target=self._ping_thread,
            args=(info.address, info.port),
            daemon=True
        ).start()

    def _ping_thread(self, address: str, port: int) -> None:
        try:
            family = socket.AF_INET6 if ':' in address else socket.AF_INET
            with socket.socket(family, socket.SOCK_DGRAM) as sock:
                sock.settimeout(5.0)
                start = time.monotonic()
                sock.sendto(b'\x0b', (address, port))
                try:
                    data = sock.recv(10)
                    if data == b'\x0c':
                        self._ping_ms = (time.monotonic() - start) * 1000
                except socket.timeout:
                    pass
        except Exception:
            pass
        finally:
            self._ping_running = False
            if self._window_open:
                babase.pushcall(self._update_ping_button, from_other_thread=True)

    def _update_ping_button(self) -> None:
        if self._ping_button is None or not self._ping_button.exists():
            return
        bui.buttonwidget(
            edit=self._ping_button,
            label=f'{round(self._ping_ms)}',
            textcolor=_ping_color(self._ping_ms)
        )

    def _send_ping_chat(self) -> None:
        fmt = str(lparty_config.get(CFG_NAME_PING_MSG_FORMAT, get_lang_text('Settings.pingMsgFormatDefault')))
        if '{}' in fmt:
            bs.chatmessage(fmt.format(round(self._ping_ms)))

    def on_chat_message(self, msg: str) -> None:
        if bui.app.config.get(_CFG_CHAT_MUTED, False):
            return
        sender = msg.partition(': ')[0] if ': ' in msg else None
        if sender and self._is_sender_blocked(sender):
            return

        if self._server_manager_window is not None:
            try:
                self._server_manager_window.handle_chat_message(msg)
            except Exception:
                pass

        if self._window_open:
            self._add_msg(msg)

    def _get_max_visible_chat_messages(self) -> int:
        return int(lparty_config.get(CFG_NAME_MAX_VISIBLE_CHAT_MESSAGES, 25))

    def _filter_messages_for_hidden_roster(self, messages: list[str]) -> list[str]:
        if not self._roster_hidden:
            return messages
        visible: list[str] = []
        for msg in messages:
            if ': ' not in msg:
                visible.append(msg)
                continue
            sender = msg.partition(': ')[0]
            if self._get_sender_category(sender) != 99:
                visible.append(msg)
        return visible

    def _add_msg(self, msg: str, scroll_to: bool = True) -> None:
        # Format sender
        sender = None
        if ': ' in msg:
            sender, _, body = msg.partition(': ')
            if self._is_sender_blocked(sender):
                return
            if self._roster_hidden and self._get_sender_category(sender) == 99:
                return
            if is_word_censor_enabled():
                body = word_censor_text(body)
            display_msg = self._format_chat_sender(sender) + ': ' + body
        else:
            if is_word_censor_enabled():
                msg = word_censor_text(msg)
            display_msg = msg

        msg_color = _sender_chat_color(sender)

        spec = None
        account = ''
        if sender:
            account = self._sender_account(sender)
            if not self._is_self_sender(account, sender):
                spec = self._row_icon_spec(account, sender)

        row, txt = self._create_chat_row(msg, display_msg, msg_color, spec)

        self._chat_rows.append(row)
        self._chat_texts.append(txt)
        self._chat_raw_msgs.append(display_msg)
        self._chat_senders.append(sender)
        max_visible = self._get_max_visible_chat_messages()
        while len(self._chat_texts) > max_visible:
            self._chat_texts.pop(0)
            if self._chat_rows:
                self._chat_rows.pop(0).delete()
            self._chat_raw_msgs.pop(0)
            if self._chat_senders:
                self._chat_senders.pop(0)
        if scroll_to:
            bui.containerwidget(edit=self._columnwidget, visible_child=row)

    def _create_chat_row(
        self,
        raw_msg: str,
        text: str,
        color: tuple[float, float, float],
        spec: dict | None,
    ) -> tuple[bui.Widget, bui.Widget]:
        row_width = self._scroll_width * 0.94
        row_height = 14.0
        _, offset = _chat_row_metrics(spec)
        row = bui.containerwidget(
            parent=self._columnwidget,
            size=(row_width, row_height),
            background=False,
        )
        txt = selectable_chat_text(
            parent=row,
            text=text,
            color=color,
            scale=0.55,
            size=(900, row_height),
            maxwidth=row_width - offset,
        )
        if offset:
            bui.textwidget(edit=txt, position=(offset, 0))
        bui.textwidget(
            edit=txt,
            on_activate_call=bui.CallStrict(self._on_chat_msg_press, raw_msg, txt),
        )
        if spec:
            icon_pos = _chat_icon_position(row_width, row_height)
            self._chat_icons[id(row)] = _create_chat_icon_widget(row, icon_pos, spec)
        return row, txt

    def _apply_row_icon(
        self,
        row: bui.Widget,
        txt: bui.Widget | None,
        spec: dict | None,
    ) -> None:
        row_width = self._scroll_width * 0.94
        row_height = 14.0
        icon_size, offset = _chat_row_metrics(spec)
        icon = self._chat_icons.get(id(row))
        icon_pos = _chat_icon_position(row_width, row_height)
        if spec:
            if icon is None or not icon.exists():
                self._chat_icons.pop(id(row), None)
                self._chat_icons[id(row)] = _create_chat_icon_widget(row, icon_pos, spec)
            else:
                bui.imagewidget(
                    edit=icon,
                    position=icon_pos,
                    size=(icon_size, icon_size),
                )
                _edit_chat_icon_widget(icon, spec)
        elif icon is not None:
            if icon.exists():
                icon.delete()
            self._chat_icons.pop(id(row), None)
        if txt is not None and txt.exists():
            bui.textwidget(
                edit=txt,
                position=(offset, 0.0),
                maxwidth=row_width - offset,
            )

    def _refresh_chat_icons(self) -> None:
        if not self._window_open or not self._root_widget.exists():
            return
        live = {id(row) for row in self._chat_rows}
        for key in [k for k in self._chat_icons if k not in live]:
            self._chat_icons.pop(key, None)
        for i, (row, sender) in enumerate(
            zip(self._chat_rows, self._chat_senders)
        ):
            if not sender or not row.exists():
                continue
            account = self._sender_account(sender)
            if self._is_self_sender(account, sender):
                spec = None
            else:
                spec = self._row_icon_spec(account, sender)
            icon = self._chat_icons.get(id(row))
            if spec and icon is not None and icon.exists():
                _edit_chat_icon_widget(icon, spec)
                continue
            if spec is None and icon is None:
                continue
            txt = self._chat_texts[i] if i < len(self._chat_texts) else None
            self._apply_row_icon(row, txt, spec)

    def _on_chat_msg_press(self, msg: str, widget: bui.Widget | None) -> None:
        if self._refreshing_chat:
            return
        if widget is not None and not widget.exists():
            return
        self._pressed_chat_msg = msg
        self._pressed_chat_widget = widget
        sender, _, _ = msg.partition(': ')
        self._pressed_chat_sender = sender.strip()
        language = _global_language

        # Resolve sender's account from roster
        self._popup_account = ''
        self._popup_chat_roster_entry = None
        idx = self._get_roster_idx_for_sender(self._pressed_chat_sender)
        if idx is not None:
            self._popup_chat_roster_entry = self._roster_snapshot[idx]
            self._popup_account = self._popup_chat_roster_entry.get('display_string', '')
            _popup_aliases = self._roster_aliases.get(idx, set())
        else:
            # Fallback to stored playerinfo
            match = _get_playerinfo_match(self._pressed_chat_sender)
            if match is not None:
                account = match.get('display_string', '')
                # If the player rejoined, link the old message
                roster_idx = self._get_roster_idx_for_sender(account)
                if roster_idx is not None:
                    self._popup_chat_roster_entry = self._roster_snapshot[roster_idx]
                    self._popup_account = account
                    _popup_aliases = self._roster_aliases.get(roster_idx, set())
                else:
                    self._popup_chat_roster_entry = match
                    self._popup_account = account
                    _popup_aliases = aliases_from_roster_entry(match)
            else:
                _popup_aliases = set()
        self._popup_account_aliases = _popup_aliases
        blocked = is_blocked(self._popup_account, aliases=_popup_aliases) if self._popup_account else False
        'remove_blacklist' if blocked else 'add_blacklist'
        get_lang_text('PartyWindow.unblockUser' if blocked else 'PartyWindow.addBlacklist')

        _entry = self._popup_chat_roster_entry
        _is_host_entry = _entry is not None and _entry.get('client_id') == -1
        _is_self_entry = False
        try:
            plus = babase.app.plus
            if plus is not None:
                raw_local = plus.get_v1_account_display_string()
                if raw_local:
                    local_acc = _normalize_account_name(raw_local).strip()
                    if self._popup_account:
                        _is_self_entry = local_acc == self._popup_account.strip()
                    if not _is_self_entry:
                        sender_str = self._pressed_chat_sender.strip()
                        _is_self_entry = sender_str in (local_acc, raw_local.strip())
        except Exception:
            pass
        _restrict = _is_host_entry or _is_self_entry

        choices = ['chat_translate', 'chat_copy', 'chat_insert']
        choices_display = _creat_Lstr_list([
            language.get_text('ChatPopup.translateText'),
            language.get_text('ChatPopup.copyText'),
            language.get_text('ChatPopup.insertText'),
        ])
        self._pressed_dm_uid = None
        if not _restrict:
            dm_uid = self._uid_for_account(self._popup_account) if self._popup_account else None
            if dm_uid:
                self._pressed_dm_uid = dm_uid
                choices.append('chat_dm')
                choices_display.append(
                    babase.Lstr(value=language.get_text('ChatPopup.directMessage'))
                )
        if _entry and not _restrict:
            choices.append('chat_player')
            choices_display.append(babase.Lstr(value=language.get_text('ChatPopup.playerOption')))

        highlight: dict[int, tuple] = {}
        if self._pressed_dm_uid and self._pressed_dm_uid not in get_online_friend_ids():
            highlight[choices.index('chat_dm')] = (0.4, 0.4, 0.4)

        pos = (
            widget.get_screen_space_center()
            if widget and widget.exists()
            else (400.0, 300.0)
        )
        pos = (pos[0] * 1.1, pos[1])

        self._popup_type = 'chat_msg'
        _ThemedPopupMenu(
            position=pos,
            scale=_get_popup_window_scale(),
            choices=choices,
            choices_display=choices_display,
            current_choice=choices[0],
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
            highlight_choices=highlight if highlight else None,
        )

    def _toggle_name_display(self) -> None:
        if self._icon_button is None or not self._icon_button.exists():
            return
        if not bs.get_game_roster():
            return

        self._roster_show_account = not self._roster_show_account

        if self._roster_show_account:
            self._profile_icon_tex = 'achievementTeamPlayer'
        else:
            self._profile_icon_tex = 'achievementSharingIsCaring'
        self._check_party_state()

        # Rebuild roster
        self._roster = []
        self._roster_layout_dirty = True
        self._update()

        bui.getsound('gunCocking').play()

    def _apply_account_names(self) -> None:
        roster: list = getattr(self, '_roster', [])
        name_widgets: list = getattr(self, '_name_widgets', [])
        if not roster or not name_widgets:
            return

        for idx, entry in enumerate(roster):
            if entry.get('client_id') == -1:
                continue
            widget_idx = self._name_widget_index(idx)
            if widget_idx >= len(name_widgets):
                break
            widget = name_widgets[widget_idx]
            if widget.exists():
                client_id = entry.get('client_id', '')
                name = _normalize_account_name(entry['display_string'])
                bui.textwidget(
                    edit=widget,
                    text=f'{name} ({client_id})' if client_id != '' else name,
                )

    def _keep_visible_when_hidden(self, idx: int) -> bool:
        if not self._roster or idx >= len(self._roster):
            return False
        return _get_entry_category_for_entry(self._roster[idx]) != 99

    def _get_entry_category(self, idx: int) -> int:
        """Returns sort category: 0=host, 1=self, 2=friend, 3=nicknamed, 99=hidden"""
        if not self._roster or idx >= len(self._roster):
            return 99
        return self._roster_category.get(idx, 99)

    def _get_sender_category(self, sender: str) -> int:
        """Return category for a chat sender using cached roster data"""
        if not sender or not self._roster:
            return 99
        idx = self._get_roster_idx_for_sender(sender)
        if idx is None:
            return 99
        return self._roster_category.get(idx, 99)

    def _apply_filtered_roster_layout(self) -> None:
        """Reposition name widgets showing only host/self/friends/nicknamed entries"""
        if not self._roster or not self._name_widgets:
            return
        total = min(len(self._roster), len(self._name_widgets))
        visible = sorted(
            (self._roster_category.get(i, 99), i)
            for i in range(total)
            if self._roster_category.get(i, 99) < 99
        )
        hidden_indices = [
            i for i in range(total)
            if self._roster_category.get(i, 99) == 99
        ]

        accent = _global_theme.get_color('COLOR_ACCENT')
        self._get_cached_friend_names()
        all_players = self._get_cached_all_players()
        show_nickname = not self._roster_show_account

        n = len(visible)
        c_height = 24
        is_small = bui.app.ui_v1.uiscale is bui.UIScale.SMALL

        if n == 0:
            for i in hidden_indices:
                w = self._name_widgets[i]
                if w.exists():
                    bui.textwidget(edit=w, text='', position=(-1000, -1000))
            bui.scrollwidget(
                edit=self._scrollwidget,
                size=(self._scroll_width, self._compute_scroll_height(0)),
                position=(37, 80),
            )
            return

        columns = 1 if n == 1 else 2 if n == 2 else 3
        rows = int(math.ceil(n / columns))
        c_width = (self._width * 0.9) / max(3, columns)
        c_width_total = c_width * columns
        c_height * rows
        y_offset = 20 if is_small else 0

        for display_idx, (cat, orig_idx) in enumerate(visible):
            yr = display_idx // columns
            xr = display_idx % columns
            px = self._width * 0.5 - c_width_total * 0.5 + c_width * xr + 12
            py = self._height - 65 - c_height * yr - 15 + y_offset
            w_idx = self._name_widget_index(orig_idx)
            if w_idx >= len(self._name_widgets):
                continue
            w = self._name_widgets[w_idx]
            if not w.exists():
                continue
            entry = self._roster[orig_idx]
            acc = entry.get('display_string', '')
            entry_aliases = self._roster_aliases.get(orig_idx, set())
            if cat == 0 or cat == 1:
                color = accent
            elif cat == 2:
                color = (0.3, 1.0, 0.4)
            else:
                color = (1.0, 0.6, 0.2)
            if acc and is_blocked(acc, aliases=entry_aliases):
                color = (1.0, 0.3, 0.3)

            edits: dict = {
                'position': (px, py),
                'scale': 0.55 if is_small else 0.65,
                'color': color,
                'h_align': 'center',
            }
            nickname = ''
            if show_nickname and acc:
                players_list = entry.get('players', [])
                if any(p.get('name_full') for p in players_list):
                    real_name = _normalize_account_name(acc)
                    player_data = all_players.get(real_name) or all_players.get(acc)
                    if player_data:
                        nickname = (player_data.get('nickname') or '').strip()
            if nickname:
                edits['text'] = _fmt_nickname(nickname)
            bui.textwidget(edit=w, **edits)

        for orig_idx in hidden_indices:
            w_idx = self._name_widget_index(orig_idx)
            if w_idx >= len(self._name_widgets):
                continue
            w = self._name_widgets[w_idx]
            if w.exists():
                bui.textwidget(edit=w, text='', position=(-1000, -1000))

        bui.scrollwidget(
            edit=self._scrollwidget,
            size=(self._scroll_width, self._compute_scroll_height(n)),
            position=(37, 80),
        )

    def _on_title_click(self) -> None:
        self._roster_hidden = not self._roster_hidden
        bui.app.config[CFG_NAME_ROSTER_HIDDEN] = {
            'server': self._last_recorded_server,
            'hidden': self._roster_hidden,
        }
        bui.app.config.commit()
        self._invalidate_roster_cache()
        self._roster = None
        if self._roster_hidden:
            self._update()
            self._apply_filtered_roster_layout()
            self._reload_chat_messages()
        else:
            self._update()
            self._reload_chat_messages()
        bui.getsound('click01').play()

    def _filter_chat_messages(self) -> None:
        """Remove existing chat messages from senders hidden by roster filter"""
        if not self._roster_hidden:
            return
        hidden = self._get_cached_hidden_senders()
        kept_texts: list[bui.Widget] = []
        kept_raw: list[str] = []
        kept_senders: list[str | None] = []
        kept_rows: list[bui.Widget] = []
        rows = self._chat_rows
        for i, (txt, raw, sender) in enumerate(zip(
            self._chat_texts, self._chat_raw_msgs, self._chat_senders
        )):
            if sender is not None and _normalize_identifier(sender) in hidden:
                if txt.exists():
                    txt.delete()
                if i < len(rows) and rows[i].exists():
                    rows[i].delete()
            else:
                kept_texts.append(txt)
                kept_raw.append(raw)
                kept_senders.append(sender)
                if i < len(rows):
                    kept_rows.append(rows[i])
        self._chat_texts = kept_texts
        self._chat_raw_msgs = kept_raw
        self._chat_senders = kept_senders
        self._chat_rows = kept_rows

    def _reload_chat_messages(self) -> None:
        for txt in self._chat_texts:
            if txt.exists():
                txt.delete()
        for row in self._chat_rows:
            if row.exists():
                row.delete()
        self._chat_rows = []
        self._chat_icons.clear()
        self._chat_texts, self._chat_raw_msgs, self._chat_senders = [], [], []
        all_msgs = list(bs.get_chat_messages())
        visible_msgs = self._filter_messages_for_hidden_roster(all_msgs)
        max_visible = self._get_max_visible_chat_messages()
        self._start_batch_message_load(visible_msgs[-max_visible:])

    def _on_menu_button_press(self) -> None:
        choices = ['opsiBisu', 'wordCensor', 'recentPlayers']
        choices_display = [
            babase.Lstr(value=get_lang_text('Menu.muteChatsOption')),
            babase.Lstr(value=get_lang_text(
                'GlobalChatMenu.censorOff' if is_word_censor_enabled()
                else 'GlobalChatMenu.censorOn'
            )),
            babase.Lstr(value=get_lang_text('Menu.recentPlayers')),
        ]
        if bool(lparty_config.get(CFG_NAME_USE_AUTORESPONDER, False)):
            choices.append('autoResponder')
            choices_display.append(
                babase.Lstr(value=get_lang_text('Menu.autoResponder'))
            )

        user = get_session().get('user', {})
        if is_staff_role(user.get('role', 'USER')):
            choices.insert(2, 'finder')
            choices_display.insert(
                2, babase.Lstr(value=get_lang_text('Menu.finder'))
            )

        server_name = get_current_server_name()
        if (
            bs.get_connection_to_host_info_2() is not None
            and has_server_chat_log(server_name)
        ):
            choices.insert(1, 'serverLogs')
            choices_display.insert(
                1, babase.Lstr(value=get_lang_text('Menu.serverLogs'))
            )

        choices.append('replays')
        choices_display.append(babase.Lstr(value=get_lang_text('Menu.replays')))

        if bs.get_connection_to_host_info_2() is None:
            choices.append('tint')
            choices_display.append(babase.Lstr(value=get_lang_text('Menu.tint')))

        server_info = bs.get_connection_to_host_info_2()
        if server_info is not None and not server_info.name.startswith('Private Party '):
            is_fav = self._is_favorite(server_info.address, server_info.port)
            fav_key = 'Menu.removeFromFavorites' if is_fav else 'Menu.addToFavorites'
            choices.append('removeFromFavorites' if is_fav else 'addToFavorites')
            choices_display.append(babase.Lstr(value=get_lang_text(fav_key)))

        choices.append('shareMod')
        choices_display.append(babase.Lstr(value=get_lang_text('Menu.shareMod')))

        check_updates_idx: int | None = None
        if bs.get_connection_to_host_info_2() is None:
            check_updates_idx = len(choices)
            choices.append('checkUpdates')
            choices_display.append(babase.Lstr(value=get_lang_text('Menu.checkUpdates')))
            choices.append('changelog')
            choices_display.append(babase.Lstr(value=get_lang_text('Menu.changelog')))
            choices.append('credits')
            choices_display.append(babase.Lstr(value=get_lang_text('Menu.credits')))
            choices.append('getMoreMods')
            choices_display.append(babase.Lstr(value=get_lang_text('Menu.getMoreMods')))

        if self._is_connected():
            stats_button = self._get_stats_button()
            if stats_button is not None:
                if 'serverLogs' in choices:
                    stats_idx = choices.index('serverLogs')
                elif 'wordCensor' in choices:
                    stats_idx = choices.index('wordCensor')
                else:
                    stats_idx = len(choices)
                choices.insert(stats_idx, 'stats')
                choices_display.insert(
                    stats_idx,
                    babase.Lstr(value=get_lang_text('Menu.stats')),
                )

        from ._kick import (
            get_active_vote_request, get_active_vote_target_name,
        )
        kick_vote_idx: int | None = None
        if get_active_vote_request() is not None:
            target = get_active_vote_target_name()
            if target:
                kick_label = get_lang_text('Kick.menu_target').format(
                    name=target)
            else:
                kick_label = get_lang_text('Kick.menu')
            kick_vote_idx = 1
            choices.insert(kick_vote_idx, 'kickVote')
            choices_display.insert(
                kick_vote_idx, babase.Lstr(value=kick_label))

        highlight: dict[int, tuple] = {}
        if kick_vote_idx is not None:
            highlight[kick_vote_idx] = (1.0, 0.25, 0.25)
        if self._update_available and check_updates_idx is not None:
            highlight[check_updates_idx] = (0.3, 1.0, 0.3)

        _ThemedPopupMenu(
            position=self._menu_button.get_screen_space_center(),
            scale=(
                1.55 if bui.app.ui_v1.uiscale is babase.UIScale.SMALL
                else 1.4 if bui.app.ui_v1.uiscale is babase.UIScale.MEDIUM
                else _get_popup_window_scale()
            ),
            width=170.0,
            choices=choices,
            choices_display=choices_display,
            current_choice=choices[0],
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
            scroll_color=_global_theme.get_color('COLOR_ACCENT'),
            highlight_choices=highlight if highlight else None,
        )
        self._popup_type = 'menu'

    def _subscribe_to_theme_changes(self, theme: ReactiveTheme) -> None:
        theme.subscribe('COLOR_BUTTON', self._update_buttons_background_color)
        theme.subscribe('COLOR_PRIMARY', self._update_title_color)
        theme.subscribe('COLOR_SECONDARY', self._update_button_text_color)
        theme.subscribe('COLOR_TERTIARY', self._update_subtitle_color)
        theme.subscribe('COLOR_BACKGROUND', self._update_background_color)
        theme.subscribe('COLOR_ACCENT', self._update_scroll_color)
        theme.subscribe('COLOR_ACCENT', self._update_own_name_color)
        self._theme = theme
        self._color_subscriptions = [
            ('COLOR_BUTTON', self._update_buttons_background_color),
            ('COLOR_PRIMARY', self._update_title_color),
            ('COLOR_SECONDARY', self._update_button_text_color),
            ('COLOR_TERTIARY', self._update_subtitle_color),
            ('COLOR_BACKGROUND', self._update_background_color),
            ('COLOR_ACCENT', self._update_scroll_color),
            ('COLOR_ACCENT', self._update_own_name_color),
        ]

    def _subscribe_to_visibility_changes(self, vis) -> None:
        vis.subscribe('chat_view_button', self._on_chat_view_visibility)
        vis.subscribe('server_manager', self._on_server_manager_visibility)
        vis.subscribe('ping_button', self._on_ping_button_visibility)
        vis.subscribe('ip_button', self._on_ip_button_visibility)
        vis.subscribe('profile_button', self._on_profile_button_visibility)
        vis.subscribe('gather_button', self._on_gather_button_visibility)
        vis.subscribe('search_button', self._on_search_button_visibility)
        vis.subscribe('chats_button', self._on_chats_button_visibility)
        vis.subscribe('friends_button', self._on_friends_button_visibility)
        vis.subscribe('achievements_button', self._on_achievements_button_visibility)
        vis.subscribe('camera_button', self._on_camera_button_visibility)
        vis.subscribe('translate_button', self._on_translate_button_visibility)
        vis.subscribe('nav_messages', self._on_nav_messages_visibility)
        self._visibility = vis
        self._visibility_subscriptions = [
            ('chat_view_button', self._on_chat_view_visibility),
            ('server_manager', self._on_server_manager_visibility),
            ('ping_button', self._on_ping_button_visibility),
            ('ip_button', self._on_ip_button_visibility),
            ('profile_button', self._on_profile_button_visibility),
            ('gather_button', self._on_gather_button_visibility),
            ('search_button', self._on_search_button_visibility),
            ('chats_button', self._on_chats_button_visibility),
            ('friends_button', self._on_friends_button_visibility),
            ('achievements_button', self._on_achievements_button_visibility),
            ('camera_button', self._on_camera_button_visibility),
            ('translate_button', self._on_translate_button_visibility),
            ('nav_messages', self._on_nav_messages_visibility),
        ]

    def _subscribe_to_language_changes(self, language: ReactiveLanguage) -> None:
        language.subscribe('PartyWindow.title', self._update_title_text)
        language.subscribe('PartyWindow.emptyStr', self._update_empty_str)
        language.subscribe('PartyWindow.emptyStr2', self._update_empty_str2)
        language.subscribe('Button.trans', self._update_trans_button_label)
        language.subscribe('PartyWindow.chatMuted', self._update_chat_muted_text)
        self._language = language
        self._language_subscriptions = [
            ('PartyWindow.title', self._update_title_text),
            ('PartyWindow.emptyStr', self._update_empty_str),
            ('PartyWindow.emptyStr2', self._update_empty_str2),
            ('Button.trans', self._update_trans_button_label),
            ('PartyWindow.chatMuted', self._update_chat_muted_text),
        ]

    def _open_server_manager(self) -> None:
        if self._server_manager_window is not None:
            try:
                self._server_manager_window._close()
            except Exception:
                pass
        from ._servermanager import ServerManagerWindow
        self._server_manager_window = ServerManagerWindow()

    def _on_chat_view_button_press(self) -> None:
        show_cid = lparty_config.get(CFG_NAME_CHAT_VIEWER_SHOW_CID, False)
        cid_text = get_lang_text('chatHideCid' if show_cid else 'chatShowCid')

        view_type = lparty_config.get(CFG_NAME_CHAT_VIEWER_TYPE, False)
        current = {
            CHAT_VIEW_TYPE_PROFILE: 'chatViewProfile',
            CHAT_VIEW_TYPE_ACCOUNT: 'chatViewAccount',
            CHAT_VIEW_TYPE_MULTI: 'chatViewMulti',
        }.get(view_type, 'chatViewOff')

        choices = [
            'chatShowOrHideCid',
            'chatViewProfile',
            'chatViewAccount',
            'chatViewMulti',
            'chatViewOff',
        ]
        choices_display = _creat_Lstr_list([
            cid_text,
            get_lang_text('chatViewProfile'),
            get_lang_text('chatViewAccount'),
            get_lang_text('chatViewMulti'),
            get_lang_text('chatViewOff'),
        ])
        highlight: dict[int, tuple[float, float, float]] = {}
        if current in choices:
            highlight[choices.index(current)] = (0.3, 1.0, 0.3)
        self._popup_type = 'chat_view'
        _ThemedPopupMenu(
            position=self._chat_view_button.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            width=170,
            choices=choices,
            choices_display=choices_display,
            highlight_choices=highlight if highlight else None,
            current_choice=current,
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
            scroll_color=_global_theme.get_color('COLOR_ACCENT'),
        )

    def _format_chat_sender(self, sender: str) -> str:
        idx = self._get_roster_idx_for_sender(sender)
        if idx is not None:
            return _format_sender(
                sender,
                match=self._roster_snapshot[idx],
                all_players=self._get_cached_all_players(),
            )
        # Fallback to stored playerinfo
        match = self._sender_match_cache.get(sender)
        if match is None:
            match = _get_playerinfo_match(sender)
            self._sender_match_cache[sender] = match
        return _format_sender(
            sender,
            match=match,
            all_players=self._get_cached_all_players(),
        )

    def _refresh_chat(self) -> None:
        self._refreshing_chat = True
        self._nav_idx = -1
        self._nav_prev_idx = -1
        self._nav_prev_widget = None
        self._chat_raw_msgs.clear()
        self._chat_senders.clear()
        while self._chat_texts:
            txt = self._chat_texts.pop(0)
            if txt.exists():
                txt.delete()
        while self._chat_rows:
            row = self._chat_rows.pop(0)
            if row.exists():
                row.delete()
        self._chat_icons.clear()
        self._invalidate_friend_cache()
        all_msgs = list(bs.get_chat_messages())
        visible_msgs = self._filter_messages_for_hidden_roster(all_msgs)
        max_visible = self._get_max_visible_chat_messages()
        to_load = visible_msgs[-max_visible:]
        for msg in to_load:
            self._add_msg(msg)
        babase.apptimer(0.3, bui.WeakCallStrict(self._end_chat_refresh))

    def _end_chat_refresh(self) -> None:
        self._refreshing_chat = False

    def refresh_after_nickname_change(self) -> None:
        self._invalidate_roster_cache()
        self._refresh_chat()
        self._roster = None
        self._update()

    def refresh_chat_colors(self) -> None:
        for i, widget in enumerate(self._chat_texts):
            if not widget.exists():
                continue
            sender = self._chat_senders[i] if i < len(self._chat_senders) else None
            bui.textwidget(edit=widget, color=_sender_chat_color(sender))

    def _translate_chat_widget(self, msg: str, widget: bui.Widget | None) -> None:
        sender_part, _, message_part = msg.partition(': ')
        if not message_part:
            translate_widget_text(msg, widget)
            return
        sender_part = sender_part.strip()
        prefix = self._format_chat_sender(sender_part) + ': '
        text_to_translate = ''.join(c for c in message_part if ord(c) < 0xF000).strip()
        if text_to_translate:
            translate_widget_text(text_to_translate, widget, prefix=prefix)

    def _on_translate_button_press(self) -> None:
        if not self._translate_button_armed:
            self._translate_button_armed = True
            babase.apptimer(0.3, self._translate_text_field)
        else:
            self._translate_button_armed = False
            TranslationSettings()

    def _translate_text_field(self) -> None:
        if not self._translate_button_armed:
            return
        self._translate_button_armed = False
        content = bui.textwidget(query=self._text_field)
        if not content or not content.strip():
            from ._bauiv1x import Toast
            bui.getsound('frosty02').play()
            existing = getattr(self, '_translate_toast', None)
            if existing and not existing.transitioning_out:
                existing.dismiss()
            self._translate_toast = Toast(
                parent=self._root_widget,
                text=get_lang_text('translateHintDoublePress'),
            )
            return
        translate_widget_text(
            content,
            self._text_field,
            source_key=CFG_NAME_TRANSLATE_SOURCE_TEXT_FIELD,
            destination_key=CFG_NAME_TRANSLATE_DESTINATION_TEXT_FIELD,
        )

    def _send_chat_message(self) -> None:
        if babase.app.config.get(_CFG_CHAT_MUTED, False):
            bui.getsound('error').play()
            return
        text = str(bui.textwidget(query=self._text_field)).strip()
        if not text:
            self._show_quick_respond_window()
            return
        if self._is_ping_all_command(text):
            self._send_ping_all()
            bui.textwidget(edit=self._text_field, text='')
            try:
                if get_save_chat_text():
                    clear_saved_chat_text('party')
            except Exception:
                pass
            return
        if self._is_dm_command(text):
            self._send_direct_message(text)
            return
        for chunk in self._split_dm_body(text):
            bs.chatmessage(chunk)
        bui.textwidget(edit=self._text_field, text='')
        try:
            if get_save_chat_text():
                clear_saved_chat_text('party')
        except Exception:
            pass

    def _ping_all_command(self) -> str:
        cmd = str(
            lparty_config.get(
                CFG_NAME_PING_ALL_COMMAND, PING_ALL_COMMAND_DEFAULT
            )
        ).strip()
        return cmd or PING_ALL_COMMAND_DEFAULT

    def _is_ping_all_command(self, text: str) -> bool:
        cmd = self._ping_all_command()
        return bool(cmd) and text.strip().casefold() == cmd.casefold()

    def _send_ping_all(self) -> None:
        from . import _stats

        _stats.fetch_stats_page(partial(_ping_all_page, self._ping_all_command()))

    @staticmethod
    def _split_dm_body(text: str) -> list[str]:
        chunks: list[str] = []
        while len(text) > 64:
            chunks.append(text[:63] + '-')
            text = text[63:]
        chunks.append(text)
        return chunks

    def _dm_command_format(self) -> str:
        fmt = str(lparty_config.get(CFG_NAME_DM_MSG_FORMAT, DM_MSG_FORMAT_DEFAULT))
        if '{}' not in fmt or not fmt.startswith('/'):
            return DM_MSG_FORMAT_DEFAULT
        return fmt

    def _dm_command_probe(self) -> str:
        return self._dm_command_format().partition('{}')[0].rstrip()

    def _is_dm_command(self, text: str) -> bool:
        probe = self._dm_command_probe()
        if not probe or not text.startswith(probe):
            return False
        rest = text[len(probe):]
        return not rest or rest[0].isspace()

    def _parse_dm_command(self, text: str) -> tuple[str, str] | None:
        """Split an outgoing text into (account, body) when it is a DM command."""
        if not self._is_dm_command(text):
            return None
        rest = text[len(self._dm_command_probe()):].lstrip()
        if not rest:
            return None
        _, _, suffix = self._dm_command_format().partition('{}')
        if suffix and suffix in rest:
            account, _, body = rest.partition(suffix)
        else:
            account, _, body = rest.partition(' ')
        account = account.strip()
        body = body.strip()
        if not account:
            return None
        return account, body

    @staticmethod
    def _dm_friend_nickname(uid: str) -> str:
        try:
            for friend in get_cached_friends():
                if str(friend.get('friend_uid') or '') == uid:
                    nick = str(friend.get('friend_nickname') or '').strip()
                    if nick:
                        return nick
        except Exception:
            pass
        return ''

    def _insert_direct_message_command(self) -> None:
        uid = getattr(self, '_pressed_dm_uid', None)
        if not uid:
            return
        if uid not in get_online_friend_ids():
            babase.screenmessage(
                get_lang_text('ChatPopup.directMessageOffline'),
                color=(1.0, 0.45, 0.45),
            )
            bui.getsound('error').play()
            return
        account = _strip_logo_chars(str(getattr(self, '_popup_account', '')))
        if not account:
            return
        fmt = self._dm_command_format()
        try:
            insert = fmt.format(account)
        except Exception:
            insert = DM_MSG_FORMAT_DEFAULT.format(account)
        if insert and not insert[-1].isspace():
            insert += ' '
        self._append_to_chat(insert)

    def _send_direct_message(self, text: str) -> None:
        parsed = self._parse_dm_command(text)
        if parsed is None:
            babase.screenmessage(
                get_lang_text('Settings.dmMsgFormatHint'),
                color=(1.0, 0.45, 0.45),
            )
            bui.getsound('error').play()
            return
        account, body = parsed
        uid = self._uid_for_account(account)
        if uid is None:
            babase.screenmessage(
                get_lang_text('ChatPopup.playerNotFound'), color=(1.0, 0.5, 0.5)
            )
            bui.getsound('error').play()
            return
        if uid not in get_online_friend_ids():
            babase.screenmessage(
                get_lang_text('ChatPopup.directMessageOffline'), color=(1.0, 0.45, 0.45)
            )
            bui.getsound('error').play()
            return
        if not body:
            babase.screenmessage(get_lang_text('dmEmptyMessage'), color=(1.0, 0.3, 0.3))
            bui.getsound('error').play()
            return

        user = get_session().get('user', {})
        my_id = str(user.get('uid', ''))
        my_name = str(user.get('name', '?'))
        my_nick = str(user.get('nickname') or '').strip() or my_name
        fnick = self._dm_friend_nickname(uid) or account
        chunks = self._split_dm_body(body)

        def _run() -> None:
            failed = False
            for i, chunk in enumerate(chunks):
                msg_id = f'dm_{int(time.time() * 1000)}_{i}'
                if not ensure_friends_session().send_dm(uid, chunk, msg_id):
                    failed = True
                    break

            def _apply() -> None:
                if failed:
                    babase.screenmessage(
                        get_lang_text('DM.sendFailed'), color=(1.0, 0.3, 0.3)
                    )
                    bui.getsound('error').play()
                    return
                for chunk in chunks:
                    try:
                        append_dm_message(uid, fnick, my_id, my_nick, chunk)
                    except Exception:
                        pass
                if self._text_field is not None and self._text_field.exists():
                    bui.textwidget(edit=self._text_field, text='')
                try:
                    if get_save_chat_text():
                        clear_saved_chat_text('party')
                except Exception:
                    pass
                babase.screenmessage(get_lang_text('ChatPopup.directMessageSent'))
                bui.getsound('swish').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _show_quick_respond_window(self) -> None:
        choices = load_quick_responds()
        edit_order_text = f'*** {get_lang_text("QuickRespond.editOrder")} ***'
        choices.insert(0, edit_order_text)
        send_btn = getattr(self, '_send_button', None)
        if send_btn is None or not send_btn.exists():
            return
        self._popup_type = 'quickRespond'
        _ThemedPopupMenu(
            position=send_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=choices,
            current_choice=choices[-1],
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
            scroll_color=_global_theme.get_color('COLOR_ACCENT'),
            scroll_threshold=4,
        )

    def _show_icons_popup(self) -> None:
        self._popup_type = 'icons'
        _ThemedPopupMenu(
            position=self._icons_button.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=_SPECIAL_CHARS,
            current_choice='',
            width=80.0,
            maxwidth=80.0,
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
            scroll_color=_global_theme.get_color('COLOR_ACCENT')
        )

    def _append_to_chat(self, text: str) -> None:
        if not hasattr(self, '_text_field') or not self._text_field.exists():
            return
        current = bui.textwidget(query=self._text_field)
        bui.textwidget(edit=self._text_field, text=current + text)

    _NAV_MARK = '>> '

    def _nav_restore_prev(self) -> None:
        if self._nav_prev_widget and self._nav_prev_widget.exists():
            raw = (
                self._chat_raw_msgs[self._nav_prev_idx]
                if 0 <= self._nav_prev_idx < len(self._chat_raw_msgs)
                else ''
            )
            sender = (
                self._chat_senders[self._nav_prev_idx]
                if 0 <= self._nav_prev_idx < len(self._chat_senders)
                else None
            )
            color = _sender_chat_color(sender)
            bui.textwidget(
                edit=self._nav_prev_widget,
                text=raw,
                color=color,
            )
        self._nav_prev_widget = None
        self._nav_prev_idx = -1

    def _nav_apply_highlight(self, widget: bui.Widget, idx: int) -> None:
        raw = self._chat_raw_msgs[idx] if 0 <= idx < len(self._chat_raw_msgs) else ''
        highlighted = self._NAV_MARK + raw
        color = _global_theme.get_color('COLOR_TERTIARY')
        bui.textwidget(
            edit=widget,
            text=highlighted,
            color=color,
        )
        queried = str(bui.textwidget(query=widget))
        self._nav_prev_widget = widget
        self._nav_prev_idx = idx

    def _previous_message(self) -> None:
        if not self._chat_texts:
            return
        if self._nav_idx == -1:
            self._nav_idx = len(self._chat_texts) - 1
        else:
            self._nav_idx -= 1
            if self._nav_idx < 0:
                self._nav_idx = -1
                self._nav_restore_prev()
                bui.textwidget(edit=self._text_field, text='')
                return
        raw = self._chat_raw_msgs[self._nav_idx] if self._nav_idx < len(self._chat_raw_msgs) else ''
        widget = self._chat_texts[self._nav_idx]
        bui.containerwidget(
            edit=self._columnwidget, visible_child=self._chat_row_at(self._nav_idx, widget)
        )
        self._nav_restore_prev()
        self._nav_apply_highlight(widget, self._nav_idx)
        bui.textwidget(edit=self._text_field, text=raw)

    def _chat_row_at(self, idx: int, fallback: bui.Widget) -> bui.Widget:
        if 0 <= idx < len(self._chat_rows):
            row = self._chat_rows[idx]
            if row.exists():
                return row
        return fallback

    def _next_message(self) -> None:
        if not self._chat_texts:
            return
        if self._nav_idx == -1:
            self._nav_idx = 0
        else:
            self._nav_idx += 1
            if self._nav_idx >= len(self._chat_texts):
                self._nav_idx = -1
                self._nav_restore_prev()
                bui.textwidget(edit=self._text_field, text='')
                return
        raw = self._chat_raw_msgs[self._nav_idx] if self._nav_idx < len(self._chat_raw_msgs) else ''
        widget = self._chat_texts[self._nav_idx]
        bui.containerwidget(
            edit=self._columnwidget, visible_child=self._chat_row_at(self._nav_idx, widget)
        )
        self._nav_restore_prev()
        self._nav_apply_highlight(widget, self._nav_idx)
        bui.textwidget(edit=self._text_field, text=raw)

    def _on_nav_clear(self) -> None:
        self._nav_idx = -1
        self._nav_restore_prev()
        bui.textwidget(edit=self._text_field, text='')

    def _ip_port_msg(self) -> None:
        info = bs.get_connection_to_host_info_2()
        if info and info.address and info.port:
            bui.textwidget(edit=self._text_field, text=f'{info.address}:{info.port}')
        else:
            bui.getsound('error').play()

    def _open_gather(self) -> None:
        clear_active_party_window(self)
        self._window_open = False
        self._party_check_timer = None
        self._menu_flash_timer = None
        self._unsubscribe_all_changes()
        if self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_left')
            root = self._root_widget
            babase.apptimer(0.5, root.delete)
        from . import _gather as _gm
        import bauiv1lib.gather as _bgather
        if _gm._orig_gather_window is None:
            _gm._orig_gather_window = _bgather.GatherWindow
        _bgather.GatherWindow = GatherModified
        GatherModified(transition='in_left', from_party=True)

    def _update_background_color(self, new_color: tuple) -> None:
        self.background_color = new_color
        if self._root_widget and self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, color=new_color)

    def _update_scroll_color(self, new_color: tuple) -> None:
        if self._scrollwidget and self._scrollwidget.exists():
            bui.scrollwidget(edit=self._scrollwidget, color=new_color)

    def _update_own_name_color(self, new_color: tuple) -> None:
        name_w = getattr(self, '_own_roster_name', None)
        if name_w is not None and name_w.exists():
            bui.textwidget(edit=name_w, color=new_color)

    def _update_buttons_background_color(self, new_color: tuple) -> None:
        self.button_color = new_color
        for btn in [
            getattr(self, '_close_button', None),
            getattr(self, '_chat_view_button', None),
            getattr(self, '_search', None),
            getattr(self, '_chats', None),
            getattr(self, '_friends', None),
            getattr(self, '_camera', None),
            getattr(self, '_icons_button', None),
            getattr(self, '_translate_button', None),
            getattr(self, '_settings_button', None),
            getattr(self, '_ping_button', None),
            getattr(self, '_icon_button', None),
            getattr(self, '_ip_button', None),
            getattr(self, '_gather_button', None),
            getattr(self, '_next_button', None),
            getattr(self, '_previous_button', None),
            getattr(self, '_nav_clear_button', None),
        ]:
            if btn and btn.exists():
                bui.buttonwidget(edit=btn, color=new_color)

    def _update_title_color(self, new_color: tuple) -> None:
        self.title_color = new_color
        txt = getattr(self, '_title_text', None)
        if txt and txt.exists():
            bui.textwidget(edit=txt, color=new_color)

    def _update_button_text_color(self, new_color: tuple) -> None:
        self.subtitle_color = new_color
        for btn in [
            getattr(self, '_search', None),
            getattr(self, '_chats', None),
            getattr(self, '_friends', None),
            getattr(self, '_camera', None),
            getattr(self, '_translate_button', None),
        ]:
            if btn and btn.exists():
                bui.buttonwidget(edit=btn, textcolor=new_color)
        self.bg_color = new_color
        txt = getattr(self, '_empty_str', None)
        if txt and txt.exists():
            bui.textwidget(edit=txt, color=new_color)

    def _update_subtitle_color(self, new_color: tuple) -> None:
        self.text_color = new_color
        txt = getattr(self, '_empty_str_2', None)
        if txt and txt.exists():
            bui.textwidget(edit=txt, color=new_color)

    def _update_title_text(self, new_text: str) -> None:
        if bs.get_game_roster():
            return
        txt = getattr(self, '_title_text', None)
        if txt and txt.exists():
            bui.textwidget(edit=txt, text=new_text)

    def _update_empty_str(self, new_text: str) -> None:
        if bs.get_game_roster():
            return
        txt = getattr(self, '_empty_str', None)
        if txt and txt.exists():
            bui.textwidget(edit=txt, text=new_text)

    def _update_empty_str2(self, new_text: str) -> None:
        if bs.get_game_roster():
            return
        txt = getattr(self, '_empty_str_2', None)
        if txt and txt.exists():
            bui.textwidget(edit=txt, text=new_text)

    def _update_chat_muted_text(self, new_text: str) -> None:
        w = getattr(self, '_lparty_muted_text', None)
        if w and w.exists():
            bui.textwidget(edit=w, text=new_text)

    def _update_trans_button_label(self, new_text: str) -> None:
        btn = getattr(self, '_translate_button', None)
        if btn and btn.exists():
            bui.buttonwidget(edit=btn, label=new_text)

    def _show_camera_popup(self) -> None:
        self._popup_type = 'camera'
        _ThemedPopupMenu(
            position=self._camera.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            width=160.0,
            choices=['cameraSet', 'cameraGet'],
            choices_display=_creat_Lstr_list([
                get_lang_text('Camera.setCamera'),
                get_lang_text('Camera.getCamera'),
            ]),
            current_choice='cameraSet',
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
            scroll_color=_global_theme.get_color('COLOR_ACCENT'),
        )

    def _unsubscribe_theme_changes(self) -> None:
        if hasattr(self, '_color_subscriptions') and hasattr(self, '_theme'):
            for color_name, callback in self._color_subscriptions:
                self._theme.unsubscribe(color_name, callback)
            self._color_subscriptions.clear()

    def _unsubscribe_language_changes(self) -> None:
        if hasattr(self, '_language_subscriptions') and hasattr(self, '_language'):
            for text_key, callback in self._language_subscriptions:
                self._language.unsubscribe(text_key, callback)
            self._language_subscriptions.clear()

    def _unsubscribe_visibility_changes(self) -> None:
        if hasattr(self, '_visibility_subscriptions') and hasattr(self, '_visibility'):
            for key, callback in self._visibility_subscriptions:
                self._visibility.unsubscribe(key, callback)
            self._visibility_subscriptions.clear()

    def _on_chat_view_visibility(self, visible: bool) -> None:
        if self._in_game and self._party_ui_active():
            if visible:
                if self._chat_view_button is None or not self._chat_view_button.exists():
                    icon_btn_size = (32, 32)
                    self._chat_view_button = bui.buttonwidget(
                        parent=self._root_widget,
                        size=icon_btn_size,
                        scale=self._btn_scale,
                        label='',
                        button_type='square',
                        autoselect=False,
                        color=self.button_color,
                        position=(0, 0),
                        on_activate_call=self._on_chat_view_button_press,
                    )
                    self._center_icon('chat_view', self._chat_view_button, 'inventoryIcon', 0)
            else:
                if self._chat_view_button is not None and self._chat_view_button.exists():
                    self._chat_view_button.delete()
                self._chat_view_button = None
        self._reposition_right_buttons()

    def _on_server_manager_visibility(self, visible: bool) -> None:
        if visible:
            if self._server_manager_btn is None or not self._server_manager_btn.exists():
                uiscale = bui.app.ui_v1.uiscale
                self._server_manager_btn = bui.buttonwidget(
                    parent=self._root_widget,
                    size=(28, 28),
                    scale=self._btn_scale,
                    label='',
                    texture=bui.gettexture('ouyaUButton'),
                    color=(1, 1, 1),
                    position=(
                        self._width - 59 if uiscale is bui.UIScale.SMALL else (self._width - 30 if uiscale is bui.UIScale.MEDIUM else self._width - 47) - 50,
                        self._height - 29 if uiscale is bui.UIScale.SMALL else self._height - 42,
                    ),
                    on_activate_call=self._open_server_manager,
                )
        else:
            if self._server_manager_btn is not None and self._server_manager_btn.exists():
                self._server_manager_btn.delete()
            self._server_manager_btn = None

    def _on_ping_button_visibility(self, visible: bool) -> None:
        if not visible:
            if self._ping_button is not None and self._ping_button.exists():
                self._ping_button.delete()
            self._ping_button = None

    def _on_ip_button_visibility(self, visible: bool) -> None:
        if not visible:
            if self._ip_button is not None and self._ip_button.exists():
                self._ip_button.delete()
            self._ip_button = None

    def _on_profile_button_visibility(self, visible: bool) -> None:
        if not visible:
            if self._profile_button is not None and self._profile_button.exists():
                self._profile_button.delete()
            self._profile_button = None

    def _on_gather_button_visibility(self, visible: bool) -> None:
        if not visible:
            if self._gather_button is not None and self._gather_button.exists():
                self._gather_button.delete()
            self._gather_button = None

    def _on_search_button_visibility(self, visible: bool) -> None:
        if visible:
            if self._search is None or not self._search.exists():
                icon_btn_size = (32, 32)
                self._search = bui.buttonwidget(
                    parent=self._root_widget,
                    size=icon_btn_size,
                    scale=self._btn_scale,
                    label='',
                    button_type='square',
                    color=self.button_color,
                    position=(0, 0),
                    on_activate_call=lambda: ProfileSearch(self._root_widget),
                )
                self._center_icon('search', self._search, _assets.gtt('search_ic').get(), 0, width_delta=-2.0)
        else:
            if self._search is not None and self._search.exists():
                self._search.delete()
            self._search = None
        self._reposition_right_buttons()

    def _on_chats_button_visibility(self, visible: bool) -> None:
        if visible:
            if self._chats is None or not self._chats.exists():
                _is_small = self.uiscale is babase.UIScale.SMALL
                icon_btn_size = (32, 32)
                self._chats = bui.buttonwidget(
                    parent=self._root_widget,
                    size=icon_btn_size,
                    scale=self._btn_scale,
                    label='',
                    button_type='square',
                    color=self.button_color,
                    position=(0, 0),
                    on_activate_call=lambda: DMWindow(),
                )
                self._center_icon('chats', self._chats, 'quoteBubble', 0)
                _dm_label_x = icon_btn_size[0] * self._btn_scale / 2 - 2 + (2 if _is_small else 0) + (1 if self.uiscale is babase.UIScale.MEDIUM else 0)
                _dm_label_y = icon_btn_size[1] * self._btn_scale / 2
                self._dm_label = bui.textwidget(
                    parent=self._root_widget,
                    position=(_dm_label_x, _dm_label_y),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text='DM',
                    scale=0.45 * self._btn_scale,
                    color=(0.0, 0.0, 0.0),
                )
                _is_medium = self.uiscale is babase.UIScale.MEDIUM
                _dm_badge_size = (int(24 * 0.5) + 5) if _is_small else (int(24 * 0.7) if _is_medium else 24)
                self._dm_badge_img = bui.imagewidget(
                    parent=self._root_widget,
                    position=(0, 0),
                    size=(_dm_badge_size, _dm_badge_size),
                    texture=bui.gettexture('circle'),
                    color=(0.9, 0.1, 0.1),
                    opacity=0.0,
                )
                self._dm_badge_num = bui.textwidget(
                    parent=self._root_widget,
                    position=(0, 0),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text='',
                    scale=0.65 * 0.5 if _is_small else (0.55 * 0.7 if _is_medium else 0.55),
                    color=(1.0, 1.0, 1.0),
                )
                self._update_dm_badge()
                # self._gchat_badge_img = bui.imagewidget(
                #     parent=self._root_widget,
                #     position=(0, 0),
                #     size=(_dm_badge_size - 2, _dm_badge_size - 2),
                #     texture=bui.gettexture('circleZigZag'),
                #     color=(0.62, 0.3, 0.95),
                #     opacity=0.0,
                # )
                
                self._gchat_badge_num = bui.textwidget(
                    parent=self._root_widget,
                    position=(0, 0),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text='',
                    scale=0.65 * 0.5 if _is_small else (0.55 * 0.7 if _is_medium else 0.55),
                    color=(1.0, 1.0, 1.0),
                )
                add_global_unread_listener(self._update_gchat_badge)
                self._update_gchat_badge()
        else:
            if self._chats is not None and self._chats.exists():
                self._chats.delete()
            self._chats = None
            if self._dm_label is not None and self._dm_label.exists():
                self._dm_label.delete()
            self._dm_label = None
            if self._dm_badge_img is not None and self._dm_badge_img.exists():
                self._dm_badge_img.delete()
            self._dm_badge_img = None
            if self._dm_badge_num is not None and self._dm_badge_num.exists():
                self._dm_badge_num.delete()
            self._dm_badge_num = None
            if self._gchat_badge_img is not None and self._gchat_badge_img.exists():
                self._gchat_badge_img.delete()
            self._gchat_badge_img = None
            if self._gchat_badge_num is not None and self._gchat_badge_num.exists():
                self._gchat_badge_num.delete()
            self._gchat_badge_num = None
        self._reposition_right_buttons()

    def _on_friends_button_visibility(self, visible: bool) -> None:
        if visible:
            if self._friends is None or not self._friends.exists():
                icon_btn_size = (32, 32)
                self._friends = bui.buttonwidget(
                    parent=self._root_widget,
                    size=icon_btn_size,
                    scale=self._btn_scale,
                    label='',
                    button_type='square',
                    color=self.button_color,
                    position=(0, 0),
                    on_activate_call=self._show_friends_popup,
                )
                self._center_icon('friends', self._friends, _assets.gtt('friends_ic').get(), 0, fudge=0.0, y_offset=1.0)
                _is_small = self.uiscale is babase.UIScale.SMALL
                _is_medium = self.uiscale is babase.UIScale.MEDIUM
                _online_badge_size = (int(24 * 0.5) + 5) if _is_small else (int(24 * 0.7) if _is_medium else 24)
                self._online_badge_img = bui.imagewidget(
                    parent=self._root_widget,
                    position=(0, 0),
                    size=(_online_badge_size, _online_badge_size),
                    texture=bui.gettexture('circle'),
                    color=(0.08, 0.75, 0.2),
                    opacity=0.0,
                )
                self._online_badge_num = bui.textwidget(
                    parent=self._root_widget,
                    position=(0, 0),
                    size=(0, 0),
                    h_align='center',
                    v_align='center',
                    text='',
                    scale=0.65 * 0.5 if _is_small else (0.55 * 0.7 if _is_medium else 0.55),
                    color=(0.0, 0.0, 0.0),
                )
                self._update_online_badge()
        else:
            if self._friends is not None and self._friends.exists():
                self._friends.delete()
            self._friends = None
            if self._online_badge_img is not None and self._online_badge_img.exists():
                self._online_badge_img.delete()
            self._online_badge_img = None
            if self._online_badge_num is not None and self._online_badge_num.exists():
                self._online_badge_num.delete()
            self._online_badge_num = None
        self._reposition_right_buttons()

    def _on_achievements_button_visibility(self, visible: bool) -> None:
        if visible:
            if self._icons_button is None or not self._icons_button.exists():
                icon_btn_size = (32, 32)
                self._icons_button = bui.buttonwidget(
                    parent=self._root_widget,
                    size=icon_btn_size,
                    scale=self._btn_scale,
                    label='',
                    button_type='square',
                    color=self.button_color,
                    position=(0, 0),
                    on_activate_call=self._show_icons_popup
                )
                self._center_icon('achievements', self._icons_button, 'achievementsIcon', 0)
        else:
            if self._icons_button is not None and self._icons_button.exists():
                self._icons_button.delete()
            self._icons_button = None
        self._reposition_right_buttons()

    def _on_camera_button_visibility(self, visible: bool) -> None:
        if visible:
            if self._camera is None or not self._camera.exists():
                icon_btn_size = (32, 32)
                self._camera = bui.buttonwidget(
                    parent=self._root_widget,
                    size=icon_btn_size,
                    scale=self._btn_scale,
                    label='',
                    button_type='square',
                    color=self.button_color,
                    position=(0, 0),
                    on_activate_call=self._show_camera_popup
                )
                self._center_icon('camera', self._camera, _assets.gtt('camera_ic').get(), 0, fudge=0.0, height_delta=-3.0, y_offset=1.0)
        else:
            if self._camera is not None and self._camera.exists():
                self._camera.delete()
            self._camera = None
        self._reposition_right_buttons()

    def _on_translate_button_visibility(self, visible: bool) -> None:
        if visible:
            if self._translate_button is None or not self._translate_button.exists():
                is_small = self.uiscale is babase.UIScale.SMALL
                trans_scale = 1.0 if is_small else self._btn_scale
                self._translate_button = bui.buttonwidget(
                    parent=self._root_widget,
                    size=(60, 30),
                    scale=trans_scale,
                    label=get_lang_text('Button.trans'),
                    button_type='square',
                    color=self.button_color,
                    textcolor=self.text_color,
                    position=(self._width - self._btn_x_offset, 33 if is_small else (35 if self.uiscale is babase.UIScale.MEDIUM else 33)),
                    on_activate_call=self._on_translate_button_press
                )
        else:
            if self._translate_button is not None and self._translate_button.exists():
                self._translate_button.delete()
            self._translate_button = None

    def _on_nav_messages_visibility(self, visible: bool) -> None:
        is_small = self.uiscale is babase.UIScale.SMALL
        chat_nav_x = -11 if is_small else -7
        if visible:
            if self._next_button is None or not self._next_button.exists():
                self._next_button = bui.buttonwidget(
                    parent=self._root_widget,
                    position=(chat_nav_x, 16),
                    size=(28, 28),
                    label=special_char(bui.SpecialChar.DOWN_ARROW),
                    button_type='square',
                    autoselect=False,
                    repeat=True,
                    color=self.button_color,
                    textcolor=self.title_color,
                    scale=1.0,
                    on_activate_call=bui.CallStrict(self._next_message),
                )
            if self._previous_button is None or not self._previous_button.exists():
                previous_btn_y = (
                    self._height * 0.0425 * 3 + 8 if is_small else
                    self._height * 0.0425 * 2.275 + 8 if self.uiscale is babase.UIScale.MEDIUM else
                    self._height * 0.0425 * 1.85 + 8
                )
                self._previous_button = bui.buttonwidget(
                    parent=self._root_widget,
                    position=(chat_nav_x, previous_btn_y),
                    size=(28, 28),
                    label=special_char(bui.SpecialChar.UP_ARROW),
                    button_type='square',
                    autoselect=False,
                    repeat=True,
                    color=self.button_color,
                    textcolor=self.title_color,
                    scale=1.0,
                    on_activate_call=bui.CallStrict(self._previous_message),
                )
            if self._nav_clear_button is None or not self._nav_clear_button.exists():
                nav_clear_y = (
                    self._height * 0.075 + 8.5 if is_small else
                    self._height * 0.0575 + 8.5 if self.uiscale is babase.UIScale.MEDIUM else
                    self._height * 0.055 + 8.5
                )
                self._nav_clear_button = bui.buttonwidget(
                    parent=self._root_widget,
                    position=(chat_nav_x - 45, nav_clear_y),
                    size=(28, 28),
                    scale=1.0,
                    label='',
                    color=self.button_color,
                    textcolor=self.title_color,
                    on_activate_call=bui.CallStrict(self._on_nav_clear),
                    autoselect=False,
                )
                self._center_icon(
                    'nav_clear', self._nav_clear_button, 'replayIcon',
                    nav_clear_y, chat_nav_x - 45, size=28.0, scale=1.0,
                    icon_scale=1.1, fudge=0.0,
                )
        else:
            if self._next_button is not None and self._next_button.exists():
                self._next_button.delete()
            self._next_button = None
            if self._previous_button is not None and self._previous_button.exists():
                self._previous_button.delete()
            self._previous_button = None
            if self._nav_clear_button is not None and self._nav_clear_button.exists():
                self._nav_clear_button.delete()
            self._nav_clear_button = None
            self._center_icon('nav_clear', None, 'replayIcon', 0)

    def _center_icon(
        self,
        key: str,
        btn: bui.Widget | None,
        texture: str | bui.Texture,
        btn_y: float,
        btn_x: float | None = None,
        size: float = 32.0,
        scale: float | None = None,
        icon_scale: float = 1.2,
        fudge: float = 1.0,
        width_delta: float = 0.0,
        height_delta: float = 0.0,
        y_offset: float = 0.0,
    ) -> None:
        """Draw a button's icon centered horizontally.

        The engine draws a button's own icon 5px left of its center, so
        we draw it ourselves as a sibling widget centered on the button,
        the same way the DM label is centered. Removes it when the
        button is gone.
        """
        icon = self._center_icons.get(key)
        if btn is None or not btn.exists():
            if icon is not None:
                if icon.exists():
                    icon.delete()
                self._center_icons.pop(key, None)
            return
        if scale is None:
            scale = self._btn_scale
        if btn_x is None:
            btn_x = self._width - self._btn_x_offset
        px = 34.0 * icon_scale * scale
        pw = px + width_delta
        ph = px + height_delta
        cx = btn_x + size * scale * 0.5 + fudge
        cy = btn_y + size * scale * 0.5 + y_offset
        pos = (cx - pw * 0.5, cy - ph * 0.5)
        tex = bui.gettexture(texture) if isinstance(texture, str) else texture
        if icon is None or not icon.exists():
            self._center_icons[key] = bui.imagewidget(
                parent=self._root_widget,
                position=pos,
                size=(pw, ph),
                texture=tex,
            )
        else:
            bui.imagewidget(
                edit=icon,
                position=pos,
                size=(pw, ph),
                texture=tex,
            )

    def _reposition_right_buttons(self) -> None:
        btn_spacing = self._btn_spacing
        btn_x_offset = self._btn_x_offset

        _show_search = self._search is not None and self._search.exists()
        _show_chats = self._chats is not None and self._chats.exists()
        _show_friends = self._friends is not None and self._friends.exists()
        _show_camera = self._camera is not None and self._camera.exists()
        _show_achievements = self._icons_button is not None and self._icons_button.exists()
        _show_chat_view = self._chat_view_button is not None and self._chat_view_button.exists()

        _visible = []
        if _show_chat_view:
            _visible.append('chat_view')
        if _show_search:
            _visible.append('search')
        if _show_chats:
            _visible.append('chats')
        if _show_friends:
            _visible.append('friends')
        if _show_camera:
            _visible.append('camera')
        if _show_achievements:
            _visible.append('achievements')

        _num = len(_visible)
        _start_y = self._height // 2 + (btn_spacing * (_num - 1)) // 2

        _is_small = self.uiscale is babase.UIScale.SMALL
        _is_medium = self.uiscale is babase.UIScale.MEDIUM

        for _key, _btn, _tex in (
            ('search', self._search, _assets.gtt('search_ic').get()),
            ('chats', self._chats, 'quoteBubble'),
            ('friends', self._friends, _assets.gtt('friends_ic').get()),
            ('camera', self._camera, _assets.gtt('camera_ic').get()),
            ('achievements', self._icons_button, 'achievementsIcon'),
            ('chat_view', self._chat_view_button, 'inventoryIcon'),
        ):
            if _btn is None or not _btn.exists():
                self._center_icon(_key, _btn, _tex, 0)

        if _show_search:
            _idx = _visible.index('search')
            _pos_y = _start_y - btn_spacing * _idx
            bui.buttonwidget(edit=self._search, position=(self._width - btn_x_offset, _pos_y))
            self._center_icon('search', self._search, _assets.gtt('search_ic').get(), _pos_y, width_delta=-2.0)

        if _show_chats:
            _idx = _visible.index('chats')
            _pos_y = _start_y - btn_spacing * _idx
            bui.buttonwidget(edit=self._chats, position=(self._width - btn_x_offset, _pos_y))
            self._center_icon('chats', self._chats, 'quoteBubble', _pos_y)
            if self._dm_label is not None and self._dm_label.exists():
                icon_btn_size = (32, 32)
                _dm_label_x = self._width - btn_x_offset + icon_btn_size[0] * self._btn_scale / 2 - 2 + (1 if _is_small else 0) + (1 if _is_medium else 0)
                _dm_label_y = _pos_y + icon_btn_size[1] * self._btn_scale / 2
                bui.textwidget(edit=self._dm_label, position=(_dm_label_x, _dm_label_y))
            if self._dm_badge_img is not None and self._dm_badge_img.exists():
                _dm_badge_size = (int(24 * 0.5) + 5) if _is_small else (int(24 * 0.7) if _is_medium else 24)
                _dm_badge_cx = (self._width - btn_x_offset + 54 - 30) if _is_small else ((self._width - btn_x_offset + 46 - 13) if _is_medium else (self._width - btn_x_offset + 46))
                _dm_badge_cy = (_pos_y + 35 + 10 - 27) if _is_small else ((_pos_y + 35 - 10) if _is_medium else (_pos_y + 35))
                bui.imagewidget(edit=self._dm_badge_img, position=(_dm_badge_cx - _dm_badge_size // 2, _dm_badge_cy - _dm_badge_size // 2))
                bui.textwidget(edit=self._dm_badge_num, position=(_dm_badge_cx, _dm_badge_cy))
            if self._gchat_badge_img is not None and self._gchat_badge_img.exists():
                _gchat_badge_size = (int(24 * 0.5) + 5) if _is_small else (int(24 * 0.7) if _is_medium else 24)
                _gchat_badge_size -= 2
                _gchat_badge_cx = (self._width - btn_x_offset + 54 - 30) if _is_small else ((self._width - btn_x_offset + 46 - 13) if _is_medium else (self._width - btn_x_offset + 46))
                _gchat_badge_top = 18 if _is_small else (25 if _is_medium else 35)
                _gchat_badge_cy = _pos_y + 32 * self._btn_scale - _gchat_badge_top + 3
                bui.imagewidget(edit=self._gchat_badge_img, position=(_gchat_badge_cx - _gchat_badge_size // 2, _gchat_badge_cy - _gchat_badge_size // 2))
                bui.textwidget(edit=self._gchat_badge_num, position=(_gchat_badge_cx, _gchat_badge_cy))

        if _show_friends:
            _idx = _visible.index('friends')
            _pos_y = _start_y - btn_spacing * _idx
            bui.buttonwidget(edit=self._friends, position=(self._width - btn_x_offset, _pos_y))
            self._center_icon('friends', self._friends, _assets.gtt('friends_ic').get(), _pos_y, fudge=0.0, y_offset=1.0)
            if self._online_badge_img is not None and self._online_badge_img.exists():
                _online_badge_size = (int(24 * 0.5) + 5) if _is_small else (int(24 * 0.7) if _is_medium else 24)
                _online_badge_cx = (self._width - btn_x_offset + 54 - 30) if _is_small else ((self._width - btn_x_offset + 46 - 13) if _is_medium else (self._width - btn_x_offset + 46))
                _online_badge_cy = (_pos_y + 35 + 10 - 27) if _is_small else ((_pos_y + 35 - 10) if _is_medium else (_pos_y + 35))
                bui.imagewidget(edit=self._online_badge_img, position=(_online_badge_cx - _online_badge_size // 2, _online_badge_cy - _online_badge_size // 2))
                bui.textwidget(edit=self._online_badge_num, position=(_online_badge_cx, _online_badge_cy))

        if _show_camera:
            _idx = _visible.index('camera')
            _pos_y = _start_y - btn_spacing * _idx
            bui.buttonwidget(edit=self._camera, position=(self._width - btn_x_offset, _pos_y))
            self._center_icon('camera', self._camera, _assets.gtt('camera_ic').get(), _pos_y, fudge=0.0, height_delta=-3.0, y_offset=1.0)

        if _show_achievements:
            _idx = _visible.index('achievements')
            _pos_y = _start_y - btn_spacing * _idx
            bui.buttonwidget(edit=self._icons_button, position=(self._width - btn_x_offset, _pos_y))
            self._center_icon('achievements', self._icons_button, 'achievementsIcon', _pos_y)

        if _show_chat_view:
            _idx = _visible.index('chat_view')
            _pos_y = _start_y - btn_spacing * _idx
            bui.buttonwidget(edit=self._chat_view_button, position=(self._width - btn_x_offset, _pos_y))
            self._center_icon('chat_view', self._chat_view_button, 'inventoryIcon', _pos_y)

    def _on_uiscale_change(self, _: babase.UIScale) -> None:
        if not self._window_open:
            return
        clear_active_party_window(self)
        _uiscale_unsubscribe(self._on_uiscale_change)
        self._window_open = False
        self._party_check_timer = None
        self._unsubscribe_theme_changes()
        self._unsubscribe_language_changes()
        self._unsubscribe_visibility_changes()
        remove_unread_dm_listener(self._update_dm_badge)
        remove_global_unread_listener(self._update_gchat_badge)
        remove_online_status_listener(self._update_online_badge)
        if getattr(self, '_friend_change_listener_registered', False):
            remove_friend_list_change_listener(self._refresh_roster_display)
            self._friend_change_listener_registered = False
        if self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_scale')
        babase.apptimer(0.25, LessPartyWindow)

    def _unsubscribe_all_changes(self) -> None:
        self._unsubscribe_theme_changes()
        self._unsubscribe_language_changes()
        self._unsubscribe_visibility_changes()
        _uiscale_unsubscribe(self._on_uiscale_change)
        remove_unread_dm_listener(self._update_dm_badge)
        remove_global_unread_listener(self._update_gchat_badge)
        remove_online_status_listener(self._update_online_badge)
        if getattr(self, '_friend_change_listener_registered', False):
            remove_friend_list_change_listener(self._refresh_roster_display)
            self._friend_change_listener_registered = False

    def _update_dm_badge(self) -> None:
        if not (self._root_widget.exists() and hasattr(self, '_dm_badge_img')):
            return
        count = len(get_all_unread_dm_counts())
        visible = count > 0
        bui.imagewidget(edit=self._dm_badge_img, opacity=1.0 if visible else 0.0)
        bui.textwidget(edit=self._dm_badge_num, text=str(count) if visible else '')

    def _update_gchat_badge(self) -> None:
        if not bui.in_logic_thread():
            babase.pushcall(self._update_gchat_badge, from_other_thread=True)
            return
        if not (self._root_widget.exists() and hasattr(self, '_gchat_badge_img')):
            return
        img = self._gchat_badge_img
        num = self._gchat_badge_num
        if img is None or not img.exists() or num is None or not num.exists():
            return
        count = get_global_unread_count()
        visible = count > 0
        bui.imagewidget(edit=img, opacity=1.0 if visible else 0.0)
        bui.textwidget(edit=num, text=str(count) if visible else '')

    def _update_online_badge(self) -> None:
        if not (self._root_widget.exists() and hasattr(self, '_online_badge_img')):
            return
        count = len(get_online_friend_ids())
        visible = count > 0
        bui.imagewidget(edit=self._online_badge_img, opacity=1.0 if visible else 0.0)
        bui.textwidget(edit=self._online_badge_num, text=str(count) if visible else '')

    def _on_party_member_press(self, client_id: int, is_host: bool,
                               widget: bui.Widget) -> None:
        entry = next(
            (e for e in (self._roster or []) if e.get('client_id') == client_id),
            None
        )

        language = _global_language
        manage_label = get_lang_text('ServerManager.manage').format(client_id)
        acc = entry.get('display_string', '') if entry else ''
        aliases = self._extract_aliases_from_roster_entry(entry) if entry else set()
        blocked = is_blocked(acc, aliases=aliases) if acc else bool(aliases and is_blocked('', aliases=aliases))
        friends = load_friends()
        acc_aliases = _aliases_from_text(acc)
        friend_entry = next(
            (
                f for f in friends
                if (
                    _aliases_from_text(f.get('name', ''))
                    | _aliases_from_text(f.get('account_id', ''))
                    | set().union(*(_aliases_from_text(a) for a in f.get('accounts', []) or []))
                ) & acc_aliases
            ),
            None,
        )
        is_friend = friend_entry is not None
        self._popup_account = acc
        self._popup_account_aliases = aliases
        self._popup_friend_entry = friend_entry

        block_choice = 'remove_blacklist' if blocked else 'add_blacklist'
        block_label = get_lang_text('PartyWindow.unblockUser' if blocked else 'PartyWindow.addBlacklist')
        friend_choice = 'remove_friend_local' if is_friend else 'add_friend'
        friend_label = get_lang_text('PartyWindow.removeFriend' if is_friend else 'PartyWindow.addFriend')

        is_self = False
        try:
            plus = babase.app.plus
            if plus is not None:
                raw_local = plus.get_v1_account_display_string()
                if raw_local and acc:
                    is_self = _normalize_account_name(raw_local).strip() == acc.strip()
        except Exception:
            pass

        items = []
        is_host_session = bs.get_foreground_host_session() is not None
        self._popup_kick_request = None
        if not is_host and not is_self:
            if self._can_kick_member(client_id, is_host_session):
                if not is_host_session:
                    self._popup_kick_request = self._get_kick_request(client_id)
                items.append(('kick', self._kick_menu_label(is_host_session)))
            if bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_ENABLED, False)):
                items.append(('modpanel', babase.Lstr(value=manage_label)))
        items.append(('mention', babase.Lstr(value=language.get_text('PartyWindow.mention'))))
        if not is_host and not is_self:
            items += [
                ('player_info', babase.Lstr(value=get_lang_text('ChatPopup.playerInfo'))),
            ]
        if not is_host:
            items.append(('info', babase.Lstr(value=get_lang_text('PartyWindow.viewAccount'))))
        if not is_host and not is_self:
            items += [
                (friend_choice, babase.Lstr(value=friend_label)),
                (block_choice, babase.Lstr(value=block_label)),
            ]
        choices = [i[0] for i in items]
        choices_display = [i[1] for i in items]

        self._popup_party_member_client_id = client_id
        self._popup_party_member_is_host = is_host
        self._popup_type = 'partyMemberPress'

        self._menu_popup = _ThemedPopupMenu(
            position=widget.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            width=170.0,
            choices=choices,
            choices_display=choices_display,
            current_choice=choices[0],
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
        )

    def _can_kick_member(self, client_id: int, is_host_session: bool) -> bool:
        if is_host_session:
            return True
        info = bs.get_connection_to_host_info_2()
        if info is None or info.build_number < 14248:
            return False
        if info.build_number >= HOST_UI_MIN_BUILD:
            return self._get_kick_request(client_id) is not None
        return True

    def _kick_menu_label(self, is_host_session: bool) -> Any:
        if is_host_session:
            try:
                from bauiv1 import _classicassets
                return _classicassets.strings.ui.kick
            except Exception:
                return babase.Lstr(
                    value=get_lang_text('ServerManager.command.kick'))
        return babase.Lstr(value=get_lang_text('PartyWindow.voteToKick'))

    def _get_kick_request(self, client_id: int | None) -> Any | None:
        if client_id is None or _hostui is None:
            return None
        classic = bui.app.classic
        host_ui = getattr(classic, 'host_ui', None) if classic else None
        if host_ui is None:
            return None
        try:
            return host_ui.get_kick_request(client_id)
        except Exception:
            return None

    def _open_kick_request(self, request: Any) -> None:
        if _hostui is None or LangStrSpecValue is None:
            return
        self.close()
        self._open_host_page(
            _hostui.Button(
                label=LangStrSpecValue.literal(''),
                placement=_hostui.ButtonPlacement.PARTY_MENU,
                request=request,
            )
        )

    def _open_host_page(self, button: Any) -> None:
        try:
            from bauiv1lib.docui import DocUIWindow, WindowOptions
            from bauiv1lib.hostdocui import HostDocUIController
        except Exception:
            if show_host_docui_window is not None:
                show_host_docui_window(button)
            return

        controller = HostDocUIController()

        def _create() -> Any:
            window = controller.create_window(
                button.request,
                options=WindowOptions(layout=button.layout),
            )
            _apply_host_page_theme(window)
            return window

        try:
            bui.app.ui_v1.auxiliary_window_activate(
                win_type=DocUIWindow,
                win_create_call=bui.CallStrict(_create),
                win_extra_type_id=(
                    f'{HostDocUIController.get_window_extra_type_id()}'
                    f':{button.request.path}'
                ),
            )
        except Exception:
            if show_host_docui_window is not None:
                show_host_docui_window(button)

    def _get_stats_button(self) -> Any | None:
        """Our host's stats page button, if it offers one"""
        if _hostui is None or _hroutes is None:
            return None
        classic = bui.app.classic
        host_ui = getattr(classic, 'host_ui', None) if classic else None
        if host_ui is None:
            return None
        try:
            stats_path = _hroutes.Stats().request().path
            for placement in (
                _hostui.ButtonPlacement.IN_GAME_MENU,
                _hostui.ButtonPlacement.PARTY_MENU,
            ):
                for button in host_ui.get_shown_buttons(placement):
                    if button.request.path == stats_path:
                        return button
        except Exception:
            return None
        return None

    def _show_left_player_options(
        self,
        account: str,
        aliases: set[str],
        sender: str,
    ) -> None:
        language = _global_language

        blocked = is_blocked(account, aliases=aliases) if account else False
        friend_entry = find_friend_entry_by_name(account) if account else None
        is_friend = friend_entry is not None

        block_choice = 'remove_blacklist' if blocked else 'add_blacklist'
        block_label = get_lang_text('PartyWindow.unblockUser' if blocked else 'PartyWindow.addBlacklist')
        friend_choice = 'remove_friend_local' if is_friend else 'add_friend'
        friend_label = get_lang_text('PartyWindow.removeFriend' if is_friend else 'PartyWindow.addFriend')

        has_player_info = account and account in self._get_cached_all_players()

        items: list[tuple[str, babase.Lstr]] = [
            ('mention', babase.Lstr(value=language.get_text('PartyWindow.mention'))),
        ]
        if has_player_info:
            items.append(('player_info', babase.Lstr(value=get_lang_text('ChatPopup.playerInfo'))))
        items.append(('info', babase.Lstr(value=get_lang_text('PartyWindow.viewAccount'))))
        items.append((friend_choice, babase.Lstr(value=friend_label)))
        items.append((block_choice, babase.Lstr(value=block_label)))

        self._popup_account = account
        self._popup_account_aliases = aliases
        self._popup_friend_entry = friend_entry
        self._popup_type = 'leftPlayerOptions'

        _ThemedPopupMenu(
            position=self.get_root_widget().get_screen_space_center(),
            scale=_get_popup_window_scale(),
            width=170.0,
            choices=[i[0] for i in items],
            choices_display=[i[1] for i in items],
            current_choice=items[0][0],
            delegate=self,
            bg_color=self.background_color,
            text_color=self.title_color,
        )

    def _getObjectByID(self, type: str = 'playerName',
                       ID: int | None = None) -> object:
        if ID is None:
            ID = self._popup_party_member_client_id
        type = type.lower()
        output = []

        if not self._roster:
            return None

        for entry in self._roster:
            if type.startswith('all'):
                if type in ('roster', 'fullrecord'):
                    output.append(entry)
                elif 'player' in type and entry['players']:
                    if 'namefull' in type:
                        output += [p['name_full'] for p in entry['players']]
                    elif 'name' in type:
                        output += [p['name'] for p in entry['players']]
                    elif 'playerid' in type:
                        output += [p['id'] for p in entry['players']]
                elif type in ('account', 'displaystring'):
                    output.append(entry['display_string'])
            elif entry['client_id'] == ID:
                try:
                    if type in ('roster', 'fullrecord'):
                        return entry
                    elif 'player' in type and entry['players']:
                        single = len(entry['players']) == 1 or 'singleplayer' in type
                        if single:
                            if 'namefull' in type:
                                return entry['players'][0]['name_full']
                            elif 'name' in type:
                                return entry['players'][0]['name']
                            elif 'playerid' in type:
                                return entry['players'][0]['id']
                        else:
                            if 'namefull' in type:
                                return [p['name_full'] for p in entry['players']]
                            elif 'name' in type:
                                return [p['name'] for p in entry['players']]
                            elif 'playerid' in type:
                                return [p['id'] for p in entry['players']]
                    elif type in ('account', 'displaystring'):
                        return entry['display_string']
                except Exception:
                    pass

        return None if not output else output

    def popup_menu_selected_choice(self, popup_window: PopupMenuWindow,
                                   choice: str) -> None:
        if self._popup_type == 'mentionSelect':
            current = str(bui.textwidget(query=self._text_field))
            bui.textwidget(edit=self._text_field, text=current + f'@{choice} ')
            return

        if self._popup_type == 'icons':
            self._append_to_chat(choice)
            return

        if self._popup_type == 'quickRespond':
            edit_order_text = f'*** {get_lang_text("QuickRespond.editOrder")} ***'
            if choice == edit_order_text:
                SortMessagesList(
                    data=load_quick_responds(),
                    write_data_func=save_quick_responds,
                    label=get_lang_text('QuickRespond.label'),
                )
            else:
                self._append_to_chat(choice)
            return

        if self._popup_type == 'chat_msg':
            msg = getattr(self, '_pressed_chat_msg', '')
            widget = getattr(self, '_pressed_chat_widget', None)
            if choice == 'chat_translate':
                self._translate_chat_widget(msg, widget)
            elif choice == 'chat_copy':
                if bui.clipboard_is_supported():
                    bui.clipboard_set_text(msg)
                    babase.screenmessage(get_lang_text('Global.copiedToClipboard'))
            elif choice == 'chat_insert':
                self._append_to_chat(msg)
            elif choice == 'chat_dm':
                self._insert_direct_message_command()
            elif choice == 'chat_player':
                sender = getattr(self, '_pressed_chat_sender', '')
                account = getattr(self, '_popup_account', '')
                aliases = getattr(self, '_popup_account_aliases', set())
                client_id = None
                is_host = False
                if account:
                    account_norm = _normalize_identifier(account)
                    for entry in bs.get_game_roster() or []:
                        if _normalize_identifier(entry.get('display_string', '')) == account_norm:
                            client_id = entry.get('client_id')
                            is_host = client_id == -1
                            break

                if client_id is not None:
                    babase.apptimer(0.15, babase.WeakCallPartial(
                        self._on_party_member_press, client_id, is_host,
                        self.get_root_widget()
                    ))
                elif account:
                    self._show_left_player_options(account, aliases, sender)
                else:
                    babase.screenmessage(
                        get_lang_text('ChatPopup.playerNotFound'),
                        color=(1, 0.5, 0.5),
                    )
            elif choice == 'chat_mention':
                entry = getattr(self, '_popup_chat_roster_entry', None)
                if not entry:
                    return
                account = entry.get('display_string', '')
                player_names = [
                    p.get('name_full') or p.get('name', '')
                    for p in entry.get('players', [])
                    if p.get('name_full') or p.get('name')
                ]
                names: list[str] = []
                if account:
                    names.append(account.strip())
                for n in player_names:
                    n_clean = n.strip()
                    if n_clean and n_clean not in names:
                        names.append(n_clean)
                if not names:
                    return
                self._popup_type = 'mentionSelect'
                _ThemedPopupMenu(
                    position=popup_window.root_widget.get_screen_space_center(),
                    scale=_get_popup_window_scale(),
                    width=170.0,
                    choices=names,
                    choices_display=_creat_Lstr_list(names),
                    current_choice=names[0],
                    delegate=self,
                    bg_color=self.background_color,
                    text_color=self.title_color,
                )
            elif choice == 'add_blacklist':
                acc = getattr(self, '_popup_account', '')
                aliases = getattr(self, '_popup_account_aliases', set())
                if acc:
                    set_blocked(acc, True, aliases=aliases)
                    friend_entry = find_friend_entry_by_name(acc)
                    if friend_entry:
                        remove_friend(str(friend_entry.get('id', '')))
                        TIP(f'{acc} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                    else:
                        TIP(f'{acc} {get_lang_text("Global.addedSuccessfully")}')
                    self._refresh_roster_display()
                    self._close_menu_popup()
            elif choice == 'remove_blacklist':
                acc = getattr(self, '_popup_account', '')
                aliases = getattr(self, '_popup_account_aliases', set())
                if acc:
                    set_blocked(acc, False, aliases=aliases)
                    TIP(f'{acc} {get_lang_text("Global.removedSuccessfully")}')
                    self._refresh_roster_display()
                    self._close_menu_popup()
            return

        if self._popup_type == 'chat_view':
            if choice == 'chatShowOrHideCid':
                lparty_config[CFG_NAME_CHAT_VIEWER_SHOW_CID] = not lparty_config.get(
                    CFG_NAME_CHAT_VIEWER_SHOW_CID, False)
            elif choice == 'chatViewProfile':
                lparty_config[CFG_NAME_CHAT_VIEWER_TYPE] = CHAT_VIEW_TYPE_PROFILE
            elif choice == 'chatViewAccount':
                lparty_config[CFG_NAME_CHAT_VIEWER_TYPE] = CHAT_VIEW_TYPE_ACCOUNT
            elif choice == 'chatViewMulti':
                lparty_config[CFG_NAME_CHAT_VIEWER_TYPE] = CHAT_VIEW_TYPE_MULTI
            elif choice == 'chatViewOff':
                lparty_config[CFG_NAME_CHAT_VIEWER_TYPE] = False
            save_lparty_config(lparty_config)
            self._refresh_chat()
            return

        if self._popup_type == 'menu':
            if choice == 'opsiBisu':
                is_muted = babase.app.config.get(_CFG_CHAT_MUTED, False)
                mute_key = 'unmuteChat' if is_muted else 'muteChat'
                mute_text = 'Menu.unmuteChat' if is_muted else 'Menu.muteChat'
                self._popup_type = 'mute'
                _ThemedPopupMenu(
                    position=self._menu_button.get_screen_space_center(),
                    scale=_get_popup_window_scale(),
                    width=170,
                    choices=[mute_key, 'muteUsers'],
                    choices_display=_creat_Lstr_list([
                        get_lang_text(mute_text),
                        get_lang_text('Menu.muteUsers'),
                    ]),
                    current_choice=mute_key,
                    delegate=self,
                    bg_color=self.background_color,
                    text_color=self.title_color,
                )
            elif choice == 'wordCensor':
                enabling = not is_word_censor_enabled()
                set_word_censor_enabled(enabling)
                self._refresh_chat()
                if enabling:
                    from ._wordsensoring import WordCensorManagerPopup
                    WordCensorManagerPopup()
                else:
                    bui.screenmessage(
                        get_lang_text('GlobalChatMenu.censorDisabled'),
                        color=(0.6, 0.6, 0.6),
                    )
            elif choice == 'stats':
                button = self._get_stats_button()
                if button is None:
                    bui.getsound('error').play()
                else:
                    self._close_menu_popup()
                    from ._stats import StatsWindow
                    StatsWindow(self._menu_button)
            elif choice == 'kickVote':
                from ._kick import (
                    KickWindow, get_active_vote_request,
                )
                request = get_active_vote_request()
                if request is None:
                    bui.getsound('error').play()
                else:
                    self._close_menu_popup()
                    KickWindow(-1, '', self._menu_button, request)
            elif choice == 'replays':
                auto_replays_enabled = lparty_config.get(
                    CFG_NAME_AUTO_REPLAY_ENABLED, False
                )
                replay_choices = ['saveLastGameReplay', 'lastAutoReplays']
                replay_display = _creat_Lstr_list([
                    get_lang_text('Menu.saveReplay'),
                    get_lang_text('Menu.lastAutoReplays'),
                ])
                highlight = None
                if not auto_replays_enabled:
                    highlight = {1: (0.5, 0.5, 0.5)}
                self._popup_type = 'replays'
                _ThemedPopupMenu(
                    position=self._menu_button.get_screen_space_center(),
                    scale=_get_popup_window_scale(),
                    width=170,
                    choices=replay_choices,
                    choices_display=replay_display,
                    current_choice=replay_choices[0],
                    delegate=self,
                    bg_color=self.background_color,
                    text_color=self.title_color,
                    highlight_choices=highlight,
                )
            elif choice == 'serverLogs':
                PlayerInfoPopup(server_name=get_current_server_name())
            elif choice == 'recentPlayers':
                RecentPlayersWindow()
            elif choice == 'finder':
                FinderPopup()
            elif choice == 'autoResponder':
                AutoResponderWindow()
            elif choice == 'addToFavorites':
                info = bs.get_connection_to_host_info_2()
                if info is not None:
                    self._add_to_favorites(info.name, info.address, info.port)
            elif choice == 'removeFromFavorites':
                info = bs.get_connection_to_host_info_2()
                if info is not None:
                    self._confirm_remove_favorite_from_menu(
                        info.name, info.address, info.port
                    )
            elif choice == 'tint':
                TintWindow()
            elif choice == 'credits':
                CreditsWindow(self._menu_button)
            elif choice == 'checkUpdates':
                from ._updater import UpdateWindow
                UpdateWindow(start_check=True)
            elif choice == 'shareMod':
                self._share_mod()
            elif choice == 'changelog':
                ChangelogWindow()
            elif choice == 'getMoreMods':
                self._open_mods_site()
            return

        if self._popup_type == 'mute':
            if choice in ('muteChat', 'unmuteChat'):
                muting = (choice == 'muteChat')
                cfg = babase.app.config
                cfg[_CFG_CHAT_MUTED] = muting
                # Keep game chat muted so C++ routes messages through our monitor/on_chat_message
                cfg['Chat Muted'] = True
                cfg.apply_and_commit()
                for w in list(self._chat_texts):
                    if w.exists():
                        w.delete()
                self._chat_texts.clear()
                self._chat_senders.clear()
                self._chat_raw_msgs.clear()
                for row in list(self._chat_rows):
                    if row.exists():
                        row.delete()
                self._chat_rows.clear()
            elif choice == 'muteUsers':
                MuteUsersWindow(self.get_root_widget())
            return

        if self._popup_type == 'replays':
            if choice == 'saveLastGameReplay':
                self._save_last_game_replay()
            elif choice == 'lastAutoReplays':
                if lparty_config.get(CFG_NAME_AUTO_REPLAY_ENABLED, False):
                    AutoReplaysWindow(party_window=self)
                else:
                    bui.screenmessage(
                        bui.Lstr(value=get_lang_text('AutoReplays.enableHint')),
                        color=(1.0, 0.65, 0.0),
                    )
            return

        if self._popup_type == 'camera':
            if choice == 'cameraGet':
                if not _load_camera_positions():
                    bui.screenmessage(
                        get_lang_text('Camera.positions.noPositions'),
                        color=(1.0, 0.5, 0.0),
                    )
                else:
                    CameraPositionsWindow()
            elif choice == 'cameraSet':
                self.close()
                CameraOverlay()
            return

        if self._popup_type == 'banTimePress':
            result = bs.disconnect_client(
                self._popup_party_member_client_id, ban_time=int(choice))
            if not result:
                bui.getsound('error').play()
                bs.broadcastmessage(
                    babase.Lstr(resource='getTicketsWindow.unavailableText'),
                    color=(1, 0, 0))
            return

        if self._popup_type == 'partyMemberPress':
            if choice == 'kick':
                request = self._popup_kick_request
                self._popup_kick_request = None
                if request is not None:
                    account = self._getObjectByID('account') or ''
                    from ._kick import (
                        KickWindow, is_default_kick_request,
                        get_active_vote_request, get_active_vote_target_name,
                        normalize_name,
                    )
                    if not is_default_kick_request(request):
                        self._open_kick_request(request)
                        return
                    active_request = get_active_vote_request()
                    active_name = (
                        get_active_vote_target_name()
                        if active_request is not None else ''
                    )
                    if active_request is not None and active_name:
                        if normalize_name(account) != normalize_name(
                            active_name
                        ):
                            bui.screenmessage(
                                get_lang_text('Kick.vote_active').format(
                                    name=active_name),
                                color=(1.0, 0.65, 0.0),
                            )
                            bui.getsound('error').play()
                            return
                        KickWindow(
                            self._popup_party_member_client_id,
                            account,
                            self._menu_button,
                            active_request,
                        )
                        return
                    KickWindow(
                        self._popup_party_member_client_id,
                        account,
                        self._menu_button,
                        request,
                    )
                    return
                account = self._getObjectByID('account')
                if not account:
                    return
                areYouSureToKickText = get_lang_text('PartyWindow.areYouSureToKick')
                _cw = ConfirmWindow(
                    text=f'{areYouSureToKickText} {account}?',
                    action=self._kick_selected_player,
                    cancel_button=True,
                    cancel_is_selected=True,
                    color=_global_theme.get_color('COLOR_PRIMARY'),
                    text_scale=1.0,
                    origin_widget=self.get_root_widget()
                )
                bui.containerwidget(edit=_cw.root_widget,
                                    color=_global_theme.get_color('COLOR_BACKGROUND'))
            elif choice == 'info':
                account = self._getObjectByID('account')
                if not account:
                    return
                clean_name = account.replace(V2_LOGO, '')
                from ._profile import ProfileSearchWindow
                ProfileSearchWindow(self.get_root_widget(), v2=clean_name)
            elif choice == 'player_info':
                account = self._getObjectByID('account')
                players = get_all_players()
                if account and account in players:
                    babase.apptimer(0.15, lambda n=account: PlayerInfoPopup(n))
                else:
                    babase.screenmessage(get_lang_text('ChatPopup.playerNotFound'),
                                        color=(1, 0.5, 0.5))
            elif choice == 'add_friend':
                account = self._getObjectByID('account')
                if not account:
                    return
                clean_name = account.replace(V2_LOGO, '')
                self._add_friend(clean_name)
                if is_blocked(account):
                    set_blocked(account, False)
                    TIP(f'{account} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                self._refresh_roster_display()
                self._close_menu_popup()
            elif choice == 'mention':
                account = self._getObjectByID('account')
                player_names = self._getObjectByID('playerNameFull') or []
                if isinstance(player_names, str):
                    player_names = [player_names]
                names: list[str] = []
                if account:
                    names.append(str(account).strip())
                for n in player_names:
                    n_clean = str(n).strip()
                    if n_clean and n_clean not in names:
                        names.append(n_clean)
                if not names:
                    return
                self._popup_type = 'mentionSelect'
                _ThemedPopupMenu(
                    position=popup_window.root_widget.get_screen_space_center(),
                    scale=_get_popup_window_scale(),
                    width=170.0,
                    choices=names,
                    choices_display=_creat_Lstr_list(names),
                    current_choice=names[0],
                    delegate=self,
                    bg_color=self.background_color,
                    text_color=self.title_color,
                )
            elif choice == 'modpanel':
                self._server_manager_window = ServerManagerWindow(
                    client_id=self._popup_party_member_client_id)
            elif choice == 'add_blacklist':
                acc = getattr(self, '_popup_account', '') or self._getObjectByID('account') or ''
                aliases = getattr(self, '_popup_account_aliases', set())
                if acc:
                    set_blocked(acc, True, aliases=aliases)
                    friend_entry = find_friend_entry_by_name(acc)
                    if friend_entry:
                        remove_friend(str(friend_entry.get('id', '')))
                        TIP(f'{acc} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                    else:
                        TIP(f'{acc} {get_lang_text("Global.addedSuccessfully")}', sound=None)
                    bui.getsound('boo').play()
                    self._refresh_roster_display()
                    self._close_menu_popup()
            elif choice == 'remove_blacklist':
                acc = getattr(self, '_popup_account', '') or self._getObjectByID('account') or ''
                aliases = getattr(self, '_popup_account_aliases', set())
                if acc:
                    set_blocked(acc, False, aliases=aliases)
                    TIP(f'{acc} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                    bui.getsound('aww').play()
                    self._refresh_roster_display()
                    self._close_menu_popup()
            elif choice == 'remove_friend_local':
                fe = getattr(self, '_popup_friend_entry', None)
                if fe:
                    remove_friend(fe['id'])
                    TIP(f'{fe["name"]} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                    bui.getsound('boo').play()
                    self._refresh_roster_display()
                    self._close_menu_popup()
            return

        if self._popup_type == 'leftPlayerOptions':
            account = getattr(self, '_popup_account', '')
            if not account:
                return
            aliases = getattr(self, '_popup_account_aliases', set())
            if choice == 'info':
                clean_name = account.replace(V2_LOGO, '')
                from ._profile import ProfileSearchWindow
                ProfileSearchWindow(self.get_root_widget(), v2=clean_name)
            elif choice == 'player_info':
                players = get_all_players()
                if account in players:
                    babase.apptimer(0.15, lambda n=account: PlayerInfoPopup(n))
                else:
                    babase.screenmessage(
                        get_lang_text('ChatPopup.playerNotFound'),
                        color=(1, 0.5, 0.5),
                    )
            elif choice == 'add_friend':
                clean_name = account.replace(V2_LOGO, '')
                self._add_friend(clean_name)
                if is_blocked(account):
                    set_blocked(account, False)
                    TIP(f'{account} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                self._refresh_roster_display()
                self._close_menu_popup()
            elif choice == 'mention':
                record = get_all_players().get(account)
                player_names = record.get('profile_name', []) if record else []
                names: list[str] = []
                if account:
                    names.append(str(account).strip())
                for n in player_names:
                    n_clean = str(n).strip()
                    if n_clean and n_clean not in names:
                        names.append(n_clean)
                if not names:
                    return
                self._popup_type = 'mentionSelect'
                _ThemedPopupMenu(
                    position=popup_window.root_widget.get_screen_space_center(),
                    scale=_get_popup_window_scale(),
                    width=170.0,
                    choices=names,
                    choices_display=_creat_Lstr_list(names),
                    current_choice=names[0],
                    delegate=self,
                    bg_color=self.background_color,
                    text_color=self.title_color,
                )
            elif choice == 'add_blacklist':
                if account:
                    set_blocked(account, True, aliases=aliases)
                    friend_entry = find_friend_entry_by_name(account)
                    if friend_entry:
                        remove_friend(str(friend_entry.get('id', '')))
                        TIP(f'{account} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                    else:
                        TIP(f'{account} {get_lang_text("Global.addedSuccessfully")}', sound=None)
                    bui.getsound('boo').play()
                    self._refresh_roster_display()
                    self._close_menu_popup()
            elif choice == 'remove_blacklist':
                if account:
                    set_blocked(account, False, aliases=aliases)
                    TIP(f'{account} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                    bui.getsound('aww').play()
                    self._refresh_roster_display()
                    self._close_menu_popup()
            elif choice == 'remove_friend_local':
                fe = getattr(self, '_popup_friend_entry', None)
                if fe:
                    remove_friend(fe['id'])
                    TIP(f'{fe["name"]} {get_lang_text("Global.removedSuccessfully")}', sound=None)
                    bui.getsound('boo').play()
                    self._refresh_roster_display()
                    self._close_menu_popup()
            return

    # FIXME: In some tests, friends or blocked
    # users weren't displaying correctly; I'll have to look into it later if someone reports it.
    def _add_friend(self, friend: str) -> None:
        if not friend or not friend.strip():
            TIP(get_lang_text('Global.fieldEmpty'), (1, 0, 0))
            bui.getsound('error').play()
            return

        prefixed_friend = f'{V2_LOGO}{friend.strip()}'
        friends = load_friends()

        for f in friends:
            if f['name'] == prefixed_friend:
                TIP(f'{prefixed_friend} {get_lang_text("Global.alreadyInList")}')
                return

        existing_ids = [int(f['id']) for f in friends if f['id'].isdigit()]
        new_id = str(max(existing_ids) + 1 if existing_ids else 0).zfill(2)

        add_friend(
            name=prefixed_friend,
            friend_id=new_id,
            accounts=[],
            account_pb=None,
            account_id=None
        )
        TIP(f'{prefixed_friend} {get_lang_text("Global.addedSuccessfully")}', sound=None)
        bui.getsound('aww').play()
        self._refresh_roster_display()

    def _kick_selected_player(self) -> None:
        if self._popup_party_member_client_id != -1:
            if bs.get_foreground_host_session() is not None:
                self._popup_type = 'banTimePress'
                choices = [0, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 99999999]
                PopupMenuWindow(
                    position=self.get_root_widget().get_screen_space_center(),
                    scale=_get_popup_window_scale(),
                    choices=[str(c) for c in choices],
                    choices_display=_creat_Lstr_list(
                        [f'Ban for {c} second(s).' for c in choices]),
                    current_choice='0',
                    delegate=self
                )
            else:
                request = self._get_kick_request(
                    self._popup_party_member_client_id)
                if request is not None:
                    self._open_kick_request(request)
                    return
                info = bs.get_connection_to_host_info_2()
                if bool(info) and info.build_number < 14248:
                    bui.getsound('error').play()
                    bs.broadcastmessage(
                        babase.Lstr(resource='getTicketsWindow.unavailableText'),
                        color=(1, 0, 0))
                else:
                    result = bs.disconnect_client(
                        self._popup_party_member_client_id, ban_time=5 * 60)
                    if not result:
                        bui.getsound('error').play()
                        bs.broadcastmessage(
                            babase.Lstr(resource='getTicketsWindow.unavailableText'),
                            color=(1, 0, 0))
        else:
            bui.getsound('error').play()
            bs.broadcastmessage(
                babase.Lstr(resource='internal.cantKickHostError'),
                color=(1, 0, 0))

    def _extract_aliases_from_roster_entry(
        self,
        entry: dict[str, Any],
    ) -> set[str]:
        """Return normalized identifiers for a roster entry"""
        return aliases_from_roster_entry(entry)

    def _resolve_sender_to_aliases(self, sender: str) -> set[str]:
        """Build all known identifiers for a chat sender using cached roster data"""
        cached = self._sender_aliases_cache.get(sender)
        if cached is not None:
            return cached
        idx = self._get_roster_idx_for_sender(sender)
        if idx is not None:
            aliases = set(self._roster_aliases.get(idx, set()))
            aliases.update(_aliases_from_text(sender))
        else:
            aliases = _resolve_sender_aliases(sender)
        self._sender_aliases_cache[sender] = aliases
        return aliases

    def _is_sender_blocked(self, sender: str) -> bool:
        aliases = self._resolve_sender_to_aliases(sender)
        if not aliases:
            return False
        return is_blocked(sender, aliases=aliases)

    def _save_last_game_replay(self) -> None:
        ReplayNameSavingPopup()

    def _favorite_key(self, address: str, port: int) -> str:
        return f'{address}@{port}'

    def _is_favorite(self, address: str | None, port: int | None) -> bool:
        if not address:
            return False
        config = babase.app.config
        saved = config.get('Saved Servers', {})
        if not isinstance(saved, dict):
            return False
        return self._favorite_key(address, port if port is not None else -1) in saved

    def _confirm_remove_favorite_from_menu(
        self, name: str, address: str | None, port: int | None
    ) -> None:
        if not address:
            return
        confirm = ConfirmWindow(
            text=get_lang_text('FavoriteServers.deleteConfirm').format(name=name),
            action=bui.CallStrict(self._remove_favorite, name, address, port),
            ok_text=get_lang_text('FavoriteServers.remove'),
            cancel_text=get_lang_text('gatherFilterCancel'),
        )
        bui.containerwidget(
            edit=confirm.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _remove_favorite(
        self, name: str, address: str | None, port: int | None
    ) -> None:
        if not address:
            return
        config = babase.app.config
        saved = config.get('Saved Servers', {})
        key = self._favorite_key(address, port if port is not None else -1)
        if isinstance(saved, dict) and key in saved:
            del saved[key]
            config['Saved Servers'] = saved
            config.commit()
            bui.getsound('gunCocking').play()
            msg = get_lang_text('Menu.removedFromFavorites').replace('{name}', name)
            bui.screenmessage(msg, color=(1, 0.7, 0.2))

    def _add_to_favorites(self, name: str, address: str | None, port: int | None) -> None:
        addr = address or ''
        if not addr:
            bui.screenmessage(
                babase.Lstr(resource='internal.invalidAddressErrorText'),
                color=(1, 0, 0),
            )
            bui.getsound('error').play()
            return
        p = port if port is not None else -1
        if p > 65535 or p < 0:
            bui.screenmessage(
                babase.Lstr(resource='internal.invalidPortErrorText'),
                color=(1, 0, 0),
            )
            bui.getsound('error').play()
            return
        if not name:
            name = f'{addr}@{p}'
        config = babase.app.config
        if not isinstance(config.get('Saved Servers'), dict):
            config['Saved Servers'] = {}
        config['Saved Servers'][f'{addr}@{p}'] = {
            'addr': addr,
            'port': p,
            'name': name,
        }
        config.commit()
        bui.getsound('gunCocking').play()
        msg = get_lang_text('Menu.addedToFavorites').replace('{name}', name)
        bui.screenmessage(msg, color=(0, 1, 0))

    def color_picker_selected_color(self, picker: object, color: tuple) -> None:
        tag = picker.get_tag()  # type: ignore[attr-defined]
        if tag == 'COLOR_BACKGROUND':
            lparty_config[CFG_NAME_COLOR_BACKGROUND] = color
            _global_theme.update_colors({'COLOR_BACKGROUND': color})

    def color_picker_closing(self, _: object) -> None:
        save_lparty_config(lparty_config)

    def _show_friends_popup(self) -> None:
        import threading
        self._update_online_badge()
        if not is_logged_in():
            bui.screenmessage('You need to log in first.', color=(1, 0.5, 0))
            return

        def _run() -> None:
            body, status = api('friends_list')
            friends = body if status == 200 and isinstance(body, list) else []
            babase.pushcall(lambda: _show(friends), from_other_thread=True)

        def _show(friends: list) -> None:
            if not self._root_widget.exists():
                return
            if not friends:
                bui.screenmessage(
                    get_lang_text('DM.noFriendsYet'), color=(0.7, 0.7, 0.7)
                )
                return
            pos = self._friends.get_screen_space_center()
            _FriendPickerWindow(
                friends=friends,
                position=pos,
                on_select=lambda f: _FriendActionWindow(
                    friend=f,
                    position=pos,
                    is_online=f.get('friend_uid') in get_online_friend_ids(),
                    on_invite=lambda: self._invite_friend_to_party(f),
                    on_message=lambda: self._message_friend(f),
                    on_account=lambda: self._view_friend_account(f),
                ),
            )

        threading.Thread(target=_run, daemon=True).start()

    def _invite_friend_to_party(self, friend: dict) -> None:
        import threading
        info = bs.get_connection_to_host_info_2()
        if info is None or not info.address:
            bui.screenmessage(get_lang_text('Invite.notConnected'), color=(1, 0.6, 0.2))
            return
        receiver_uid = friend.get('friend_uid', '')
        server_name = info.name or 'BombSquad Server'
        friend_nick = friend.get('friend_nickname', '?')
        ip = info.address
        port = str(info.port)

        def _run() -> None:
            ok = ensure_friends_session().send_server_invite(receiver_uid, server_name, ip, port)

            def _apply() -> None:
                if ok:
                    user = get_session().get('user', {})
                    my_uid = user.get('uid', '')
                    my_nick = user.get('nickname') or user.get('name', '?')
                    append_invite_message(
                        receiver_uid, friend_nick, my_uid, my_nick,
                        server_name, ip, str(port),
                    )
                    dm = get_active_dm_window()
                    if (dm is not None and dm._root_widget.exists() and
                            dm._chat_friend is not None and
                            dm._chat_friend.get('friend_uid') == receiver_uid):
                        dm._add_invite_widget(
                            my_nick, server_name, ip, str(port), is_mine=True,
                        )
                    bui.screenmessage(
                        get_lang_text('Invite.sentTo').format(nick=friend_nick),
                        color=(0, 1, 0.5),
                    )
                else:
                    bui.screenmessage('Failed to send invite.', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _message_friend(self, friend: dict) -> None:
        fid = friend.get('friend_uid', '')
        nick = friend.get('friend_nickname', '?')
        set_dm_chat_target({'type': 'friend', 'friend_uid': fid, 'friend_nickname': nick})
        DMWindow()

    def _view_friend_account(self, friend: dict) -> None:
        AccountWindow(
            uid=friend.get('friend_uid') or '',
            nickname=friend.get('friend_nickname', '?'),
            source_widget=getattr(self, '_root_widget', None),
            is_self=False,
            is_friend=True,
        )

    def _close_base(self) -> None:
        clear_active_party_window(self)
        self._window_open = False
        self._party_check_timer = None
        self._menu_flash_timer = None
        self._mention_check_timer = None
        self._old_msg_load_timer = None
        self._old_msg_load_queue = []
        self._close_mention_selector()
        self._unsubscribe_all_changes()

        # Exit our menu popup
        if self._menu_popup is not None:
            self._menu_popup.on_popup_cancel()

        if not self._root_widget or self._root_widget.transitioning_out:
            return

        bui.containerwidget(edit=self._root_widget, transition='out_scale')

    def close(self) -> None:
        self._window_open = False
        self._party_check_timer = None
        self._mention_check_timer = None
        self._close_mention_selector()
        self._unsubscribe_all_changes()
        self._close_base()

    def close_with_sound(self) -> None:
        if get_save_chat_text():
            if hasattr(self, '_text_field') and self._text_field.exists():
                text = bui.textwidget(query=self._text_field) or ''
                try:
                    set_saved_chat_text('party', text)
                except Exception:
                    pass
        self._window_open = False
        self._party_check_timer = None
        self._mention_check_timer = None
        self._close_mention_selector()
        self._unsubscribe_all_changes()
        if self._root_widget and not self._root_widget.transitioning_out:
            bui.getsound('swish').play()
        self._close_base()

    def _get_mention_selector_rect(self) -> tuple[float, float, float, float]:
        if bui.app.ui_v1.uiscale is bui.UIScale.SMALL:
            return (37.0, 79.0, self._scroll_width - 10, 150.0)
        return (37.0, 84.0, self._scroll_width - 10, 150.0)

    def _check_mention_selector(self) -> None:
        """Detect '@' in the chat field and show/hide the mention selector"""
        if (
            not self._root_widget
            or not self._root_widget.exists()
            or not self._text_field
            or not self._text_field.exists()
        ):
            return
        text = str(bui.textwidget(query=self._text_field))
        if text == self._mention_last_text:
            return
        self._mention_last_text = text
        last_at = text.rfind('@')
        if last_at == -1:
            self._close_mention_selector()
            return
        query = text[last_at + 1:]
        if ' ' in query:
            self._close_mention_selector()
            return
        self._update_mention_selector(query)

    def _update_mention_selector(self, query: str) -> None:
        """Build or refresh the mention selector filtered by query"""
        roster = bs.get_game_roster() or []
        if not roster:
            self._close_mention_selector()
            return

        names: list[tuple[str, str]] = []
        seen: set[str] = set()
        for entry in roster:
            account = entry.get('display_string', '')
            candidates: list[str] = []
            if account:
                candidates.append(account)
            for player in entry.get('players', []):
                name = player.get('name_full') or player.get('name', '')
                if name:
                    candidates.append(name)
            for name in candidates:
                if name in seen:
                    continue
                seen.add(name)
                names.append((name, name))

        query_lower = query.lower()
        filtered = [
            (display, insertion)
            for display, insertion in names
            if query_lower in display.lower()
        ]
        if not filtered:
            self._close_mention_selector()
            return

        self._build_mention_selector(filtered)

    def _build_mention_selector(self, players: list[tuple[str, str]]) -> None:
        """Create the mention selector UI with vertical buttons"""
        self._close_mention_selector()
        x, y, width, height = self._get_mention_selector_rect()
        root = bui.scrollwidget(
            parent=self._root_widget,
            position=(x, y),
            size=(width, height),
            color=_global_theme.get_color('COLOR_ACCENT'),
        )
        btn_height = 30
        pad = 2
        btn_x = 10
        btn_w = width * 0.6
        container_h = max(height, len(players) * (btn_height + pad) + pad)
        container = bui.containerwidget(
            parent=root,
            size=(width - 20, container_h),
            background=False,
        )
        self._mention_selector_root = root
        cy = container_h - pad - btn_height
        txt_color = _global_theme.get_color('COLOR_PRIMARY')
        for display, insertion in players:
            btn = bui.buttonwidget(
                parent=container,
                position=(btn_x, cy),
                size=(btn_w, btn_height),
                label='',
                texture=bui.gettexture('white'),
                on_activate_call=bui.WeakCallStrict(
                    self._insert_mention, insertion, display
                ),
                color=_global_theme.get_color('COLOR_BUTTON'),
                enable_sound=False,
            )
            bui.textwidget(
                parent=container,
                position=(btn_x - 27, cy + btn_height * 0.5 - 2),
                size=(btn_w - 16, 0),
                text=bui.Lstr(value=display),
                scale=0.8,
                h_align='left',
                v_align='center',
                color=txt_color,
                maxwidth=btn_w - 16,
                selectable=False,
            )
            self._mention_selector_buttons.append(btn)
            cy -= btn_height + pad

    def _insert_mention(self, insertion: str, display: str) -> None:
        if not self._text_field or not self._text_field.exists():
            return
        text = str(bui.textwidget(query=self._text_field))
        last_at = text.rfind('@')
        if last_at == -1:
            return
        query = text[last_at + 1:]
        tail = text[last_at + 1 + len(query):]
        new_text = text[:last_at] + '@' + insertion + ' ' + tail
        bui.textwidget(edit=self._text_field, text=new_text)
        self._close_mention_selector()
        self._mention_last_text = new_text

    def _close_mention_selector(self) -> None:
        if self._mention_selector_root is not None:
            if self._mention_selector_root.exists():
                self._mention_selector_root.delete()
            self._mention_selector_root = None
        self._mention_selector_buttons.clear()


class _FriendPickerWindow(PopupWindow):

    def __init__(self, friends: list, position: tuple, on_select) -> None:
        self._on_select = on_select
        bg = _global_theme.get_color('COLOR_BUTTON')
        txt_color = _global_theme.get_color('COLOR_PRIMARY')

        row_h = 26
        icon_size = 18
        width = 130
        pad = 4
        max_visible = 6
        visible = min(len(friends), max_visible)
        height = visible * row_h + pad * 2 + 10

        super().__init__(
            position=position,
            size=(width, height),
            bg_color=bg,
            scale=_get_popup_window_scale(),
        )
        bui.containerwidget(edit=self.root_widget, color=bg)

        scroll = bui.scrollwidget(
            parent=self.root_widget,
            position=(pad, pad),
            size=(width - pad * 2, height - pad * 2),
            border_opacity=0.0,
            color=_global_theme.get_color('COLOR_ACCENT'),
        )

        container_h = len(friends) * row_h
        container = bui.containerwidget(
            parent=scroll,
            size=(width - pad * 2 - 20, container_h),
            background=False,
        )

        y = container_h - row_h - 2
        txt_w = width - pad * 2 - 20 - icon_size - 6
        online_ids = get_online_friend_ids()
        local_user_uid = get_session().get('user', {}).get('uid')
        accent_color = _global_theme.get_color('COLOR_ACCENT')
        for friend in friends:
            nick = friend.get('friend_nickname', '?')
            display = nick[:5] + '...' if len(nick) > 5 else nick
            is_online = friend.get('friend_uid') in online_ids
            is_me = local_user_uid is not None and friend.get('friend_uid') == local_user_uid

            bui.imagewidget(
                parent=container,
                position=(2, y + (row_h - icon_size) // 2),
                size=(icon_size, icon_size),
                texture=bui.gettexture('cuteSpaz'),
            )

            _dot_size = 10
            _dot_cx = 2 + icon_size - 4
            _dot_cy = y + (row_h - icon_size) // 2 + 4
            bui.imagewidget(
                parent=container,
                position=(_dot_cx - _dot_size // 2, _dot_cy - _dot_size // 2),
                size=(_dot_size, _dot_size),
                texture=bui.gettexture('circle'),
                color=(0.2, 0.85, 0.2) if is_online else (0.35, 0.35, 0.35),
            )

            bui.textwidget(
                parent=container,
                position=(icon_size, y + row_h / 2 - 13),
                size=(txt_w, row_h),
                text=display,
                scale=0.85,
                maxwidth=txt_w,
                color=accent_color if is_me else txt_color,
                h_align='left',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                on_activate_call=lambda f=friend: self._select(f),
            )
            y -= row_h

    def _select(self, friend: dict) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')
        self._on_select(friend)

    def on_popup_cancel(self) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')


class _FriendActionWindow(PopupWindow):

    def __init__(self, friend: dict, position: tuple,
                 is_online: bool, on_invite, on_message, on_account) -> None:
        bg = _global_theme.get_color('COLOR_BUTTON')
        txt_color = _global_theme.get_color('COLOR_PRIMARY')
        disabled_color = (0.38, 0.38, 0.38)

        row_h = 26
        width = 160

        actions = [
            (get_lang_text('FriendAction.inviteToParty'), on_invite, True),
            (get_lang_text('FriendAction.sendMessage'), on_message, True),
            (get_lang_text('FriendAction.viewAccount'), on_account, False),
        ]
        height = len(actions) * row_h + 8

        super().__init__(
            position=position,
            size=(width, height),
            bg_color=bg,
            scale=_get_popup_window_scale(),
        )
        bui.containerwidget(edit=self.root_widget, color=bg)

        y = height - row_h - 8
        for label, cb, needs_online in actions:
            enabled = not needs_online or is_online
            kw: dict = {}
            if enabled:
                kw = {
                    'selectable': True,
                    'click_activate': True,
                    'autoselect': True,
                    'on_activate_call': lambda c=cb: self._act(c),
                }
            bui.textwidget(
                parent=self.root_widget,
                position=(-4, y + row_h / 2 - 4),
                size=(width - 8, row_h),
                text=label,
                scale=0.8,
                maxwidth=width - 20,
                color=txt_color if enabled else disabled_color,
                h_align='left',
                v_align='center',
                **kw,
            )
            y -= row_h

    def _act(self, callback) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')
        callback()

    def on_popup_cancel(self) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')


# dev_console_add_text fails with RuntimeError if the dev console is not
# active (debug build only, happens when UI scale changes mid-refresh).
# Patch DevConsoleTab.text so the error doesn't propagate back to C++.
# It's annoying to see the console error; I want to fix this later
try:
    import babase as _babase_dc
    DevConsoleTab = _babase_dc.DevConsoleTab
    _orig_dc_text = DevConsoleTab.text

    def _safe_dc_text(self, text, *args, **kwargs):
        try:
            return _orig_dc_text(self, text, *args, **kwargs)
        except RuntimeError:
            pass

    DevConsoleTab.text = _safe_dc_text
except Exception:
    pass

_install_chat_screenmessage_interceptor()


def _patch_chat_hooks() -> None:
    import logging
    import baclassic

    _orig_activate = baclassic.ClassicAppSubsystem.party_icon_activate

    def _patched_activate(self, origin):
        _orig_activate(self, origin)

    baclassic.ClassicAppSubsystem.party_icon_activate = _patched_activate
    logging.info('[LParty] chat hooks patched')

    _start_hud_chat_monitor()


babase.apptimer(0.5, _patch_chat_hooks)

register_shutdown_disconnect()

_ORIGINAL_PARTY_WINDOW = _original_party.PartyWindow
_original_party.PartyWindow = LessPartyWindow