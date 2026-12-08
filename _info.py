# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import json
from json import load, dump
import os
from typing import Any, Dict, Iterable, List, Optional, Set

import babase
import bascenev1 as bs
import bauiv1 as bui

from ._constants import (
    special_char,
    PLAYERS_DIRECTORY, PLAYERINFO_FILE, JSONS_DEFAULT_INDENT_FILE,
    COLOR_SCREENCMD_NORMAL, CFG_NAME_MAX_PLAYERINFO, CFG_NAME_JOIN_NOTIFICATIONS,
    V2_LOGO,
    CFG_NAME_CHAT_VIEWER_TYPE, CFG_NAME_CHAT_VIEWER_SHOW_CID, CFG_NAME_ROSTER_HIDDEN,
    CHAT_VIEW_TYPE_PROFILE,
    CHAT_VIEW_TYPE_ACCOUNT, CHAT_VIEW_TYPE_MULTI,
)
from ._storage import lparty_config, get_lang_text, load_friends, build_friend_names_set

BLACKLIST_FILE = os.path.join(PLAYERS_DIRECTORY, 'blacklist.json')

_NICKNAME_MAX_LEN = 12
_SPECIAL_CHARS = [special_char(i) for i in bui.SpecialChar]


def find_friend_entry_by_name(name: str) -> dict | None:
    """Return a friend entry whose name matches the given name."""
    clean = name.replace(V2_LOGO, '').strip().lower()
    if not clean:
        return None
    for friend in load_friends():
        fname = friend.get('name', '').replace(V2_LOGO, '').strip().lower()
        if fname == clean:
            return friend
    return None


def _fmt_nickname(nick: str) -> str:
    if len(nick) > _NICKNAME_MAX_LEN:
        nick = nick[:_NICKNAME_MAX_LEN] + '...'
    return f'#{nick}'


def _normalize_account_name(name: str) -> str:
    if name and name[0] in _SPECIAL_CHARS:
        return name
    return V2_LOGO + name if name else name


def _loose_identifier(value: Any) -> str:
    """Aggressive key: keep only alphanumerics (drops punctuation/format)."""
    return ''.join(ch for ch in _normalize_identifier(value) if ch.isalnum())


def _roster_name_candidates(entry: dict[str, Any]) -> Iterable[str]:
    """Yield every name a roster entry exposes (account + profiles)."""
    display = entry.get('display_string', '')
    if display:
        yield display
    for player in entry.get('players', []) or []:
        for key in ('name', 'name_full', 'nameFull'):
            name = player.get(key, '')
            if name:
                yield name


def _match_roster_entry(sender: str, roster: list) -> dict[str, Any] | None:
    """Best-effort match when the sender name comes truncated.

    The game trims long chat names with a trailing ellipsis, so fall back
    to a loose prefix comparison (shortest candidate wins).
    """
    probe = _loose_identifier(sender)
    if len(probe) < 3:
        return None
    best: tuple[int, dict[str, Any]] | None = None
    for entry in roster:
        for name in _roster_name_candidates(entry):
            cand = _loose_identifier(name)
            if cand and cand.startswith(probe):
                if best is None or len(cand) < best[0]:
                    best = (len(cand), entry)
    return best[1] if best is not None else None


