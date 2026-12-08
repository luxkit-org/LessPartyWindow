# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import atexit
import json
import os
import threading
import time
import uuid
import weakref
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING, Union

import _babase
import babase
import bascenev1 as bs
import bauiv1 as bui
from bauiv1 import screenmessage as push

if TYPE_CHECKING:
    from .party import LessPartyWindow
    from ._dm import DMWindow

from ._constants import (
    REMOTE_DIRECTORY, MEDIA_DIRECTORY, DM_MSGS_FILE,
    REMOTE_REPLAYS_DIRECTORY, CHATGLOBAL_BLACKLIST_FILE,
    CFG_NAME_GLOBAL_GATHER, CFG_NAME_CAMERA_LAST_USED,
    CFG_NAME_GLOBAL_CHAT_NOTIFY, CFG_NAME_SHOW_CHANGELOG_ON_UPDATE,
    CFG_NAME_DM_GLOBAL_MUTED,
    CFG_NAME_TRANSLATE_SOURCE_OTHER, CFG_NAME_TRANSLATE_DESTINATION_OTHER,
    CFG_NAME_TRANSLATE_SOURCE_TEXT_FIELD, CFG_NAME_TRANSLATE_DESTINATION_TEXT_FIELD,
    sanitize_replay_name, LUX_WEB_URL, V2_LOGO,
)
from ._notifications import notify_dm_received, notify_global_chat_received
from ._storage import (
    lparty_config, load_friends, save_lparty_config, get_lang_text,
    load_friends_cache, save_friends_cache, clear_friends_cache,
    get_cached_friend_icon, set_cached_friend_icon,
    get_cached_friend_v2, set_cached_friend_v2,
)
from ._misc import log_uiscale, _uiscale_start_monitor
from ._monitor import _roster_start_monitor, _chat_start_monitor
from ._misc import get_active_party_window, insert_into_chat_field
from . import _api
from . import _assets


_SESSION_START = datetime.now(timezone.utc)
_dm_window_open = False
_active_dm_window: 'Optional[weakref.ref[DMWindow]]' = None
_SCREENMSG_CFG_KEY = 'dm_screenmsg_enabled'
_server_online: bool | None = None
_online_friend_uids: set = set()
_online_status_listeners: list = []
_pending_request_count: int = 0
_pending_request_listeners: list = []
_global_unread_count: int = 0
_global_unread_listeners: list = []
_active_dm_chat_friend_uid: Optional[str] = None
_unread_dm_listeners: list = []
_friend_list_change_listeners: list = []
_global_chat_status_listeners: list = []


def set_server_online(val: bool) -> None:
    global _server_online
    if _server_online != val:
        _server_online = val
        _notify_global_chat_status_listeners()


def is_server_online() -> bool | None:
    """Returns True/False once ping completes"""
    return _server_online


def get_online_friend_ids() -> frozenset:
    """Returns the set of currently online friend UIDs"""
    return frozenset(_online_friend_uids)


def normalize_friend(friend: dict) -> dict:
    if friend.get('uid'):
        return friend
    copy = dict(friend)
    copy['uid'] = friend.get('friend_uid') or friend.get('uid') or ''
    return copy


def add_online_status_listener(cb) -> None:
    if cb not in _online_status_listeners:
        _online_status_listeners.append(cb)


def remove_online_status_listener(cb) -> None:
    try:
        _online_status_listeners.remove(cb)
    except ValueError:
        pass


def _notify_online_status_listeners() -> None:
    for cb in list(_online_status_listeners):
        try:
            cb()
        except Exception:
            pass


def add_global_chat_status_listener(cb) -> None:
    if cb not in _global_chat_status_listeners:
        _global_chat_status_listeners.append(cb)


def remove_global_chat_status_listener(cb) -> None:
    try:
        _global_chat_status_listeners.remove(cb)
    except ValueError:
        pass


def _notify_global_chat_status_listeners() -> None:
    for cb in list(_global_chat_status_listeners):
        try:
            cb()
        except Exception:
            pass


_global_chat_mode: str = 'normal'
_global_chat_mode_listeners: list = []


def get_global_chat_mode() -> str:
    return _global_chat_mode


def _set_global_chat_mode(mode: str) -> None:
    global _global_chat_mode
    if mode not in ('normal', 'muted', 'staff_only'):
        mode = 'normal'
    if _global_chat_mode != mode:
        _global_chat_mode = mode
        for cb in list(_global_chat_mode_listeners):
            try:
                cb()
            except Exception:
                pass


def add_global_chat_mode_listener(cb) -> None:
    if cb not in _global_chat_mode_listeners:
        _global_chat_mode_listeners.append(cb)


def remove_global_chat_mode_listener(cb) -> None:
    try:
        _global_chat_mode_listeners.remove(cb)
    except ValueError:
        pass


def get_pending_request_count() -> int:
    return _pending_request_count


def set_pending_request_count(count: int) -> None:
    global _pending_request_count
    _pending_request_count = count
    _notify_pending_request_listeners()


def add_pending_request_listener(cb) -> None:
    if cb not in _pending_request_listeners:
        _pending_request_listeners.append(cb)


def remove_pending_request_listener(cb) -> None:
    try:
        _pending_request_listeners.remove(cb)
    except ValueError:
        pass


def _notify_pending_request_listeners() -> None:
    for cb in list(_pending_request_listeners):
        try:
            cb()
        except Exception:
            pass


def get_global_unread_count() -> int:
    return _global_unread_count


def clear_global_unread() -> None:
    global _global_unread_count
    if _global_unread_count > 0:
        _global_unread_count = 0
        _notify_global_unread_listeners()


def increment_global_unread() -> None:
    global _global_unread_count
    _global_unread_count += 1
    _notify_global_unread_listeners()


def add_global_unread_listener(cb) -> None:
    if cb not in _global_unread_listeners:
        _global_unread_listeners.append(cb)


def remove_global_unread_listener(cb) -> None:
    try:
        _global_unread_listeners.remove(cb)
    except ValueError:
        pass


def _notify_global_unread_listeners() -> None:
    for cb in list(_global_unread_listeners):
        try:
            cb()
        except Exception:
            pass


def set_active_dm_chat(friend_uid: Optional[str]) -> None:
    global _active_dm_chat_friend_uid
    _active_dm_chat_friend_uid = friend_uid


def get_active_dm_chat() -> Optional[str]:
    return _active_dm_chat_friend_uid


def add_unread_dm_listener(cb) -> None:
    if cb not in _unread_dm_listeners:
        _unread_dm_listeners.append(cb)


def remove_unread_dm_listener(cb) -> None:
    try:
        _unread_dm_listeners.remove(cb)
    except ValueError:
        pass


def _notify_unread_dm_listeners() -> None:
    for cb in list(_unread_dm_listeners):
        try:
            cb()
        except Exception:
            pass


def add_friend_list_change_listener(cb) -> None:
    if cb not in _friend_list_change_listeners:
        _friend_list_change_listeners.append(cb)


def remove_friend_list_change_listener(cb) -> None:
    try:
        _friend_list_change_listeners.remove(cb)
    except ValueError:
        pass


def _notify_friend_list_change_listeners() -> None:
    for cb in list(_friend_list_change_listeners):
        try:
            cb()
        except Exception:
            pass


def get_unread_dm_count(friend_uid: str) -> int:
    """Return unread message count for a conversation"""
    return load_dm_msgs().get(friend_uid, {}).get('unread', 0)


def get_all_unread_dm_counts() -> dict:
    """Return {friend_uid: count} for all conversations with unread > 0"""
    return {
        fid: data['unread']
        for fid, data in load_dm_msgs().items()
        if data.get('unread', 0) > 0
    }


def clear_unread_dm_count(friend_uid: str) -> None:
    """Reset unread count to 0 for a conversation"""
    data = load_dm_msgs()
    if data.get(friend_uid, {}).get('unread', 0) > 0:
        data[friend_uid]['unread'] = 0
        _save_dm_msgs(data)
        _notify_unread_dm_listeners()


def increment_unread_dm_count(friend_uid: str) -> None:
    """Increment unread count by 1 for a conversation"""
    data = load_dm_msgs()
    if friend_uid not in data:
        data[friend_uid] = {'nickname': '?', 'messages': [], 'unread': 0}
    data[friend_uid]['unread'] = data[friend_uid].get('unread', 0) + 1
    _save_dm_msgs(data)
    _notify_unread_dm_listeners()


def _on_friend_request_received(sender_nick: str) -> None:
    global _pending_request_count
    _pending_request_count += 1
    _notify_pending_request_listeners()
    try:
        import bauiv1 as bui
        bui.screenmessage(get_lang_text('FriendRequest.received').format(nick=sender_nick), color=(1.0, 0.65, 0.0))
        _assets.play('friend_request_received', 'shieldUp')
    except Exception as e:
            pass


def _on_friend_request_accepted_by_other(sender_nick: str) -> None:
    refresh_online_friends()
    _notify_friend_list_change_listeners()
    try:
        import bauiv1 as bui
        bui.screenmessage(get_lang_text('FriendRequest.acceptedBy').format(nick=sender_nick), color=(0, 1, 0))
        _assets.play('notification_5', 'cashRegister')
    except Exception as e:
        pass


def _format_ban_duration(ban_type: str, duration: int | None) -> str:
    if ban_type == 'permanent':
        return get_lang_text('Admin.permanent').lower()
    if duration is None:
        return ''
    if ban_type == 'hours':
        unit = get_lang_text('Admin.hour') if duration == 1 else get_lang_text('Admin.hours')
    elif ban_type == 'days':
        unit = get_lang_text('Admin.day') if duration == 1 else get_lang_text('Admin.days')
    else:
        unit = ''
    return f'{duration} {unit}'


def _mute_remaining_seconds(expires_at: str | None, duration_sec: int | None) -> int:
    if expires_at:
        try:
            ts_str = expires_at.replace('Z', '+00:00').replace(' ', 'T')
            if ts_str and ts_str[-3] in ('+', '-') and ts_str[-2:].isdigit():
                ts_str += ':00'
            expires = datetime.fromisoformat(ts_str)
            remaining = int((expires - datetime.now(timezone.utc)).total_seconds())
            if remaining > 0:
                return remaining
        except Exception:
            pass
    if isinstance(duration_sec, (int, float)) and duration_sec > 0:
        return int(duration_sec)
    return 0


def _format_mute_remaining(expires_at: str | None, duration_sec: int | None) -> str:
    remaining = _mute_remaining_seconds(expires_at, duration_sec)
    if remaining > 0:
        minutes = remaining // 60
        seconds = remaining % 60
        if minutes > 0:
            return f'{minutes}m {seconds}s'
        return f'{seconds}s'
    return ''


def show_banned_screenmessage(data: dict) -> None:
    try:
        import bauiv1 as bui
        reason = (data.get('reason') or '').strip()
        ban_type = data.get('banType') or data.get('ban_type') or 'permanent'
        duration = data.get('duration')
        duration_text = _format_ban_duration(ban_type, duration)
        if reason:
            text = get_lang_text('BanNotification.bannedWithReason').format(duration=duration_text, reason=reason)
        else:
            text = get_lang_text('BanNotification.banned').format(duration=duration_text)
        bui.screenmessage(text, color=(1, 0.3, 0.3))
        bui.getsound('shieldDown').play()
    except Exception:
        pass


def _on_user_banned(data: dict) -> None:
    _set_local_ban(data)
    if _should_announce_mute():
        show_banned_screenmessage(data)


_LOCAL_BAN_UNTIL: float | None = None
_LAST_BAN_DATA: dict = {}


def _ban_duration_seconds(data: dict) -> float | None:
    ban_type = data.get('banType') or data.get('ban_type') or 'permanent'
    duration = data.get('duration')
    if ban_type == 'permanent' or not isinstance(duration, (int, float)):
        return None
    if ban_type == 'hours':
        return float(duration) * 3600.0
    if ban_type == 'days':
        return float(duration) * 86400.0
    return float(duration)


