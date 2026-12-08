# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from typing import Any

from bacommon.assetpackage import ApverNum
from bauiv1._assetref import AssetGroup as UIGroup
from bascenev1._assetref import AssetGroup as SceneGroup

PACKAGE = 'a-b15193244.less.261010'
_APVER = ApverNum(670)
_GROUP = 'assets'
_TREE = {
    'assets': {
        'lux_logo': 't',
        'camera_ic': 't',
        'friends_ic': 't',
        'search_ic': 't',
        'error_404_ic': 't',
        'buymeacoffe_ic': 't',
        'paypal_ic': 't',
    },
    'sounds': {
        'discord_notification': 's',
        'file_sent_success': 's',
        'friend_request_received': 's',
        'game_invite_sent': 's',
        'game_invite_success': 's',
        'message_sent': 's',
        'mod_update_success': 's',
        'notification_1': 's',
        'notification_2': 's',
        'notification_3': 's',
        'notification_5': 's',
        'surprised': 's',
        'update_1': 's',
        'update_2': 's',
        'update_3': 's',
    },
}

_ui = UIGroup(_APVER, _TREE[_GROUP], _GROUP)
_scene = SceneGroup(_APVER, _TREE[_GROUP], _GROUP)
_sounds = UIGroup(_APVER, _TREE['sounds'], 'sounds')


def _resolve(node: Any, parts: list, group: str, kind: str) -> Any:
    try:
        for part in parts:
            node = getattr(node, part)
    except AttributeError as exc:
        raise KeyError(
            f'{kind} not found in {PACKAGE}: {group}/' + '/'.join(parts)
        ) from exc
    return node


def gtt(name: str, scene: bool = False) -> Any:
    node: Any = _scene if scene else _ui
    parts = name.replace('/', '.').split('.')
    if parts[0] == _GROUP:
        parts = parts[1:]
    return _resolve(node, parts, 'assets', 'Texture')


def gts(name: str) -> Any:
    node: Any = _sounds
    parts = name.replace('/', '.').split('.')
    if parts[0] == 'sounds':
        parts = parts[1:]
    return _resolve(node, parts, 'sounds', 'Sound')


def play(name: str, fallback: 'str | None' = None) -> None:
    try:
        gts(name).get().play()
        return
    except Exception:
        pass
    if not fallback:
        return
    try:
        import bauiv1 as bui
        bui.getsound(fallback).play()
    except Exception:
        pass
