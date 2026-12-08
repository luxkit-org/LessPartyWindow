# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from json import load, dump
import logging
import os
import threading
import time
from typing import Any, Dict, List, Optional

import babase

import babase

from ._constants import (
    CONFIGS_FILE, FRIENDS_FILE, BOTS_FILE, FRIENDS_CACHE_FILE,
    CFG_NAME_PREFFERED_LANG, default_lparty_config,
    INVALID_KEY_TEXT, DEFAULT_LANGUAGES_DICT,
    DEFAULT_AVAILABLE_LANG_ID_LIST, JSONS_DEFAULT_INDENT_FILE,
    get_language_names_dict, MY_DIRECTORY, REMOTE_DIRECTORY,
    PLAYERS_DIRECTORY, V2_LOGO,
)
from ._translations import Translate_Texts


def _tip(msg: str, **kwargs) -> None:
    try:
        from ._misc import TIP
        TIP(msg, **kwargs)
    except Exception:
        logging.warning('[lparty storage] %s', msg)


def format_ban_remaining(ban: dict) -> str:
    ban_type = ban.get('ban_type', '')
    if ban_type == 'permanent':
        return get_lang_text('Admin.permanent')
    expires = ban.get('expires_at')
    if not expires:
        return '?'
    try:
        from datetime import datetime, timezone
        exp = datetime.fromisoformat(str(expires).replace('Z', '+00:00'))
        remaining = max(0, int((exp - datetime.now(timezone.utc)).total_seconds()))
        h, rem = divmod(remaining, 3600)
        m, s = divmod(rem, 60)
        if h > 0:
            return f'{h}h {m}m {s}s'
        if m > 0:
            return f'{m}m {s}s'
        return f'{s}s'
    except Exception:
        return '?'


def format_relative_time(
    ts: float | None,
    prefix: str = 'RecentPlayers',
    fallback: str | None = None,
) -> str:
    """Return a human-readable relative time string from a timestamp"""
    if ts is None:
        return fallback or ''
    elapsed = time.time() - ts
    if elapsed < 60:
        return get_lang_text(f'{prefix}.justNow')
    minutes = int(elapsed / 60)
    if minutes < 60:
        return get_lang_text(f'{prefix}.minutesAgo').replace('{n}', str(minutes))
    hours = int(elapsed / 3600)
    if hours < 24:
        return get_lang_text(f'{prefix}.hoursAgo').replace('{n}', str(hours))
    days = int(elapsed / 86400)
    return get_lang_text(f'{prefix}.daysAgo').replace('{n}', str(days))


def build_friend_names_set(
    friends: List[Dict[str, Any]] | None = None,
    v2_logo: str | None = None,
) -> set[str]:
    if friends is None:
        friends = load_friends()
    if v2_logo is None:
        v2_logo = V2_LOGO
    friend_names: set[str] = set()
    for f in friends:
        n = f.get('name', '')
        if not n:
            continue
        friend_names.add(n)
        friend_names.add(n.replace(v2_logo, ''))
        friend_names.add(f'{v2_logo}{n}')
    return friend_names


def load_saved_server_favorites() -> List[Dict[str, Any]]:
    """Return Saved Servers entries as normalized dicts"""
    saved = babase.app.config.get('Saved Servers', {})
    if not isinstance(saved, dict):
        return []
    entries: List[Dict[str, Any]] = []
    for key, data in saved.items():
        if isinstance(data, dict):
            addr = data.get('addr') or ''
            port = int(data.get('port', -1) or -1)
            name = data.get('name') or (addr or key)
        else:
            addr, _, port_str = str(key).partition('@')
            port = int(port_str) if port_str.isdigit() else -1
            name = str(key)
        entries.append({
            'key': str(key),
            'name': str(name),
            'address': str(addr),
            'port': port,
        })
    return entries


lparty_config: Dict[str, Any] = {}
friends_list: List[Dict[str, Any]] = []

# Session-only state
_save_chat_text: bool = True
_saved_chat_texts: dict[str, str] = {}

_loading = False


def get_save_chat_text() -> bool:
    return _save_chat_text