def _set_local_ban(data: dict) -> None:
    global _LOCAL_BAN_UNTIL, _LAST_BAN_DATA
    _LAST_BAN_DATA = dict(data) if isinstance(data, dict) else {}
    ban_type = _LAST_BAN_DATA.get('banType') or _LAST_BAN_DATA.get('ban_type') or 'permanent'
    if ban_type == 'permanent':
        _LOCAL_BAN_UNTIL = float('inf')
        _notify_global_chat_status_listeners()
        return
    expires_at = _LAST_BAN_DATA.get('expiresAt') or _LAST_BAN_DATA.get('expires_at')
    if expires_at:
        try:
            ts_str = expires_at.replace('Z', '+00:00').replace(' ', 'T')
            if ts_str and ts_str[-3] in ('+', '-') and ts_str[-2:].isdigit():
                ts_str += ':00'
            expires = datetime.fromisoformat(ts_str)
            remaining = (expires - datetime.now(timezone.utc)).total_seconds()
            _LOCAL_BAN_UNTIL = time.monotonic() + remaining if remaining > 0 else None
            _notify_global_chat_status_listeners()
            return
        except Exception:
            pass
    secs = _ban_duration_seconds(_LAST_BAN_DATA)
    if secs is None:
        _LOCAL_BAN_UNTIL = float('inf')
    elif secs > 0:
        _LOCAL_BAN_UNTIL = time.monotonic() + secs
    else:
        _LOCAL_BAN_UNTIL = None
    _notify_global_chat_status_listeners()


def clear_local_ban() -> None:
    global _LOCAL_BAN_UNTIL
    _LOCAL_BAN_UNTIL = None
    _notify_global_chat_status_listeners()


def is_locally_banned() -> bool:
    return _LOCAL_BAN_UNTIL is not None and time.monotonic() < _LOCAL_BAN_UNTIL


def local_ban_remaining() -> float:
    if _LOCAL_BAN_UNTIL is None:
        return 0.0
    return max(0.0, _LOCAL_BAN_UNTIL - time.monotonic())


def local_ban_permanent() -> bool:
    return _LOCAL_BAN_UNTIL is not None and _LOCAL_BAN_UNTIL == float('inf')


def last_ban_data() -> dict:
    return dict(_LAST_BAN_DATA)


def _on_user_muted(data: dict) -> None:
    _set_local_mute(data)
    if _should_announce_mute():
        try:
            bui.screenmessage(
                get_lang_text('MuteNotification.muted').format(
                    time=_format_mute_remaining(
                        data.get('expiresAt') if isinstance(data, dict) else None,
                        data.get('durationSec') if isinstance(data, dict) else None,
                    )
                ),
                color=(1, 0.5, 0.0),
            )
        except Exception:
            pass


_LAST_MUTE_MSG_AT: float | None = None
_MUTE_MSG_MIN_GAP_SEC = 2.5


def _should_announce_mute() -> bool:
    global _LAST_MUTE_MSG_AT
    now = time.monotonic()
    if (_LAST_MUTE_MSG_AT is not None
            and now - _LAST_MUTE_MSG_AT < _MUTE_MSG_MIN_GAP_SEC):
        return False
    _LAST_MUTE_MSG_AT = now
    return True


_LOCAL_MUTE_UNTIL: float | None = None


def _set_local_mute(data: dict) -> None:
    global _LOCAL_MUTE_UNTIL
    secs = _mute_remaining_seconds(data.get('expiresAt'), data.get('durationSec'))
    if secs > 0:
        _LOCAL_MUTE_UNTIL = time.monotonic() + secs
        _notify_global_chat_status_listeners()


def clear_local_mute() -> None:
    global _LOCAL_MUTE_UNTIL
    _LOCAL_MUTE_UNTIL = None
    _notify_global_chat_status_listeners()


def is_locally_muted() -> bool:
    return _LOCAL_MUTE_UNTIL is not None and time.monotonic() < _LOCAL_MUTE_UNTIL


def local_mute_remaining() -> int:
    if _LOCAL_MUTE_UNTIL is None:
        return 0
    return max(0, int(_LOCAL_MUTE_UNTIL - time.monotonic()))


def _on_chat_error(data: dict) -> None:
    try:
        import bauiv1 as bui
        reason = data.get('reason') if isinstance(data, dict) else None
        if reason == 'rate_limited':
            retry = data.get('retryAfter', 10)
            text = get_lang_text('Chat.rateLimited').format(seconds=retry)
            bui.screenmessage(text, color=(1, 0.5, 0.0))
            bui.getsound('error').play()
    except Exception:
        pass


def _announce_global_error(reason: str) -> None:
    try:
        import bauiv1 as bui
        if reason == 'chat.muted':
            bui.screenmessage(get_lang_text('GlobalChat.chatMuted'), color=(1, 0.3, 0.3))
        elif reason == 'chat.staff_only':
            bui.screenmessage(get_lang_text('GlobalChat.staffOnly'), color=(1, 0.5, 0.0))
        else:
            bui.screenmessage(get_lang_text('DM.sendFailed'), color=(1, 0.3, 0.3))
        bui.getsound('error').play()
    except Exception:
        pass


def get_session_start() -> datetime:
    return _SESSION_START


def set_dm_window_open(val: bool) -> None:
    global _dm_window_open
    _dm_window_open = val


def is_dm_window_open() -> bool:
    return _dm_window_open


def close_dm_window() -> None:
    global _active_dm_window
    dm_ref = _active_dm_window
    dm = dm_ref() if dm_ref is not None else None
    if dm is not None:
        try:
            dm._close()
        except Exception:
            pass


def get_active_dm_window() -> 'Optional[DMWindow]':
    dm_ref = _active_dm_window
    return dm_ref() if dm_ref is not None else None


def set_active_dm_window_ref(dm: 'Optional[DMWindow]') -> None:
    global _active_dm_window
    _active_dm_window = weakref.ref(dm) if dm is not None else None


def add_dm_delivery_listener(cb: Callable) -> None:
    if cb not in _dm_delivery_listeners:
        _dm_delivery_listeners.append(cb)


def remove_dm_delivery_listener(cb: Callable) -> None:
    try:
        _dm_delivery_listeners.remove(cb)
    except ValueError:
        pass


def get_screenmsg_enabled() -> bool:
    return bool(babase.app.config.get(_SCREENMSG_CFG_KEY, True))


def set_screenmsg_enabled(val: bool) -> None:
    babase.app.config[_SCREENMSG_CFG_KEY] = val
    babase.app.config.apply_and_commit()

_CFG_KEY = 'dm_auth'
_ACCOUNTS_KEY = 'dm_accounts'
_DM_TARGET_KEY = 'dm_chat_target'
_INVITE_BLOCK_KEY = 'dm_invite_block'
_PENDING_AUTH_EVENT_KEY = 'dm_pending_auth_event'
_INVITE_BLOCK_DEFAULT_MINUTES = 5
_INVITE_BLOCK_MAX_MINUTES = 300


def get_session() -> dict:
    return babase.app.config.get(_CFG_KEY, {})


def get_dm_chat_target() -> Optional[dict]:
    uid = _get_my_user_id()
    if uid is None:
        return None
    return babase.app.config.get(_DM_TARGET_KEY, {}).get(uid)


def set_dm_chat_target(target: Optional[dict]) -> None:
    uid = _get_my_user_id()
    if uid is None:
        return
    targets = dict(babase.app.config.get(_DM_TARGET_KEY, {}))
    if target is None:
        targets.pop(uid, None)
    else:
        targets[uid] = target
    babase.app.config[_DM_TARGET_KEY] = targets
    babase.app.config.apply_and_commit()


def get_invite_block(nickname: str) -> Optional[dict]:
    blocks = babase.app.config.get(_INVITE_BLOCK_KEY, {})
    block = blocks.get(nickname)
    if not block:
        return None
    try:
        until = datetime.fromisoformat(block['until'])
        if datetime.now(timezone.utc) < until:
            return block
        # expired: clean up
        new_blocks = {k: v for k, v in blocks.items() if k != nickname}
        babase.app.config[_INVITE_BLOCK_KEY] = new_blocks
        babase.app.config.apply_and_commit()
        return None
    except Exception:
        return None


def set_invite_block(nickname: str, minutes: int) -> None:
    from datetime import timedelta
    minutes = max(1, min(minutes, _INVITE_BLOCK_MAX_MINUTES))
    blocks = dict(babase.app.config.get(_INVITE_BLOCK_KEY, {}))
    until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
    blocks[nickname] = {'until': until, 'minutes': minutes}
    babase.app.config[_INVITE_BLOCK_KEY] = blocks
    babase.app.config.apply_and_commit()


def clear_invite_block(nickname: str) -> None:
    blocks = dict(babase.app.config.get(_INVITE_BLOCK_KEY, {}))
    if nickname in blocks:
        del blocks[nickname]
        babase.app.config[_INVITE_BLOCK_KEY] = blocks
        babase.app.config.apply_and_commit()


def is_invite_blocked(nickname: str) -> bool:
    return get_invite_block(nickname) is not None


def is_global_chat_muted() -> bool:
    return bool(lparty_config.get(CFG_NAME_DM_GLOBAL_MUTED, False))


def _censor_global_content(text: str) -> str:
    if not text:
        return text
    try:
        from ._wordsensoring import censor_text, is_enabled
        if is_enabled():
            return censor_text(text)
    except Exception:
        pass
    return text


_global_chat_muted: dict = {}
_global_chat_blocked: dict = {}
_global_chat_blacklist_loaded = False


def load_global_chat_blacklist() -> None:
    global _global_chat_blocked, _global_chat_blacklist_loaded
    _global_chat_blocked = {}
    try:
        with open(CHATGLOBAL_BLACKLIST_FILE, encoding='utf-8') as f:
            data = json.load(f)
        raw = data.get('blocked', [])
        if isinstance(raw, list):
            for entry in raw:
                if not isinstance(entry, dict):
                    continue
                uid = str(entry.get('uid') or '').strip()
                if not uid:
                    continue
                _global_chat_blocked[uid] = {
                    'uid': uid,
                    'name': entry.get('name') or entry.get('primary') or '?',
                    'timestamp': entry.get('timestamp'),
                }
    except Exception:
        pass
    _global_chat_blacklist_loaded = True


def save_global_chat_blacklist() -> None:
    try:
        os.makedirs(REMOTE_DIRECTORY, exist_ok=True)
        with open(CHATGLOBAL_BLACKLIST_FILE, 'w', encoding='utf-8') as f:
            json.dump({
                'blocked': sorted(
                    _global_chat_blocked.values(),
                    key=lambda e: e.get('timestamp') or 0,
                )
            }, f, indent=2)
    except Exception:
        pass


def _ensure_global_chat_blacklist_loaded() -> None:
    if not _global_chat_blacklist_loaded:
        load_global_chat_blacklist()


def is_global_chat_user_muted(uid) -> bool:
    return uid is not None and str(uid) in _global_chat_muted


def is_global_chat_user_blocked(uid) -> bool:
    _ensure_global_chat_blacklist_loaded()
    return uid is not None and str(uid) in _global_chat_blocked


def is_global_chat_user_filtered(uid) -> bool:
    return is_global_chat_user_muted(uid) or is_global_chat_user_blocked(uid)


def add_global_chat_mute(uid, name: str) -> None:
    uid = str(uid or '')
    if not uid:
        return
    _global_chat_muted[uid] = {
        'uid': uid,
        'name': name or '?',
        'timestamp': int(time.time()),
    }
    purge_global_chat_user(uid)


def remove_global_chat_mute(uid) -> None:
    _global_chat_muted.pop(str(uid or ''), None)


def add_global_chat_block(uid, name: str) -> None:
    uid = str(uid or '')
    if not uid:
        return
    _ensure_global_chat_blacklist_loaded()
    _global_chat_blocked[uid] = {
        'uid': uid,
        'name': name or '?',
        'timestamp': int(time.time()),
    }
    save_global_chat_blacklist()
    purge_global_chat_user(uid)