def _format_sender(
    sender: str,
    match: dict[str, Any] | None = None,
    all_players: dict[str, Any] | None = None,
) -> str:
    """Format chat sender name based on current chat view setting."""
    view_type = lparty_config.get(CFG_NAME_CHAT_VIEWER_TYPE, False)
    show_cid = lparty_config.get(CFG_NAME_CHAT_VIEWER_SHOW_CID, False)

    if not view_type:
        return sender

    if match is None:
        roster = bs.get_game_roster() or []
        roster_index: dict[str, dict[str, Any]] = {}
        for entry in roster:
            display = entry.get('display_string', '')
            if display:
                roster_index[_normalize_identifier(display)] = entry
                loose = _loose_identifier(display)
                if loose:
                    roster_index[loose] = entry
            for player in entry.get('players', []) or []:
                for key in ('name', 'name_full', 'nameFull'):
                    name = player.get(key, '')
                    if name:
                        roster_index[_normalize_identifier(name)] = entry
                        loose = _loose_identifier(name)
                        if loose:
                            roster_index[loose] = entry

        match = roster_index.get(_normalize_identifier(sender))
        if match is None:
            match = roster_index.get(_loose_identifier(sender))
        if match is None:
            match = _match_roster_entry(sender, roster)

        if match is None:
            for entry in roster:
                for player in entry.get('players', []):
                    name = player.get('name', '')
                    name_full = player.get('name_full', '')
                    if sender in (name, name_full) or name in sender or name_full in sender:
                        match = entry
                        break
                if match:
                    break

        # Fallback to stored playerinfo
        if match is None:
            match = _get_playerinfo_match(sender)

    if not match:
        return sender

    account = match.get('display_string', sender)
    profiles_full = [
        p.get('name_full', '') or p.get('name', '')
        for p in match.get('players', [])
        if p.get('name_full') or p.get('name')
    ]
    profile_joint = ', '.join(profiles_full) if profiles_full else sender
    client_id = match.get('client_id', -1)
    cid_prefix = f'[{client_id}] ' if show_cid and client_id >= 0 else ''

    if profiles_full:
        real_name = _normalize_account_name(account)
        players = all_players if all_players is not None else get_all_players()
        pdata = players.get(real_name) or players.get(account)
        if pdata:
            nick = (pdata.get('nickname') or '').strip()
            if nick:
                return cid_prefix + _fmt_nickname(nick)

    account_icon = account[0] if account and account[0] in _SPECIAL_CHARS else ''

    if view_type == CHAT_VIEW_TYPE_PROFILE:
        return cid_prefix + (profile_joint if profiles_full else sender)
    if view_type == CHAT_VIEW_TYPE_ACCOUNT:
        return cid_prefix + account
    if view_type == CHAT_VIEW_TYPE_MULTI:
        if account != profile_joint:
            return cid_prefix + account + ' | ' + profile_joint
        return cid_prefix + account
    if account_icon and not sender.startswith(account_icon):
        return account_icon + sender
    return sender


def _format_sender_global(sender: str) -> str:
    """Format chat sender name for screenmessage use."""
    return _format_sender(sender)

_player_alias_index: Dict[str, str] = {}
_player_aliases_cache: Dict[str, Set[str]] = {}


def _build_player_alias_index() -> None:
    """Rebuild the alias index from the current in-memory playerinfo."""
    global _player_alias_index, _player_aliases_cache
    _player_alias_index = {}
    _player_aliases_cache = {}
    for real_name, record in playerinfo.items():
        aliases: Set[str] = set()
        aliases.update(_aliases_from_text(real_name))
        aliases.update(_aliases_from_text(record.get('account_id', '')))
        for profile in record.get('profile_name', []) or []:
            aliases.update(_aliases_from_text(profile))
        _player_aliases_cache[real_name] = aliases
        for alias in aliases:
            if alias and alias not in _player_alias_index:
                _player_alias_index[alias] = real_name


def _invalidate_player_alias_index() -> None:
    """Drop alias caches so they are rebuilt on next use."""
    global _player_alias_index, _player_aliases_cache
    _player_alias_index = {}
    _player_aliases_cache = {}


def _get_playerinfo_match(sender: str) -> dict[str, Any] | None:
    """Return a roster-like dict for a sender using stored playerinfo."""
    if not _player_alias_index:
        _build_player_alias_index()
    sender_norm = _normalize_identifier(sender)
    real_name = _player_alias_index.get(sender_norm)
    if not real_name:
        return None
    record = playerinfo.get(real_name)
    if not record:
        return None
    players = [
        {'name': pname, 'name_full': pname}
        for pname in (record.get('profile_name') or [])
        if pname
    ]
    return {
        'display_string': real_name,
        'client_id': -2,
        'players': players,
    }


def get_local_account_name() -> Optional[str]:
    """Return the local user's account display string, with V2 logo if needed."""
    try:
        plus = babase.app.plus
        if plus is None:
            return None
        raw_local = plus.get_v1_account_display_string()
        if not raw_local:
            return None
        special_chars = [special_char(c) for c in babase.SpecialChar]
        return raw_local if raw_local[0] in special_chars else V2_LOGO + raw_local
    except Exception:
        return None