def set_save_chat_text(value: bool) -> None:
    global _save_chat_text
    _save_chat_text = value


def get_saved_chat_text(key: str) -> str:
    return _saved_chat_texts.get(key, '')


def set_saved_chat_text(key: str, value: str) -> None:
    _saved_chat_texts[key] = value


def clear_saved_chat_text(key: str) -> None:
    _saved_chat_texts.pop(key, None)


_friends_cache_lock = threading.Lock()


_ICONS_KEY = '_icons'
_V2_KEY = '_v2'


def _ensure_remote_dir() -> None:
    if not os.path.exists(REMOTE_DIRECTORY):
        os.makedirs(REMOTE_DIRECTORY)


def _load_all_friends_cache() -> dict:
    """Load the full friends cache file."""
    try:
        _ensure_remote_dir()
        if not os.path.exists(FRIENDS_CACHE_FILE):
            return {}
        with open(FRIENDS_CACHE_FILE, 'r', encoding='utf-8') as f:
            raw = load(f) or {}
        if not raw:
            return {}
        icons = raw.get(_ICONS_KEY)
        if any(key.isdigit() for key in raw.keys()):
            migrated = _migrate_friends_cache(raw)
            if isinstance(icons, dict) and isinstance(migrated, dict):
                migrated[_ICONS_KEY] = icons
            v2s = raw.get(_V2_KEY)
            if isinstance(v2s, dict) and isinstance(migrated, dict):
                migrated[_V2_KEY] = v2s
            return migrated
        return raw
    except Exception:
        return {}