def remove_global_chat_block(uid) -> None:
    _ensure_global_chat_blacklist_loaded()
    if _global_chat_blocked.pop(str(uid or ''), None) is not None:
        save_global_chat_blacklist()


def get_global_chat_muted() -> list:
    return sorted(_global_chat_muted.values(), key=lambda e: e.get('timestamp') or 0)


def get_global_chat_blocked() -> list:
    _ensure_global_chat_blacklist_loaded()
    return sorted(_global_chat_blocked.values(), key=lambda e: e.get('timestamp') or 0)


def purge_global_chat_user(uid) -> None:
    uid = str(uid or '')
    if not uid:
        return
    gs = get_global_session()
    if gs is not None:
        gs._cache = [
            m for m in gs._cache
            if str(m.get('sender_uid') or m.get('uid')) != uid
        ]


_pending_access_token: Optional[str] = None
_pending_session_id: Optional[str] = None


def get_access_token() -> Optional[str]:
    if _pending_access_token is not None:
        return _pending_access_token
    return get_session().get('accessToken')


def get_session_secret() -> Optional[str]:
    return get_session().get('sessionSecret')


def get_session_id() -> Optional[str]:
    if _pending_session_id is not None:
        return _pending_session_id
    return get_session().get('sessionId')


def _get_current_user_name() -> str:
    user = get_session().get('user', {})
    return user.get('nickname') or user.get('name') or ''


def _save_access_token(token: str) -> None:
    global _pending_access_token
    _pending_access_token = token

    def _apply():
        global _pending_access_token
        config = babase.app.config
        session = dict(config.get(_CFG_KEY, {}))
        session["accessToken"] = token
        config[_CFG_KEY] = session
        config.apply_and_commit()
        _pending_access_token = None

    try:
        _apply()
    except RuntimeError:
        babase.pushcall(_apply, from_other_thread=True)


def _save_session_id(session_id: str) -> None:
    global _pending_session_id
    _pending_session_id = session_id

    def _apply():
        global _pending_session_id
        config = babase.app.config
        session = dict(config.get(_CFG_KEY, {}))
        session["sessionId"] = session_id
        config[_CFG_KEY] = session
        config.apply_and_commit()
        _pending_session_id = None

    try:
        _apply()
    except RuntimeError:
        babase.pushcall(_apply, from_other_thread=True)


def is_logged_in() -> bool:
    session = get_session()
    return bool(session.get("sessionSecret") and session.get("user", {}).get("uid"))


def get_accounts_list() -> list:
    return list(babase.app.config.get(_ACCOUNTS_KEY, []))


def _save_accounts_list(accounts: list) -> None:
    babase.app.config[_ACCOUNTS_KEY] = accounts
    babase.app.config.apply_and_commit()


def remove_account_from_list(key: str | int) -> None:
    uid = str(key)
    accounts = [a for a in get_accounts_list() if str(a.get('user', {}).get('uid', '')) != uid]
    _save_accounts_list(accounts)
    clear_friends_cache(uid)
    if str(get_session().get('user', {}).get('uid', '')) == uid:
        full_logout()


def _apply_session_to_config(data: dict) -> None:
    config = babase.app.config
    previous = get_session()
    user = data.get('user', previous.get('user', {}))
    secret = data.get('sessionSecret', '')
    access = data.get('accessToken', '')
    session_id = data.get('sessionId', '')
    if not session_id and previous.get('user', {}).get('uid') == user.get('uid'):
        session_id = previous.get('sessionId', '')
    config[_CFG_KEY] = {
        'accessToken': access,
        'sessionSecret': secret,
        'sessionId': session_id,
        'user': user,
    }
    if user.get('uid') and secret:
        uid = str(user.get('uid'))
        name = str(user.get('name', '') or user.get('nickname', ''))
        accounts = list(config.get(_ACCOUNTS_KEY, []))
        found = False
        for i, acc in enumerate(accounts):
            acc_uid = str(acc.get('user', {}).get('uid', ''))
            acc_name = str(acc.get('user', {}).get('name', '') or acc.get('user', {}).get('nickname', ''))
            if acc_uid == uid or (name and acc_name == name):
                accounts[i] = {'user': user, 'sessionSecret': secret, 'sessionId': session_id}
                found = True
                break
        if not found:
            accounts.append({'user': user, 'sessionSecret': secret, 'sessionId': session_id})
        config[_ACCOUNTS_KEY] = accounts


def _activate_account() -> None:
    session = get_session()
    name = session.get('user', {}).get('name', '')
    if not name:
        return
    try:
        import _baclassic
        cached = cfg.get('AccountCache', {})
        if not isinstance(cached, dict):
            cached = {}
        # IGNORE THIS, IT WILL BE USED IN LUX HEHE..
        _baclassic.set_root_ui_account_values(
            tickets=-1, tokens=-1,
            league_type='', league_number=-1, league_rank=-1,
            achievements_percent_text='', level_text='', xp_text='',
            inbox_count=-1, inbox_count_is_max=False,
            inbox_announce_text='', gold_pass=False,
            chest_0_appearance='', chest_1_appearance='',
            chest_2_appearance='', chest_3_appearance='',
            chest_0_create_time=-1.0, chest_1_create_time=-1.0,
            chest_2_create_time=-1.0, chest_3_create_time=-1.0,
            chest_0_unlock_time=-1.0, chest_1_unlock_time=-1.0,
            chest_2_unlock_time=-1.0, chest_3_unlock_time=-1.0,
            chest_0_unlock_tokens=-1, chest_1_unlock_tokens=-1,
            chest_2_unlock_tokens=-1, chest_3_unlock_tokens=-1,
            chest_0_ad_allow_time=-1.0, chest_1_ad_allow_time=-1.0,
            chest_2_ad_allow_time=-1.0, chest_3_ad_allow_time=-1.0,
            store_style='', purple_tickets=-1,
        )
        _baclassic.set_root_ui_account_values(
            tickets=cached.get('tickets', 0),
            tokens=cached.get('tokens', 0),
            league_type=cached.get('league_type', ''),
            league_number=cached.get('league_number', -1),
            league_rank=cached.get('league_rank', -1),
            achievements_percent_text='',
            level_text=cached.get('level_text', ''),
            xp_text=cached.get('xp_text', ''),
            inbox_count=-1,
            inbox_count_is_max=False,
            inbox_announce_text='',
            gold_pass=cached.get('gold_pass', False),
            chest_0_appearance='',
            chest_1_appearance='',
            chest_2_appearance='',
            chest_3_appearance='',
            chest_0_create_time=-1.0,
            chest_1_create_time=-1.0,
            chest_2_create_time=-1.0,
            chest_3_create_time=-1.0,
            chest_0_unlock_time=-1.0,
            chest_1_unlock_time=-1.0,
            chest_2_unlock_time=-1.0,
            chest_3_unlock_time=-1.0,
            chest_0_unlock_tokens=-1,
            chest_1_unlock_tokens=-1,
            chest_2_unlock_tokens=-1,
            chest_3_unlock_tokens=-1,
            chest_0_ad_allow_time=-1.0,
            chest_1_ad_allow_time=-1.0,
            chest_2_ad_allow_time=-1.0,
            chest_3_ad_allow_time=-1.0,
            store_style='',
            purple_tickets=cached.get('purple_tickets', 0),
        )
        _baclassic.set_have_live_account_values(True)
    except Exception:
        pass


def save_session(data: dict) -> None:
    global _session_rejected_handled
    with _session_rejected_lock:
        _session_rejected_handled = False
    _apply_session_to_config(data)
    babase.app.config.apply_and_commit()
    _activate_account()


def patch_session_user(fields: dict) -> None:
    session = get_session()
    user = {**session.get('user', {}), **fields}
    save_session({**session, 'user': user})


def clear_session() -> None:
    config = babase.app.config
    config.pop(_CFG_KEY, None)
    config.apply_and_commit()


_UA = 'Mozilla/5.0 (compatible)'


def api(key: str, params: Optional[dict] = None,
        body: Optional[dict] = None) -> tuple[Any, int]:
    return _api.api_call(key, params, body)


def api_upload(key: str, params: Optional[dict],
               file_path: str, field_name: str) -> tuple[Any, int]:
    return _api.api_upload(key, params, file_path, field_name)


def api_download(key: str,
                 params: Optional[dict] = None) -> tuple[Optional[bytes], int]:
    return _api.api_download(key, params)


def translate_text(text: str, src: str, dst: str) -> str:
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError

    url = f'{_api._BASE_URL}/translate'
    body = json.dumps({'text': text, 'source': src, 'target': dst}).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
        'Accept': 'application/json',
        'Origin': LUX_WEB_URL,
        'Referer': f'{LUX_WEB_URL}/',
    }
    req = Request(url, data=body, headers=headers, method='POST')

    try:
        with urlopen(req, timeout=15, context=_api._ssl_context) as response:
            raw = response.read().decode('utf-8')
            data = json.loads(raw)
            if data.get('ok'):
                return data.get('translatedText', text)
            return text
    except HTTPError as e:
        error_body = e.read().decode('utf-8', errors='replace')
        print(f'[translate_text] HTTPError {e.code}: {error_body[:200]}')
        try:
            error_data = json.loads(error_body)
            detail = error_data.get('detail', '')
            if 'empty_text' in detail or 'text: Too small' in detail:
                raise ValueError('translate_empty_text')
            if 'missing_target' in detail or 'target: Invalid' in detail:
                raise ValueError('translate_missing_target')
        except (json.JSONDecodeError, ValueError):
            pass
        raise
    except Exception as e:
        print(f'[translate_text] Exception: {type(e).__name__}: {e}')
        raise


def translate_widget_text(
    text: str,
    widget: bui.Widget | None,
    prefix: str = '',
    source_key: str = CFG_NAME_TRANSLATE_SOURCE_OTHER,
    destination_key: str = CFG_NAME_TRANSLATE_DESTINATION_OTHER,
) -> None:
    from threading import Thread

    text = text.strip()
    if not text or not any(c.isalpha() for c in text):
        bui.getsound('error').play()
        babase.screenmessage(
            get_lang_text('translateEmptyText'),
            color=(1.0, 0.3, 0.3),
        )
        return

    src = lparty_config.get(source_key, 'auto')
    dst = lparty_config.get(destination_key, '')
    if not dst:
        bui.getsound('error').play()
        babase.screenmessage(
            get_lang_text('translateMissingTarget'),
            color=(1.0, 0.3, 0.3),
        )
        return

    babase.screenmessage(get_lang_text('translateTranslating'), color=(0.6, 0.6, 1.0))

    def _apply(translated: str) -> None:
        if translated.lower() == text.lower():
            return
        if widget and widget.exists():
            bui.textwidget(edit=widget, text=prefix + translated)

    def _run() -> None:
        try:
            translated = translate_text(text, src, dst)
            babase.pushcall(lambda: _apply(translated), from_other_thread=True)
        except ValueError as e:
            error_key = str(e)
            print(f'[translate_widget_text] ValueError: {error_key}')
            babase.pushcall(
                lambda: babase.screenmessage(
                    get_lang_text(error_key) if get_lang_text(error_key) != error_key else str(e),
                    color=(1.0, 0.3, 0.3),
                ),
                from_other_thread=True,
            )
        except Exception as e:
            print(f'[translate_widget_text] Exception: {type(e).__name__}: {e}')
            babase.pushcall(
                lambda: babase.screenmessage(
                    get_lang_text('translateFailed'),
                    color=(1.0, 0.3, 0.3),
                ),
                from_other_thread=True,
            )

    Thread(target=_run, daemon=True).start()


def _stop_social_sessions() -> None:
    global _pending_request_count, _global_unread_count, _global_session, _friends_session, _sessions_session
    _api.invalidate_access_token_cache()
    _online_friend_uids.clear()
    _pending_request_count = 0
    _global_unread_count = 0
    with _global_session_lock:
        gs = _global_session
        _global_session = None
    with _friends_session_lock:
        fs = _friends_session
        _friends_session = None
    with _sessions_session_lock:
        ss = _sessions_session
        _sessions_session = None
    if gs is not None:
        gs.stop()
    if fs is not None:
        fs.stop()
    if ss is not None:
        ss.stop()
    clear_session()