def _aliases_from_text(text: str) -> set[str]:
    """Return normalized aliases from a display/profile name."""
    norm = _normalize_identifier(text)
    if not norm:
        return set()
    aliases = {norm}
    for part in norm.split('/'):
        part = part.strip()
        if part:
            aliases.add(part)
    return aliases


def _resolve_sender_aliases(sender: str, roster: list | None = None) -> set[str]:
    """Build all known identifiers for a chat sender using roster and history."""
    aliases = _aliases_from_text(sender)
    v2_logo = special_char(babase.SpecialChar.V2_LOGO)

    if sender and sender[0] == v2_logo:
        aliases.update(_aliases_from_text(sender.replace(v2_logo, '')))

    if roster is None:
        roster = bs.get_game_roster() or []

    entry = _match_roster_entry(sender, roster)
    if entry is not None:
        aliases.update(aliases_from_roster_entry(entry))
        return aliases

    for entry in roster:
        entry_aliases = aliases_from_roster_entry(entry)
        for player in entry.get('players', []) or []:
            for key in ('name', 'name_full', 'nameFull'):
                n = player.get(key, '')
                if n and (sender == n or n in sender or sender in n):
                    aliases.update(entry_aliases)
                    return aliases

    sender_norm = _normalize_identifier(sender)
    if not _player_alias_index:
        _build_player_alias_index()
    real_name = _player_alias_index.get(sender_norm)
    if real_name:
        aliases.update(_player_aliases_cache.get(real_name, set()))
        aliases.add(sender_norm)

    return aliases


def _is_sender_blocked_global(sender: str, roster: list | None = None) -> bool:
    """Return True if the sender is blocked."""
    aliases = _resolve_sender_aliases(sender, roster)
    if not aliases:
        return False
    return is_blocked(sender, aliases=aliases)


def _get_entry_category_for_entry(entry: dict[str, Any]) -> int:
    """Return sort category: 0=host, 1=self, 2=friend, 3=nicknamed, 99=hidden."""
    if entry.get('client_id') == -1:
        return 0
    acc = entry.get('display_string', '')
    try:
        plus = babase.app.plus
        if plus is not None:
            raw = plus.get_v1_account_display_string()
            if raw and acc and _normalize_account_name(raw).strip() == acc.strip():
                return 1
    except Exception:
        pass
    friend_names = build_friend_names_set()
    if acc and (acc in friend_names or acc.replace(V2_LOGO, '') in friend_names):
        return 2
    if acc:
        _all_players = get_all_players()
        real_name = _normalize_account_name(acc)
        player_data = _all_players.get(real_name) or _all_players.get(acc)
        if player_data and (player_data.get('nickname') or '').strip():
            return 3
    return 99


def _is_sender_filtered(
    sender: str,
    roster: list | None = None,
    server_info: Any = None,
) -> bool:
    """Return True if chat from sender should be hidden based on roster filter."""
    if server_info is None:
        return False
    key = f'{server_info.address}:{server_info.port}' if server_info.address else ''
    cfg = bui.app.config.get(CFG_NAME_ROSTER_HIDDEN, {})
    if not isinstance(cfg, dict) or cfg.get('server') != key or not cfg.get('hidden'):
        return False
    if roster is None:
        roster = bs.get_game_roster() or []
    entry = _match_roster_entry(sender, roster)
    if entry is None:
        sender_norm = _normalize_identifier(sender)
        for candidate in roster:
            display = candidate.get('display_string', '')
            if _normalize_identifier(display) == sender_norm:
                entry = candidate
                break
            for player in candidate.get('players', []) or []:
                for key in ('name', 'name_full', 'nameFull'):
                    n = player.get(key, '')
                    if n and _normalize_identifier(n) == sender_norm:
                        entry = candidate
                        break
                if entry is not None:
                    break
            if entry is not None:
                break
    if entry is None:
        return False
    return _get_entry_category_for_entry(entry) == 99

