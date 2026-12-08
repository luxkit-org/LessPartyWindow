# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from datetime import datetime
import json
import os
import threading
from threading import Thread
from typing import Any

import babase
import bascenev1 as bs

from ._constants import (
    special_char,
    CHATS_DIRECTORY, CHATS_JSON_FILE,
    CFG_NAME_MAX_CHAT_LOGS, CFG_NAME_JOIN_NOTIFICATIONS,
    CFG_NAME_USE_AUTORESPONDER,
    JSONS_DEFAULT_INDENT_FILE,
)
from ._info import (
    sync_from_roster, get_all_players, is_blocked, aliases_from_roster_entry,
    _is_sender_blocked_global, _is_sender_filtered, get_local_account_name,
    _match_roster_entry,
)
from ._storage import load_friends, get_lang_text, lparty_config, build_friend_names_set
from ._autoresponder import _check_and_send

_chats_json_lock = threading.Lock()

def _safe_dirname(name: str) -> str:
    """Strip filesystem-unsafe characters from a server name."""
    unsafe = set('<>:"/\\|?*')
    result = ''.join(c for c in name if c not in unsafe and ord(c) >= 32)
    return result.strip() or 'Unknown'


def log_message(
    real_name: str,
    profile: str,
    text: str,
    server_name: str,
) -> None:
    os.makedirs(CHATS_DIRECTORY, exist_ok=True)
    _write_chats_json(real_name, profile, text)
    _write_server_log(real_name, profile, text, server_name)