def full_logout() -> None:
    clear_local_mute()
    clear_local_ban()
    key = get_session().get('user', {}).get('uid')
    if key is not None:
        clear_friends_cache(key)
    _stop_social_sessions()


def force_logout_and_remove_account(message: str) -> None:
    global _force_logout_last_time
    with _force_logout_lock:
        now = time.time()
        if now - _force_logout_last_time < 3.0:
            return
        _force_logout_last_time = now
    user = get_session().get('user', {})
    key = str(user.get('uid') or user.get('id') or '')
    full_logout()
    if key:
        remove_account_from_list(key)
    try:
        close_dm_window()
        bui.screenmessage(message, color=(1.0, 0.3, 0.3))
        bui.getsound('error').play()
    except Exception:
        pass
    try:
        if get_accounts_list():
            from ._accounts import AccountsActionSheet, party_parent_widget
            AccountsActionSheet(popup_widget=party_parent_widget())
        else:
            from ._dm import DMWindow
            DMWindow()
    except Exception:
        pass


def _set_pending_auth_event(reason_key: str, name: str = '') -> None:
    def _apply() -> None:
        babase.app.config[_PENDING_AUTH_EVENT_KEY] = {
            'reason': reason_key,
            'name': name,
        }
        babase.app.config.apply_and_commit()
    try:
        _apply()
    except RuntimeError:
        babase.pushcall(_apply, from_other_thread=True)


def _consume_pending_auth_event() -> tuple[Optional[str], str]:
    value = babase.app.config.get(_PENDING_AUTH_EVENT_KEY)
    if value:
        try:
            del babase.app.config[_PENDING_AUTH_EVENT_KEY]
            babase.app.config.apply_and_commit()
        except Exception:
            pass
    if isinstance(value, dict):
        return value.get('reason'), value.get('name', '')
    if isinstance(value, str):
        return value, ''
    return None, ''


def logout_current_account_and_show(reason_key: str, name: str = '') -> None:
    def _run() -> None:
        _consume_pending_auth_event()
        message = get_lang_text(reason_key)
        if name:
            message = message.replace('{name}', name)
        force_logout_and_remove_account(message)
    try:
        _run()
    except RuntimeError:
        babase.pushcall(_run, from_other_thread=True)


_session_rejected_lock = threading.Lock()
_session_rejected_handled = False


def _handle_session_rejected() -> None:
    global _session_rejected_handled
    with _session_rejected_lock:
        if _session_rejected_handled:
            return
        _session_rejected_handled = True
    print('[party] session rejected by server, signing out')
    name = _get_current_user_name()
    _set_pending_auth_event('Session.signedOutElsewhere', name)
    babase.pushcall(
        lambda: logout_current_account_and_show('Session.signedOutElsewhere', name),
        from_other_thread=True,
    )


def _sio_token_refresher() -> Optional[str]:
    token = _api.refresh_access_token()
    if token is None and is_logged_in() and _api.last_refresh_status() in (401, 403):
        _handle_session_rejected()
    return token


def _try_refresh_session() -> bool:
    success, auth_error, body = _refresh_current_session()
    if success:
        body2, status2 = api('auth_me')
        if status2 == 200 and isinstance(body2, dict) and body2.get('uid'):
            session_data = {
                'sessionSecret': get_session_secret() or '',
                'user': body2,
                'accessToken': get_access_token() or '',
            }
            babase.pushcall(
                lambda: save_session(session_data), from_other_thread=True
            )
            return True
    if auth_error:
        code = body.get('code') if isinstance(body, dict) else None
        name = _get_current_user_name()
        if code == 'account.not_found':
            logout_current_account_and_show('Session.accountDeleted', name)
        else:
            logout_current_account_and_show('Session.signedOutElsewhere', name)
        return False
    return False


def _refresh_current_session() -> tuple[bool, bool, Any]:
    secret = get_session_secret()
    if not secret:
        return False, True, {}
    body, status = api(
        'session_token', {},
        {'sessionSecret': secret, 'deviceUuid': _api.get_device_uuid()},
    )
    if status == 200 and isinstance(body, dict) and body.get('accessToken'):
        new_token = body['accessToken']
        _save_access_token(new_token)
        session_id = body.get('sessionId')
        if session_id:
            _save_session_id(session_id)
        return True, False, body
    if status == 401:
        return False, True, body
    return False, False, body


def validate_active_account() -> bool:
    if not is_logged_in():
        return False
    if not get_access_token():
        return _try_refresh_session()
    body, status = api('auth_me')
    name = body.get('nickname') or body.get('name') or _get_current_user_name() if isinstance(body, dict) else _get_current_user_name()
    if status == 404:
        logout_current_account_and_show('Session.accountDeleted', name)
        return False
    if status == 401:
        code = body.get('code') if isinstance(body, dict) else None
        if code == 'account.not_found':
            logout_current_account_and_show('Session.accountDeleted', name)
            return False
        if code == 'session.revoked':
            logout_current_account_and_show('Session.signedOutElsewhere', name)
            return False
    if status == 200 and isinstance(body, dict) and body.get('uid'):
        refreshed, auth_error, refresh_body = _refresh_current_session()
        if auth_error:
            code = refresh_body.get('code') if isinstance(refresh_body, dict) else None
            if code == 'account.not_found':
                logout_current_account_and_show('Session.accountDeleted', name)
            else:
                logout_current_account_and_show('Session.signedOutElsewhere', name)
            return False
        secret = get_session().get('sessionSecret', '') or ''
        session_data = {
            'sessionSecret': secret,
            'user': body,
            'accessToken': get_access_token() or '',
        }
        babase.pushcall(
            lambda: save_session(session_data), from_other_thread=True
        )
        return True
    if status == 0 or (isinstance(status, int) and status >= 500):
        return False
    return _try_refresh_session()


def _start_social_sessions() -> None:
    def _run() -> None:
        _sio_token_refresher()
        if not is_logged_in():
            return
        ensure_friends_session()
        ensure_sessions_session()
        babase.pushcall(_schedule_presence_keepalive, from_other_thread=True)

    threading.Thread(target=_run, daemon=True).start()


def _show_welcome(game_name: str, api_nick: str) -> None:
    if not game_name and not api_nick:
        return
    if api_nick and game_name:
        msg = get_lang_text('Welcome.both').format(nick=api_nick, game=game_name)
    elif api_nick:
        msg = get_lang_text('Welcome.onlyNick').format(nick=api_nick)
    else:
        msg = get_lang_text('Welcome.onlyGame').format(game=game_name)
    babase.screenmessage(msg, color=(0.5, 1.0, 0.7))


def sync_v2_account(game_name: str) -> None:
    clean = game_name.replace(V2_LOGO, '').strip()
    if not clean or not is_logged_in():
        return
    body, status = api('auth_me')
    if status != 200 or not isinstance(body, dict):
        return
    if (body.get('v2') or '').strip() == clean:
        return
    result, put_status = api('user_me_v2', body={'v2': clean})
    if put_status == 200 and isinstance(result, dict):
        babase.pushcall(
            lambda: patch_session_user({'v2': result.get('v2', clean)}),
            from_other_thread=True,
        )


def log_active_accounts() -> None:
    # IGNORE THIS, IT WILL BE USED IN LUX HEHE
    plus = babase.app.plus
    game_name = ''
    if plus is not None:
        try:
            game_name = plus.get_v1_account_display_string()
        except Exception:
            pass

    pending_reason, pending_name = _consume_pending_auth_event()
    if pending_reason and is_logged_in():
        logout_current_account_and_show(pending_reason, pending_name)
        return

    if not is_logged_in():
        if game_name:
            _show_welcome(game_name, '')
        return

    def _run() -> None:
        if not validate_active_account():
            if game_name:
                babase.pushcall(
                    lambda: _show_welcome(game_name, ''),
                    from_other_thread=True,
                )
            return
        user = get_session().get('user', {})
        api_nick = (user.get('nickname') or user.get('name', '')) if is_server_online() else ''
        babase.pushcall(
            lambda: _show_welcome(game_name, api_nick),
            from_other_thread=True,
        )
        sync_v2_account(game_name)
        _start_social_sessions()

    threading.Thread(target=_run, daemon=True).start()


def ensure_online_presence() -> None:
    if not is_logged_in():
        return
    if not validate_active_account():
        return
    _start_social_sessions()


def _schedule_presence_keepalive() -> None:
    global _presence_keepalive_scheduled
    if not is_logged_in():
        _presence_keepalive_scheduled = False
        return
    try:
        ensure_friends_session()
        ensure_sessions_session()
    except Exception:
        pass
    if _presence_keepalive_scheduled:
        return
    _presence_keepalive_scheduled = True

    def _run() -> None:
        global _presence_keepalive_scheduled
        _presence_keepalive_scheduled = False
        _schedule_presence_keepalive()

    babase.apptimer(30.0, _run)


_shutdown_disconnect_registered = False


def _post_presence_disconnect() -> None:
    if not is_logged_in():
        return
    token = get_access_token() or ''
    if not token:
        return

    from urllib.request import Request, urlopen

    url = f'{_api._BASE_URL}/presence/disconnect'
    req = Request(url, data=b'', headers={
        'Authorization': f'Bearer {token}',
        'User-Agent': 'Mozilla/5.0 (compatible)',
    }, method='POST')
    try:
        with urlopen(req, timeout=3.0, context=_api._ssl_context):
            pass
    except Exception as e:
        print(f'[party] presence disconnect failed: {e}')


def register_shutdown_disconnect() -> None:
    global _shutdown_disconnect_registered
    if _shutdown_disconnect_registered:
        return
    _shutdown_disconnect_registered = True
    try:
        import asyncio
        babase.app.add_shutdown_task(asyncio.to_thread(_post_presence_disconnect))
    except Exception as e:
        print(f'[party] shutdown disconnect registration failed: {e}')


_primary_changed_reg = None
_presence_keepalive_scheduled = False


def _on_global_primary_changed(handle) -> None:
    if handle is None:
        _stop_social_sessions()
        close_dm_window()
    else:
        threading.Thread(target=ensure_online_presence, daemon=True).start()
        dm = get_active_dm_window()
        if dm is not None and dm._root_widget.exists():
            def _reload() -> None:
                try:
                    dm._close()
                except Exception:
                    pass
                import party._dm as _dm_module
                babase.apptimer(0.3, _dm_module.DMWindow)
            babase.pushcall(_reload, from_other_thread=True)


def _wire_global_account_callbacks() -> None:
    global _primary_changed_reg
    plus = babase.app.plus
    if plus is None:
        babase.apptimer(1.0, _wire_global_account_callbacks)
        return
    try:
        _primary_changed_reg = (
            plus.accounts.on_primary_account_changed_callbacks.register(
                _on_global_primary_changed
            )
        )
    except AttributeError:
        pass
    if is_logged_in():
        threading.Thread(target=ensure_online_presence, daemon=True).start()


def _parse_ppm_for_ui(file_path: str, grid_size: int = 20) -> Optional[list]:
    from math import floor
    try:
        with open(file_path, 'rb') as f:
            magic = f.readline().strip()
            if magic != b'P6':
                return None
            ow = oh = 0
            mv: Optional[int] = None
            while ow == 0 or oh == 0 or mv is None:
                line = f.readline().strip()
                if line.startswith(b'#'):
                    continue
                parts = line.split()
                if ow == 0 and len(parts) >= 2:
                    ow, oh = int(parts[0]), int(parts[1])
                    if len(parts) >= 3:
                        mv = int(parts[2])
                elif mv is None and parts:
                    mv = int(parts[0])
            if ow > 8192 or oh > 8192:
                return None
            if ow * oh > 64_000_000:
                return None
            raw = f.read(ow * oh * 3)
        if len(raw) < ow * oh * 3:
            return None
        tw = th = grid_size
        xsf = ow / tw
        ysf = oh / th
        mv_f = max(mv or 255, 1)
        pixels = []
        for ty in range(th):
            for tx in range(tw):
                ox = min(ow - 1, floor(tx * xsf))
                oy = min(oh - 1, floor(ty * ysf))
                idx = (oy * ow + ox) * 3
                pixels.append((raw[idx] / mv_f, raw[idx + 1] / mv_f, raw[idx + 2] / mv_f))
        return pixels
    except Exception as e:
        print(f'[PPM] parse error: {e}')
        return None