_blacklist: Dict[str, Set[str]] = {}

def _normalize_identifier(value: Any) -> str:
    """Strip icons/private chars, collapse whitespace and lowercase."""
    text = str(value or '')
    try:
        text = text.replace(special_char(bui.SpecialChar.V2_LOGO), '')
    except Exception:
        pass
    text = ''.join(char for char in text if not ('\ue000' <= char <= '\uf8ff'))
    return ' '.join(text.split()).strip().casefold()


def _aliases_from_identifier(value: Any) -> Set[str]:
    norm = _normalize_identifier(value)
    if not norm:
        return set()
    aliases = {norm}
    for part in norm.split('/'):
        part = part.strip()
        if part:
            aliases.add(part)
    return aliases


def aliases_from_roster_entry(entry: dict[str, Any]) -> Set[str]:
    """Return normalized aliases for a BombSquad roster entry."""
    aliases: Set[str] = set()

    display = entry.get('display_string') or entry.get('displayString') or ''
    if display:
        aliases.update(_aliases_from_identifier(display))

    account_id = ''
    for player in entry.get('players', []) or []:
        for key in ('account_id', 'accountID'):
            raw = player.get(key)
            if raw and raw != '_local':
                account_id = str(raw)
                break
        if account_id:
            break
    if account_id:
        aliases.add(account_id.lower())

    for player in entry.get('players', []) or []:
        for key in ('name_full', 'nameFull', 'name'):
            raw = player.get(key)
            if raw:
                aliases.update(_aliases_from_identifier(raw))

    return aliases


def load_blacklist() -> Set[str]:
    """Return the set of primary blocked names (UI compatibility)."""
    global _blacklist
    try:
        with open(BLACKLIST_FILE, encoding='utf-8') as f:
            data = json.load(f)
        raw = data.get('blocked', [])
        _blacklist = {}
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, str):
                    primary = _normalize_identifier(entry)
                    if primary:
                        _blacklist[primary] = {primary}
                elif isinstance(entry, dict):
                    primary = _normalize_identifier(entry.get('primary', ''))
                    aliases = {
                        _normalize_identifier(a)
                        for a in entry.get('aliases', [])
                        if _normalize_identifier(a)
                    }
                    if primary:
                        aliases.add(primary)
                        _blacklist[primary] = aliases
    except FileNotFoundError:
        _blacklist = {}
    except Exception:
        _blacklist = {}
    return set(_blacklist.keys())


def load_blacklist_ordered() -> List[str]:
    """Return primary blocked names in insertion order (most recent last)."""
    global _blacklist
    load_blacklist()
    return list(_blacklist.keys())


def init_blacklist() -> None:
    """Create blacklist.json with empty data if it doesn't exist."""
    if not os.path.exists(BLACKLIST_FILE):
        save_blacklist()


def save_blacklist() -> None:
    try:
        os.makedirs(PLAYERS_DIRECTORY, exist_ok=True)
        with open(BLACKLIST_FILE, 'w', encoding='utf-8') as f:
            json.dump(
                {
                    'blocked': [
                        {'primary': p, 'aliases': sorted(a)}
                        for p, a in _blacklist.items()
                    ]
                },
                f,
                indent=JSONS_DEFAULT_INDENT_FILE,
                ensure_ascii=False,
            )
    except Exception:
        import babase
        babase.print_exception()


def _find_primary_by_alias(alias: str) -> Optional[str]:
    norm = _normalize_identifier(alias)
    if not norm:
        return None
    if norm in _blacklist:
        return norm
    for primary, aliases in _blacklist.items():
        if norm in aliases:
            return primary
    return None


def is_blocked(identifier: Any, aliases: Optional[Iterable[Any]] = None) -> bool:
    """Return True if identifier (or any alias) matches a blocked entry."""
    candidates = _aliases_from_identifier(identifier)
    if aliases:
        for a in aliases:
            candidates.update(_aliases_from_identifier(a))
    if not candidates:
        return False
    for primary, blocked_aliases in _blacklist.items():
        if candidates & blocked_aliases:
            return True
    return False