def _write_chats_json(real_name: str, profile: str, text: str) -> None:
    with _chats_json_lock:
        try:
            data: dict = {}
            if os.path.exists(CHATS_JSON_FILE):
                try:
                    with open(CHATS_JSON_FILE, 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                        if content:
                            data = json.loads(content)
                except (json.JSONDecodeError, ValueError):
                    os.remove(CHATS_JSON_FILE)
            data.setdefault(real_name, []).append(f'{profile} >> {text}')
            with open(CHATS_JSON_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
        except Exception as e:
            print(f'[chat_logger] chats.json error: {e}')


def _trim_server_logs(max_logs: int) -> None:
    try:
        entries = [
            e for e in os.scandir(CHATS_DIRECTORY)
            if e.is_dir()
        ]
        if len(entries) <= max_logs:
            return
        entries.sort(key=lambda e: e.stat().st_mtime)
        import shutil
        for entry in entries[:len(entries) - max_logs]:
            shutil.rmtree(entry.path, ignore_errors=True)
    except Exception as e:
        print(f'[chat_logger] trim error: {e}')


def _write_server_log(
    real_name: str,
    profile: str,
    text: str,
    server_name: str,
) -> None:
    if not server_name:
        return

    safe_name = _safe_dirname(server_name)
    server_dir = os.path.join(CHATS_DIRECTORY, safe_name)
    log_file = os.path.join(server_dir, 'ChatLog.txt')

    first_time = not os.path.exists(server_dir)
    if first_time:
        with _chats_json_lock:
            from ._storage import lparty_config
            if not os.path.exists(server_dir):
                max_logs = int(lparty_config.get(CFG_NAME_MAX_CHAT_LOGS, 100))
                _trim_server_logs(max_logs)
                os.makedirs(server_dir, exist_ok=True)
                _notify_created(server_name)

    now = datetime.now().strftime('%d-%m-%Y | %H:%M:%S')
    if profile and profile != real_name:
        sender_part = f'[{real_name} | {profile}]'
    else:
        sender_part = f'[{real_name}]'

    try:
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f'[{now}] {sender_part} >> {text}\n')
    except Exception as e:
        print(f'[chat_logger] ChatLog.txt error: {e}')


def _notify_created(server_name: str) -> None:
    import babase
    from bauiv1 import screenmessage
    babase.pushcall(
        lambda: screenmessage(
            get_lang_text('chatLog.created').format(server=server_name),
            color=(1.0, 0.6, 0.2),
        ),
        from_other_thread=True,
    )


_chat_last_count: int = 0
_chat_monitor_started: bool = False


def _chat_poll() -> None:
    global _chat_last_count
    try:
        msgs = bs.get_chat_messages()
        count = len(msgs)
        if count < _chat_last_count:
            _chat_last_count = count
        elif count > _chat_last_count:
            new_msgs = list(msgs[_chat_last_count:])
            _chat_last_count = count
            roster = list(bs.get_game_roster() or [])
            if new_msgs:
                server_info = bs.get_connection_to_host_info_2()
                server_name = (
                    server_info.name
                    if server_info and server_info.name
                    else 'Party'
                )
                Thread(
                    target=_process_messages,
                    args=(new_msgs, roster, server_name, server_info),
                    daemon=True,
                ).start()
    except Exception as e:
        print(f'[monitor] chat_poll error: {e}')
        import traceback
        traceback.print_exc()
    babase.apptimer(1.0, _chat_poll)


def _find_v2_for_sender(
    sender: str,
    roster: list,
    special_chars: list,
    v2_logo: str,
) -> tuple[str | None, str]:
    candidates = [e for e in roster if e.get('client_id') != -1]
    entry = _match_roster_entry(sender, candidates)
    if entry is None:
        # Legacy substring fallback for exact/short names.
        for e in candidates:
            for player in e.get('players', []):
                name = player.get('name', '')
                name_full = player.get('name_full', '')
                if sender in (name, name_full) or name in sender or name_full in sender:
                    entry = e
                    break
            if entry is not None:
                break
    if entry is None:
        return None, sender
    raw = entry.get('display_string', '')
    if not raw:
        return None, sender
    real_name = raw if raw[0] in special_chars else v2_logo + raw
    profile = ''
    for player in entry.get('players', []) or []:
        profile = player.get('name_full') or player.get('name') or ''
        if profile:
            break
    return real_name, profile or sender


def _process_messages(msgs: list[str], roster: list, server_name: str, server_info: Any = None) -> None:
    from babase import SpecialChar

    special_chars = [special_char(c) for c in SpecialChar]
    v2_logo = special_char(SpecialChar.V2_LOGO)

    # Get local user to optionally skip own messages
    local_name = get_local_account_name()

    for msg in msgs:
        if ': ' not in msg:
            continue
        sender, _, body = msg.partition(': ')
        body = body.strip()
        if not body:
            continue

        real_name, profile = _find_v2_for_sender(
            sender, roster, special_chars, v2_logo
        )

        if lparty_config.get(CFG_NAME_USE_AUTORESPONDER, False):
            if not _is_sender_blocked_global(sender, roster) and not _is_sender_filtered(sender, roster, server_info):
                try:
                    _check_and_send(sender, body)
                except Exception as e:
                    print(f'[monitor] autorespond error: {e}')
                    import traceback
                    traceback.print_exc()

        if real_name is None:
            continue
        if local_name and real_name == local_name:
            continue

        log_message(real_name, profile, body, server_name)


def _chat_start_monitor() -> None:
    """Start polling chat for new messages"""
    global _chat_monitor_started
    if _chat_monitor_started:
        return
    _chat_monitor_started = True
    babase.apptimer(2.0, _chat_poll)


_roster_last_roster: list = []
_roster_monitor_started: bool = False


def _notify_joins(roster: list, new_display_strings: frozenset) -> set[str]:
    """Show colored screenmessages for blacklisted/friend/nicknamed players joining"""
    notified: set[str] = set()
    if not new_display_strings:
        return notified
    if not lparty_config.get(CFG_NAME_JOIN_NOTIFICATIONS, True):
        return notified
    try:
        from bauiv1 import screenmessage

        v2_logo = special_char(babase.SpecialChar.V2_LOGO)
        special_chars = [special_char(c) for c in babase.SpecialChar]

        def _normalize(name: str) -> str:
            if name and name[0] in special_chars:
                return name
            return v2_logo + name if name else name

        friend_names = build_friend_names_set(v2_logo=v2_logo)

        all_players = get_all_players()

        for entry in roster:
            raw_name: str = entry.get('display_string', '')
            if not raw_name or raw_name.startswith('<HIDDEN>'):
                continue
            if entry.get('client_id') == -1:
                continue
            if raw_name not in new_display_strings:
                continue

            real_name = _normalize(raw_name)
            player_data = all_players.get(real_name) or all_players.get(raw_name)
            nickname = (player_data.get('nickname') or '').strip() if player_data else ''

            aliases = aliases_from_roster_entry(entry)
            if is_blocked(real_name, aliases=aliases):
                msg = get_lang_text('playerInfo.joinBlacklist').format(name=real_name)
                screenmessage(msg, color=(1.0, 0.3, 0.3))
                notified.add(raw_name)
            elif real_name in friend_names or raw_name in friend_names:
                nick_suffix = f' #{nickname[:12]}' if nickname else ''
                msg = get_lang_text('playerInfo.joinFriend').format(name=real_name) + nick_suffix
                screenmessage(msg, color=(0.3, 1.0, 0.4))
                notified.add(raw_name)
            elif nickname:
                msg = get_lang_text('playerInfo.joinNickname').format(
                    name=real_name, nickname=nickname[:12])
                screenmessage(msg, color=(1.0, 0.6, 0.2))
                notified.add(raw_name)
    except Exception:
        pass
    return notified


def _roster_poll() -> None:
    global _roster_last_roster
    try:
        roster = bs.get_game_roster()
        roster_key = frozenset(p.get('display_string', '') for p in roster)
        last_key = frozenset(p.get('display_string', '') for p in _roster_last_roster)

        if roster_key != last_key:
            new_display_strings = roster_key - last_key
            _roster_last_roster = list(roster)
            if roster:
                server_info = bs.get_connection_to_host_info_2()
                server_name = (
                    server_info.name
                    if server_info and server_info.name
                    else 'Party'
                )
                server_address = server_info.address if server_info else ''
                server_port = int(server_info.port) if server_info and server_info.port else 0
                notified = _notify_joins(roster, new_display_strings)
                _roster_copy = list(roster)
                Thread(
                    target=_run_sync,
                    args=(_roster_copy, server_name, server_address, server_port,
                          new_display_strings, frozenset(notified)),
                    daemon=True,
                ).start()
    except Exception:
        pass
    babase.apptimer(1.0, _roster_poll)

def _run_sync(
    roster: list,
    server_name: str,
    server_address: str,
    server_port: int,
    new_display_strings: frozenset = frozenset(),
    notified_display_strings: frozenset = frozenset(),
) -> None:
    sync_from_roster(
        roster, server_name, server_address, server_port,
        logmsg=True,
        new_display_strings=new_display_strings,
        notified_display_strings=notified_display_strings,
    )


def _roster_start_monitor() -> None:
    global _roster_monitor_started
    if _roster_monitor_started:
        return
    _roster_monitor_started = True
    babase.apptimer(1.0, _roster_poll)


def get_current_server_name() -> str:
    """Return the current connected server's display name."""
    server_info = bs.get_connection_to_host_info_2()
    return server_info.name if server_info and server_info.name else 'Party'


def _server_chat_log_path(server_name: str) -> str:
    safe_name = _safe_dirname(server_name)
    return os.path.join(CHATS_DIRECTORY, safe_name, 'ChatLog.txt')


def has_server_chat_log(server_name: str) -> bool:
    """Return True if the server has a non-empty ChatLog.txt"""
    if not server_name:
        return False
    log_file = _server_chat_log_path(server_name)
    if not os.path.exists(log_file):
        return False
    try:
        with open(log_file, 'r', encoding='utf-8') as f:
            return bool(f.read().strip())
    except Exception:
        return False


def load_server_chat_log(server_name: str) -> list[str]:
    if not server_name:
        return []
    log_file = _server_chat_log_path(server_name)
    try:
        if os.path.exists(log_file):
            with open(log_file, 'r', encoding='utf-8') as f:
                lines = [line.strip() for line in f if line.strip()]
                return list(reversed(lines))
    except Exception as e:
        print(f'[chat_logger] load error: {e}')
    return []


def get_server_chat_log_last_ts(server_name: str) -> float | None:
    """Return the last modification timestamp of the server's ChatLog.txt"""
    if not server_name:
        return None
    log_file = _server_chat_log_path(server_name)
    try:
        if os.path.exists(log_file):
            return os.path.getmtime(log_file)
    except Exception as e:
        print(f'[chat_logger] mtime error: {e}')
    return None