def sync_my_role() -> None:
    body, status = api('auth_me')
    if status != 200 or not isinstance(body, dict):
        return
    new_role = body.get('role')
    if not new_role:
        return
    current_role = get_session().get('user', {}).get('role')
    if new_role != current_role:
        _api.invalidate_access_token_cache()
        _api.refresh_access_token()
        babase.pushcall(
            lambda: patch_session_user({'role': new_role}),
            from_other_thread=True,
        )


def switch_to_account(
    account: dict,
    on_success=None,
    on_failure=None,
) -> None:
    secret = account.get('sessionSecret', '')
    user = account.get('user', {})

    _stop_social_sessions()

    def _run() -> None:
        body, status = api(
            'session_token', {},
            {'sessionSecret': secret, 'deviceUuid': _api.get_device_uuid()},
        )
        if status == 200 and isinstance(body, dict) and body.get('accessToken'):

            def _apply() -> None:
                save_session({
                    'sessionSecret': secret,
                    'user': user,
                    'accessToken': body.get('accessToken', ''),
                })
                ensure_friends_session()
                if on_success:
                    on_success()

            babase.pushcall(_apply, from_other_thread=True)
        elif status == 401:
            def _expired() -> None:
                key = str(user.get('uid') or user.get('id') or '')
                if key:
                    remove_account_from_list(key)
                if on_failure:
                    on_failure('expired')

            babase.pushcall(_expired, from_other_thread=True)
        else:
            if on_failure:
                babase.pushcall(lambda: on_failure('network'), from_other_thread=True)

    threading.Thread(target=_run, daemon=True).start()


class GlobalChatSession:

    def __init__(self) -> None:
        self._handle: Optional[int] = None
        self._created_at: float = time.monotonic()
        self._cache: list[dict] = []
        self._listeners: list = []

    def start(self) -> None:
        threading.Thread(target=self._start_in_bg, daemon=True).start()

    def stop(self) -> None:
        h = self._handle
        self._handle = None
        if h is not None:
            _api.sio_stop(h)
            _api.sio_destroy(h)
        _notify_global_chat_status_listeners()

    def send(self, content: str) -> bool:
        if is_locally_banned() or is_locally_muted():
            return False
        h = self._handle
        if h is None:
            return False
        return _api.sio_emit(h, 'global:send', json.dumps({'content': content}))

    def get_cache(self) -> list[dict]:
        return list(self._cache)

    def add_listener(self, cb) -> None:
        if cb not in self._listeners:
            self._listeners.append(cb)

    def remove_listener(self, cb) -> None:
        try:
            self._listeners.remove(cb)
        except ValueError:
            pass

    def _start_in_bg(self) -> None:
        token = _api.refresh_access_token() or get_access_token() or ''
        h = _api.sio_create('/global', token)
        _api.sio_set_listener(h, self._on_event)
        _api.sio_set_token_refresher(h, _sio_token_refresher)
        _api.sio_start(h)
        self._handle = h
        babase.pushcall(_notify_global_chat_status_listeners, from_other_thread=True)

    def _on_event(self, event: str, data_json: str) -> None:
        try:
            data = json.loads(data_json)
        except Exception:
            return
        if event == 'global:receive':
            _r_sender_uid = data.get('sender_uid') or data.get('uid')
            if is_global_chat_user_filtered(_r_sender_uid):
                return
            self._cache.append(data)
            if len(self._cache) > 200:
                self._cache.pop(0)
            _viewing_global = is_dm_window_open() and get_active_dm_chat() is None
            _my_uid = get_session().get('user', {}).get('uid')
            _sender_uid = data.get('sender_uid') or data.get('uid')
            _is_own = _sender_uid is not None and _sender_uid == _my_uid
            if not _is_own and not is_global_chat_muted() and not _viewing_global:
                increment_global_unread()

            def _dispatch(m=data) -> None:
                for cb in list(self._listeners):
                    try:
                        cb(m)
                    except Exception:
                        pass
                if (lparty_config.get(CFG_NAME_GLOBAL_CHAT_NOTIFY, False)
                        and not is_global_chat_muted()
                        and not _viewing_global):
                    try:
                        my_uid = get_session().get('user', {}).get('uid')
                        sender_uid = m.get('sender_uid') or m.get('uid')
                        if sender_uid is not None and sender_uid == my_uid:
                            return
                        notify_global_chat_received(
                            m.get('nickname', '?'),
                            _censor_global_content(m.get('content', '')),
                            m.get('uid') or m.get('sender_uid'),
                        )
                    except Exception:
                        pass

            babase.pushcall(_dispatch, from_other_thread=True)
        elif event == 'global:mode':
            mode = data.get('mode', 'normal') if isinstance(data, dict) else 'normal'
            babase.pushcall(lambda m=mode: _set_global_chat_mode(m), from_other_thread=True)
        elif event == 'global:error':
            reason = data.get('reason', '') if isinstance(data, dict) else ''
            babase.pushcall(lambda r=reason: _announce_global_error(r), from_other_thread=True)
        elif event == 'user:muted':
            babase.pushcall(
                lambda m=data: _on_user_muted(m),
                from_other_thread=True,
            )
        elif event == 'user:banned':
            babase.pushcall(
                lambda b=data: _on_user_banned(b),
                from_other_thread=True,
            )


_global_session: Optional[GlobalChatSession] = None
_global_session_lock = threading.Lock()
_SESSION_START_TIMEOUT = 12.0


def get_global_session() -> Optional[GlobalChatSession]:
    return _global_session


def ensure_global_session() -> GlobalChatSession:
    """Return the singleton chat session, starting/restarting if needed..."""
    global _global_session
    with _global_session_lock:
        if _global_session is not None:
            h = _global_session._handle
            if h is not None and _api.sio_is_connected(h):
                return _global_session
            if time.monotonic() - _global_session._created_at < _SESSION_START_TIMEOUT:
                return _global_session
        if _global_session is not None:
            _global_session.stop()
        _global_session = GlobalChatSession()
        _global_session.start()
        return _global_session


def get_friends_status() -> str:
    """Return 'connecting', 'disconnected' or 'ready'"""
    if not is_logged_in():
        return 'disconnected'
    if is_server_online() is False:
        return 'disconnected'
    session = get_friends_session()
    if session is None:
        return 'disconnected'
    h = session._handle
    if h is not None and _api.sio_is_connected(h):
        return 'ready'
    if h is not None and _api.sio_is_alive(h):
        return 'connecting'
    if time.monotonic() - session._created_at < _SESSION_START_TIMEOUT:
        return 'connecting'
    return 'disconnected'


def get_global_chat_status() -> str:
    if is_locally_banned() or is_locally_muted():
        return 'restricted'
    if _ban_check_pending:
        return 'connecting'
    if is_server_online() is False:
        return 'disconnected'
    session = get_global_session()
    if session is None:
        return 'connecting' if is_server_online() is None else 'disconnected'
    h = session._handle
    if h is not None and _api.sio_is_connected(h):
        return 'ready'
    if h is not None and _api.sio_is_alive(h):
        return 'connecting'
    if time.monotonic() - session._created_at < _SESSION_START_TIMEOUT:
        return 'connecting'
    return 'disconnected'


_health_check_started = False
_health_check_timer: Optional[threading.Timer] = None


def _start_health_check_loop(interval: float = 15.0) -> None:
    global _health_check_started, _health_check_timer
    if _health_check_started:
        return
    _health_check_started = True

    def _tick() -> None:
        try:
            _, status = api('health')
            set_server_online(status == 200)
            if is_logged_in() and get_global_chat_status() == 'disconnected':
                ensure_global_session()
        except Exception:
            set_server_online(False)
        finally:
            global _health_check_timer
            _health_check_timer = threading.Timer(interval, _tick)
            _health_check_timer.daemon = True
            _health_check_timer.start()

    _health_check_timer = threading.Timer(interval, _tick)
    _health_check_timer.daemon = True
    _health_check_timer.start()


_ban_check_pending = False
_ban_last_checked: Optional[float] = None


def refresh_local_ban_from_server() -> None:
    global _ban_check_pending, _ban_last_checked
    now = time.monotonic()
    if _ban_last_checked is not None and now - _ban_last_checked < 60.0:
        return
    _ban_check_pending = True
    _notify_global_chat_status_listeners()

    def _run(attempt: int = 1) -> None:
        global _ban_check_pending, _ban_last_checked
        try:
            body, status = api('auth_me_ban')
            if status == 200 and isinstance(body, dict):
                if body.get('banned'):
                    _set_local_ban(body.get('ban') or {})
                else:
                    clear_local_ban()
            elif attempt < 3:
                threading.Timer(2.0 * attempt, lambda: _run(attempt + 1)).start()
                return
        except Exception:
            if attempt < 3:
                threading.Timer(2.0 * attempt, lambda: _run(attempt + 1)).start()
                return
        _ban_check_pending = False
        _ban_last_checked = time.monotonic()
        babase.pushcall(_notify_global_chat_status_listeners, from_other_thread=True)

    threading.Thread(target=lambda: _run(1), daemon=True).start()