def set_blocked(
    account: Any,
    blocked: bool,
    aliases: Optional[Iterable[Any]] = None,
) -> None:
    """Block/unblock a player by primary account and optional aliases."""
    primary = _normalize_identifier(account)
    if not primary:
        return

    if not blocked:
        existing_primary = _find_primary_by_alias(primary)
        if existing_primary:
            _blacklist.pop(existing_primary, None)
        save_blacklist()
        return

    new_aliases = set()
    if aliases:
        for a in aliases:
            new_aliases.update(_aliases_from_identifier(a))
    new_aliases.add(primary)

    existing = _blacklist.get(primary, set())
    existing.update(new_aliases)
    _blacklist[primary] = existing
    save_blacklist()


# Keyed by player's real name
playerinfo: Dict[str, Dict[str, Any]] = {}

# Default values for a player record
default_player_record: Dict[str, Any] = {
    'profile_name': [],
    'nickname': '',
    'client_id': '?',
    'pb_id': None,
    'account_id': None,
    'last_met_ts': None,
    'mutual_server': [],
    'searched_bcs': None,
    '_id': None,
}


def _ensure_dir() -> None:
    if not os.path.exists(PLAYERS_DIRECTORY):
        os.makedirs(PLAYERS_DIRECTORY)


def _migrate_record(name: str, record: Dict[str, Any]) -> bool:
    changed = False
    for key, default_val in default_player_record.items():
        if key not in record:
            record[key] = default_val
            changed = True

    # Drop legacy fields
    for legacy in ('last_met', 'messages', 'messages_sent'):
        if legacy in record:
            del record[legacy]
            changed = True

    # Normalize profile_name to list
    profile = record.get('profile_name')
    if isinstance(profile, str):
        record['profile_name'] = [profile] if profile else []
        changed = True
    elif profile is None:
        record['profile_name'] = []
        changed = True

    # Normalize mutual_server to list of dicts
    mutual = record.get('mutual_server')
    if mutual and not isinstance(mutual, list):
        record['mutual_server'] = [mutual]
        changed = True
    if isinstance(mutual, list):
        normalized = []
        for entry in mutual:
            if isinstance(entry, str):
                normalized.append({'name': entry, 'address': '', 'port': 0, 'timestamp': 0})
                changed = True
            else:
                normalized.append(entry)
        if mutual != normalized:
            record['mutual_server'] = normalized
            changed = True

    return changed


def load_playerinfo(is_from_backup: bool = False) -> Dict[str, Dict[str, Any]]:
    """Load player info from disk"""
    global playerinfo
    try:
        if os.path.exists(PLAYERINFO_FILE):
            with open(PLAYERINFO_FILE, 'r', encoding='utf-8') as f:
                data: Dict[str, Dict[str, Any]] = load(f)

            changed = False
            for name, record in data.items():
                if _migrate_record(name, record):
                    changed = True

            playerinfo = data
            _build_player_alias_index()
            if changed:
                save_playerinfo(playerinfo, force=True)
            return playerinfo

        _ensure_dir()
        playerinfo = {}
        _build_player_alias_index()
        save_playerinfo(playerinfo, first_boot=True)
        return playerinfo

    except Exception as e:
        print(f'[playerinfo] load error: {e}')
        try:
            if os.path.exists(PLAYERINFO_FILE):
                os.remove(PLAYERINFO_FILE)
                if not is_from_backup:
                    return load_playerinfo(is_from_backup=True)
        except Exception as e2:
            print(f'[playerinfo] backup recovery error: {e2}')

    playerinfo = {}
    return playerinfo


def _trim_playerinfo(data: Dict[str, Dict[str, Any]], max_entries: int) -> bool:
    """Remove oldest players (by last_met_ts) if over limit"""
    if len(data) <= max_entries:
        return False
    sorted_names = sorted(
        data.keys(),
        key=lambda n: data[n].get('last_met_ts') or 0,
    )
    to_remove = len(data) - max_entries
    for name in sorted_names[:to_remove]:
        del data[name]
    return True