def _migrate_friends_cache(old_data: dict) -> dict:
    """Migrate friends_cache from numeric id keys to uid keys."""
    try:
        from ._network import get_session
        session_user = get_session().get('user', {})
        current_uid = session_user.get('uid')
        if not current_uid:
            return {}
        current_uid = str(current_uid)
        new_data: dict = {}
        old_entry = old_data.get(str(session_user.get('id', '')), old_data.get(first_key(old_data), {}))
        if old_entry:
            friends = old_entry.get('friends', [])
            migrated_friends = []
            for f in friends:
                migrated_friends.append({
                    'friend_uid': f.get('friend_uid', ''),
                    'friend_name': f.get('friend_name', f.get('name', '')),
                    'friend_nickname': f.get('friend_nickname', f.get('nickname', '')),
                    'status': f.get('status', 'ACCEPTED'),
                    'created_at': f.get('created_at', ''),
                    'updated_at': f.get('updated_at', ''),
                })
            new_data[current_uid] = {
                'cached_at': old_entry.get('cached_at', ''),
                'friends': migrated_friends,
            }
        icons = old_data.get(_ICONS_KEY)
        if isinstance(icons, dict):
            new_data[_ICONS_KEY] = icons
        v2s = old_data.get(_V2_KEY)
        if isinstance(v2s, dict):
            new_data[_V2_KEY] = v2s
        with open(FRIENDS_CACHE_FILE, 'w', encoding='utf-8') as f:
            dump(new_data, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
        return new_data
    except Exception:
        return old_data


def first_key(d: dict) -> str:
    return next(iter(d.keys()), '')


def load_friends_cache(user_id: str | int | None = None) -> dict:
    if user_id is None:
        return {}
    uid = str(user_id)
    with _friends_cache_lock:
        return _load_all_friends_cache().get(uid, {})


def save_friends_cache(user_id: str | int, data: dict) -> None:
    uid = str(user_id)
    with _friends_cache_lock:
        try:
            _ensure_remote_dir()
            all_data = _load_all_friends_cache()
            all_data[uid] = data
            with open(FRIENDS_CACHE_FILE, 'w', encoding='utf-8') as f:
                dump(all_data, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
        except Exception:
            pass


def get_cached_friend_icon(friend_uid: str | int) -> Optional[Dict[str, Any]]:
    uid = str(friend_uid)
    if not uid:
        return None
    with _friends_cache_lock:
        icons = _load_all_friends_cache().get(_ICONS_KEY)
    if not isinstance(icons, dict):
        return None
    raw = icons.get(uid)
    if not isinstance(raw, dict):
        return None
    return {
        'char_key': str(raw.get('char_key') or 'neoSpaz'),
        'color': tuple(raw.get('color') or (1, 1, 1)),
        'highlight': tuple(raw.get('highlight') or (1, 1, 1)),
    }


def set_cached_friend_icon(friend_uid: str | int, icon: Dict[str, Any]) -> None:
    uid = str(friend_uid)
    if not uid or not isinstance(icon, dict):
        return
    with _friends_cache_lock:
        try:
            from datetime import datetime, timezone
            _ensure_remote_dir()
            all_data = _load_all_friends_cache()
            icons = all_data.get(_ICONS_KEY)
            if not isinstance(icons, dict):
                icons = {}
            icons[uid] = {
                'char_key': str(icon.get('char_key') or 'neoSpaz'),
                'color': list(icon.get('color') or (1, 1, 1)),
                'highlight': list(icon.get('highlight') or (1, 1, 1)),
                'cached_at': datetime.now(timezone.utc).isoformat(),
            }
            all_data[_ICONS_KEY] = icons
            with open(FRIENDS_CACHE_FILE, 'w', encoding='utf-8') as f:
                dump(all_data, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
        except Exception:
            pass


def get_cached_friend_v2(friend_uid: str | int) -> Optional[str]:
    uid = str(friend_uid)
    if not uid:
        return None
    with _friends_cache_lock:
        v2s = _load_all_friends_cache().get(_V2_KEY)
    if not isinstance(v2s, dict):
        return None
    raw = v2s.get(uid)
    if not isinstance(raw, dict):
        return None
    val = str(raw.get('v2') or '').strip()
    return val if val else None


def set_cached_friend_v2(friend_uid: str | int, v2: str) -> None:
    uid = str(friend_uid)
    clean = str(v2 or '').strip()
    if not uid or not clean:
        return
    with _friends_cache_lock:
        try:
            from datetime import datetime, timezone
            _ensure_remote_dir()
            all_data = _load_all_friends_cache()
            v2s = all_data.get(_V2_KEY)
            if not isinstance(v2s, dict):
                v2s = {}
            v2s[uid] = {
                'v2': clean,
                'cached_at': datetime.now(timezone.utc).isoformat(),
            }
            all_data[_V2_KEY] = v2s
            with open(FRIENDS_CACHE_FILE, 'w', encoding='utf-8') as f:
                dump(all_data, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
        except Exception:
            pass


def load_cached_v2_index() -> Dict[str, str]:
    """Build a {v2_account: uid} map from the friends cache v2 section."""
    with _friends_cache_lock:
        v2s = _load_all_friends_cache().get(_V2_KEY)
    if not isinstance(v2s, dict):
        return {}
    index: Dict[str, str] = {}
    for uid, raw in v2s.items():
        if isinstance(raw, dict):
            v2 = str(raw.get('v2') or '').strip()
            if v2:
                index[v2] = str(uid)
    return index


def clear_friends_cache(user_id: str | int | None = None) -> None:
    if user_id is None:
        return
    uid = str(user_id)
    with _friends_cache_lock:
        try:
            all_data = _load_all_friends_cache()
            if uid in all_data:
                del all_data[uid]
                with open(FRIENDS_CACHE_FILE, 'w', encoding='utf-8') as f:
                    dump(all_data, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
        except Exception:
            pass


def load_lparty_config(is_from_backup: bool = False,
                       read_only: bool = False) -> Dict[str, Any]:
    global lparty_config, _loading
    if _loading:
        return dict(default_lparty_config)
    _loading = True
    try:
        if os.path.exists(CONFIGS_FILE):
            updated = False
            with open(CONFIGS_FILE, 'r') as file:
                loaded = load(file)

            if read_only:
                _loading = False
                return loaded

            lparty_config.clear()
            lparty_config.update(loaded)

            if not read_only:
                keys_to_remove = [k for k in lparty_config
                                   if k not in default_lparty_config]
                for key in keys_to_remove:
                    del lparty_config[key]
                    if not updated:
                        updated = True

                for default_key, default_value in default_lparty_config.items():
                    if default_key not in lparty_config:
                        lparty_config[default_key] = default_value
                        if not updated:
                            updated = True

                if updated:
                    save_lparty_config(lparty_config)
            _loading = False
            return lparty_config
        else:
            if not os.path.exists(MY_DIRECTORY):
                os.makedirs(MY_DIRECTORY)
            save_lparty_config(default_lparty_config, first_boot=True)
            lparty_config.clear()
            lparty_config.update(default_lparty_config)
            _loading = False
            return default_lparty_config
    except Exception as e:
        _loading = False
        print(e)
        try:
            if os.path.exists(CONFIGS_FILE) and os.path.isfile(CONFIGS_FILE):
                os.remove(CONFIGS_FILE)
                if not is_from_backup:
                    load_lparty_config(is_from_backup=True)
        except Exception as e2:
            print(e2)
    lparty_config.clear()
    lparty_config.update(default_lparty_config)
    return default_lparty_config


def save_lparty_config(config: Dict[str, Any],
                       first_boot: bool = False,
                       force: bool = False) -> None:
    global lparty_config
    try:
        if not config:
            return
        on_disk = load_lparty_config(read_only=True)
        if not force and not first_boot and on_disk == config:
            return
        with open(CONFIGS_FILE, 'w', encoding='utf-8') as file:
            dump(config, file, indent=JSONS_DEFAULT_INDENT_FILE)
            _snapshot = dict(config)
            lparty_config.clear()
            lparty_config.update(_snapshot)
    except FileNotFoundError:
        with open(CONFIGS_FILE, 'w', encoding='utf-8') as file:
            dump(config, file, indent=JSONS_DEFAULT_INDENT_FILE)
    except Exception:
        pass


def update_lparty_config(key: str, value: Any) -> None:
    global lparty_config
    if not lparty_config:
        load_lparty_config()
    if lparty_config and key in lparty_config:
        lparty_config[key] = value
        save_lparty_config(lparty_config)
        load_lparty_config()


_bots_state: Dict[str, Any] = {}


def load_bots() -> Dict[str, Any]:
    global _bots_state
    try:
        if os.path.exists(BOTS_FILE):
            with open(BOTS_FILE, 'r', encoding='utf-8') as file:
                _bots_state = load(file)
            return _bots_state
        _bots_state = {'global_duration': 300, 'bots': []}
        return _bots_state
    except Exception as e:
        print(e)
        _bots_state = {'global_duration': 300, 'bots': []}
        return _bots_state


def save_bots(state: Dict[str, Any]) -> None:
    """Persist bot state to disk."""
    global _bots_state
    try:
        if not os.path.exists(MY_DIRECTORY):
            os.makedirs(MY_DIRECTORY)
        with open(BOTS_FILE, 'w', encoding='utf-8') as file:
            dump(state, file, indent=JSONS_DEFAULT_INDENT_FILE)
            _bots_state = state
    except Exception as e:
        print(e)


def load_friends(is_from_backup: bool = False) -> List[Dict[str, Any]]:
    """Load friends list from disk, creating an empty one if absent."""
    global friends_list
    try:
        if os.path.exists(FRIENDS_FILE):
            with open(FRIENDS_FILE, 'r', encoding='utf-8') as file:
                friends_list = load(file)

            changed = False
            for friend in friends_list:
                if 'name' not in friend or 'id' not in friend:
                    friends_list.remove(friend)
                    changed = True
                    continue
                for key in ('accounts', 'account_pb', 'account_id'):
                    if key not in friend:
                        friend[key] = None
                        changed = True

            if changed:
                save_friends(friends_list)
            return friends_list

        if not os.path.exists(PLAYERS_DIRECTORY):
            os.makedirs(PLAYERS_DIRECTORY)
        friends_list = []
        save_friends(friends_list, first_boot=True)
        from ._info import init_blacklist
        init_blacklist()
        return friends_list

    except Exception as e:
        print(e)
        try:
            if os.path.exists(FRIENDS_FILE):
                os.remove(FRIENDS_FILE)
                if not is_from_backup:
                    return load_friends(is_from_backup=True)
        except Exception as e2:
            print(e2)
    friends_list = []
    return friends_list


def _notify_friends_changed() -> None:
    """Notify listeners that the local friends list changed."""
    try:
        from ._network import _notify_friend_list_change_listeners
        _notify_friend_list_change_listeners()
    except Exception:
        pass


def save_friends(data: List[Dict[str, Any]],
                 first_boot: bool = False,
                 force: bool = False,
                 notify: bool = False) -> None:
    """Persist friends list to disk."""
    global friends_list
    try:
        if not force and not first_boot and load_friends() == data:
            return
        with open(FRIENDS_FILE, 'w', encoding='utf-8') as file:
            dump(data, file, indent=JSONS_DEFAULT_INDENT_FILE)
        friends_list = data
        if notify:
            _notify_friends_changed()
    except Exception as e:
        print(e)


def add_friend(name: str, friend_id: str,
               accounts: List[str] | None = None,
               account_pb: str | None = None,
               account_id: str | None = None) -> None:
    """Add a new friend, skipping duplicates by id"""
    load_friends()
    for f in friends_list:
        if f['id'] == friend_id:
            return
    friends_list.append({
        'name': name,
        'id': friend_id,
        'accounts': accounts or [],
        'account_pb': account_pb,
        'account_id': account_id,
    })
    save_friends(friends_list, notify=True)


def remove_friend(friend_id: str) -> None:
    load_friends()
    original_len = len(friends_list)
    friends_list[:] = [f for f in friends_list if f['id'] != friend_id]
    if len(friends_list) != original_len:
        save_friends(friends_list, notify=True)


def update_friend(friend_id: str, key: str, value: Any) -> None:
    load_friends()
    for f in friends_list:
        if f['id'] == friend_id:
            f[key] = value
            save_friends(friends_list, notify=True)
            return


def add_account(friend_id: str, account_name: str) -> None:
    load_friends()
    for f in friends_list:
        if f['id'] == friend_id:
            if f['accounts'] is None:
                f['accounts'] = []
            if account_name not in f['accounts']:
                f['accounts'].append(account_name)
                save_friends(friends_list, notify=True)
            return


def remove_account(friend_id: str, account_name: str) -> None:
    load_friends()
    for f in friends_list:
        if f['id'] == friend_id and f['accounts']:
            if account_name in f['accounts']:
                f['accounts'].remove(account_name)
                save_friends(friends_list, notify=True)
            return


_APP_LANG_TO_ID: Dict[str, str] = {
    'English': 'en',
    'Spanish': 'es',
    'SpanishLatinAmerica': 'es',
    'SpanishSpain': 'es',
    'Portuguese': 'pt',
    'PortugueseBrazil': 'pt',
    'PortuguesePortugal': 'pt',
    'Russian': 'ru',
    'Hindi': 'hi',
    'Malayalam': 'ml',
    'Indonesian': 'id',
}


def get_app_lang_as_id() -> str:
    if not lparty_config:
        load_lparty_config()

    party_lang = lparty_config.get(CFG_NAME_PREFFERED_LANG)
    if party_lang in DEFAULT_LANGUAGES_DICT:
        return party_lang

    try:
        app_lang = babase.app.lang.language
    except Exception:
        app_lang = ''
    return _APP_LANG_TO_ID.get(app_lang, 'en')


def get_languages_for_current_platform() -> Dict[str, str]:
    if babase.app.classic.platform != 'android':
        return {
            lang_id: lang_info['name']
            for lang_id, lang_info in DEFAULT_LANGUAGES_DICT.items()
            if lang_info['pc_compatible']
        }
    return get_language_names_dict()


def get_lang_text(key: str, lang_id: Optional[str] = None) -> str:
    invalid_text = INVALID_KEY_TEXT.format(key)
    lang = (lang_id if lang_id in DEFAULT_AVAILABLE_LANG_ID_LIST
            else get_app_lang_as_id())

    text = Translate_Texts.get(key, {}).get(lang, '')
    if not text:
        en_text = Translate_Texts.get(key, {}).get('en', '')
        if en_text:
            return f'*{en_text}'

    return text if text else f'**{invalid_text}'