class FriendsSession:

    def __init__(self) -> None:
        self._handle: Optional[int] = None
        self._created_at: float = time.monotonic()
        self._dm_listeners: dict = {}
        self._all_dm_listeners: list = []
        self._server_invite_listeners: list = []
        self._replay_listeners: list = []
        self._heartbeat_timer: Optional[threading.Timer] = None
        self._heartbeat_count: int = 0
        self._online_friends_timer: Optional[threading.Timer] = None

    def start(self) -> None:
        threading.Thread(target=self._start_in_bg, daemon=True).start()

    def stop(self) -> None:
        if self._heartbeat_timer:
            self._heartbeat_timer.cancel()
            self._heartbeat_timer = None
        if self._online_friends_timer:
            self._online_friends_timer.cancel()
            self._online_friends_timer = None
        h = self._handle
        self._handle = None
        if h is not None:
            _api.sio_stop(h)
            _api.sio_destroy(h)

    def send_server_invite(self, receiver_uid: str, server_name: str, ip: str, port: str) -> bool:
        h = self._handle
        if h is None:
            return False
        payload = json.dumps({
            'receiverUid': receiver_uid,
            'serverName': server_name,
            'serverIp': ip,
            'serverPort': port,
        })
        ok = _api.sio_emit(h, 'server:info', payload)
        if ok:
            babase.pushcall(
                lambda: _assets.play('game_invite_sent', 'cashRegister'),
                from_other_thread=True,
            )
        return ok

    def send_dm(self, receiver_uid: str, content: str, msg_id: str) -> bool:
        if is_locally_muted():
            return False
        h = self._handle
        if h is None:
            return False
        payload = json.dumps({'receiverUid': receiver_uid, 'content': content, 'messageId': msg_id})
        return _api.sio_emit(h, 'chat:send', payload)

    def add_dm_listener(self, friend_uid: str, cb) -> None:
        _dm_listener_registry.add((friend_uid, cb))
        listeners = self._dm_listeners.setdefault(friend_uid, [])
        if cb not in listeners:
            listeners.append(cb)

    def remove_dm_listener(self, friend_uid: str, cb) -> None:
        _dm_listener_registry.discard((friend_uid, cb))
        try:
            self._dm_listeners.get(friend_uid, []).remove(cb)
        except ValueError:
            pass

    def add_all_dm_listener(self, cb) -> None:
        if cb not in self._all_dm_listeners:
            self._all_dm_listeners.append(cb)

    def remove_all_dm_listener(self, cb) -> None:
        try:
            self._all_dm_listeners.remove(cb)
        except ValueError:
            pass

    def add_server_invite_listener(self, cb) -> None:
        if cb not in self._server_invite_listeners:
            self._server_invite_listeners.append(cb)

    def remove_server_invite_listener(self, cb) -> None:
        try:
            self._server_invite_listeners.remove(cb)
        except ValueError:
            pass

    def add_replay_listener(self, cb) -> None:
        if cb not in self._replay_listeners:
            self._replay_listeners.append(cb)

    def remove_replay_listener(self, cb) -> None:
        try:
            self._replay_listeners.remove(cb)
        except ValueError:
            pass

    def _start_in_bg(self) -> None:
        token = get_access_token() or ''
        h = _api.sio_create('/friends', token)
        _api.sio_set_listener(h, self._on_event)
        _api.sio_set_token_refresher(h, _sio_token_refresher)
        _api.sio_start(h)
        self._handle = h

        start = time.monotonic()
        while not _api.sio_is_connected(h) and time.monotonic() - start < 10.0:
            time.sleep(0.05)

        _api.sio_emit(h, 'heartbeat', '[]')
        time.sleep(0.5)
        _api.sio_emit(h, 'getOnlineFriends', '{}')
        babase.pushcall(self._schedule_online_friends_refresh, from_other_thread=True)
        babase.pushcall(self._schedule_heartbeat, from_other_thread=True)

    def request_online_friends(self) -> None:
        h = self._handle
        if h is not None:
            _api.sio_emit(h, 'getOnlineFriends', '{}')

    def _send_heartbeat(self) -> None:
        h = self._handle
        if h is not None:
            _api.sio_emit(h, 'heartbeat', '[]')
        self._schedule_heartbeat()

    def _schedule_heartbeat(self) -> None:
        if self._handle is None:
            return
        if self._heartbeat_timer:
            self._heartbeat_timer.cancel()
        t = threading.Timer(30.0, self._send_heartbeat)
        t.daemon = True
        t.start()
        self._heartbeat_timer = t

    def _refresh_online_friends(self) -> None:
        self.request_online_friends()
        self._schedule_online_friends_refresh()

    def _schedule_online_friends_refresh(self) -> None:
        if self._handle is None:
            return
        if self._online_friends_timer:
            self._online_friends_timer.cancel()
        t = threading.Timer(13.0, self._refresh_online_friends)
        t.daemon = True
        t.start()
        self._online_friends_timer = t

    def _on_event(self, event: str, data_json: str) -> None:
        try:
            data = json.loads(data_json)
        except Exception:
            return
        if event == '_sio_ack':
            result = data[0] if isinstance(data, list) and data else data
            if isinstance(result, dict) and 'onlineFriends' in result:
                uid_set = {str(x) for x in result['onlineFriends']}
                _online_friend_uids.clear()
                _online_friend_uids.update(uid_set)
            babase.pushcall(_notify_online_status_listeners, from_other_thread=True)
        elif event == 'onlineFriends':
            info = data if isinstance(data, dict) else {}
            uid_set = {str(x) for x in info.get('onlineFriends', [])}
            _online_friend_uids.clear()
            _online_friend_uids.update(uid_set)
            babase.pushcall(_notify_online_status_listeners, from_other_thread=True)
        elif event == 'chat:receive':
            msg = data
            sender_uid = msg.get('senderUid')

            def _dispatch(m=msg, suid=sender_uid) -> None:
                for cb in list(self._all_dm_listeners):
                    try:
                        cb(m)
                    except Exception:
                        babase.print_exception()
                for cb in list(self._dm_listeners.get(suid, [])):
                    try:
                        cb(m)
                    except Exception:
                        babase.print_exception()

            babase.pushcall(_dispatch, from_other_thread=True)
        elif event == 'chat:delivered':
            delivery = data if isinstance(data, dict) else {}

            def _dispatch_delivery(d=delivery) -> None:
                for cb in list(_dm_delivery_listeners):
                    try:
                        cb(d)
                    except Exception:
                        pass

            babase.pushcall(_dispatch_delivery, from_other_thread=True)
        elif event == 'server:info':
            invite = data

            def _dispatch_invite(inv=invite) -> None:
                for cb in list(self._server_invite_listeners):
                    try:
                        cb(inv)
                    except Exception as e:
                        pass

            babase.pushcall(_dispatch_invite, from_other_thread=True)
        elif event == 'friendRequest':
            req_info = data if isinstance(data, dict) else {}
            sender_nick = req_info.get('senderNickname', '?')
            babase.pushcall(
                lambda n=sender_nick: _on_friend_request_received(n),
                from_other_thread=True,
            )
        elif event == 'friendRequestAccepted':
            req_info = data if isinstance(data, dict) else {}
            sender_nick = req_info.get('friendNickname', '?')
            babase.pushcall(
                lambda n=sender_nick: _on_friend_request_accepted_by_other(n),
                from_other_thread=True,
            )
        elif event == 'user:banned':
            ban_info = data if isinstance(data, dict) else {}
            babase.pushcall(
                lambda b=ban_info: _on_user_banned(b),
                from_other_thread=True,
            )
        elif event == 'user:muted':
            mute_info = data if isinstance(data, dict) else {}
            babase.pushcall(
                lambda m=mute_info: _on_user_muted(m),
                from_other_thread=True,
            )
        elif event == 'chat:error':
            error_info = data if isinstance(data, dict) else {}
            babase.pushcall(
                lambda e=error_info: _on_chat_error(e),
                from_other_thread=True,
            )
        elif event == 'friendOnlineStatus':
            status_info = data if isinstance(data, dict) else {}
            uid = status_info.get('uid')
            is_online = status_info.get('isOnline')
            if uid is not None and is_online is not None:
                if is_online:
                    _online_friend_uids.add(str(uid))
                else:
                    _online_friend_uids.discard(str(uid))
                babase.pushcall(_notify_online_status_listeners, from_other_thread=True)
        elif event == 'friendRemoved':
            info = data if isinstance(data, dict) else {}
            uid = info.get('friendUid')
            if uid is not None:
                babase.pushcall(
                    lambda u=str(uid): mark_friend_removed(u),
                    from_other_thread=True,
                )
        elif event == 'replayTransfer':
            transfer_info = data if isinstance(data, dict) else {}

            try:
                _rname = transfer_info.get('originalName') or ''
                _lower = _rname.lower()
                _icon = '⬡' if _lower.endswith('.py') else (
                    '\U0001f5bc' if _lower.endswith('.ppm') else '▶'
                )
                bui.get_string_width(
                    f'{_icon} {_rname}', suppress_warning=True
                )
            except Exception:
                pass

            def _dispatch_replay(t=transfer_info) -> None:
                for cb in list(self._replay_listeners):
                    try:
                        cb(t)
                    except Exception as e:
                        pass

            babase.pushcall(_dispatch_replay, from_other_thread=True)
        elif event == 'heartbeat':
            pass
        else:
            print(f"[party/friends] unhandled event={event!r} data={str(data)[:120]!r}")


class SessionsSession:
    """Socket.IO session for the /sessions namespace"""

    def __init__(self) -> None:
        self._handle: Optional[int] = None
        self._created_at: float = time.monotonic()

    def start(self) -> None:
        threading.Thread(target=self._start_in_bg, daemon=True).start()

    def stop(self) -> None:
        h = self._handle
        self._handle = None
        if h is not None:
            _api.sio_stop(h)
            _api.sio_destroy(h)

    def _start_in_bg(self) -> None:
        h = _api.sio_create('/sessions', get_access_token() or '')
        _api.sio_set_listener(h, self._on_event)
        _api.sio_set_token_refresher(h, _sio_token_refresher)
        _api.sio_start(h)
        self._handle = h

    def _on_event(self, event: str, data_json: str) -> None:
        try:
            data = json.loads(data_json)
        except Exception:
            babase.print_exception()
            return
        try:
            self._handle_event(event, data)
        except Exception:
            babase.print_exception()

    def _handle_event(self, event: str, data: Any) -> None:
        if event == 'session:revoked':
            info = data if isinstance(data, dict) else {}
            revoked_id = info.get('sessionId')
            current_id = get_session_id()
            print(f"[party/sessions] revoked sessionId={revoked_id!r} "
                  f"current={current_id!r} logged_in={is_logged_in()}")
            if not revoked_id:
                print("[party/sessions] ignored: no sessionId in payload")
                return
            if current_id and str(revoked_id) != str(current_id):
                print("[party/sessions] ignored: different session")
                return
            if not current_id and not is_logged_in():
                print("[party/sessions] ignored: not logged in")
                return
            name = _get_current_user_name()
            print(f"[party/sessions] signing out user={name!r}")
            _set_pending_auth_event('Session.signedOutElsewhere', name)
            babase.pushcall(
                lambda: logout_current_account_and_show('Session.signedOutElsewhere', name),
                from_other_thread=True,
            )
        elif event == 'account:deleted':
            name = _get_current_user_name()
            _set_pending_auth_event('Session.accountDeleted', name)
            babase.pushcall(
                lambda: logout_current_account_and_show('Session.accountDeleted', name),
                from_other_thread=True,
            )
        elif event == 'account:password_changed':
            _set_pending_auth_event('Session.passwordChanged')
            babase.pushcall(
                lambda: logout_current_account_and_show('Session.passwordChanged'),
                from_other_thread=True,
            )


_friends_session: Optional[FriendsSession] = None
_friends_session_lock = threading.Lock()
_sessions_session: Optional[SessionsSession] = None
_sessions_session_lock = threading.Lock()
_sessions_session_created_at = 0.0
_force_logout_lock = threading.Lock()
_force_logout_last_time = 0.0
_dm_listener_registry: set[tuple[str, Callable]] = set()
_recent_server_invites: list[tuple[float, str | None, str, str, str]] = []
_INVITE_DEDUP_SECONDS = 5.0
_dm_delivery_listeners: list[Callable] = []
_dm_msgs_lock = threading.Lock()

def _on_global_dm_receive(msg: dict) -> None:
    sender_uid = msg.get('senderUid')
    raw_nick = (msg.get('senderNickname') or '').strip()
    display_name = raw_nick if raw_nick not in ('', '?') else (msg.get('senderName') or '?')
    sender_name = display_name
    sender_nick = display_name
    content = msg.get('content', '')
    chat_is_open = False

    if is_invite_blocked(sender_nick):
        return

    if sender_uid is not None:
        try:
            append_dm_message(sender_uid, sender_nick, sender_uid, sender_nick, content)
        except Exception:
            pass
        chat_is_open = _dm_window_open and _active_dm_chat_friend_uid == sender_uid
        if not chat_is_open:
            try:
                increment_unread_dm_count(sender_uid)
            except Exception:
                pass

    if not chat_is_open:
        notify_dm_received(sender_name, content, sender_uid)


_friend_icon_cache: dict[str, dict] = {}


def _extract_friend_icon_data(body: dict) -> dict:
    from ._constants import extract_account_icon_data
    return extract_account_icon_data(body)


def get_friend_icon_data(friend_uid: str) -> Optional[dict]:
    key = str(friend_uid)
    data = _friend_icon_cache.get(key)
    if data is not None:
        return data
    data = get_cached_friend_icon(key)
    if data is not None:
        _friend_icon_cache[key] = data
    return data


def cache_friend_icon_data(friend_uid: str, data: dict) -> None:
    key = str(friend_uid)
    if not key or not isinstance(data, dict):
        return
    _friend_icon_cache[key] = data
    set_cached_friend_icon(key, data)


_friend_v2_cache: dict[str, str] = {}


def get_friend_v2(friend_uid: str) -> Optional[str]:
    key = str(friend_uid)
    data = _friend_v2_cache.get(key)
    if data is not None:
        return data
    data = get_cached_friend_v2(key)
    if data is not None:
        _friend_v2_cache[key] = data
    return data