def save_playerinfo(
    data: Dict[str, Dict[str, Any]],
    first_boot: bool = False,
    force: bool = False,
) -> None:
    """Persist player info to disk, skipping if unchanged."""
    global playerinfo
    try:
        _ensure_dir()
        max_entries = int(lparty_config.get(CFG_NAME_MAX_PLAYERINFO, 1000))
        _trim_playerinfo(data, max_entries)

        if not force and not first_boot:
            try:
                with open(PLAYERINFO_FILE, 'r', encoding='utf-8') as f:
                    on_disk = load(f)
                if on_disk == data:
                    return
            except Exception:
                pass
        with open(PLAYERINFO_FILE, 'w', encoding='utf-8') as f:
            dump(data, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
        playerinfo = data
        _build_player_alias_index()
    except Exception as e:
        print(f'[playerinfo] save error: {e}')


def get_player(name: str) -> Dict[str, Any]:
    if not playerinfo:
        load_playerinfo()
    if name not in playerinfo:
        playerinfo[name] = dict(default_player_record)
    return playerinfo[name]


def update_player(name: str, key: str, value: Any) -> None:
    record = get_player(name)
    record[key] = value
    save_playerinfo(playerinfo, force=True)


def upsert_player(name: str, data: Dict[str, Any]) -> None:
    record = get_player(name)
    record.update(data)
    save_playerinfo(playerinfo, force=True)
    _build_player_alias_index()


def add_profile_name(name: str, profile: str) -> None:
    record = get_player(name)
    profiles: List[str] = record.setdefault('profile_name', [])
    if profile and profile not in profiles:
        profiles.append(profile)
        save_playerinfo(playerinfo, force=True)
        _build_player_alias_index()


def add_mutual_server(name: str, server: str) -> None:
    record = get_player(name)
    servers: List[str] = record.setdefault('mutual_server', [])
    if server and server not in servers:
        servers.append(server)
        save_playerinfo(playerinfo, force=True)


def remove_player(name: str) -> None:
    if name in playerinfo:
        del playerinfo[name]
        save_playerinfo(playerinfo, force=True)
        _build_player_alias_index()


def get_all_players() -> Dict[str, Dict[str, Any]]:
    if not playerinfo:
        load_playerinfo()
    return playerinfo


def sync_from_roster(
    roster: list,
    server_name: str,
    server_address: str = '',
    server_port: int = 0,
    cmdprint: bool = False,
    logmsg: bool = False,
    new_display_strings: frozenset = frozenset(),
    notified_display_strings: frozenset = frozenset(),
) -> None:
    """Process a game roster and persist player data"""
    import time
    import babase
    from babase import SpecialChar
    from bauiv1 import screenmessage

    def _msg(text: str) -> None:
        if logmsg:
            if not lparty_config.get(CFG_NAME_JOIN_NOTIFICATIONS, True):
                return
            babase.pushcall(
                lambda t=text: screenmessage(t, color=COLOR_SCREENCMD_NORMAL),
                from_other_thread=True,
            )

    if not roster:
        return

    if not playerinfo:
        load_playerinfo()

    now_ts = time.time()
    v2_logo = special_char(SpecialChar.V2_LOGO)
    special_chars = [special_char(c) for c in SpecialChar]
    changed = False

    # Get local user's account name to skip it
    local_name = get_local_account_name()

    for entry in roster:
        raw_name: str = entry.get('display_string', '')
        players_list: list = entry.get('players', [])
        client_id = entry.get('client_id', '?')

        if not raw_name:
            continue

        # Skip hidden server-side names
        if raw_name.startswith('<HIDDEN>'):
            continue

        # Skip the host
        if client_id == -1:
            continue

        # Prefix V2 logo
        if raw_name[0] in special_chars:
            real_name = raw_name
        else:
            real_name = v2_logo + raw_name

        # Skip the local user
        if local_name and real_name == local_name:
            continue

        full_names: List[str] = [p['name_full'] for p in players_list if 'name_full' in p]
        profile_names = full_names

        account_id: Optional[str] = None
        for p in players_list:
            raw_id = p.get('account_id') or p.get('accountID')
            if raw_id and raw_id != '_local':
                account_id = str(raw_id)
                break

        profile_joint = ', '.join(profile_names) if profile_names else ''
        existing: Optional[Dict[str, Any]] = playerinfo.get(real_name)

        already_notified = raw_name in notified_display_strings

        if existing is None:
            playerinfo[real_name] = dict(default_player_record)
            playerinfo[real_name].update({
                'profile_name': profile_names,
                'client_id': client_id,
                'account_id': account_id,
                'last_met_ts': now_ts,
                'mutual_server': [{'name': server_name, 'address': server_address, 'port': server_port, 'timestamp': now_ts}] if server_name else [],
            })
            changed = True
            if profile_names:
                if not already_notified:
                    _msg(get_lang_text('playerInfo.newPlayer').format(
                        name=real_name, profile=profile_joint, cid=client_id))
                if cmdprint:
                    print(get_lang_text('playerInfo.newPlayer').format(
                        name=real_name, profile=profile_joint, cid=client_id))
            else:
                if not already_notified:
                    _msg(get_lang_text('playerInfo.newPlayerNoProfile').format(
                        name=real_name, cid=client_id))
                if cmdprint:
                    print(get_lang_text('playerInfo.newPlayerNoProfile').format(
                        name=real_name, cid=client_id))
        else:
            # Update client_id
            if existing.get('client_id') != client_id:
                _msg(get_lang_text('playerInfo.updateClientId').format(
                    name=real_name,
                    old=existing.get('client_id', '?'),
                    new=client_id,
                ))
                if cmdprint:
                    print(get_lang_text('playerInfo.updateClientId').format(
                        name=real_name,
                        old=existing.get('client_id', '?'),
                        new=client_id,
                    ))
                existing['client_id'] = client_id
                changed = True

            # Update account_id
            if account_id and existing.get('account_id') != account_id:
                existing['account_id'] = account_id
                changed = True

            # Update profile_name
            last_profiles: List[str] = existing.get('profile_name') or []
            if profile_names and last_profiles != profile_names:
                if last_profiles:
                    _msg(get_lang_text('playerInfo.updateProfileName').format(
                        name=real_name, profile=profile_joint, cid=client_id))
                    if cmdprint:
                        print(get_lang_text('playerInfo.updateProfileName').format(
                            name=real_name, profile=profile_joint, cid=client_id))
                    existing['profile_name'] = profile_names
                else:
                    _msg(get_lang_text('playerInfo.addProfileName').format(
                        name=real_name, profile=profile_joint, cid=client_id))
                    if cmdprint:
                        print(get_lang_text('playerInfo.addProfileName').format(
                            name=real_name, profile=profile_joint, cid=client_id))
                    existing['profile_name'] = profile_names
                changed = True
            elif not profile_names and last_profiles:
                if cmdprint:
                    print(get_lang_text('playerInfo.refreshProfileName').format(
                        name=real_name,
                        profile=', '.join(last_profiles),
                        cid=client_id,
                    ))

            # Update mutual_server
            mutual: List[Any] = existing.get('mutual_server') or []
            if isinstance(mutual, str):
                mutual = [mutual]
            # Normalize old string entries to dicts
            normalized = []
            for entry in mutual:
                if isinstance(entry, str):
                    normalized.append({'name': entry, 'address': '', 'port': 0, 'timestamp': 0})
                else:
                    normalized.append(entry)
            mutual = normalized
            if server_name and not any(isinstance(e, dict) and e.get('name') == server_name for e in mutual):
                if not mutual:
                    _msg(get_lang_text('playerInfo.mutualServerFirst').format(
                        name=real_name, server=server_name))
                    if cmdprint:
                        print(get_lang_text('playerInfo.mutualServerFirst').format(
                            name=real_name, server=server_name))
                else:
                    _msg(get_lang_text('playerInfo.mutualServerAdded').format(
                        name=real_name, server=server_name))
                    if cmdprint:
                        print(get_lang_text('playerInfo.mutualServerAdded').format(
                            name=real_name, server=server_name))
                mutual.append({'name': server_name, 'address': server_address, 'port': server_port, 'timestamp': now_ts})
                existing['mutual_server'] = mutual
                changed = True

            existing['last_met_ts'] = now_ts

    if changed:
        save_playerinfo(playerinfo, force=True)