def cache_friend_v2(friend_uid: str, v2: str) -> None:
    key = str(friend_uid)
    clean = str(v2 or '').strip()
    if not key or not clean:
        return
    _friend_v2_cache[key] = clean
    set_cached_friend_v2(key, clean)

_DEFAULT_ICON_DATA = {'char_key': 'neoSpaz', 'color': (1, 1, 1), 'highlight': (1, 1, 1)}


def fetch_friend_icon_data(friend_uid: str, callback: Callable[[dict], None]) -> None:
    key = str(friend_uid)
    cached = get_friend_icon_data(key)
    if cached is not None:
        callback(cached)
        return

    def _run(attempt: int = 1) -> None:
        try:
            body, status = api('user_by_uid', {'uid': key})
            if status == 200 and isinstance(body, dict):
                data = _extract_friend_icon_data(body)
                cache_friend_icon_data(key, data)
                v2 = body.get('v2') or ''
                if v2:
                    cache_friend_v2(key, v2)
                babase.pushcall(lambda: callback(data), from_other_thread=True)
                return
        except Exception:
            pass
        if attempt < 3:
            threading.Timer(0.8 * attempt, lambda: _run(attempt + 1)).start()
            return
        babase.pushcall(lambda: callback(_DEFAULT_ICON_DATA), from_other_thread=True)

    threading.Thread(target=lambda: _run(), daemon=True).start()


_v2_fetch_attempted: set = set()


def fetch_friend_v2(friend_uid: str) -> None:
    key = str(friend_uid)
    if not key or key in _v2_fetch_attempted:
        return
    if get_friend_v2(key) is not None:
        return
    _v2_fetch_attempted.add(key)

    def _run() -> None:
        try:
            body, status = api('user_by_uid', {'uid': key})
            if status == 200 and isinstance(body, dict):
                v2 = body.get('v2') or ''
                if v2:
                    cache_friend_v2(key, v2)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()


def _watch_dm_notification_icon(entry: dict, sender_uid) -> None:
    if sender_uid is None:
        return

    def _apply(data: dict) -> None:
        try:
            parent = entry.get('icon_parent')
            if parent is None or not parent.exists():
                return
            pos = entry.get('icon_pos', (0, 0))
            size = entry.get('icon_size', (48, 48))

            existing = entry.get('icon')
            if existing is not None and existing.exists():
                existing.delete()

            char_key = data.get('char_key', 'neoSpaz')
            color = data.get('color', (1, 1, 1))
            highlight = data.get('highlight', (1, 1, 1))
            icon_widget = bui.imagewidget(
                parent=parent,
                position=pos,
                size=size,
                texture=bui.gettexture(f'{char_key}Icon'),
                tint_texture=bui.gettexture(f'{char_key}IconColorMask'),
                mask_texture=bui.gettexture('characterIconMask'),
                tint_color=color, tint2_color=highlight, opacity=1,
            )
            entry['icon'] = icon_widget
            entry['widgets'].append(icon_widget)
        except Exception as e:
            print(f'[dm-notif] icon update failed: {e}')

    fetch_friend_icon_data(str(sender_uid), _apply)


def _is_duplicate_server_invite(invite: dict) -> bool:
    global _recent_server_invites
    now = time.monotonic()
    sender_uid = invite.get('senderUid')
    server_name = invite.get('serverName', '')
    server_ip = invite.get('serverIp', '')
    server_port = str(invite.get('serverPort', ''))
    key = (sender_uid, server_name, server_ip, server_port)

    _recent_server_invites = [
        (ts, sid, name, ip, port)
        for ts, sid, name, ip, port in _recent_server_invites
        if now - ts < _INVITE_DEDUP_SECONDS
    ]

    for ts, sid, name, ip, port in _recent_server_invites:
        if (sid, name, ip, port) == key:
            return True

    _recent_server_invites.append((now, *key))
    return False


def _on_global_server_invite(invite: dict) -> None:
    import random
    sender = invite.get('senderNickname', '?')
    if is_invite_blocked(sender):
        return
    if _is_duplicate_server_invite(invite):
        return
    try:
        _assets.play('game_invite_sent', random.choice(['aww', 'ooh', 'wow', 'woo2']))
        from ._friends import ServerInvitePopup
        ServerInvitePopup(invite=invite)
    except Exception:
        pass


def _on_global_replay_transfer(transfer: dict) -> None:
    sender_uid = transfer.get('senderUid')
    transfer_id = transfer.get('transferId', 0)
    replay_name = transfer.get('originalName', 'replay.brp')
    sender_nick = transfer.get('senderNickname', '?')

    if sender_uid is None:
        return

    if is_invite_blocked(sender_nick):
        return

    friend_nick = sender_nick
    dm = get_active_dm_window()
    if dm is not None:
        for f in getattr(dm, '_friends', []):
            if f.get('friend_uid') == sender_uid:
                friend_nick = f.get('friend_nickname', sender_nick)
                break

    is_mod = replay_name.lower().endswith('.py')
    is_ppm = replay_name.lower().endswith('.ppm')
    is_replay = not is_mod and not is_ppm
    local_path: str | None = None
    if is_replay:
        local_path = _compute_remote_replay_path(replay_name)

    try:
        append_replay_message(sender_uid, friend_nick, sender_uid, sender_nick,
                               transfer_id, replay_name, is_mine=False,
                               local_path=local_path)
    except Exception:
        pass

    chat_open = (dm is not None and dm._root_widget.exists() and
                 dm._chat_friend is not None and
                 dm._chat_friend.get('friend_uid') == sender_uid)

    if is_mod:
        threading.Thread(
            target=_auto_download_received_mod,
            args=(transfer_id, replay_name),
            daemon=True,
        ).start()
    elif is_replay and local_path is not None:
        threading.Thread(
            target=_auto_download_received_replay,
            args=(transfer_id, local_path, sender_uid, sender_uid),
            daemon=True,
        ).start()

    if chat_open:
        try:
            dm._add_replay_widget(replay_name, transfer_id, is_mine=False,
                                   local_path=local_path)
        except Exception:
            pass
    else:
        try:
            lower = replay_name.lower()
            icon = '⬡' if lower.endswith('.py') else ('\U0001f5bc' if lower.endswith('.ppm') else '▶')
            notify_dm_received(sender_nick, f'{icon} {replay_name}', sender_uid)
        except Exception:
            pass


def _compute_remote_replay_path(replay_name: str) -> str:
    import os
    os.makedirs(REMOTE_REPLAYS_DIRECTORY, exist_ok=True)
    base = sanitize_replay_name(os.path.splitext(replay_name)[0]) or 'Replay'
    suffix = datetime.now().strftime('%d_%m_%y_%H_%M')
    path = os.path.join(REMOTE_REPLAYS_DIRECTORY, f'{base}-{suffix}.brp')
    if not os.path.exists(path):
        return path
    counter = 2
    while True:
        path = os.path.join(
            REMOTE_REPLAYS_DIRECTORY, f'{base}-{counter:02d}-{suffix}.brp'
        )
        if not os.path.exists(path):
            return path
        counter += 1


def _auto_download_received_replay(transfer_id: int, save_path: str,
                                    sender_uid: str, friend_uid: str) -> None:
    import os
    if os.path.exists(save_path):
        return
    data, status = api_download('replay_download', {'transfer_id': str(transfer_id)})
    if status != 200 or data is None:
        return
    try:
        with open(save_path, 'wb') as f:
            f.write(data)
    except Exception:
        return
    try:
        with _dm_msgs_lock:
            all_data = _load_all_dm_msgs()
            uid = _get_my_user_id()
            if uid is None:
                return
            conv = all_data.get(uid, {}).get(friend_uid, {}).get('messages', [])
            for msg in reversed(conv):
                if (msg.get('type') == 'replay'
                        and msg.get('transfer_id') == transfer_id
                        and msg.get('sender_uid') == sender_uid
                        and not msg.get('is_mine', False)):
                    msg['local_path'] = save_path
                    break
            _save_dm_msgs(all_data.get(uid, {}))
    except Exception:
        pass


def _auto_download_received_mod(transfer_id: int, mod_name: str) -> None:
    import os
    mods_root = _babase.env().get('python_directory_user', '')
    less_mods_dir = os.path.join(mods_root, 'LessPartyWindow', 'mods')
    os.makedirs(less_mods_dir, exist_ok=True)
    save_path = os.path.join(less_mods_dir, mod_name)
    if os.path.exists(save_path):
        return
    data, status = api_download('replay_download', {'transfer_id': str(transfer_id)})
    if status != 200 or data is None:
        return
    try:
        with open(save_path, 'wb') as f:
            f.write(data)
    except Exception:
        pass


def get_friends_session() -> Optional[FriendsSession]:
    return _friends_session


def ensure_friends_session() -> FriendsSession:
    global _friends_session
    with _friends_session_lock:
        if _friends_session is not None:
            h = _friends_session._handle
            age = time.monotonic() - _friends_session._created_at
            if age < _SESSION_START_TIMEOUT:
                return _friends_session
            if h is not None and _api.sio_is_connected(h):
                return _friends_session
            print(f"[party/friends] recreate reason={'no_handle' if h is None else 'not_connected'} "
                  f"age={age:.2f}s")
        if _friends_session is not None:
            _friends_session.stop()
        _friends_session = FriendsSession()
        _friends_session.start()
        _friends_session.add_all_dm_listener(_on_global_dm_receive)
        _friends_session.add_server_invite_listener(_on_global_server_invite)
        _friends_session.add_replay_listener(_on_global_replay_transfer)
        for friend_id, cb in _dm_listener_registry:
            _friends_session.add_dm_listener(friend_id, cb)
        return _friends_session


def refresh_online_friends() -> None:
    if not is_logged_in():
        return
    session = ensure_friends_session()
    session.request_online_friends()


def mark_friend_removed(friend_uid: str) -> None:
    _online_friend_uids.discard(str(friend_uid))
    _notify_online_status_listeners()
    _notify_friend_list_change_listeners()
    refresh_online_friends()


def ensure_sessions_session() -> SessionsSession:
    global _sessions_session, _sessions_session_created_at
    with _sessions_session_lock:
        is_alive = _api.sio_is_alive(_sessions_session._handle or -1) if _sessions_session else False
        recently_created = _sessions_session is not None and (time.time() - _sessions_session_created_at) < 2.0
        if _sessions_session is None or (not is_alive and not recently_created):
            if _sessions_session is not None:
                _sessions_session.stop()
            _sessions_session = SessionsSession()
            _sessions_session_created_at = time.time()
            _sessions_session.start()
        return _sessions_session


def _ensure_remote_dir() -> void:
    if not os.path.exists(REMOTE_DIRECTORY):
        os.makedirs(REMOTE_DIRECTORY)
    if not os.path.exists(MEDIA_DIRECTORY):
        os.makedirs(MEDIA_DIRECTORY)


def get_cached_friends() -> list[dict]:
    uid = _get_my_user_id()
    if uid is None:
        return []
    return load_friends_cache(uid).get('friends', [])


def set_cached_friends(friends: list[dict]) -> None:
    uid = _get_my_user_id()
    if uid is None:
        return
    save_friends_cache(uid, {
        'cached_at': datetime.now(timezone.utc).isoformat(),
        'friends': friends,
    })


def _rate_limit_minutes(info: dict | None = None) -> int:
    try:
        info = info if info is not None else _api.last_http_info()
    except Exception:
        info = {}
    try:
        wait = info.get("retry_after")
        if isinstance(wait, int):
            return max(1, -(-wait // 60))
    except Exception:
        pass
    try:
        reset = info.get("ratelimit_reset")
        if isinstance(reset, int):
            import time as _time
            return max(1, -(-max(0, reset - int(_time.time())) // 60))
    except Exception:
        pass
    return 1


def _report_rate_limit(status: int, body: Any, announce: bool = True) -> None:
    err = body.get("error", "") if isinstance(body, dict) else ""
    if status == 403 and "ip.blocked" in str(err):
        msg = "Lux API: this IP is blocked (ip.blocked). Try again later."
    elif status == 429:
        mins = _rate_limit_minutes()
        msg = get_lang_text('DMWindow.rateLimited').format(minutes=mins)
    else:
        msg = f"Lux API: request refused ({status} {err})."
    print(f"[lux] {msg}")
    if not announce:
        return
    try:
        bui.screenmessage(msg, color=(1, 0.3, 0.3))
    except Exception:
        pass


def refresh_friends(
    on_cache: Callable[[list[dict]], None] | None = None,
    on_refresh: Callable[[list[dict]], None] | None = None,
    attempt: int = 1,
    on_blocked: Callable[[int, str], None] | None = None,
    on_rate_limited: Callable[[int], None] | None = None,
) -> None:
    if on_cache:
        cached = get_cached_friends()
        try:
            on_cache(cached)
        except RuntimeError:
            babase.pushcall(lambda: on_cache(cached), from_other_thread=True)

    def _run() -> None:
        if attempt == 1:
            _api.refresh_access_token()
        body, status = api('friends_list')

        def _apply() -> None:
            if status == 200 and isinstance(body, list):
                friends = [normalize_friend(f) for f in body]
                set_cached_friends(friends)
                if on_refresh:
                    on_refresh(friends)
            elif status in (429, 403):
                _report_rate_limit(status, body,
                                   announce=(on_blocked if status == 403 else on_rate_limited) is None)
                if status == 403 and on_blocked:
                    err = body.get("error", "") if isinstance(body, dict) else ""
                    on_blocked(status, str(err))
                elif status == 429 and on_rate_limited:
                    on_rate_limited(_rate_limit_minutes())
            elif status == 401 and attempt < 3:
                threading.Timer(
                    0.5 * attempt,
                    lambda: refresh_friends(on_cache, on_refresh, attempt + 1, on_blocked, on_rate_limited),
                ).start()
            elif attempt < 3:
                threading.Timer(
                    1.0 * attempt,
                    lambda: refresh_friends(on_cache, on_refresh, attempt + 1, on_blocked, on_rate_limited),
                ).start()

        babase.pushcall(_apply, from_other_thread=True)

    threading.Thread(target=_run, daemon=True).start()


def _get_my_user_id() -> Optional[str]:
    uid = get_session().get('user', {}).get('uid')
    return str(uid) if uid is not None else None


def _load_all_dm_msgs() -> dict:
    try:
        _ensure_remote_dir()
        if not os.path.exists(DM_MSGS_FILE):
            return {}
        with open(DM_MSGS_FILE, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        if not raw:
            return {}
        first = next(iter(raw.values()))
        if isinstance(first, dict) and 'messages' in first:
            accounts = get_accounts_list()
            if len(accounts) == 1:
                uid = str(accounts[0].get('user', {}).get('uid', ''))
                if uid:
                    migrated = {uid: raw}
                    with open(DM_MSGS_FILE, 'w', encoding='utf-8') as f:
                        json.dump(migrated, f, indent=1, ensure_ascii=False)
                    return migrated
            return {}
        return raw
    except Exception:
        return {}


def load_dm_msgs() -> dict:
    uid = _get_my_user_id()
    if uid is None:
        return {}
    return _load_all_dm_msgs().get(uid, {})


def _save_dm_msgs(data: dict) -> None:
    uid = _get_my_user_id()
    if uid is None:
        return
    try:
        _ensure_remote_dir()
        all_data = _load_all_dm_msgs()
        all_data[uid] = data
        with open(DM_MSGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, indent=1, ensure_ascii=False)
    except Exception:
        pass


def get_conversation_msgs(friend_uid: str) -> list:
    return load_dm_msgs().get(friend_uid, {}).get('messages', [])


def append_dm_message(friend_uid: str, friend_nickname: str,
                      sender_uid: str, sender_nick: str, content: str) -> None:
    with _dm_msgs_lock:
        data = load_dm_msgs()
        if friend_uid not in data:
            data[friend_uid] = {'nickname': friend_nickname, 'messages': []}
        else:
            data[friend_uid]['nickname'] = friend_nickname
        data[friend_uid]['messages'].append({
            'sender_uid': sender_uid,
            'nickname': sender_nick,
            'content': content,
            'ts': datetime.now(timezone.utc).isoformat(),
        })
        _save_dm_msgs(data)


def append_replay_message(friend_uid: str, friend_nickname: str,
                          sender_uid: str, sender_nick: str,
                          transfer_id: int, replay_name: str,
                          is_mine: bool,
                          local_path: str | None = None) -> None:
    with _dm_msgs_lock:
        data = load_dm_msgs()
        if friend_uid not in data:
            data[friend_uid] = {'nickname': friend_nickname, 'messages': []}
        else:
            data[friend_uid]['nickname'] = friend_nickname
        msg: dict[str, Any] = {
            'sender_uid': sender_uid,
            'nickname': sender_nick,
            'type': 'replay',
            'replay_name': replay_name,
            'transfer_id': transfer_id,
            'is_mine': is_mine,
            'ts': datetime.now(timezone.utc).isoformat(),
        }
        if local_path is not None:
            msg['local_path'] = local_path
        data[friend_uid]['messages'].append(msg)
        _save_dm_msgs(data)


def append_invite_message(friend_uid: str, friend_nickname: str,
                          sender_uid: str, sender_nick: str,
                          server_name: str, server_ip: str,
                          server_port: str) -> None:
    """Append a server invite entry to the conversation history"""
    with _dm_msgs_lock:
        data = load_dm_msgs()
        if friend_uid not in data:
            data[friend_uid] = {'nickname': friend_nickname, 'messages': []}
        else:
            data[friend_uid]['nickname'] = friend_nickname
        data[friend_uid]['messages'].append({
            'sender_uid': sender_uid,
            'nickname': sender_nick,
            'type': 'invite',
            'server_name': server_name,
            'server_ip': server_ip,
            'server_port': server_port,
            'ts': datetime.now(timezone.utc).isoformat(),
        })
        _save_dm_msgs(data)


# Start module monitors and subscribe to the global account session
_api.set_access_token_getter(get_access_token)
_api.set_secret_getter(get_session_secret)
_api.set_token_saver(_save_access_token)
_api.set_session_id_saver(_save_session_id)
log_uiscale('party_module_load')
_uiscale_start_monitor()
_roster_start_monitor()
_chat_start_monitor()

def _show_auto_update_dynamic_island(version: str) -> None:
    try:
        from ._updater import show_update_dynamic_island
        show_update_dynamic_island(version)
    except Exception:
        bui.screenmessage(
            get_lang_text('Updater.autoUpdateStarted'),
            color=(0.5, 0.5, 1.0),
        )


def _apply_auto_update(remote_version: str) -> None:
    """Finish an automatic update on the main thread"""
    try:
        import importlib
        from ._updater import _reload_party_modules, AUTO_UPDATE_KEY
        try:
            cfg = bui.app.config
            au_cfg = cfg.setdefault(AUTO_UPDATE_KEY, {})
            au_cfg['last_downloaded_version'] = remote_version
            cfg.apply_and_commit()
        except Exception:
            pass
        _reload_party_modules()
        try:
            updater_module = importlib.import_module('party._updater')
            changelog_module = importlib.import_module('party._changelog')
            version = updater_module.VERSION
            title = ''
            date = ''
            for entry in changelog_module.CHANGELOG:
                if entry.get('version') == version:
                    date = entry.get('date', '')
                    title = changelog_module.get_lang_text(entry['title_key'])
                    break
            if title:
                announcement = get_lang_text('Updater.autoUpdated').format(
                    version=version, date=date, title=title
                )
            else:
                announcement = get_lang_text(
                    'Updater.autoUpdatedFallback'
                ).format(version=version)
        except Exception:
            from ._updater import _get_fresh_update_announcement
            announcement = _get_fresh_update_announcement(auto=True)
        bui.screenmessage(announcement, color=(0.3, 0.9, 0.3))
        try:
            from ._bauiv1x import Notification

            virt = bui.get_virtual_screen_size()
            size = (360, 150)
            margin = 40
            sx = (virt[0] - size[0]) / 2 - margin
            sy = -(virt[1] - size[1]) / 2 + margin
            Notification(
                parent=bui.get_special_widget('overlay_stack'),
                title=get_lang_text('Notification.updatedTitle'),
                text=get_lang_text('Updater.restartRequired'),
                duration=5.2,
                action_label=get_lang_text('Notification.dismiss'),
                action_callback=None,
                secondary_label=None,
                secondary_callback=None,
                color=(0.94, 0.94, 0.94),
                stack_offset=(sx, sy),
            )
            import random
            finish_sounds = [
                'achievement', 'nice', 'ding', 'dingSmall',
                'cashRegister', 'cashRegister2', 'assassinFall',
            ]
            bui.getsound(random.choice(finish_sounds)).play()
        except Exception:
            pass
        try:
            show_changelog = bool(
                bui.app.config.get(CFG_NAME_SHOW_CHANGELOG_ON_UPDATE, False)
            )
        except Exception:
            show_changelog = False
        if show_changelog:
            global _pending_auto_changelog
            _pending_auto_changelog = True
    except Exception:
        pass


def _check_for_mod_update() -> None:
    try:
        from ._updater import (
            check_version_blocking, download_mod_blocking,
            _read_auto_update, AUTO_UPDATE_KEY,
        )
        info = check_version_blocking()
        remote = info.get("remote_version")
        if info.get("update_available") and remote:
            if _read_auto_update():
                try:
                    last_downloaded = bui.app.config.get(
                        AUTO_UPDATE_KEY, {}
                    ).get('last_downloaded_version', '')
                except Exception:
                    last_downloaded = ''
                if remote == last_downloaded:
                    return
                babase.pushcall(
                    lambda: _show_auto_update_dynamic_island(remote),
                    from_other_thread=True,
                )
                ok, msg = download_mod_blocking(info)
                if not ok:
                    babase.pushcall(
                        lambda m=msg: bui.screenmessage(m, color=(1, 0.5, 0.5)),
                        from_other_thread=True,
                    )
                    return
                babase.pushcall(
                    lambda r=remote: _apply_auto_update(r),
                    from_other_thread=True,
                )
            else:
                notification = get_lang_text(
                    'Updater.updateAvailable'
                ).format(version=remote)
                babase.pushcall(
                    lambda n=notification: bui.screenmessage(
                        n, color=(0.3, 0.9, 0.3)
                    ),
                    from_other_thread=True,
                )
    except Exception:
        pass


_mod_update_check_scheduled = False
_pending_auto_changelog = False


def _schedule_mod_update_check() -> None:
    global _mod_update_check_scheduled
    if _mod_update_check_scheduled:
        return
    _mod_update_check_scheduled = True
    babase.apptimer(
        5.0,
        lambda: threading.Thread(
            target=_check_for_mod_update, daemon=True
        ).start(),
    )


def _check_pending_auto_changelog() -> None:
    global _pending_auto_changelog
    try:
        if _pending_auto_changelog:
            _pending_auto_changelog = False
            try:
                from ._changelog import ChangelogWindow

                ChangelogWindow()
            except Exception:
                pass
    finally:
        babase.apptimer(1.0, _check_pending_auto_changelog)


babase.apptimer(1.0, _check_pending_auto_changelog)


# Defer scheduling until the main loop is running so the apptimer fires reliably
babase.pushcall(_schedule_mod_update_check)
babase.pushcall(_wire_global_account_callbacks)


def _start_presence_at_boot() -> None:
    if not is_logged_in():
        return
    _start_social_sessions()


babase.apptimer(2.0, _start_presence_at_boot)


_shutdown_hook_registered = False


def _register_shutdown_hook() -> None:
    global _shutdown_hook_registered
    if _shutdown_hook_registered:
        return
    _shutdown_hook_registered = True

    def _on_interpreter_exit() -> None:
        try:
            _stop_social_sessions()
        except Exception:
            pass

    atexit.register(_on_interpreter_exit)


_register_shutdown_hook()