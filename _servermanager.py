# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import colorsys
import json
import os
import logging
import math
import random
import socket
import threading
import time
import traceback
import weakref
from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Tuple

import babase
import bascenev1 as bs
import bauiv1 as bui
from bauiv1lib.colorpicker import ColorPickerExact
from bauiv1lib.popup import PopupMenuWindow

from ._bauiv1x import Dropdown, SegmentedControl, ColorSlider, ColorPicker
from ._misc import (
    ThemedPopupMenu, spinner, spinner_set_visible, wrap_text)
from ._constants import (
    special_char,
    V2_LOGO, resolve_character_key,
    SERVERMANAGER_FILE, SERVERMANAGER_PLAYER_IDS_FILE, MY_DIRECTORY,
    JSONS_DEFAULT_INDENT_FILE, CFG_NAME_SERVER_MANAGER_SEND_DIRECTLY,
)
from ._storage import (
    get_lang_text, lparty_config, load_lparty_config,
    get_save_chat_text, get_saved_chat_text, set_saved_chat_text,
    clear_saved_chat_text)


def _print_exception(msg: str = '') -> None:
    try:
        logging.exception(msg or 'Unhandled exception')
    except Exception:
        traceback.print_exc()


def _get_ping_color(ping_val):
    try:
        if ping_val < 75:
            return (0.0, 1.0, 0.0)
        if ping_val < 150:
            return (0.5, 1.0, 0.0)
        if ping_val < 300:
            return (1.0, 1.0, 0.0)
        if ping_val < 600:
            return (1.0, 0.5, 0.0)
        return (1.0, 0.0, 0.0)
    except Exception:
        return (0.6, 0.6, 0.6)


def _creat_Lstr_list(strings: list) -> list:
    return [babase.Lstr(value=s) for s in strings]


def _popup_scale() -> float:
    ui = bui.app.ui_v1.uiscale
    return (2.3 if ui is bui.UIScale.SMALL else
            1.65 if ui is bui.UIScale.MEDIUM else 1.23)



AVAILABLE_EFFECTS: List[str] = [
    'spark', 'sparkground', 'sweat', 'sweatground', 'distortion',
    'glow', 'shine', 'highlightshine', 'scorch', 'ice', 'iceground',
    'slime', 'metal', 'splinter', 'rainbow', 'fairydust', 'firespark',
    'noeffect',
]


_DURATION_VARIANT_LABELS: Dict[str, str] = {
    '0.5': 'ServerManager.variant.duration.12h',
    '1': 'ServerManager.variant.duration.1d',
    '7': 'ServerManager.variant.duration.7d',
    '30': 'ServerManager.variant.duration.30d',
}


_COLOR_FORMATS: Dict[str, str] = {
    'space': 'ServerManager.colorFormat.space',
    'comma_space': 'ServerManager.colorFormat.commaSpace',
    'comma': 'ServerManager.colorFormat.comma',
}


DEFAULT_COMMANDS: List[Dict[str, Any]] = [
    {"name": "ServerManager.command.ban", "template": "/ban {client_id} {variant} {reason}", "section": "ServerManager.section.moderation", "variants": ["0.5", "1", "7", "30"]},
    {"name": "ServerManager.command.unban", "template": "/unban {client_id}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.kick", "template": "/kick {client_id} {reason}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.remove", "template": "/remove {client_id}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.removeAll", "template": "/remove all", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.mute", "template": "/mute {client_id} {variant} {reason}", "section": "ServerManager.section.moderation", "variants": ["0.5", "1", "7", "30"]},
    {"name": "ServerManager.command.unmute", "template": "/unmute {client_id}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.muteGlobal", "template": "/mute", "section": "ServerManager.section.chat", "variants": []},
    {"name": "ServerManager.command.unmuteGlobal", "template": "/unmute", "section": "ServerManager.section.chat", "variants": []},
    {"name": "ServerManager.command.info", "template": "/info {client_id}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.kickvoteDisable", "template": "/kickvote disable {client_id}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.kickvoteEnable", "template": "/kickvote enable {client_id}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.getRoles", "template": "/getroles {client_id}", "section": "ServerManager.section.moderation", "variants": []},
    {"name": "ServerManager.command.mapTint", "template": "/tint {color}", "section": "ServerManager.section.effects", "variants": [], "color_format": "space"},
    {"name": "ServerManager.command.effects", "template": "/effect {variant} {client_id}", "section": "ServerManager.section.effects", "variants": list(AVAILABLE_EFFECTS)},
]


def _default_section_order() -> List[str]:
    return [
        'ServerManager.section.effects',
        'ServerManager.section.chat',
        'ServerManager.section.moderation',
        'ServerManager.section.custom',
    ]


def _default_commands() -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    for c in DEFAULT_COMMANDS:
        variants: List[Dict[str, str]] = []
        for value in c.get("variants", []):
            label_key = _DURATION_VARIANT_LABELS.get(str(value))
            label = get_lang_text(label_key) if label_key else str(value)
            variants.append({'value': str(value), 'label': label})
        result.append({
            "name": get_lang_text(c["name"]),
            "template": c["template"],
            "key": c["name"],
            "section": c.get("section", "ServerManager.section.custom"),
            "variants": variants,
            "color_format": _normalize_color_format(c.get("color_format", "space")),
        })
    return result


def _resolve_command_names(commands: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    default_by_template = {c["template"]: c["name"] for c in DEFAULT_COMMANDS}
    default_keys = {c["name"] for c in DEFAULT_COMMANDS}
    default_sections = {c["name"]: c.get("section", "ServerManager.section.custom") for c in DEFAULT_COMMANDS}
    default_variants = {c["name"]: _normalize_variants(c.get("variants", [])) for c in DEFAULT_COMMANDS}
    default_color_formats = {c["name"]: _normalize_color_format(c.get("color_format", "space")) for c in DEFAULT_COMMANDS}
    result: List[Dict[str, Any]] = []
    for cmd in commands:
        item = dict(cmd)
        key = item.get('key')
        if isinstance(key, str) and key in default_keys:
            item['name'] = get_lang_text(key)
            if 'section' not in item:
                item['section'] = default_sections.get(key, 'ServerManager.section.custom')
            if 'variants' not in item:
                item['variants'] = default_variants.get(key, [])
            if 'color_format' not in item:
                item['color_format'] = default_color_formats.get(key, 'space')
        elif 'key' not in item:
            default_key = default_by_template.get(item['template'])
            if default_key is not None:
                item['key'] = default_key
                item['name'] = get_lang_text(default_key)
                if 'section' not in item:
                    item['section'] = default_sections.get(default_key, 'ServerManager.section.custom')
                if 'variants' not in item:
                    item['variants'] = default_variants.get(default_key, [])
                if 'color_format' not in item:
                    item['color_format'] = default_color_formats.get(default_key, 'space')
        item['variants'] = _normalize_variants(item.get('variants', []))
        item['color_format'] = _normalize_color_format(item.get('color_format', 'space'))
        result.append(item)
    return result


def _load_commands_data() -> Dict[str, Any]:
    try:
        if os.path.exists(SERVERMANAGER_FILE):
            with open(SERVERMANAGER_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                commands = _resolve_command_names(data.get('commands', []))
                section_order = data.get('section_order', [])
                return {'commands': commands, 'section_order': section_order}
            if isinstance(data, list) and all(
                isinstance(item, dict) and 'name' in item and 'template' in item
                for item in data
            ):
                section_order: List[str] = []
                for cmd in data:
                    section = cmd.get('section', 'ServerManager.section.custom')
                    if section not in section_order:
                        section_order.append(section)
                return {'commands': _resolve_command_names(data), 'section_order': section_order}
    except Exception:
        pass
    return {'commands': _default_commands(), 'section_order': _default_section_order()}


def _save_commands(commands: List[Dict[str, Any]], section_order: List[str]) -> None:
    try:
        os.makedirs(MY_DIRECTORY, exist_ok=True)
        with open(SERVERMANAGER_FILE, 'w', encoding='utf-8') as f:
            json.dump({'commands': commands, 'section_order': section_order}, f, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
    except Exception:
        pass


def update_player_ids_from_list(message: str, player_ids: dict) -> dict:
    lines = message.split('\n')
    new_ids: dict[str, int] = {}

    if 'Name' in message and 'Client ID' in message and 'Player ID' in message:
        for line in lines:
            line_stripped = line.strip()
            if ': ' in line_stripped:
                line_stripped = line_stripped.split(': ', 1)[1].strip()
            if not line_stripped or 'Name' in line_stripped or '_' in line_stripped or 'Client ID' in line_stripped:
                continue
            parts = line_stripped.split()
            if len(parts) >= 3:
                client_id = parts[1]
                player_id = int(parts[2])
                new_ids[client_id] = player_id
    else:
        roster = bs.get_game_roster() or []
        player_ids_by_name: dict[str, int] = {}
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if ': ' in line:
                line = line.split(': ', 1)[1]
            if '|' not in line:
                continue
            parts = line.split('|')
            if len(parts) >= 2:
                first_part = parts[0].strip()
                if first_part.isdigit():
                    player_id = int(first_part)
                    name_part = parts[1].strip()
                    if ' - ' in name_part:
                        account_name = name_part.split(' - ')[0].strip()
                    else:
                        account_name = name_part.strip()
                    if account_name:
                        player_ids_by_name[account_name] = player_id

        for entry in roster:
            players = entry.get('players', [])
            for p in players:
                player_name = p.get('name', '').replace('...', '').strip()
                if player_name in player_ids_by_name:
                    player_id = player_ids_by_name[player_name]
                    client_id = str(entry.get('client_id'))
                    new_ids[client_id] = player_id

    if new_ids:
        player_ids.update(new_ids)
        _save_player_ids(player_ids)
    return player_ids


def _load_player_ids() -> dict[str, int]:
    try:
        if os.path.exists(SERVERMANAGER_PLAYER_IDS_FILE):
            with open(SERVERMANAGER_PLAYER_IDS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {str(k): int(v) for k, v in data.items()}
    except Exception:
        pass
    return {}


def _save_player_ids(player_ids: dict[str, int]) -> None:
    try:
        os.makedirs(MY_DIRECTORY, exist_ok=True)
        with open(SERVERMANAGER_PLAYER_IDS_FILE, 'w', encoding='utf-8') as f:
            json.dump(player_ids, f, indent=JSONS_DEFAULT_INDENT_FILE)
    except Exception:
        pass


def _normalize_variants(variants: Any) -> List[Dict[str, str]]:
    result: List[Dict[str, str]] = []
    for item in variants or []:
        if isinstance(item, dict):
            value = str(item.get('value', '')).strip()
            label = str(item.get('label', value)).strip()
        else:
            value = str(item).strip()
            label = value
        if value:
            result.append({'value': value, 'label': label or value})
    return result


def _normalize_color_format(fmt: Any) -> str:
    fmt = str(fmt).strip().lower().replace(' ', '_').replace('-', '_')
    if fmt in ('comma_space', 'comma_and_space', 'r,_g,_b'):
        return 'comma_space'
    if fmt in ('comma', 'rgb', 'r,g,b'):
        return 'comma'
    return 'space'

_FX_T0 = time.time()
_CFG_THEME = 'BetterParty_Theme'
_CFG_FX = 'BetterParty_FX'
_CFG_SPEED = 'BetterParty_Speed'
_CFG_HISTORY = 'BetterParty_ServerHistory'
_CFG_AUTO = 'BetterParty_Auto'
_CFG_SECTION = 'BetterParty_Section'
_CFG_IDS_COMMAND = 'BetterParty_IdsCommand'
_SAVED_CHAT_KEY = 'servermanager'

_TIP_KEYS = [
    'ServerManager.tip1', 'ServerManager.tip2', 'ServerManager.tip3', 'ServerManager.tip4',
    'ServerManager.tip5', 'ServerManager.tip6', 'ServerManager.tip7', 'ServerManager.tip8',
    'ServerManager.tip9', 'ServerManager.tip10', 'ServerManager.tip11',
    'ServerManager.tip12', 'ServerManager.tip13', 'ServerManager.tip14',
    'ServerManager.tip15', 'ServerManager.tip16', 'ServerManager.tip17',
]

_FX_LEVEL_NAMES = ['Off', 'Low', 'High']
_SPEED_VALUES = [0.5, 1.0, 1.8]
_SPEED_NAMES = ['Slow', 'Normal', 'Fast']

THEMES: Dict[str, Dict[str, Any]] = {
    'Aurora': dict(a=(0.16, 0.38, 0.92), b=(0.16, 0.75, 0.35), mode='wave',
                   tex=('circleSoft', 'star'), dir=1),
    'Neon Pink': dict(a=(1.0, 0.12, 0.62), b=(0.55, 0.15, 1.0), mode='wave',
                      tex=('heart', 'star', 'circleSoft'), dir=1),
    'Lava': dict(a=(1.0, 0.28, 0.05), b=(0.75, 0.05, 0.12), mode='wave',
                 tex=('star', 'circleSoft'), dir=1),
    'Ocean': dict(a=(0.05, 0.40, 0.95), b=(0.02, 0.78, 0.80), mode='wave',
                  tex=('circleOutline', 'circleSoft'), dir=1),
    'Toxic': dict(a=(0.25, 0.95, 0.12), b=(0.75, 0.90, 0.10), mode='wave',
                  tex=('circleSoft', 'star'), dir=1),
    'Galaxy': dict(a=(0.40, 0.10, 0.85), b=(0.08, 0.15, 0.55), mode='wave',
                   tex=('star', 'star', 'circleSoft'), dir=1),
    'Candy': dict(a=(1.0, 0.55, 0.80), b=(0.50, 0.80, 1.0), mode='wave',
                  tex=('heart', 'circleSoft'), dir=1),
    'Gold Rush': dict(a=(1.0, 0.78, 0.12), b=(0.95, 0.45, 0.05), mode='wave',
                      tex=('star', 'circleSoft'), dir=1),
    'Frost': dict(a=(0.55, 0.85, 1.0), b=(0.85, 0.93, 1.0), mode='wave',
                  tex=('circleSoft', 'star'), dir=-1),
    'Sunset': dict(a=(1.0, 0.35, 0.25), b=(0.65, 0.20, 0.90), mode='wave',
                   tex=('circleSoft', 'star'), dir=1),
    'Matrix': dict(a=(0.05, 0.80, 0.25), b=(0.0, 0.45, 0.15), mode='wave',
                   tex=('circleSoft',), dir=-1),
    'Midnight': dict(a=(0.08, 0.10, 0.30), b=(0.22, 0.12, 0.48), mode='wave',
                     tex=('star', 'circleSoft'), dir=1),
    'Rainbow': dict(a=(1.0, 0.2, 0.2), b=(0.2, 0.2, 1.0), mode='rainbow',
                    tex=('star', 'heart', 'circleSoft'), dir=1),
}
THEME_ORDER = list(THEMES.keys())


def _get_theme(name: str) -> Dict[str, Any]:
    th = THEMES.get(name)
    if th is not None:
        return th
    a, b = THEMES['Aurora']['a'], THEMES['Aurora']['b']
    try:
        saved = babase.app.config.get('PartyWindow_Wave_Colors')
        if (isinstance(saved, (list, tuple)) and len(saved) == 2
                and all(isinstance(c, (list, tuple)) and len(c) == 3 for c in saved)):
            a = tuple(float(x) for x in saved[0])
            b = tuple(float(x) for x in saved[1])
    except Exception:
        pass
    return dict(a=a, b=b, mode='wave', tex=('star', 'circleSoft'), dir=1)


def _theme_rgb(theme: Dict[str, Any], elapsed: float, speed: float = 1.0):
    period = 4.0 / max(0.25, speed)
    if theme.get('mode') == 'rainbow':
        h = (elapsed / (period * 2.5)) % 1.0
        s, v = 0.80, 0.95
    else:
        phase = (elapsed % period) / period
        t = (1 - math.cos(phase * 2 * math.pi)) / 2
        h_a, s_a, v_a = colorsys.rgb_to_hsv(*theme['a'])
        h_b, s_b, v_b = colorsys.rgb_to_hsv(*theme['b'])
        dh = h_b - h_a
        if dh > 0.5:
            dh -= 1.0
        elif dh < -0.5:
            dh += 1.0
        h = (h_a + dh * t) % 1.0
        s = s_a + (s_b - s_a) * t
        v = v_a + (v_b - v_a) * t
    v = min(1.0, v * (0.94 + 0.06 * math.sin(elapsed * 2.3)))
    return colorsys.hsv_to_rgb(h, s, v)


def _accent(rgb, sat: float = 0.55, val: float = 0.88):
    h, s, _v = colorsys.rgb_to_hsv(*rgb)
    return colorsys.hsv_to_rgb(h, min(1.0, 0.25 + s * sat), val)


def _light(rgb, k: float = 0.5):
    h, s, _v = colorsys.rgb_to_hsv(*rgb)
    return colorsys.hsv_to_rgb(h, s * k, 1.0)


def _fmt_dur(sec: float) -> str:
    m, s = divmod(int(max(0, sec)), 60)
    h, m = divmod(m, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


def _ago(ts: float) -> str:
    if not ts:
        return ''
    d = time.time() - ts
    if d < 45:
        return 'just now'
    if d < 3600:
        return f'{int(d // 60)}m ago'
    if d < 86400:
        return f'{int(d // 3600)}h ago'
    return f'{int(d // 86400)}d ago'


class _FXLayer:

    N_PART = 14
    N_ORB = 5
    N_TWINKLE = 16
    N_RING = 3
    N_BURST = 14
    TAIL = 0.20

    def __init__(self, root: bui.Widget, width: float, height: float,
                 level: int, theme: Dict[str, Any],
                 halos: Optional[List[Any]] = None,
                 rim: Optional[List[Tuple[float, float]]] = None) -> None:
        self._w = float(width)
        self._h = float(height)
        self._level = level
        self._theme = theme
        self._n = 0
        self._rnd = random.Random()
        self._last_pulse = -9.0
        w, h = self._w, self._h
        rnd = random.Random(7)
        soft = bui.gettexture('circleSoft')
        star = bui.gettexture('star')

        def img(tex, size=(10, 10)):
            return bui.imagewidget(parent=root, position=(0, 0), size=size,
                                   texture=tex, color=(1, 1, 1), opacity=0.0)

        self._orbs: List[Dict[str, Any]] = []
        for i in range(self.N_ORB):
            self._orbs.append(dict(
                x=rnd.uniform(0.15, 0.85) * w, y=rnd.uniform(0.2, 0.8) * h,
                r=rnd.uniform(50, 100), fx=rnd.uniform(0.12, 0.3),
                fy=rnd.uniform(0.1, 0.25), ph=rnd.uniform(0, 6.28), w=img(soft)))
        self._twk: List[Dict[str, Any]] = []
        for i in range(self.N_TWINKLE):
            self._twk.append(dict(
                x=rnd.uniform(0.06, 0.94) * w, y=rnd.uniform(0.08, 0.92) * h,
                s=rnd.uniform(5, 10), f=rnd.uniform(0.6, 1.8),
                ph=rnd.uniform(0, 6.28), op=-1.0, w=img(star)))

        self._glow = bui.imagewidget(
            parent=root, position=(w * 0.12, h - 80), size=(w * 0.76, 90),
            texture=soft, color=(1, 1, 1), opacity=0.0)
        self._shine = bui.imagewidget(
            parent=root, position=(-80, 6), size=(46, h - 12),
            texture=bui.gettexture('softRectVertical'), color=(1, 1, 1),
            opacity=0.0)
        self._tshine = bui.imagewidget(
            parent=root, position=(-80, h - 62), size=(30, 46),
            texture=bui.gettexture('softRectVertical'), color=(1, 1, 1),
            opacity=0.0)
        self._tshine_on = False

        self._halos: List[Dict[str, Any]] = []
        for cx, cy, sz in (halos or []):
            self._halos.append(dict(x=cx, y=cy, s=sz, w=img(soft, (sz, sz))))

        self._dots: List[Dict[str, Any]] = []
        for i, (u, v) in enumerate(rim or []):
            x, y = u * w, v * h
            bloom = None
            if i % 2 == 0:
                bloom = bui.imagewidget(
                    parent=root, position=(x - 9, y - 9), size=(18, 18),
                    texture=soft, color=(1, 1, 1), opacity=0.0)
            self._dots.append(dict(x=x, y=y, op=-1.0, bloom=bloom, w=None))
        for d in self._dots:
            d['w'] = bui.imagewidget(
                parent=root, position=(d['x'] - 3, d['y'] - 3), size=(6, 6),
                texture=soft, color=(1, 1, 1), opacity=0.0)

        self._parts: List[Dict[str, Any]] = []
        for i in range(self.N_PART):
            self._parts.append(dict(
                x=rnd.uniform(0.07, 0.93) * w,
                speed=rnd.uniform(0.035, 0.10), off=rnd.random(),
                amp=rnd.uniform(4, 18), freq=rnd.uniform(0.6, 1.8),
                ph=rnd.uniform(0, 6.28), size=rnd.uniform(9, 22),
                maxop=rnd.uniform(0.35, 0.8), tex_i=i, w=img(soft, (12, 12))))

        self._shoot_w = [img(star, (14, 14)), img(soft, (10, 10)),
                         img(soft, (8, 8)), img(soft, (6, 6))]
        self._shoot: Optional[Dict[str, float]] = None
        self._next_shoot = 3.0

        self._rings = [dict(t0=None, x=0.0, y=0.0,
                            w=bui.imagewidget(
                                parent=root, position=(0, 0), size=(20, 20),
                                texture=bui.gettexture('circleOutline'),
                                color=(1, 1, 1), opacity=0.0))
                       for _ in range(self.N_RING)]
        self._bursts = [dict(t0=None, x=0.0, y=0.0, vx=0.0, vy=0.0,
                             col=(1, 1, 1), w=img(star if i % 2 else soft, (12, 12)))
                        for i in range(self.N_BURST)]
        self.set_theme(theme)
        self.set_level(level)

    def set_halo(self, i: int, x: float, y: float) -> None:
        if 0 <= i < len(self._halos):
            self._halos[i]['x'] = x
            self._halos[i]['y'] = y

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = theme
        texs = theme.get('tex') or ('circleSoft',)
        for p in self._parts:
            try:
                bui.imagewidget(edit=p['w'],
                                texture=bui.gettexture(texs[p['tex_i'] % len(texs)]))
            except Exception:
                pass

    def _hi_widgets(self):
        wl = [o['w'] for o in self._orbs] + [t['w'] for t in self._twk]
        wl += [hh['w'] for hh in self._halos] + list(self._shoot_w)
        wl += [d['bloom'] for d in self._dots if d['bloom'] is not None]
        wl.append(self._tshine)
        return wl

    def set_level(self, level: int) -> None:
        self._level = level
        hide = []
        if level <= 0:
            hide += self._hi_widgets() + [self._glow, self._shine]
            hide += [p['w'] for p in self._parts] + [d['w'] for d in self._dots]
            hide += [r['w'] for r in self._rings] + [b['w'] for b in self._bursts]
            self._shoot = None
            for r in self._rings:
                r['t0'] = None
            for b in self._bursts:
                b['t0'] = None
        else:
            if level < 2:
                hide += self._hi_widgets()
                self._shoot = None
                self._tshine_on = False
                for b in self._bursts:
                    b['t0'] = None
                hide += [b['w'] for b in self._bursts]
            hide += [p['w'] for p in self._parts[self._active_count():]]
        for d in self._dots:
            d['op'] = -1.0
        for t in self._twk:
            t['op'] = -1.0
        for wd in hide:
            try:
                bui.imagewidget(edit=wd, opacity=0.0)
            except Exception:
                pass

    def _active_count(self) -> int:
        return 0 if self._level <= 0 else (6 if self._level == 1 else self.N_PART)

    def pulse(self, x: Optional[float] = None, y: Optional[float] = None) -> None:
        if self._level <= 0:
            return
        now = time.time() - _FX_T0
        if now - self._last_pulse < 0.35:
            return
        self._last_pulse = now
        ring = min(self._rings, key=lambda r: -1.0 if r['t0'] is None else r['t0'])
        ring.update(t0=now, x=self._w / 2 if x is None else x,
                    y=self._h / 2 if y is None else y)

    def burst(self, x: Optional[float] = None, y: Optional[float] = None) -> None:
        if self._level < 2:
            return
        now = time.time() - _FX_T0
        cx = self._w / 2 if x is None else x
        cy = self._h * 0.6 if y is None else y
        rnd = self._rnd
        for b in self._bursts:
            a = rnd.uniform(0, 6.283)
            sp = rnd.uniform(70, 200)
            b.update(t0=now, x=cx, y=cy, vx=math.cos(a) * sp, vy=math.sin(a) * sp,
                     col=colorsys.hsv_to_rgb(rnd.random(), 0.55, 1.0))

    def tick(self, elapsed: float, rgb, speed: float) -> None:
        if self._level <= 0:
            return
        self._n += 1
        n = self._n
        w, h = self._w, self._h
        hi = self._level >= 2
        light = _light(rgb, 0.45)
        pulse = (1 + math.sin(elapsed * 1.6 * speed)) / 2
        ih = colorsys.rgb_to_hsv(*light)[0]

        bui.imagewidget(edit=self._glow, color=light, opacity=0.12 + 0.22 * pulse)
        sx = ((elapsed * 0.13 * speed) % 1.6 - 0.3) * w
        bui.imagewidget(edit=self._shine, position=(sx, 6), opacity=0.07)

        if n % (2 if hi else 3) == 0:
            cnt = len(self._dots)
            base = 0.30 + 0.10 * pulse
            h1 = (elapsed * 0.10 * speed) % 1.0
            h2 = (h1 + 0.5) % 1.0
            recolor = (n % 12 == 0)
            for i, d in enumerate(self._dots):
                t = i / cnt
                k = 0.0
                for head in (h1, h2):
                    dist = (head - t) % 1.0
                    if dist < self.TAIL:
                        k = max(k, (1.0 - dist / self.TAIL) ** 1.6)
                op = base + (0.98 - base) * k
                if k > 0.0 or abs(op - d['op']) > 0.02 or recolor:
                    sz = 6.0 + 5.0 * k
                    col = tuple(c + (1.0 - c) * 0.75 * k for c in light)
                    bui.imagewidget(
                        edit=d['w'], position=(d['x'] - sz / 2, d['y'] - sz / 2),
                        size=(sz, sz), color=col, opacity=op)
                    if hi and d['bloom'] is not None:
                        bs_ = 16.0 + 16.0 * k
                        bui.imagewidget(
                            edit=d['bloom'],
                            position=(d['x'] - bs_ / 2, d['y'] - bs_ / 2),
                            size=(bs_, bs_), color=light,
                            opacity=0.05 + 0.30 * k)
                    d['op'] = op

        direction = self._theme.get('dir', 1)
        span = h - 2 * 17 - 20
        for p in self._parts[:self._active_count()]:
            prog = (p['off'] + elapsed * p['speed'] * speed) % 1.0
            if direction < 0:
                prog = 1.0 - prog
            sz = p['size'] * (0.75 + 0.25 * math.sin(elapsed * 2 + p['ph']))
            x = p['x'] + math.sin(elapsed * p['freq'] + p['ph']) * p['amp']
            y = 17 + 10 + prog * span
            op = math.sin(math.pi * min(1.0, max(0.0, prog))) * p['maxop']
            bui.imagewidget(edit=p['w'], position=(x - sz / 2, y - sz / 2),
                            size=(sz, sz), opacity=op, color=light)

        for r in self._rings:
            if r['t0'] is None:
                continue
            age = elapsed - r['t0']
            if age >= 1.2:
                r['t0'] = None
                bui.imagewidget(edit=r['w'], opacity=0.0)
                continue
            f = age / 1.2
            sz = 30 + f * max(w, h) * 0.95
            bui.imagewidget(edit=r['w'], position=(r['x'] - sz / 2, r['y'] - sz / 2),
                            size=(sz, sz), color=light, opacity=0.65 * (1 - f) ** 1.5)

        if not hi:
            return

        if n % 2 == 0:
            for i, o in enumerate(self._orbs):
                x = o['x'] + math.sin(elapsed * o['fx'] + o['ph']) * 45
                y = o['y'] + math.cos(elapsed * o['fy'] + o['ph']) * 30
                sz = o['r'] * (1 + 0.08 * math.sin(elapsed * 0.9 + o['ph']))
                hh, ss, _vv = colorsys.rgb_to_hsv(*light)
                col = colorsys.hsv_to_rgb((hh + 0.07 * i) % 1.0, min(1.0, ss + 0.3), 1.0)
                bui.imagewidget(
                    edit=o['w'], position=(x - sz / 2, y - sz / 2), size=(sz, sz),
                    color=col,
                    opacity=0.05 + 0.05 * (1 + math.sin(elapsed * 0.6 + o['ph'])) / 2)
            for t in self._twk:
                k = max(0.0, math.sin(elapsed * t['f'] + t['ph'])) ** 3
                op = 0.05 + 0.75 * k
                if abs(op - t['op']) > 0.04:
                    sz = t['s'] * (0.7 + 0.5 * k)
                    bui.imagewidget(
                        edit=t['w'], position=(t['x'] - sz / 2, t['y'] - sz / 2),
                        size=(sz, sz), color=light, opacity=op)
                    t['op'] = op

        for i, hl in enumerate(self._halos):
            ph = math.sin(elapsed * 2.2 * speed + i * 1.3)
            sz = hl['s'] * (1 + 0.10 * ph)
            bui.imagewidget(
                edit=hl['w'], position=(hl['x'] - sz / 2, hl['y'] - sz / 2),
                size=(sz, sz), color=light, opacity=0.10 + 0.14 * (1 + ph) / 2)

        cyc = ((elapsed * speed) % 7.0) / 7.0
        if cyc < 0.22:
            f = cyc / 0.22
            bui.imagewidget(edit=self._tshine, position=(w * 0.2 + f * w * 0.6, h - 62),
                            color=(1, 1, 1), opacity=0.30 * math.sin(math.pi * f))
            self._tshine_on = True
        elif self._tshine_on:
            bui.imagewidget(edit=self._tshine, opacity=0.0)
            self._tshine_on = False

        sh = self._shoot
        if sh is None:
            if elapsed >= self._next_shoot:
                rn = self._rnd
                self._shoot = dict(t0=elapsed, x=rn.uniform(0.08, 0.5) * w,
                                   y=rn.uniform(0.7, 0.95) * h,
                                   vx=rn.uniform(260, 340), vy=-rn.uniform(120, 190))
        else:
            age = elapsed - sh['t0']
            if age > 1.0:
                for wd in self._shoot_w:
                    bui.imagewidget(edit=wd, opacity=0.0)
                self._shoot = None
                self._next_shoot = elapsed + self._rnd.uniform(5.0, 10.0)
            else:
                for j, wd in enumerate(self._shoot_w):
                    a = age - 0.05 * j
                    if a < 0:
                        continue
                    x = sh['x'] + sh['vx'] * a
                    y = sh['y'] + sh['vy'] * a
                    sz = (14, 10, 8, 6)[j]
                    bui.imagewidget(
                        edit=wd, position=(x - sz / 2, y - sz / 2), color=light,
                        opacity=(1 - age) * (0.95, 0.55, 0.35, 0.2)[j])

        for b in self._bursts:
            if b['t0'] is None:
                continue
            age = elapsed - b['t0']
            if age >= 1.1:
                b['t0'] = None
                bui.imagewidget(edit=b['w'], opacity=0.0)
                continue
            x = b['x'] + b['vx'] * age
            y = b['y'] + b['vy'] * age - 70.0 * age * age
            sz = 16 * (1 - 0.4 * age / 1.1)
            bui.imagewidget(edit=b['w'], position=(x - sz / 2, y - sz / 2),
                            size=(sz, sz), color=b['col'],
                            opacity=0.9 * (1 - age / 1.1) ** 1.2)


def _srv_key(addr, port) -> str:
    return f'{str(addr).strip()}@{int(port)}'


def _hist() -> Dict[str, Any]:
    cfg = babase.app.config
    h = cfg.get(_CFG_HISTORY)
    if not isinstance(h, dict):
        h = {}
        cfg[_CFG_HISTORY] = h
    return h


def history_record(addr, port, name: Optional[str] = None,
                   joined: bool = True) -> Optional[Dict[str, Any]]:
    try:
        addr = str(addr).strip()
        port = int(port)
        if not addr:
            return None
        h = _hist()
        key = _srv_key(addr, port)
        now = time.time()
        e = h.get(key)
        if not isinstance(e, dict):
            e = dict(addr=addr, port=port, name=(name or addr),
                     first=now, last=now, count=0)
            h[key] = e
        if joined:
            e['count'] = int(e.get('count', 0)) + 1
            e['last'] = now
        if name and name != e.get('name'):
            e['name'] = name
        babase.app.config.commit()
        return e
    except Exception:
        _print_exception('history_record failed')
        return None


def _saved_servers() -> Dict[str, Any]:
    cfg = babase.app.config
    s = cfg.get('Saved Servers')
    if not isinstance(s, dict):
        s = {}
        cfg['Saved Servers'] = s
    return s


def _find_favorite(addr, port) -> Optional[str]:
    addr = str(addr).strip()
    for k, v in _saved_servers().items():
        try:
            if (isinstance(v, dict) and str(v.get('addr', '')).strip() == addr
                    and int(v.get('port', -1)) == int(port)):
                return k
        except Exception:
            continue
    return None


def favorites_save(addr, port, name: str):
    addr = str(addr).strip()
    port = int(port)
    name = (name or '').strip() or addr
    saved = _saved_servers()
    k = _find_favorite(addr, port)
    if k is not None:
        old = str(saved[k].get('name', ''))
        if name != old:
            saved[k]['name'] = name
            babase.app.config.commit()
            return 'renamed', old
        return 'exists', old
    saved[_srv_key(addr, port)] = {'addr': addr, 'port': port, 'name': name}
    babase.app.config.commit()
    return 'added', ''


_PING_CACHE: Dict[str, Dict[str, Any]] = {}
_PING_SEM = threading.BoundedSemaphore(6)


def _ping_once(addr: str, port: int, tries: int = 3,
               timeout: float = 1.0) -> Optional[float]:
    sock = None
    try:
        infos = socket.getaddrinfo(addr, int(port), 0, socket.SOCK_DGRAM)
        fam, _typ, _proto, _cn, sockaddr = infos[0]
        sock = socket.socket(fam, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        sock.connect(sockaddr)
        for _i in range(tries):
            t0 = time.time()
            sock.send(b'\x0b')
            try:
                res = sock.recv(10)
            except Exception:
                res = None
            if res == b'\x0c':
                return (time.time() - t0) * 1000.0
    except Exception:
        pass
    finally:
        try:
            if sock is not None:
                sock.close()
        except Exception:
            pass
    return None


def _ping_worker(addr: str, port: int, key: str) -> None:
    with _PING_SEM:
        ms = _ping_once(addr, port)
    _PING_CACHE[key] = dict(ms=ms, t=time.time(), busy=False)


def _ping_async(addr, port, force: bool = False) -> None:
    try:
        key = _srv_key(addr, port)
        cur = _PING_CACHE.get(key)
        if cur is not None and (cur.get('busy') or
                                (not force and time.time() - cur.get('t', 0) < 20)):
            return
        _PING_CACHE[key] = dict(ms=None, t=time.time(), busy=True)
        threading.Thread(target=_ping_worker, args=(str(addr), int(port), key),
                         daemon=True).start()
    except Exception:
        pass


def _ping_text(key: str):
    c = _PING_CACHE.get(key)
    if c is None:
        return '', None
    if c.get('busy'):
        return '...', None
    if c.get('ms') is None:
        return 'timeout', (1.0, 0.35, 0.35)
    return f"{int(c['ms'])} ms", _get_ping_color(c['ms'])


def _is_ip_literal(s: str) -> bool:
    for fam in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(fam, s)
            return True
        except Exception:
            pass
    return False


def _hsv(h: float, s: float, v: float):
    return colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)),
                               max(0.0, min(1.0, v)))


def _rgb_to_hsv(r, g, b):
    return colorsys.rgb_to_hsv(
        max(0.0, min(1.0, r)), max(0.0, min(1.0, g)), max(0.0, min(1.0, b)))


def _palette(rgb) -> Dict[str, Any]:
    h, s, _v = colorsys.rgb_to_hsv(*rgb)
    s = min(1.0, 0.15 + s * 0.8)
    return dict(
        body=_hsv(h, s * 0.9, 0.13), card=_hsv(h, s * 0.8, 0.21),
        head=_hsv(h, s * 0.8, 0.29), field=_hsv(h, s * 0.8, 0.10),
        edge=_hsv(h, s * 0.65, 0.72), edge_dim=_hsv(h, s * 0.65, 0.46),
        accent=_accent(rgb), light=_light(rgb, 0.45), text=_light(rgb, 0.16))


def _kind_colors(pal: Dict[str, Any]) -> Dict[str, Any]:
    return {'body': (pal['body'], pal['edge']),
            'card': (pal['card'], pal['edge_dim']),
            'head': (pal['head'], pal['edge']),
            'field': (pal['field'], pal['edge_dim'])}


class _RRect:

    def __init__(self, parent: bui.Widget, x: float, y: float, w: float,
                 h: float, r: float, color=(1, 1, 1)) -> None:
        self.parent = parent
        self.w = w
        self.h = h
        self.r = max(1.0, min(r, w / 2.0, h / 2.0))
        self.color = color
        self.parts: List[bui.Widget] = []
        self.setpos(x, y)

    def setpos(self, x: float, y: float) -> None:
        self.delete()
        r, w, h = self.r, self.w, self.h
        white = bui.gettexture('white')
        disc = bui.gettexture('circle')

        def add(px, py, pw, ph, tex):
            self.parts.append(bui.imagewidget(
                parent=self.parent, position=(px, py), size=(pw, ph),
                texture=tex, color=self.color, opacity=1.0))

        add(x + r, y, w - 2 * r, h, white)
        add(x, y + r, r, h - 2 * r, white)
        add(x + w - r, y + r, r, h - 2 * r, white)
        tile = 2 * r / 0.97
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            add(cx - tile / 2, cy - tile / 2, tile, tile, disc)

    def delete(self) -> None:
        for p in self.parts:
            if p.exists():
                p.delete()
        self.parts = []

    def recolor(self, rgb) -> None:
        self.color = rgb
        for p in self.parts:
            bui.imagewidget(edit=p, color=rgb)


class _Card:

    def __init__(self, parent, x, y, w, h, r, bw: float = 1.6) -> None:
        self.bw = bw
        self.edge = _RRect(parent, x, y, w, h, r)
        self.fill = _RRect(parent, x + bw, y + bw, w - 2 * bw, h - 2 * bw,
                           max(1.0, r - bw))

    def setpos(self, x: float, y: float) -> None:
        bw = self.bw
        self.edge.setpos(x, y)
        self.fill.setpos(x + bw, y + bw)

    def delete(self) -> None:
        self.edge.delete()
        self.fill.delete()

    def recolor(self, edge, fill) -> None:
        self.edge.recolor(edge)
        self.fill.recolor(fill)


class _SectionDropdown(Dropdown):

    FOOT_PAD = 2.0

    def build_flyout(self) -> None:
        self.total_menu_h = self.item_h * len(self.choices) + self.FOOT_PAD
        super().build_flyout()
        pal = _palette(_UI_COLOR[0])
        self.dividers: List[bui.Widget] = []
        for i in range(len(self.choices) - 1):
            item_y = self.total_menu_h - (i + 1) * self.item_h
            self.dividers.append(bui.imagewidget(
                parent=self.flyout, texture=bui.gettexture('white'),
                size=(self.size[0], 0.8),
                position=(0, item_y), color=pal['edge_dim']))
        self.bottom_edge = bui.imagewidget(
            parent=self.flyout, texture=bui.gettexture('white'),
            size=(self.size[0], self.border_thick), position=(0, 0),
            color=pal['edge_dim'], opacity=0.0)

    def anim_apply(self) -> None:
        super().anim_apply()
        try:
            for wdg in ([getattr(self, 'bottom_edge', None)] +
                        getattr(self, 'dividers', [])):
                if wdg is not None and wdg.exists():
                    bui.imagewidget(edit=wdg, opacity=self.anim_t)
        except Exception:
            pass

    def apply_theme(self, pal: Dict[str, Any]) -> None:
        self.color = pal['card']
        self.textcolor = pal['text']
        self.accent_color = pal['accent']
        self.border_col = pal['edge_dim']
        try:
            bui.imagewidget(edit=self.header_bg, color=pal['card'])
            bui.textwidget(edit=self.header_label, color=pal['text'])
            bui.textwidget(edit=self.header_arrow, color=pal['light'])
            bui.imagewidget(edit=self.header_accent_line, opacity=0.0)
            for wdg in ([getattr(self, 'bottom_edge', None)] +
                        getattr(self, 'dividers', [])):
                if wdg is not None and wdg.exists():
                    bui.imagewidget(edit=wdg, color=pal['edge_dim'])
        except Exception:
            pass
        if not (self.flyout and self.flyout.exists()):
            return
        try:
            bui.imagewidget(edit=self.menu_bg, color=pal['card'])
            bui.imagewidget(edit=self.menu_border, color=pal['edge_dim'])
            for bar in self.item_bars:
                if bar.exists():
                    bui.imagewidget(edit=bar, color=pal['accent'])
            if self.anim_t >= 0.99:
                for txt in self.item_texts:
                    if txt.exists():
                        bui.textwidget(edit=txt, color=pal['text'])
        except Exception:
            pass


def _rounded_rim(w: float, h: float, radius: float, inset: float,
                 spacing: float = 18.0) -> List[Tuple[float, float]]:
    rr = max(2.0, radius - inset)
    x0, x1, y0, y1 = inset, w - inset, inset, h - inset
    lh = (x1 - x0) - 2 * rr
    lv = (y1 - y0) - 2 * rr
    arc = math.pi * rr / 2
    total = 2 * lh + 2 * lv + 4 * arc
    n = max(24, int(round(total / spacing)))
    pts = []
    for k in range(n):
        d = total * k / n
        if d < lh:
            p = (x0 + rr + d, y0)
        else:
            d -= lh
            if d < arc:
                a = -math.pi / 2 + d / rr
                p = (x1 - rr + rr * math.cos(a), y0 + rr + rr * math.sin(a))
            else:
                d -= arc
                if d < lv:
                    p = (x1, y0 + rr + d)
                else:
                    d -= lv
                    if d < arc:
                        a = d / rr
                        p = (x1 - rr + rr * math.cos(a), y1 - rr + rr * math.sin(a))
                    else:
                        d -= arc
                        if d < lh:
                            p = (x1 - rr - d, y1)
                        else:
                            d -= lh
                            if d < arc:
                                a = math.pi / 2 + d / rr
                                p = (x0 + rr + rr * math.cos(a),
                                     y1 - rr + rr * math.sin(a))
                            else:
                                d -= arc
                                if d < lv:
                                    p = (x0, y1 - rr - d)
                                else:
                                    d -= lv
                                    a = math.pi + d / rr
                                    p = (x0 + rr + rr * math.cos(a),
                                         y0 + rr + rr * math.sin(a))
        pts.append((p[0] / w, p[1] / h))
    return pts


class _Skin:

    def __init__(self, root: bui.Widget, w: float, h: float,
                 theme: Dict[str, Any], level: int,
                 cards: List[Tuple[float, float, float, float, float, str]],
                 halos: Optional[List[Any]] = None,
                 radius: float = 18.0) -> None:
        self._items: List[Tuple[_Card, str]] = []
        self._items.append((_Card(root, 0, 0, w, h, radius, bw=2.0), 'body'))
        for x, y, cw, ch, r, kind in cards:
            self._items.append((_Card(root, x, y, cw, ch, r), kind))
        self.fx = _FXLayer(root, w, h, level, theme, halos,
                           rim=_rounded_rim(w, h, radius, 5.0))
        self.pal: Dict[str, Any] = _palette(theme['a'])
        self.recolor(theme['a'])

    def recolor(self, rgb) -> None:
        pal = _palette(rgb)
        self.pal = pal
        kinds = _kind_colors(pal)
        for card, kind in self._items:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)


_CFG_RECONNECT = 'BetterParty_Reconnect'
_CFG_ALERTS = 'BetterParty_Alerts'


class _Live:

    def __init__(self) -> None:
        self.connected = False
        self.session_start: Optional[float] = None
        self.addr = ''
        self.port = 0
        self.name = ''
        self.target: Optional[Tuple[str, int]] = None
        self.ping_ms: Optional[float] = None
        self.ping_hist: deque = deque(maxlen=24)
        self.user_left = False
        self.reconnect_at: Optional[float] = None
        self.reconnect_tries = 0


_L = _Live()
_tracker_timer: Any = None
_orig_disconnect: Any = None


def _tracker_tick() -> None:
    try:
        info = bs.get_connection_to_host_info_2()
    except Exception:
        info = None
    now = time.time()
    cfg = babase.app.config
    try:
        if info is not None:
            addr = (getattr(info, 'address', '') or '')
            port = int(getattr(info, 'port', 0) or 0)
            name = (getattr(info, 'name', '') or '').strip()
            if not _L.connected:
                _L.connected = True
                _L.session_start = now
                _L.user_left = False
                _L.reconnect_at = None
                _L.reconnect_tries = 0
                _L.ping_hist.clear()
                if addr and port:
                    history_record(addr, port, name or None, joined=True)
            _L.addr, _L.port, _L.name = addr, port, name
            if addr and port:
                _L.target = (addr, port)
                e = _hist().get(_srv_key(addr, port))
                if name and isinstance(e, dict) and e.get('name') != name:
                    e['name'] = name
                    cfg.commit()
            return
        if _L.connected:
            _L.connected = False
            _L.session_start = None
            _L.ping_ms = None
            if cfg.get(_CFG_RECONNECT, False) and not _L.user_left and _L.target:
                _L.reconnect_tries = 0
                _L.reconnect_at = now + 5.0
                bui.screenmessage('Disconnected. Auto-reconnect in 5 s '
                                  '(turn it off in the ... menu)',
                                  color=(1, 0.8, 0.3))
            _L.user_left = False
        if _L.reconnect_at is not None and now >= _L.reconnect_at:
            if not cfg.get(_CFG_RECONNECT, False) or _L.target is None:
                _L.reconnect_at = None
                return
            _L.reconnect_tries += 1
            if _L.reconnect_tries > 3:
                _L.reconnect_at = None
                bui.screenmessage('Auto-reconnect gave up', color=(1, 0.4, 0.4))
                return
            bui.screenmessage(f'Reconnecting ({_L.reconnect_tries}/3) ...',
                              color=(0.5, 1, 0.7))
            _L.reconnect_at = now + 10.0
            join_server(_L.target[0], _L.target[1])
    except Exception:
        _print_exception('tracker tick failed')


def _ping_monitor() -> None:
    while True:
        try:
            t = _L.target
            if t is not None and _L.connected:
                ms = _ping_once(t[0], t[1], tries=2, timeout=0.8)
                _L.ping_ms = ms
                _L.ping_hist.append(ms if ms is not None else 999.0)
            time.sleep(1.2)
        except Exception:
            time.sleep(2.0)


def _migrate_history() -> None:
    cfg = babase.app.config
    try:
        if _CFG_HISTORY in cfg:
            return
        for key in list(cfg.keys()):
            val = cfg.get(key)
            if (key != _CFG_HISTORY and str(key).endswith('_ServerHistory')
                    and isinstance(val, dict) and val
                    and all(isinstance(e, dict) and 'addr' in e and 'port' in e
                            for e in val.values())):
                cfg[_CFG_HISTORY] = val
                cfg.commit()
                return
    except Exception:
        pass


def _install_hooks() -> None:
    global _orig_disconnect, _tracker_timer
    if _orig_disconnect is None:
        _orig_disconnect = bs.disconnect_from_host

        def _wrapped(*args, **kwargs):
            _L.user_left = True
            _L.reconnect_at = None
            return _orig_disconnect(*args, **kwargs)
        bs.disconnect_from_host = _wrapped
        threading.Thread(target=_ping_monitor, daemon=True).start()
    _tracker_timer = babase.AppTimer(1.0, _tracker_tick, repeat=True)


def join_server(addr, port) -> None:
    addr = str(addr).strip()
    port = int(port)

    def _go(ip: str) -> None:
        try:
            if bs.get_connection_to_host_info_2() is not None:
                _L.user_left = True
                bs.disconnect_from_host()
        except Exception:
            pass
        bs.connect_to_party(ip, port=port)

    if _is_ip_literal(addr):
        _go(addr)
        return

    def _work() -> None:
        try:
            res = socket.getaddrinfo(addr, port, 0, socket.SOCK_DGRAM)[0][4][0]
        except Exception:
            res = None

        def _done() -> None:
            if res is None:
                bui.screenmessage(
                    babase.Lstr(resource='internal.unableToResolveHostText'),
                    color=(1, 0, 0))
                bui.getsound('error').play()
            else:
                _go(res)
        bui.pushcall(_done, from_other_thread=True)
    threading.Thread(target=_work, daemon=True).start()


_UI_COLOR: List[Any] = [(0.16, 0.38, 0.92)]


def _row_left(sx: float, sc: float, pad: float = 5.0) -> float:
    return -(sx * (1.0 - sc) / 2.0 + 9.0 - pad)


def _command_sections() -> List[str]:
    data = _load_commands_data()
    found = {c.get('section', 'ServerManager.section.custom')
             for c in data['commands']}
    order = [s for s in data['section_order'] if s in found]
    order += sorted(found - set(order))
    return order or ['ServerManager.section.custom']


def _dim(color, k: float = 0.5):
    return tuple(c * k for c in color[:3])


_CHAT_LEFT = _row_left(900.0, 0.6)


class _PlayerCard:

    def __init__(self, party: 'ServerManagerWindow', ent: Dict[str, Any],
                 is_host: bool, anchor) -> None:
        self._party_ref = weakref.ref(party)
        self._last_col = party._color
        acc = str(ent.get('display_string') or '').strip()
        cid = ent.get('client_id')
        profs: List[str] = []
        for pl in (ent.get('players') or [])[:3]:
            nm = str(pl.get('name_full') or pl.get('name') or '').strip()
            if nm and nm not in profs:
                profs.append(nm)
        rows: List[Tuple[str, str]] = []
        if acc:
            rows.append(('ACCOUNT NAME', acc))
        rows += [('PROFILE NAME', p) for p in profs]
        if cid is not None:
            rows.append(('CLIENT ID', str(cid)))
        title = profs[0] if profs else (acc or 'Player')
        W = 380
        H = 70 + len(rows) * 42 + 58
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 62, W - 24, 50, 12), 'head')]
        ys, y = [], H - 62 - 8 - 38
        for _r in rows:
            self._cards.append((_Card(root, 12, y, W - 24, 38, 10), 'card'))
            ys.append(y)
            y -= 42
        pal = _palette(party._color)
        self._paint(pal)

        self._btns: List[bui.Widget] = []
        close = bui.buttonwidget(
            parent=root, position=(18, H - 56), size=(38, 38),
            label=special_char(bui.SpecialChar.CLOSE), button_type='square',
            autoselect=True, color=pal['accent'], textcolor=pal['text'], on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)
        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=bui.Lstr(value=title), maxwidth=W - 130,
            h_align='center', v_align='center', color=pal['text'])
        sub = 'host' if is_host else (f'client {cid}' if cid is not None else '')
        bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 49), size=(0, 0),
            scale=0.45, text=f'tap Add to put a name in your message box   '
            f'{("(" + sub + ")") if sub else ""}', maxwidth=W - 130,
            h_align='center', v_align='center', color=(0.85, 0.93, 1.0))
        self._labels: List[bui.Widget] = []
        for (label, val), yy in zip(rows, ys):
            self._labels.append(bui.textwidget(
                parent=root, position=(22, yy + 29), size=(0, 0), scale=0.42,
                text=label, h_align='left', v_align='center',
                color=pal['light']))
            bui.textwidget(
                parent=root, position=(22, yy + 13), size=(0, 0), scale=0.8,
                text=bui.Lstr(value=val), h_align='left', v_align='center',
                maxwidth=200, color=(1, 1, 1))
            add = bui.buttonwidget(
                parent=root, position=(W - 12 - 8 - 58 * 2 - 6, yy + 4),
                size=(56, 30), label='Add', button_type='square',
                autoselect=True, color=pal['accent'], textcolor=pal['text'], text_scale=0.9,
                on_activate_call=bui.CallStrict(self._add, val))
            cp = bui.buttonwidget(
                parent=root, position=(W - 12 - 8 - 58, yy + 4),
                size=(56, 30), label='Copy', button_type='square',
                autoselect=True, color=pal['accent'], textcolor=pal['text'], text_scale=0.9,
                on_activate_call=bui.CallStrict(self._copy, val))
            self._btns += [add, cp]
        self._actions = bui.buttonwidget(
            parent=root, position=(20, 10), size=(160, 38),
            label='Kick / admin ...', button_type='square', autoselect=True,
            color=pal['accent'], textcolor=pal['text'], text_scale=0.9,
            on_activate_call=bui.CallStrict(
                self._open_actions, cid, is_host, title))
        done = bui.buttonwidget(
            parent=root, position=(W - 180, 10), size=(160, 38),
            label='Close', button_type='square', autoselect=True,
            color=pal['accent'], textcolor=pal['text'], text_scale=0.9, on_activate_call=self.close)
        self._btns += [self._actions, done]
        self._timer: Any = bui.AppTimer(
            0.25, bui.WeakCallStrict(self._tick), repeat=True)

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _tick(self) -> None:
        try:
            if not self._root.exists():
                self._timer = None
                return
            party = self._party_ref()
            if party is not None:
                self._last_col = party._color
            pal = _palette(self._last_col)
            self._paint(pal)
            for b in self._btns:
                bui.buttonwidget(edit=b, color=pal['accent'], textcolor=pal['text'])
            bui.textwidget(edit=self._title, color=pal['text'])
            for lb in self._labels:
                bui.textwidget(edit=lb, color=pal['light'])
        except Exception:
            pass

    def _open_actions(self, cid, is_host: bool, name: str) -> None:
        party = self._party_ref()
        if party is not None:
            party._on_member_press(cid, is_host, self._actions, name)

    def _add(self, value: str) -> None:
        try:
            party = self._party_ref()
            if party is not None:
                party._append_to_field(value)
                party._fx.pulse()
        except Exception:
            pass
        bui.getsound('gunCocking').play()
        bui.screenmessage(f'Added to message: {value}', color=(0, 1, 0))
        self.close()

    def _copy(self, value: str) -> None:
        if bui.clipboard_is_supported():
            bui.clipboard_set_text(value)
            bui.screenmessage(babase.Lstr(resource='copyConfirmText'),
                              color=(0, 1, 0))

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _CommandEditPopup:

    W = 430
    H = 285

    def __init__(self, party: 'ServerManagerWindow', index: int,
                 cmd: Dict[str, Any]) -> None:
        self._party_ref = weakref.ref(party)
        self._index = index
        self._last_col = party._color
        self._key = cmd.get('key') if isinstance(cmd.get('key'), str) else None
        self._orig_name = str(cmd.get('name', ''))
        self._cmd = cmd
        self._section = cmd.get('section', 'ServerManager.section.custom')
        self._variants = _normalize_variants(cmd.get('variants', []))
        self._color_format = _normalize_color_format(
            cmd.get('color_format', 'space'))
        self._var_state: Any = None
        self._popup_kind = ''
        self._menu: Any = None
        self._variant_cards: List[Any] = []
        self._cat_dd: Any = None
        W, H = self.W, self.H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 84, W - 24, 72, 12), 'head')]
        self._btns: List[bui.Widget] = []
        self._fixed_btns: List[bui.Widget] = []
        self._fields: List[bui.Widget] = []
        self._texts: List[Tuple[bui.Widget, str]] = []
        self._hints: List[Tuple[bui.Widget, bui.Widget, str]] = []
        self._variant_btns: List[bui.Widget] = []
        pal = _palette(self._last_col)
        self._paint(pal)

        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=get_lang_text('ServerManager.editCommand'),
            maxwidth=W - 130, h_align='center', v_align='center',
            color=pal['text'])
        self._texts.append((self._title, 'text'))
        self._sub = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 58), size=(0, 0),
            scale=0.45,
            text='\n'.join(wrap_text(get_lang_text('ServerManager.editHint'), 60)),
            maxwidth=W - 70, max_height=40, h_align='center',
            v_align='center', color=pal['light'])
        self._texts.append((self._sub, 'light'))
        self._close_card = _Card(root, 18, H - 54, 38, 38, 8)
        self._cards.append((self._close_card, 'head'))
        close = bui.buttonwidget(
            parent=root, position=(18, H - 54), size=(38, 38),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)

        x0 = 16
        pad = 6
        cw = W - 2 * x0
        cur = H - 98

        def take(hh: float, gap: float = 4.0) -> float:
            nonlocal cur
            cur -= hh
            y = cur
            cur -= gap
            return y

        sections = _command_sections()
        if self._section not in sections:
            sections.append(self._section)
        self._cat_dd = _SectionDropdown(
            parent=root, choices=self._dd_choices(sections),
            selected_index=sections.index(self._section),
            position=(x0, take(30)), size=(cw, 30),
            color=pal['card'], textcolor=pal['text'],
            accent_color=pal['accent'],
            on_value_change=self._pick_category)
        self._cat_dd.apply_theme(pal)
        self._section_list = sections

        self._name_field = self._field(
            x0, take(30), cw, get_lang_text('ServerManager.commandName'), 50,
            cmd.get('name', ''))
        tpl_w = cw - 42
        y_tpl = take(30)
        self._template_field = self._field(
            x0, y_tpl, tpl_w, get_lang_text('ServerManager.commandCommand'),
            100, cmd.get('template', ''))
        self._ph_btn = bui.buttonwidget(
            parent=root, position=(x0 + cw - 34, y_tpl), size=(32, 30),
            label='', texture=bui.gettexture('ouyaYButton'),
            color=(1, 1, 1), autoselect=True,
            on_activate_call=self._show_placeholder)
        self._fixed_btns.append(self._ph_btn)

        self._slot_x = x0
        self._slot_y = take(30)
        self._refresh_slots()

        bw = (cw - 16) / 3
        self._button(get_lang_text('Replay.save'), x0, 12, bw, 30, self._save)
        self._button(get_lang_text('ServerManager.deleteCommand'),
                     x0 + bw + 8, 12, bw, 30, self._delete, danger=True)
        self._button(get_lang_text('Replay.cancel'), x0 + 2 * (bw + 8), 12,
                     bw, 30, self.close)
        self._timer: Any = bui.AppTimer(
            0.25, bui.WeakCallStrict(self._tick), repeat=True)

    def _dd_choices(self, sections: List[str]) -> List[str]:
        return ([self._section_label(s) for s in sections] +
                [get_lang_text('ServerManager.newCategory')])

    @staticmethod
    def _section_label(section: str) -> str:
        return (get_lang_text(section)
                if section.startswith('ServerManager.section.') else section)

    def _field(self, x: float, y: float, w: float, hint: str,
               max_chars: int, text: str) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['field']
        card = _Card(self._root, x, y, w, 30, 8)
        card.recolor(edge, fill)
        self._cards.append((card, 'field'))
        field = bui.textwidget(
            parent=self._root, position=(x + 8, y), size=(w - 8, 30),
            editable=True, text=text, maxwidth=w - 44, max_chars=max_chars,
            h_align='left', v_align='center', autoselect=True,
            shadow=0.3, flatness=1.0, color=(1, 1, 1), description=hint)
        self._fields.append(field)
        hint_w = bui.textwidget(
            parent=self._root, position=(x + 12, y + 15), size=(0, 0),
            text=hint, scale=0.7, color=(0.8, 0.9, 1.0, 0.55),
            h_align='left', v_align='center')
        self._texts.append((hint_w, 'light'))
        self._hints.append((hint_w, field, hint))
        return field

    def _button(self, label: str, x: float, y: float, w: float, h: float,
                callback,
                extra_cards: Optional[List[Any]] = None,
                danger: bool = False) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['head']
        if danger:
            fill, edge = (0.42, 0.07, 0.07), (0.75, 0.18, 0.18)
        card = _Card(self._root, x, y, w, h, 10)
        card.recolor(edge, fill)
        entry = (card, 'head')
        if not danger:
            self._cards.append(entry)
        if extra_cards is not None:
            extra_cards.append(entry)
        btn = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7,
            on_activate_call=callback)
        self._btns.append(btn)
        return btn

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _tick(self) -> None:
        try:
            if not self._root.exists():
                self._timer = None
                return
            party = self._party_ref()
            if party is not None:
                self._last_col = party._color
            pal = _palette(self._last_col)
            self._paint(pal)
            for b in self._btns:
                bui.buttonwidget(edit=b, color=pal['accent'],
                                 textcolor=pal['text'])
            for t, role in self._texts:
                bui.textwidget(edit=t, color=pal[role])
            for hint, field, text in self._hints:
                if hint.exists() and field.exists():
                    has = bool(str(bui.textwidget(query=field) or ''))
                    bui.textwidget(edit=hint, text='' if has else text)
            for b in self._variant_btns:
                if b.exists():
                    bui.buttonwidget(edit=b, color=pal['accent'],
                                     textcolor=pal['text'])
            if self._cat_dd is not None and self._cat_dd.exists():
                self._cat_dd.apply_theme(pal)
            self._refresh_slots()
        except Exception:
            pass

    def _refresh_slots(self) -> None:
        template = str(bui.textwidget(query=self._template_field) or '')
        state = ('{variant}' in template, '{color}' in template)
        if state == self._var_state:
            return
        self._var_state = state
        for b in self._variant_btns:
            if b in self._btns:
                self._btns.remove(b)
            try:
                if b.exists():
                    b.delete()
            except Exception:
                pass
        self._variant_btns = []
        for entry in self._variant_cards:
            if entry in self._cards:
                self._cards.remove(entry)
            try:
                entry[0].delete()
            except Exception:
                pass
        self._variant_cards = []
        entries = []
        if state[0]:
            entries.append((get_lang_text('ServerManager.variants'),
                            self._show_variants))
        if state[1]:
            entries.append((get_lang_text('ServerManager.colorType'),
                            self._show_color))
        for i, (label, callback) in enumerate(entries):
            btn = self._button(label, self._slot_x + i * 104, self._slot_y,
                               96, 28, callback,
                               extra_cards=self._variant_cards)
            self._variant_btns.append(btn)

    def _pick_category(self, index: int, choice: str) -> None:
        del choice
        dd = self._cat_dd
        total = len(self._section_list)
        if index == total:
            _CategoryPopup(
                position=dd.root.get_screen_space_center(), delegate=self)
            dd.selected_index = self._section_list.index(self._section)
            bui.textwidget(edit=dd.header_label,
                           text=dd.choices[dd.selected_index])
            return
        self._section = self._section_list[index]

    def _set_section(self, section: str) -> None:
        if section and section not in self._section_list:
            self._section_list.append(section)
        self._section = section
        dd = self._cat_dd
        if dd is None or not dd.exists():
            return
        dd.choices = self._dd_choices(self._section_list)
        dd.selected_index = self._section_list.index(section)
        dd.total_menu_h = dd.item_h * len(dd.choices) + dd.FOOT_PAD
        bui.textwidget(edit=dd.header_label,
                       text=dd.choices[dd.selected_index])

    def _set_variants(self, variants) -> None:
        self._variants = _normalize_variants(variants)

    def _show_variants(self) -> None:
        party = self._party_ref()
        if party is None:
            return
        _VariantNewPopup(party, self._cmd, self._variants,
                         self._after_variant_added, persist=False)

    def _after_variant_added(self, value: str) -> None:
        self._variants = _normalize_variants(self._variants)
        self._var_state = None
        bui.screenmessage(f'{get_lang_text("ServerManager.variants")}: {value}',
                          color=(0.4, 1.0, 0.6))

    def _show_color(self) -> None:
        choices = ['space', 'comma_space', 'comma']
        self._popup_kind = 'color'
        self._menu = ThemedPopupMenu(
            position=self._root.get_screen_space_center(), scale=_popup_scale(),
            choices=choices,
            choices_display=_creat_Lstr_list(
                [get_lang_text(_COLOR_FORMATS[c]) for c in choices]),
            current_choice=self._color_format, delegate=self,
            bg_color=_palette(self._last_col)['card'],
            text_color=_palette(self._last_col)['text'],
            scroll_color=_palette(self._last_col)['accent'])

    def _show_placeholder(self) -> None:
        choices = ['player_id', 'client_id', 'pb_id', 'ballistica_id',
                   'account', 'name', 'color', 'variant', 'reason']
        keys = ['playerId', 'clientId', 'pbId', 'ballisticaId', 'account',
                'name', 'color', 'variant', 'reason']
        self._popup_kind = 'ph'
        self._menu = ThemedPopupMenu(
            position=self._root.get_screen_space_center(), scale=_popup_scale(),
            choices=choices,
            choices_display=_creat_Lstr_list(
                [get_lang_text('ServerManager.placeholder.' + k)
                 for k in keys]),
            current_choice='player_id', delegate=self,
            bg_color=_palette(self._last_col)['card'],
            text_color=_palette(self._last_col)['text'],
            scroll_color=_palette(self._last_col)['accent'])

    def popup_menu_closing(self, _popup_window) -> None:
        self._menu = None

    def popup_menu_selected_choice(self, _popup_window, choice: str) -> None:
        if self._popup_kind == 'color':
            self._color_format = _normalize_color_format(choice)
            return
        if self._popup_kind != 'ph':
            return
        template = str(bui.textwidget(query=self._template_field) or '')
        if '{}' in template:
            template = template.replace('{}', '{' + choice + '}')
        else:
            template = template + ' {' + choice + '}'
        bui.textwidget(edit=self._template_field, text=template)
        bui.getsound('achievement').play()

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def _save(self) -> None:
        party = self._party_ref()
        if party is None:
            self.close()
            return
        name = str(bui.textwidget(query=self._name_field) or '').strip()
        template = str(
            bui.textwidget(query=self._template_field) or '').strip()
        if not name or not template:
            bui.getsound('error').play()
            return
        commands = party._edit_commands
        if not (0 <= self._index < len(commands)):
            self.close()
            return
        existing = commands[self._index]
        key = self._key
        existing['key'] = (key if key is not None and
                           name == get_lang_text(key) else None)
        existing['name'] = name
        existing['template'] = template
        existing['section'] = self._section
        existing['variants'] = _normalize_variants(self._variants)
        existing['color_format'] = _normalize_color_format(self._color_format)
        if self._section not in party._edit_order:
            party._edit_order.append(self._section)
        _save_commands(commands, party._edit_order)
        bui.getsound('ding').play()
        bui.screenmessage(get_lang_text('ServerManager.saved'),
                          color=(0.4, 1.0, 0.6))
        self.close()
        party._open_section('edit')

    def _delete(self) -> None:
        party = self._party_ref()
        index = self._index
        name = self._orig_name
        self.close()
        if party is None:
            return
        _ConfirmPopup(
            party,
            get_lang_text('ServerManager.confirmDelete').format(name),
            bui.CallStrict(party._edit_delete_confirm, index),
            danger=True)

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _ConfirmPopup:

    W = 320
    H = 150
    H_SUB = 178

    def __init__(self, party: 'ServerManagerWindow', message: str,
                 on_confirm, subtitle: str = '', danger: bool = False) -> None:
        self._party_ref = weakref.ref(party)
        self._last_col = party._color
        self._on_confirm = on_confirm
        self._danger = danger
        W = self.W
        H = self.H_SUB if subtitle else self.H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = []
        body = _Card(root, 0, 0, W, H, 16, bw=2.0)
        if danger:
            body.recolor((0.75, 0.18, 0.18), (0.42, 0.07, 0.07))
        else:
            self._cards.append((body, 'body'))
        self._btns: List[bui.Widget] = []
        pal = _palette(self._last_col)
        self._paint(pal)
        self._msg = bui.textwidget(
            parent=root, position=(W / 2, H - (27 if subtitle else 60)),
            size=(0, 0), scale=0.7, text=message, maxwidth=W - 40,
            h_align='center', v_align='center', color=pal['text'])
        self._sub = None
        if subtitle:
            self._sub = bui.textwidget(
                parent=root, position=(W / 2, H - 84), size=(0, 0),
                scale=0.45, text='\n'.join(wrap_text(subtitle, 45)),
                maxwidth=W - 40, max_height=44, h_align='center',
                v_align='center', color=pal['light'])
        bw = (W - 60) / 2
        self._button(get_lang_text('ServerManager.confirmYes'), 20, 20, bw, 34,
                     self._yes, danger=danger)
        self._button(get_lang_text('Replay.cancel'), 40 + bw, 20, bw, 34,
                     self.close)
        self._timer: Any = bui.AppTimer(
            0.25, bui.WeakCallStrict(self._tick), repeat=True)

    def _button(self, label: str, x: float, y: float, w: float, h: float,
                callback, danger: bool = False) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['head']
        if danger:
            fill, edge = (0.42, 0.07, 0.07), (0.75, 0.18, 0.18)
        card = _Card(self._root, x, y, w, h, 10)
        card.recolor(edge, fill)
        if not danger:
            self._cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7,
            on_activate_call=callback)
        self._btns.append(btn)
        return btn

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _tick(self) -> None:
        try:
            if not self._root.exists():
                self._timer = None
                return
            party = self._party_ref()
            if party is not None:
                self._last_col = party._color
            pal = _palette(self._last_col)
            self._paint(pal)
            for b in self._btns:
                bui.buttonwidget(edit=b, color=pal['accent'],
                                 textcolor=pal['text'])
            bui.textwidget(edit=self._msg, color=pal['text'])
            if self._sub is not None and self._sub.exists():
                bui.textwidget(edit=self._sub, color=pal['light'])
        except Exception:
            pass

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def _yes(self) -> None:
        callback = self._on_confirm
        self.close()
        try:
            callback()
        except Exception:
            _print_exception('confirm callback failed')

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _CategoryPopup:

    W = 340
    H = 200

    def __init__(self, position, delegate=None,
                 title_key: str = 'ServerManager.newCategory',
                 hint_key: str = 'ServerManager.category',
                 sub_key: str = 'ServerManager.newCategoryHint',
                 initial: str = '', on_value=None,
                 hint_text: Optional[str] = None,
                 sub_text: Optional[str] = None) -> None:
        del position
        self._delegate = delegate
        self._on_value = on_value
        self._last_col = (getattr(delegate, '_color', None)
                          or getattr(delegate, '_last_col', None)
                          or _UI_COLOR[0])
        W, H = self.W, self.H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 84, W - 24, 72, 12), 'head')]
        self._btns: List[bui.Widget] = []
        self._texts: List[Tuple[bui.Widget, str]] = []
        pal = _palette(self._last_col)
        self._paint(pal)

        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=get_lang_text(title_key),
            maxwidth=W - 130, h_align='center', v_align='center',
            color=pal['text'])
        self._texts.append((self._title, 'text'))
        self._sub = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 58), size=(0, 0),
            scale=0.45,
            text='\n'.join(wrap_text(
                sub_text if sub_text is not None else get_lang_text(sub_key),
                45)),
            maxwidth=W - 70, max_height=40, h_align='center',
            v_align='center', color=pal['light'])
        self._texts.append((self._sub, 'light'))
        self._close_card = _Card(root, 18, H - 54, 38, 38, 8)
        self._cards.append((self._close_card, 'head'))
        close = bui.buttonwidget(
            parent=root, position=(18, H - 54), size=(38, 38),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)

        x0 = 16
        cw = W - 2 * x0
        y_field = 74.0
        fill, edge = _kind_colors(pal)['field']
        card = _Card(root, x0, y_field, cw, 34, 8)
        card.recolor(edge, fill)
        self._cards.append((card, 'field'))
        self._field = bui.textwidget(
            parent=root, position=(x0 + 8, y_field), size=(cw - 8, 34),
            editable=True, text=initial, maxwidth=cw - 44, max_chars=30,
            h_align='left', v_align='center', autoselect=True,
            shadow=0.3, flatness=1.0, color=(1, 1, 1))
        self._hint_text = (hint_text if hint_text is not None
                           else get_lang_text(hint_key))
        self._hint = bui.textwidget(
            parent=root, position=(x0 + 12, y_field + 17), size=(0, 0),
            text=self._hint_text, scale=0.7, color=(0.8, 0.9, 1.0, 0.55),
            h_align='left', v_align='center')
        bw = (cw - 8) / 2
        self._button(get_lang_text('Replay.save'), x0, 16, bw, 34, self._save)
        self._button(get_lang_text('Replay.cancel'), x0 + bw + 8, 16, bw, 34,
                     self.close)
        self._timer: Any = bui.AppTimer(
            0.25, bui.WeakCallStrict(self._tick), repeat=True)

    def _button(self, label: str, x: float, y: float, w: float, h: float,
                callback) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['head']
        card = _Card(self._root, x, y, w, h, 10)
        card.recolor(edge, fill)
        self._cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7,
            on_activate_call=callback)
        self._btns.append(btn)
        return btn

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def _tick(self) -> None:
        try:
            if not self._root.exists():
                self._timer = None
                return
            pal = _palette(self._last_col)
            self._paint(pal)
            for b in self._btns:
                bui.buttonwidget(edit=b, color=pal['accent'],
                                 textcolor=pal['text'])
            for t, role in self._texts:
                bui.textwidget(edit=t, color=pal[role])
            if self._hint.exists() and self._field.exists():
                has = bool(str(bui.textwidget(query=self._field) or ''))
                bui.textwidget(edit=self._hint,
                               text='' if has else self._hint_text)
        except Exception:
            pass

    def _save(self) -> None:
        name = str(bui.textwidget(query=self._field) or '').strip()
        if not name:
            bui.getsound('error').play()
            return
        callback = self._on_value
        delegate = self._delegate
        self.close()
        if callback is not None:
            try:
                callback(name)
            except Exception:
                _print_exception('text input failed')
            return
        if delegate is not None:
            try:
                delegate._set_section(name)
            except Exception:
                _print_exception('new category failed')

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _CategoryEditPopup:

    W = 340
    H = 210

    def __init__(self, party: 'ServerManagerWindow', section: str) -> None:
        self._party_ref = weakref.ref(party)
        self._section = section
        self._last_col = party._color
        W, H = self.W, self.H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 66, W - 24, 54, 12), 'head')]
        self._btns: List[bui.Widget] = []
        self._texts: List[Tuple[bui.Widget, str]] = []
        pal = _palette(self._last_col)
        self._paint(pal)

        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=get_lang_text('ServerManager.editCategory'),
            maxwidth=W - 130, h_align='center', v_align='center',
            color=pal['text'])
        self._texts.append((self._title, 'text'))
        self._close_card = _Card(root, 18, H - 54, 38, 38, 8)
        self._cards.append((self._close_card, 'head'))
        close = bui.buttonwidget(
            parent=root, position=(18, H - 54), size=(38, 38),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)

        x0 = 16
        cw = W - 2 * x0
        y_field = 82.0
        fill, edge = _kind_colors(pal)['field']
        card = _Card(root, x0, y_field, cw, 34, 8)
        card.recolor(edge, fill)
        self._cards.append((card, 'field'))
        self._field = bui.textwidget(
            parent=root, position=(x0 + 8, y_field), size=(cw - 8, 34),
            editable=True, text=self._section_label(section),
            maxwidth=cw - 44, max_chars=30, h_align='left', v_align='center',
            autoselect=True, shadow=0.3, flatness=1.0, color=(1, 1, 1))
        self._hint_text = get_lang_text('ServerManager.category')
        self._hint = bui.textwidget(
            parent=root, position=(x0 + 12, y_field + 17), size=(0, 0),
            text='', scale=0.7, color=(0.8, 0.9, 1.0, 0.55),
            h_align='left', v_align='center')

        bw = (cw - 16) / 3
        self._button(get_lang_text('Replay.save'), x0, 16, bw, 34, self._save)
        self._button(get_lang_text('ServerManager.deleteCategory'),
                     x0 + bw + 8, 16, bw, 34, self._delete, danger=True)
        self._button(get_lang_text('Replay.cancel'), x0 + 2 * (bw + 8), 16,
                     bw, 34, self.close)
        self._timer: Any = bui.AppTimer(
            0.25, bui.WeakCallStrict(self._tick), repeat=True)

    @staticmethod
    def _section_label(section: str) -> str:
        return (get_lang_text(section)
                if section.startswith('ServerManager.section.') else section)

    def _button(self, label: str, x: float, y: float, w: float, h: float,
                callback, danger: bool = False) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['head']
        if danger:
            fill, edge = (0.42, 0.07, 0.07), (0.75, 0.18, 0.18)
        card = _Card(self._root, x, y, w, h, 10)
        card.recolor(edge, fill)
        if not danger:
            self._cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.62,
            on_activate_call=callback)
        self._btns.append(btn)
        return btn

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def _tick(self) -> None:
        try:
            if not self._root.exists():
                self._timer = None
                return
            pal = _palette(self._last_col)
            self._paint(pal)
            for b in self._btns:
                bui.buttonwidget(edit=b, color=pal['accent'],
                                 textcolor=pal['text'])
            for t, role in self._texts:
                bui.textwidget(edit=t, color=pal[role])
        except Exception:
            pass

    def _save(self) -> None:
        name = str(bui.textwidget(query=self._field) or '').strip()
        if not name:
            bui.getsound('error').play()
            return
        party = self._party_ref()
        old = self._section
        self.close()
        if party is not None and name != old:
            party._edit_rename_category(old, name)

    def _delete(self) -> None:
        party = self._party_ref()
        old = self._section
        label = self._section_label(old)
        self.close()
        if party is None:
            return
        _ConfirmPopup(
            party,
            get_lang_text('ServerManager.confirmDeleteSection').format(label),
            bui.CallStrict(party._edit_delete_category, old),
            danger=True)

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _VariantPickPopup:

    W = 340
    H = 170

    def __init__(self, party: 'ServerManagerWindow', variants,
                 on_pick, cmd=None) -> None:
        self._party_ref = weakref.ref(party)
        self._last_col = party._color
        self._on_pick = on_pick
        self._cmd = cmd
        self._variants = list(variants or [])
        W, H = self.W, self.H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 84, W - 24, 72, 12), 'head')]
        self._btns: List[bui.Widget] = []
        self._texts: List[Tuple[bui.Widget, str]] = []
        pal = _palette(self._last_col)
        self._paint(pal)

        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=get_lang_text('ServerManager.variants'),
            maxwidth=W - 130, h_align='center', v_align='center',
            color=pal['text'])
        self._texts.append((self._title, 'text'))
        self._sub = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 58), size=(0, 0),
            scale=0.45,
            text='\n'.join(
                wrap_text(get_lang_text('ServerManager.pickVariantHint'), 45)),
            maxwidth=W - 70, max_height=40, h_align='center',
            v_align='center', color=pal['light'])
        self._texts.append((self._sub, 'light'))
        self._close_card = _Card(root, 18, H - 54, 38, 38, 8)
        self._cards.append((self._close_card, 'head'))
        close = bui.buttonwidget(
            parent=root, position=(18, H - 54), size=(38, 38),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)

        x0 = 16
        cw = W - 2 * x0
        labels = [self._variant_label(v) for v in self._variants]
        labels.append(get_lang_text('ServerManager.customVariant'))
        self._dd = _SectionDropdown(
            parent=root, choices=labels, selected_index=0,
            position=(x0, H - 140), size=(cw, 34), color=pal['card'],
            textcolor=pal['text'], accent_color=pal['accent'],
            on_value_change=self._pick)
        self._dd.apply_theme(pal)
        self._paint(pal)

    @staticmethod
    def _variant_label(item) -> str:
        if isinstance(item, dict):
            value = str(item.get('value', ''))
            return str(item.get('label', value))
        return str(item)

    @staticmethod
    def _variant_value(item) -> str:
        if isinstance(item, dict):
            return str(item.get('value', ''))
        return str(item)

    def _pick(self, index: int, _choice: str) -> None:
        if index >= len(self._variants):
            party = self._party_ref()
            if party is None:
                return
            _VariantNewPopup(party, self._cmd, self._variants, self._apply)
            return
        self._apply(self._variant_value(self._variants[index]))

    def _apply(self, value) -> None:
        callback = self._on_pick
        self.close()
        try:
            callback(str(value))
        except Exception:
            _print_exception('variant pick failed')

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _VariantNewPopup:

    W = 340
    H = 290

    def __init__(self, party: 'ServerManagerWindow', cmd, variants,
                 on_value, persist: bool = True) -> None:
        self._party_ref = weakref.ref(party)
        self._last_col = party._color
        self._cmd = cmd
        self._variants = variants
        self._on_value = on_value
        self._persist = persist
        W, H = self.W, self.H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 108, W - 24, 96, 12), 'head')]
        self._btns: List[bui.Widget] = []
        self._texts: List[Tuple[bui.Widget, str]] = []
        self._hints: List[Tuple[bui.Widget, bui.Widget, str]] = []
        pal = _palette(self._last_col)
        self._paint(pal)

        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=get_lang_text('ServerManager.customVariant'),
            maxwidth=W - 130, h_align='center', v_align='center',
            color=pal['text'])
        self._texts.append((self._title, 'text'))
        self._sub = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 56), size=(0, 0),
            scale=0.45,
            text='\n'.join(
                wrap_text(get_lang_text('ServerManager.customVariantHint'), 45)),
            maxwidth=W - 70, max_height=40, h_align='center',
            v_align='center', color=pal['light'])
        self._texts.append((self._sub, 'light'))
        self._preview = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 86), size=(0, 0),
            scale=0.5, text='', h_align='center', v_align='center',
            maxwidth=W - 60, color=pal['accent'])
        self._texts.append((self._preview, 'accent'))
        self._close_card = _Card(root, 18, H - 54, 38, 38, 8)
        self._cards.append((self._close_card, 'head'))
        close = bui.buttonwidget(
            parent=root, position=(18, H - 54), size=(38, 38),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)

        x0 = 16
        cw = W - 2 * x0
        self._value_field = self._field(
            x0, 130, cw, get_lang_text('ServerManager.variantValue'))
        self._label_field = self._field(
            x0, 82, cw, get_lang_text('ServerManager.variantName'))
        bw = (cw - 8) / 2
        self._button(get_lang_text('Replay.save'), x0, 12, bw, 34, self._save)
        self._button(get_lang_text('Replay.cancel'), x0 + bw + 8, 12, bw, 34,
                     self.close)
        self._paint(pal)
        self._refresh_preview()
        self._timer: Any = bui.AppTimer(
            0.25, bui.WeakCallStrict(self._tick), repeat=True)

    def _refresh_preview(self) -> None:
        template = ''
        if isinstance(self._cmd, dict):
            template = str(self._cmd.get('template', ''))
        try:
            value = str(bui.textwidget(query=self._value_field) or '').strip()
        except Exception:
            return
        text = template.replace('{variant}', value) if value else template
        try:
            bui.textwidget(edit=self._preview, text=text)
        except Exception:
            pass

    def _field(self, x: float, y: float, w: float, hint: str) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['field']
        card = _Card(self._root, x, y, w, 30, 8)
        card.recolor(edge, fill)
        self._cards.append((card, 'field'))
        field = bui.textwidget(
            parent=self._root, position=(x + 8, y), size=(w - 8, 30),
            editable=True, text='', maxwidth=w - 44, max_chars=30,
            h_align='left', v_align='center', autoselect=True,
            shadow=0.3, flatness=1.0, color=(1, 1, 1), description=hint)
        hint_w = bui.textwidget(
            parent=self._root, position=(x + 12, y + 15), size=(0, 0),
            text=hint, scale=0.7, color=(0.8, 0.9, 1.0, 0.55),
            h_align='left', v_align='center')
        self._texts.append((hint_w, 'light'))
        self._hints.append((hint_w, field, hint))
        return field

    def _tick(self) -> None:
        try:
            if not self._root.exists():
                self._timer = None
                return
            pal = _palette(self._last_col)
            self._paint(pal)
            for b in self._btns:
                bui.buttonwidget(edit=b, color=pal['accent'],
                                 textcolor=pal['text'])
            for t, role in self._texts:
                bui.textwidget(edit=t, color=pal[role])
            for hint, field, text in self._hints:
                if hint.exists() and field.exists():
                    has = bool(str(bui.textwidget(query=field) or ''))
                    bui.textwidget(edit=hint, text='' if has else text)
            self._refresh_preview()
        except Exception:
            pass

    def _button(self, label: str, x: float, y: float, w: float, h: float,
                callback) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['head']
        card = _Card(self._root, x, y, w, h, 10)
        card.recolor(edge, fill)
        self._cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7,
            on_activate_call=callback)
        self._btns.append(btn)
        return btn

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def _save(self) -> None:
        value = str(bui.textwidget(query=self._value_field) or '').strip()
        if not value:
            bui.getsound('error').play()
            return
        label = str(bui.textwidget(query=self._label_field) or '').strip()
        item = {'value': value, 'label': label or value}
        try:
            if not any(str(v.get('value')) == value
                       for v in self._variants if isinstance(v, dict)):
                self._variants.append(dict(item))
            if isinstance(self._cmd, dict):
                self._cmd['variants'] = list(self._variants)
                party = self._party_ref()
                if party is not None and self._persist:
                    _save_commands(party._list_commands, party._list_order)
        except Exception:
            _print_exception('variant save failed')
        callback = self._on_value
        self.close()
        bui.getsound('ding').play()
        if callback is not None:
            try:
                callback(value)
            except Exception:
                _print_exception('variant apply failed')

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _CommandArgsPopup:

    W = 430
    ROW_H = 44

    def __init__(self, party: 'ServerManagerWindow', template: str,
                 color_format: str, on_done,
                 extras: Optional[List[Tuple[str, str]]] = None) -> None:
        self._party_ref = weakref.ref(party)
        self._last_col = party._color
        self._template = template
        self._color_format = color_format
        self._on_done = on_done
        self._n_colors = template.count('{color}')
        self._n_reasons = template.count('{reason}')
        self._colors: List[Any] = [None] * self._n_colors
        self._reasons: List[Any] = [None] * self._n_reasons
        self._extras_def: List[Tuple[str, str]] = list(extras or [])
        self._extras: Dict[str, str] = {key: '' for key, _label
                                        in self._extras_def}
        self._rows: List[bui.Widget] = []
        W = self.W
        rows = self._n_colors + self._n_reasons + len(self._extras_def)
        H = 130 + rows * self.ROW_H + 56
        self._H = H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 108, W - 24, 96, 12), 'head')]
        self._btns: List[bui.Widget] = []
        self._texts: List[Tuple[bui.Widget, str]] = []
        pal = _palette(self._last_col)
        self._paint(pal)

        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=get_lang_text('ServerManager.configureCommand'),
            maxwidth=W - 130, h_align='center', v_align='center',
            color=pal['text'])
        self._texts.append((self._title, 'text'))
        self._sub = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 56), size=(0, 0),
            scale=0.45,
            text='\n'.join(
                wrap_text(get_lang_text('ServerManager.configureCommandHint'),
                          45)),
            maxwidth=W - 70, max_height=40, h_align='center',
            v_align='center', color=pal['light'])
        self._texts.append((self._sub, 'light'))
        self._preview = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 86), size=(0, 0),
            scale=0.5, text='', h_align='center', v_align='center',
            maxwidth=W - 60, color=pal['accent'])
        self._texts.append((self._preview, 'accent'))
        self._close_card = _Card(root, 18, H - 54, 38, 38, 8)
        self._cards.append((self._close_card, 'head'))
        close = bui.buttonwidget(
            parent=root, position=(18, H - 54), size=(38, 38),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)

        x0 = 16
        cw = W - 2 * x0
        y = H - 124
        for i in range(self._n_colors):
            self._rows.append(self._button(
                f'{get_lang_text("ServerManager.colorPreview")} {i + 1}',
                x0, y - self.ROW_H + 6, cw, self.ROW_H - 10,
                bui.CallStrict(self._pick_color, i)))
            y -= self.ROW_H
        for i in range(self._n_reasons):
            self._rows.append(self._button(
                f'{get_lang_text("ServerManager.reasonTitle")} {i + 1}',
                x0, y - self.ROW_H + 6, cw, self.ROW_H - 10,
                bui.CallStrict(self._pick_reason, i)))
            y -= self.ROW_H
        for key, label in self._extras_def:
            self._rows.append(self._button(
                label, x0, y - self.ROW_H + 6, cw, self.ROW_H - 10,
                bui.CallStrict(self._pick_extra, key)))
            y -= self.ROW_H
        bw = (cw - 8) / 2
        self._button(get_lang_text('Global.apply'), x0, 12, bw, 34,
                     self._apply)
        self._button(get_lang_text('Replay.cancel'), x0 + bw + 8, 12, bw, 34,
                     self.close)
        self._paint(pal)
        self._refresh()

    def _button(self, label: str, x: float, y: float, w: float, h: float,
                callback) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['head']
        card = _Card(self._root, x, y, w, h, 10)
        card.recolor(edge, fill)
        self._cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7,
            on_activate_call=callback)
        self._btns.append(btn)
        return btn

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def _preview_text(self) -> str:
        text = self._template
        for value in self._colors:
            text = text.replace('{color}', value or '{color}', 1)
        for value in self._reasons:
            text = text.replace('{reason}', value or '{reason}', 1)
        for key, _label in self._extras_def:
            token = '{' + key + '}'
            text = text.replace(token, self._extras.get(key) or token, 1)
        return text

    def _refresh(self) -> None:
        labels: List[str] = []
        for i in range(self._n_colors):
            value = self._colors[i]
            base = f'{get_lang_text("ServerManager.colorPreview")} {i + 1}'
            labels.append(f'{base}: {value}' if value else base)
        for i in range(self._n_reasons):
            value = self._reasons[i]
            base = f'{get_lang_text("ServerManager.reasonTitle")} {i + 1}'
            labels.append(f'{base}: {value}' if value else base)
        for key, label in self._extras_def:
            value = self._extras.get(key, '')
            labels.append(f'{label}: {value}' if value else label)
        for btn, label in zip(self._rows, labels):
            try:
                if btn.exists():
                    bui.buttonwidget(edit=btn, label=label)
            except Exception:
                pass
        try:
            bui.textwidget(edit=self._preview, text=self._preview_text())
        except Exception:
            pass

    def _pick_color(self, index: int) -> None:
        party = self._party_ref()
        if party is None:
            return
        _ColorPickPopup(party, self._color_format,
                        bui.CallPartial(self._set_color, index))

    def _set_color(self, index: int, color_text: str) -> None:
        if 0 <= index < len(self._colors):
            self._colors[index] = color_text
        self._refresh()

    def _pick_reason(self, index: int) -> None:
        _CategoryPopup(
            position=self._root.get_screen_space_center(),
            title_key='ServerManager.reasonTitle',
            hint_key='ServerManager.reasonHint',
            sub_key='ServerManager.reasonDescription',
            on_value=bui.CallPartial(self._set_reason, index))

    def _set_reason(self, index: int, value: str) -> None:
        if 0 <= index < len(self._reasons):
            self._reasons[index] = value
        self._refresh()

    def _pick_extra(self, key: str) -> None:
        label = key
        for item_key, item_label in self._extras_def:
            if item_key == key:
                label = item_label
                break
        _CategoryPopup(
            position=self._root.get_screen_space_center(),
            title_key='ServerManager.missingValue',
            hint_text=label,
            sub_text=get_lang_text('ServerManager.missingValueDesc').format(
                name=label),
            initial=self._extras.get(key, ''),
            on_value=bui.CallPartial(self._set_extra, key))

    def _set_extra(self, key: str, value: str) -> None:
        self._extras[key] = str(value or '').strip()
        self._refresh()

    def _apply(self) -> None:
        missing = []
        for i, value in enumerate(self._colors):
            if not value:
                missing.append(
                    f'{get_lang_text("ServerManager.colorPreview")} {i + 1}')
        for i, value in enumerate(self._reasons):
            if not value:
                missing.append(
                    f'{get_lang_text("ServerManager.reasonTitle")} {i + 1}')
        for key, label in self._extras_def:
            if not self._extras.get(key):
                missing.append(label)
        if missing:
            bui.getsound('error').play()
            bui.screenmessage(
                get_lang_text('ServerManager.missingArgs').format(
                    n=len(missing), items=', '.join(missing)),
                color=(1.0, 0.5, 0.5))
            return
        text = self._preview_text()
        callback = self._on_done
        self.close()
        try:
            callback(text)
        except Exception:
            _print_exception('args apply failed')

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class _ColorPickPopup:

    W = 440
    H = 360

    def __init__(self, party: 'ServerManagerWindow', color_format: str,
                 on_pick) -> None:
        self._party_ref = weakref.ref(party)
        self._last_col = party._color
        self._color_format = color_format
        self._on_pick = on_pick
        self._color = tuple(party._color)
        self._mode = 0
        self._mode_widgets: List[Any] = []
        W, H = self.W, self.H
        ui = bui.app.ui_v1.uiscale
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._root = root = bui.containerwidget(
            size=(W, H), transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, scale=scale, background=False)
        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / scale) * 2.5
        dim_h = (virt[1] / scale) * 2.5
        self._dim_n = 0
        self._dim_timer: Any = None
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'),
            size=(dim_w, dim_h),
            position=(W / 2.0 - dim_w / 2.0, H / 2.0 - dim_h / 2.0),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._footer = bui.buttonwidget(
            parent=root, position=(0, 0), size=(W, H),
            texture=bui.gettexture('empty'), label='', enable_sound=False)
        self._cards: List[Tuple[_Card, str]] = [
            (_Card(root, 0, 0, W, H, 16, bw=2.0), 'body'),
            (_Card(root, 12, H - 84, W - 24, 72, 12), 'head')]
        self._btns: List[bui.Widget] = []
        self._texts: List[Tuple[bui.Widget, str]] = []
        pal = _palette(self._last_col)
        self._paint(pal)

        self._title = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 30), size=(0, 0),
            scale=0.9, text=get_lang_text('ServerManager.pickColor'),
            maxwidth=W - 130, h_align='center', v_align='center',
            color=pal['text'])
        self._texts.append((self._title, 'text'))
        self._sub = bui.textwidget(
            parent=root, position=(W / 2 + 14, H - 58), size=(0, 0),
            scale=0.45,
            text='\n'.join(
                wrap_text(get_lang_text('ServerManager.pickColorHint'), 45)),
            maxwidth=W - 70, max_height=40, h_align='center',
            v_align='center', color=pal['light'])
        self._texts.append((self._sub, 'light'))
        self._close_card = _Card(root, 18, H - 54, 38, 38, 8)
        self._cards.append((self._close_card, 'head'))
        close = bui.buttonwidget(
            parent=root, position=(18, H - 54), size=(38, 38),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=close)
        self._btns.append(close)

        x0 = 16
        cw = W - 2 * x0
        btn_col = pal['card']
        self._segment = SegmentedControl(
            parent=root,
            segments=[get_lang_text('Settings.themeModeSlider'),
                      get_lang_text('Settings.themeModePicker'),
                      get_lang_text('Settings.themeModeDefault')],
            selected_index=0, position=(x0, H - 128), size=(cw, 36),
            color=btn_col, thumb_color=pal['accent'],
            on_value_change=self._set_mode)
        self._content_y = H - 268
        self._swatch = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'), size=(60, 30),
            position=(x0, 20), color=self._color)
        sw_label = bui.textwidget(
            parent=root, position=(x0 + 30, 52), size=(0, 0), scale=0.45,
            text=get_lang_text('ServerManager.colorPreview'),
            h_align='center', v_align='center', color=pal['light'])
        self._texts.append((sw_label, 'light'))
        bw = (cw - 76) / 2
        self._button(get_lang_text('Global.apply'), x0 + 68, 20, bw, 34,
                     self._apply)
        self._button(get_lang_text('Replay.cancel'), x0 + 76 + bw, 20, bw, 34,
                     self.close)
        self._build_mode()
        self._paint(pal)

    def _button(self, label: str, x: float, y: float, w: float, h: float,
                callback) -> bui.Widget:
        pal = _palette(self._last_col)
        fill, edge = _kind_colors(pal)['head']
        card = _Card(self._root, x, y, w, h, 10)
        card.recolor(edge, fill)
        self._cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7,
            on_activate_call=callback)
        self._btns.append(btn)
        return btn

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _dim_step(self) -> None:
        try:
            if not self._root.exists() or not self._dimmer.exists():
                self._dim_timer = None
                return
            self._dim_n += 1
            t = min(1.0, self._dim_n / 14.0)
            eased = t * t * (3 - 2 * t)
            bui.imagewidget(edit=self._dimmer, opacity=eased * 0.4)
            if self._dim_n >= 14:
                self._dim_timer = None
        except Exception:
            self._dim_timer = None

    def _set_mode(self, index: int, _choice: str) -> None:
        self._mode = index
        self._build_mode()

    def _clear_mode(self) -> None:
        for entry in self._mode_widgets:
            if isinstance(entry, tuple):
                card, _kind = entry
                if entry in self._cards:
                    self._cards.remove(entry)
                try:
                    card.delete()
                except Exception:
                    pass
                continue
            try:
                if entry is not None and entry.exists():
                    entry.delete()
            except Exception:
                pass
        self._mode_widgets = []

    def _build_mode(self) -> None:
        self._clear_mode()
        pal = _palette(self._last_col)
        x0 = 16
        cw = self.W - 32
        y = self._content_y
        if self._mode == 0:
            h, _s, v = _rgb_to_hsv(*self._color)
            widget = ColorSlider(
                parent=self._root, position=(x0, y), size=(cw, 124),
                hue=h, val=v, segments=90,
                on_color_change=self._set_color, bg_color=pal['card'])
            self._mode_widgets.append(widget)
        elif self._mode == 1:
            widget = ColorPicker(
                parent=self._root, position=(x0, y + 10), size=(cw, 88),
                columns=10, colors=20, selected_index=0,
                frame_color=(0.0, 0.0, 0.0), bg_color=pal['card'],
                on_color_pick=self._on_palette)
            self._mode_widgets.append(widget)
        else:
            fill, edge = _kind_colors(pal)['head']
            card = _Card(self._root, x0, y + 30, cw, 40, 10)
            card.recolor(edge, fill)
            entry = (card, 'head')
            self._cards.append(entry)
            btn = bui.buttonwidget(
                parent=self._root, position=(x0, y + 30), size=(cw, 40),
                texture=bui.gettexture('empty'),
                label=get_lang_text('ServerManager.openDefaultColorPicker'),
                autoselect=True, textcolor=pal['text'], text_scale=0.7,
                on_activate_call=self._open_game_picker)
            self._mode_widgets.append(entry)
            self._mode_widgets.append(btn)

    def _set_color(self, color) -> None:
        self._color = tuple(color)
        self._refresh_swatch()

    def _on_palette(self, _index: int, color) -> None:
        self._set_color(color)

    def _refresh_swatch(self) -> None:
        try:
            if self._swatch.exists():
                bui.imagewidget(edit=self._swatch, color=self._color)
        except Exception:
            pass

    def _open_game_picker(self) -> None:
        try:
            from bauiv1lib import colorpicker
            colorpicker.ColorPicker(
                parent=self._root,
                position=self._root.get_screen_space_center(),
                initial_color=self._color, delegate=self, tag='party_cmd')
        except Exception:
            _print_exception('color picker failed')

    def color_picker_selected_color(self, _picker, color) -> None:
        self._set_color(color)

    def color_picker_closing(self, _picker) -> None:
        pass

    def _apply(self) -> None:
        callback = self._on_pick
        text = self._format_color()
        self.close()
        try:
            callback(text)
        except Exception:
            _print_exception('color apply failed')

    def _format_color(self) -> str:
        r, g, b = (int(round(max(0.0, min(1.0, c)) * 255))
                   for c in self._color)
        if self._color_format == 'comma':
            return f'{r},{g},{b}'
        if self._color_format == 'comma_space':
            return f'{r}, {g}, {b}'
        return f'{r} {g} {b}'

    def close(self) -> None:
        try:
            if self._root and not self._root.transitioning_out:
                bui.containerwidget(edit=self._root, transition='out_scale')
        except Exception:
            pass


class ServerManagerWindow(bui.Window):

    PAD = 10
    HEAD_H = 54
    FOOT_H = 50
    INFO_H = 18
    DOCK_W = 56
    ROSTER_W = 190
    PROFILE_HEAD_H = 80

    def __init__(self, origin: Sequence[float] = (0, 0),
                 client_id: Any = None,
                 party_window: Any = None) -> None:
        self._requested_client_id = client_id
        self._party_window = party_window
        ui = bui.app.ui_v1.uiscale
        self._W = 620
        self._H = (360 if ui is bui.UIScale.SMALL else
                   440 if ui is bui.UIScale.MEDIUM else 520)
        scale = (1.7 if ui is bui.UIScale.SMALL else
                 1.3 if ui is bui.UIScale.MEDIUM else 1.0)
        self._scale = scale

        cfg = babase.app.config
        self._theme_name = cfg.get(_CFG_THEME, 'Aurora')
        if self._theme_name not in THEMES and self._theme_name != 'Custom':
            self._theme_name = 'Aurora'
        self._theme = _get_theme(self._theme_name)
        lvl = cfg.get(_CFG_FX, 2)
        self._fx_level = lvl if lvl in (0, 1, 2) else 2
        self._speed = float(cfg.get(_CFG_SPEED, 1.0))
        self._auto = bool(cfg.get(_CFG_AUTO, False))
        self._auto_t = time.time()
        self._color = _theme_rgb(self._theme, time.time() - _FX_T0,
                                 self._speed)
        _UI_COLOR[0] = self._color
        self._bg_color_a = self._theme['a']
        self._bg_color_b = self._theme['b']
        self._blend_from: Any = None
        self._blend_t0 = 0.0
        self._n = 0
        self._popup_type: Optional[str] = None
        self._menu_popup: Optional[PopupMenuWindow] = None
        self._popup_cid: Optional[int] = None
        self._popup_is_host = False
        self._popup_name = ''
        self._pending_wave_pick: Optional[str] = None
        self._chat_rows: List[bui.Widget] = []
        self._chat_msgs: List[str] = []
        self._recall_i: Optional[int] = None
        self._recall_orig = ''
        self._hl: Optional[Tuple[bui.Widget, str]] = None
        self._roster: Any = None
        self._player_ids: Dict[str, int] = _load_player_ids()
        self._ids_timer: Any = None
        self._ids_shown: Any = None
        self._tip_t = 0.0
        self._tip_i = -1
        self._tip_ip = False
        self._roster_widgets: List[bui.Widget] = []
        self._roster_dividers: List[bui.Widget] = []
        self._roster_div_map: Dict[Any, bui.Widget] = {}
        self._roster_divider: Any = None
        self._roster_focus_key: Any = None
        self._display_old = True
        self._was_connected = False
        self._was_muted = False
        self._last_title: Any = None
        self._toast: Optional[Tuple[str, Any, float]] = None
        self._my_name = ''
        try:
            self._my_name = (bui.app.plus.get_v1_account_name() or '').strip()
        except Exception:
            pass
        self._section_key: Optional[str] = None
        self._section_widgets: List[bui.Widget] = []
        self._section_btns: List[bui.Widget] = []
        self._section_texts: List[Tuple[bui.Widget, str]] = []
        self._section_cards: List[Tuple[_Card, str]] = []
        self._sec_scrolls: List[bui.Widget] = []
        self._sec_hints: List[Tuple[bui.Widget, bui.Widget, str]] = []
        self._sec_variant_btns: List[bui.Widget] = []
        self._sec_variant_cards: List[Any] = []
        self._sec_var_state: Any = None
        self._sec_x = 0.0
        self._sec_y = 0.0
        self._sec_w = 0.0
        self._sec_h = 0.0
        self._sec_slot_x = 0.0
        self._sec_slot_y = 0.0
        self._cat_dd: Any = None
        self._sec_sections: List[str] = []
        self._name_field: Any = None
        self._template_field: Any = None
        self._ph_btn: Any = None
        self._sec_section = 'ServerManager.section.custom'
        self._sec_variants: List[Dict[str, str]] = []
        self._sec_color_format = 'space'
        self._edit_commands: List[Dict[str, Any]] = []
        self._edit_order: List[str] = []
        self._list_commands: List[Dict[str, Any]] = []
        self._list_order: List[str] = []
        self._edit_rows: Dict[int, Any] = {}
        self._edit_scroll: Any = None
        self._edit_focus: Optional[int] = None
        self._profile_name: Optional[str] = None
        self._profile_display = ''
        self._profile_cid: Any = None
        self._profile_data: Any = None
        self._profile_img: Any = None
        self._profile_line: Any = None
        self._profile_line2: Any = None
        self._profile_line3: Any = None
        self._profile_line_xy: Tuple[float, float] = (0.0, 0.0)
        self._profile_spinner: Any = None
        self._profile_copyables: List[Tuple[bui.Widget, bool]] = []
        self._section_images: List[Tuple[bui.Widget, str]] = []
        self._profile_token = 0

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._W, self._H),
                transition='in_scale',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self.close_with_sound,
                scale_origin_stack_offset=origin,
                scale=scale,
                stack_offset=((0, -10) if ui is bui.UIScale.SMALL else (0, 0)),
                darken_behind=True,
                background=False),
            prevent_main_window_auto_recreate=False)
        try:
            self._build()
        except Exception:
            try:
                bui.containerwidget(edit=self._root_widget, transition='out_scale')
            except Exception:
                pass
            raise

    def _build(self) -> None:
        W, H, P = self._W, self._H, self.PAD
        root = self._root_widget

        self._footer = bui.buttonwidget(
            parent=root,
            position=(0, 0),
            size=(W, H),
            texture=bui.gettexture('empty'),
            label='',
            enable_sound=False,
        )

        hy = H - P - self.HEAD_H
        cy0 = P + self.FOOT_H + self.INFO_H + 6
        cy1 = hy - 8
        ch = cy1 - cy0
        dock_x = P
        chat_x = P + self.DOCK_W + 8
        ros_x = W - P - self.ROSTER_W
        chat_w = ros_x - 8 - chat_x
        send_w = 70
        qx = P + 8
        sx = W - P - 8 - send_w
        fx_ = qx
        fw = sx - 8 - fx_
        self._geo = dict(hy=hy, cy0=cy0, cy1=cy1, ch=ch, chat_x=chat_x,
                         chat_w=chat_w, ros_x=ros_x, sx=sx, send_w=send_w)

        bh, step = 34, 41
        dock_w = 39
        dock_y = [cy1 - 5 - bh - i * step for i in range(5)]
        dbx = dock_x + (self.DOCK_W - dock_w) / 2
        style_x = W - P - 6 - 160
        halos = [(dbx + dock_w / 2, dock_y[2] + 17, 64),
                 (dbx + dock_w / 2, dock_y[3] + 17, 64),
                 (sx + send_w / 2, P + 25, 92), (style_x + 80, hy + 27, 100)]

        self._skin = _Skin(
            root, W, H, self._theme, self._fx_level,
            [(P, hy, W - 2 * P, self.HEAD_H, 14, 'head'),
             (dock_x, cy0, self.DOCK_W, ch, 12, 'card'),
             (chat_x, cy0, chat_w, ch, 12, 'card'),
             (ros_x, cy0, self.ROSTER_W, ch, 12, 'card'),
             (P, P, W - 2 * P, self.FOOT_H, 14, 'head'),
             (fx_, P + 6, fw, self.FOOT_H - 12, 10, 'field')],
            halos=halos)
        self._fx = self._skin.fx
        self._skin.recolor(self._color)
        pal = self._skin.pal

        self._close_card = _Card(root, P + 6, hy + 7, 40, 40, 6)
        self._close_card.recolor(pal['edge'], pal['head'])
        self._close_btn = bui.buttonwidget(
            parent=root, position=(P + 6, hy + 7), size=(40, 40),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), textcolor=pal['text'],
            enable_sound=True, autoselect=True, on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=self._close_btn)
        self._spark_x0 = P + 6 + 40 + 12
        self._spark_y0 = hy + 11
        self._spark = [bui.imagewidget(
            parent=root, position=(self._spark_x0 + i * 4.4, self._spark_y0),
            size=(3.2, 2), texture=bui.gettexture('white'),
            color=(0.5, 0.5, 0.5), opacity=0.0) for i in range(24)]
        self._title = bui.textwidget(
            parent=root, position=(W / 2, hy + 37), size=(0, 0), scale=0.95,
            text=get_lang_text('PartyWindow.title'), maxwidth=230,
            h_align='center', v_align='center', color=pal['text'])
        self._sub = bui.textwidget(
            parent=root, position=(W / 2, hy + 15), size=(0, 0), scale=0.45,
            text='', maxwidth=300, h_align='center', v_align='center',
            color=(0.85, 0.93, 1.0))
        self._ids_x = style_x
        self._ids_y = hy + 9
        self._ids_card: Any = None
        self._ids_btn: Any = None

        self._dock_x = dbx
        self._dock_top = dock_y[0]
        self._dock_w = dock_w
        self._dock_h = bh
        self._dock_step = step
        self._dock_order = ['list', 'save', 'cmd', 'ip', 'style']
        self._dock_specs = {
            'style': dict(label='', tex='settingsIcon', color=pal['text'],
                          on_activate_call=self._open_settings),
            'ip': dict(label='IP', text_scale=1.05,
                       on_activate_call=self._share_ip),
            'save': dict(label='', tex='star', color=pal['text'],
                         on_activate_call=lambda: self._toggle_section('commands')),
            'list': dict(label='', tex='logIcon', color=pal['text'],
                         on_activate_call=lambda: self._toggle_section('list')),
            'cmd': dict(label='/', text_scale=1.3,
                        on_activate_call=lambda: self._toggle_section('edit')),
        }
        self._dock_btns: Dict[str, bui.Widget] = {}
        self._dock_cards: Dict[str, Any] = {}
        self._dock_icons: Dict[str, bui.Widget] = {}
        self._dock_tex_btns: List[bui.Widget] = []
        self._dock_pos: Dict[str, float] = {}
        self._dock_icon_px = 26.0
        self._dock_shown: List[str] = []
        self._rebuild_dock()

        self._chat_w = chat_w - 10
        self._scroll = bui.scrollwidget(
            parent=root, position=(chat_x + 5, cy0 + 5),
            size=(chat_w - 10, ch - 10), color=pal['accent'],
            border_opacity=0.0)
        self._col = bui.columnwidget(
            parent=self._scroll, border=2, left_border=_CHAT_LEFT, margin=0)
        self._muted_text = bui.textwidget(
            parent=root, position=(chat_x + chat_w / 2, cy0 + ch / 2),
            size=(0, 0), h_align='center', v_align='center',
            text=bui.Lstr(resource='chatMutedText'), color=(1, 1, 1, 0.0))

        self._ros_title = bui.textwidget(
            parent=root, position=(ros_x + self.ROSTER_W / 2, cy1 - 14),
            size=(0, 0), scale=0.6, text=get_lang_text('ServerManager.playersTitle'),
            h_align='center',
            v_align='center', color=pal['light'])
        self._rscroll = bui.scrollwidget(
            parent=root, position=(ros_x + 5, cy0 + 5),
            size=(self.ROSTER_W - 10, ch - 32), color=pal['accent'],
            border_opacity=0.0)
        self._ros_sx = self.ROSTER_W - 34
        self._rcol = bui.columnwidget(
            parent=self._rscroll, border=2,
            left_border=_row_left(self._ros_sx, 0.62), margin=0)
        self._empty_ros = bui.textwidget(
            parent=root, position=(ros_x + self.ROSTER_W / 2, cy0 + ch / 2 - 10),
            size=(0, 0), scale=0.6, text=get_lang_text('ServerManager.nobodyHereYet'),
            h_align='center', v_align='center', color=(1, 1, 1, 0.45),
            maxwidth=self.ROSTER_W - 20)

        self._info = bui.textwidget(
            parent=root, position=(W / 2 - 240, P + self.FOOT_H + 2),
            size=(480, 16), scale=0.5, text='', h_align='center',
            v_align='center', maxwidth=474, color=(0.8, 0.9, 1.0),
            selectable=True, click_activate=True,
            on_activate_call=self._copy_ip)

        self._text_field = bui.textwidget(
            parent=root, position=(fx_ + 8, P + 6),
            size=((fw - 8) / 0.8, (self.FOOT_H - 12) / 0.8), editable=True,
            text='', maxwidth=(fw - 8) / 0.8 - 36, shadow=0.3, flatness=1.0,
            description=bui.Lstr(resource='partyWindow.chatMessageText'),
            autoselect=True, v_align='center', corner_scale=0.8)
        self._send_card = _Card(root, sx, P + 7, send_w, 36, 10)
        self._send_card.recolor(pal['edge'], pal['head'])
        self._send_btn = bui.buttonwidget(
            parent=root, position=(sx, P + 7), size=(send_w, 36),
            texture=bui.gettexture('empty'), label=get_lang_text('Global.send'),
            textcolor=pal['text'], text_scale=0.7, enable_sound=True,
            autoselect=True, on_activate_call=self._send_chat_message)
        try:
            bui.textwidget(edit=self._text_field,
                           on_submit_call=self._send_chat_message)
        except Exception:
            pass
        bui.containerwidget(edit=root, selected_child=self._text_field)

        if get_save_chat_text():
            saved = get_saved_chat_text(_SAVED_CHAT_KEY)
            if saved:
                try:
                    bui.textwidget(edit=self._text_field, text=saved)
                except Exception:
                    pass

        self._sync_dock_attrs()

        saved = babase.app.config.get(_CFG_SECTION, 'list')
        self._open_section(
            saved if saved in ('list', 'commands', 'edit') else 'list',
            sound=False)

        self._update_timer = bui.AppTimer(
            1.0, bui.WeakCallStrict(self._update), repeat=True)
        self._fx_timer: Any = bui.AppTimer(
            0.05, bui.WeakCallStrict(self._tick), repeat=True)
        self._update()

    def _tick(self) -> None:
        try:
            if not self._root_widget.exists():
                self._fx_timer = None
                return
            el = time.time() - _FX_T0
            color = _theme_rgb(self._theme, el, self._speed)
            bf = self._blend_from
            if bf is not None:
                k = (time.time() - self._blend_t0) / 1.2
                if k >= 1.0:
                    self._blend_from = None
                else:
                    k = k * k * (3 - 2 * k)
                    color = tuple(bf[i] + (color[i] - bf[i]) * k
                                  for i in range(3))
            self._color = color
            _UI_COLOR[0] = color
            self._n += 1
            self._fx.tick(el, color, self._speed)
            if self._n % 4 == 0:
                self._skin.recolor(color)
            if self._n % 3 == 0:
                self._apply_accents(color, el)
            if self._auto and time.time() - self._auto_t > 25.0:
                self._auto_t = time.time()
                i = (THEME_ORDER.index(self._theme_name) + 1
                     if self._theme_name in THEME_ORDER else 0)
                self._apply_theme(THEME_ORDER[i % len(THEME_ORDER)],
                                  quiet=True)
        except Exception:
            pass

    def _apply_accents(self, rgb, el) -> None:
        pal = self._skin.pal
        acc = pal['accent']
        for b in self._accent_btns:
            try:
                bui.buttonwidget(edit=b, color=acc, textcolor=pal['text'])
            except Exception:
                pass
        for b in self._dock_tex_btns:
            try:
                bui.buttonwidget(edit=b, color=pal['text'])
            except Exception:
                pass
        try:
            bui.textwidget(edit=self._title, color=_light(rgb, 0.3),
                           scale=0.95 + 0.03 * math.sin(el * 2.2))
            bui.textwidget(edit=self._ros_title, color=pal['light'])
            self._send_card.recolor(pal['edge'], pal['head'])
            bui.buttonwidget(edit=self._send_btn, textcolor=pal['text'])
            if self._ids_card is not None:
                self._ids_card.recolor(pal['edge'], pal['head'])
            self._close_card.recolor(pal['edge'], pal['head'])
            for c in self._dock_cards.values():
                c.recolor(pal['edge'], pal['head'])
            for img in self._dock_icons.values():
                if img.exists():
                    bui.imagewidget(edit=img, color=pal['text'])
            for d in self._roster_dividers:
                if d.exists():
                    bui.imagewidget(edit=d, color=pal['accent'])
            bui.scrollwidget(edit=self._rscroll, color=pal['accent'])
            bui.scrollwidget(edit=self._scroll, color=pal['accent'])
            if self._section_key is not None:
                kinds = _kind_colors(pal)
                for card, kind in self._section_cards:
                    fill, edge = kinds[kind]
                    card.recolor(edge, fill)
                for b in self._section_btns:
                    bui.buttonwidget(edit=b, color=pal['accent'],
                                     textcolor=pal['text'])
                for t, role in self._section_texts:
                    bui.textwidget(edit=t, color=pal[role])
                for img, role in self._section_images:
                    if img.exists():
                        bui.imagewidget(edit=img, color=pal[role])
                if self._cat_dd is not None and self._cat_dd.exists():
                    self._cat_dd.apply_theme(pal)
                for sc in self._sec_scrolls:
                    if sc.exists():
                        bui.scrollwidget(edit=sc, color=pal['accent'])
                self._section_refresh_hints()
                self._section_refresh_variants()
        except Exception:
            pass

    def on_chat_message(self, msg: str) -> None:
        if babase.app.config.resolve('Chat Muted'):
            return
        self._add_msg(msg)
        try:
            self._fx.pulse(self._geo['chat_x'] + self._geo['chat_w'] / 2,
                           self._geo['cy0'] + self._geo['ch'] / 2)
            me = self._my_name.lower()
            if (babase.app.config.get(_CFG_ALERTS, True) and me
                    and not msg.lower().startswith(me + ':')
                    and me in msg.split(':', 1)[-1].lower()):
                bui.getsound('ding').play()
                self._fx.burst(self._geo['chat_x'] + 60, self._geo['cy1'] - 20)
                self._set_toast('someone mentioned you', (1.0, 0.85, 0.3))
        except Exception:
            pass

    def _msg_color(self, msg: str):
        low = msg.lower()
        me = self._my_name.lower()
        if 'joined ip' in low or low.startswith(' joined'):
            return (0.62, 0.75, 0.9)
        if me and low.startswith(me + ':'):
            return (0.65, 1.0, 0.75)
        if me and me in msg.split(':', 1)[-1].lower():
            return (1.0, 0.86, 0.35)
        return (0.94, 0.96, 1.0)

    def _add_msg(self, msg: str) -> None:
        # Chat panel disabled
        return
        txt = bui.textwidget(
            parent=self._col, h_align='left', v_align='center', scale=0.6,
            size=(900, 15), text=msg, autoselect=True,
            maxwidth=self._chat_w * 0.94, shadow=0.3, flatness=1.0,
            color=self._msg_color(msg), selectable=True,
            on_activate_call=bui.CallStrict(self._copy_msg, msg))
        self._chat_rows.append(txt)
        self._chat_msgs.append(msg)
        while len(self._chat_rows) > 60:
            old = self._chat_rows.pop(0)
            self._chat_msgs.pop(0)
            if self._hl is not None and self._hl[0] is old:
                self._hl = None
            old.delete()
        bui.containerwidget(edit=self._col, visible_child=txt)

    def _copy_msg(self, msg: str) -> None:
        if bui.clipboard_is_supported():
            content = msg.split(':', 1)[1].strip() if ':' in msg else msg
            bui.clipboard_set_text(content)
            bui.screenmessage(babase.Lstr(resource='copyConfirmText'),
                              color=(0, 1, 0))

    def _clear_chat(self) -> None:
        self._hl = None
        self._chat_msgs = []
        while self._chat_rows:
            self._chat_rows.pop().delete()

    def _clear_highlight(self) -> None:
        if self._hl is not None:
            row, msg = self._hl
            self._hl = None
            try:
                bui.textwidget(edit=row, color=self._msg_color(msg))
            except Exception:
                pass

    def _highlight(self, idx: Optional[int], msgs: List[str]) -> None:
        self._clear_highlight()
        if idx is None:
            return
        r = idx - (len(msgs) - len(self._chat_msgs))
        if not (0 <= r < len(self._chat_rows)) or self._chat_msgs[r] != msgs[idx]:
            try:
                r = self._chat_msgs.index(msgs[idx])
            except ValueError:
                return
        row = self._chat_rows[r]
        bui.textwidget(edit=row, color=(0.3, 1.0, 0.5))
        self._hl = (row, msgs[idx])
        bui.containerwidget(edit=self._col, visible_child=row)

    def _recall(self, older: bool) -> None:
        msgs = bs.get_chat_messages()
        if not msgs:
            bui.screenmessage('Empty chat', color=(1, 1, 0))
            bui.getsound('block').play()
            self._recall_i = None
            return
        n = len(msgs)
        if self._recall_i is None:
            self._recall_orig = bui.textwidget(query=self._text_field) or ''
            self._recall_i = n
        i = self._recall_i + (-1 if older else 1)
        if i < 0:
            i = n
        elif i > n:
            i = 0
        self._recall_i = i
        if i == n:
            text = self._recall_orig
            self._highlight(None, msgs)
        else:
            text = msgs[i].split(': ', 1)[1] if ': ' in msgs[i] else msgs[i]
            self._highlight(i, msgs)
        bui.textwidget(edit=self._text_field, text=text)
        bui.getsound('deek').play()

    def _send_chat_message(self) -> None:
        text = (bui.textwidget(query=self._text_field) or '').strip()
        if not text:
            return
        try:
            self._fx.pulse(self._geo['sx'] + self._geo['send_w'] / 2, 30)
        except Exception:
            pass
        if text == '.ip':
            self._share_ip()
            return
        elif text == '.ping':
            self._share_ping()
        elif text == '.save':
            self._save_server()
        else:
            bs.chatmessage(text)
        bui.textwidget(edit=self._text_field, text='')
        self._recall_i = None
        self._clear_highlight()
        if get_save_chat_text():
            try:
                clear_saved_chat_text(_SAVED_CHAT_KEY)
            except Exception:
                pass

    def _share_ping(self) -> None:
        ms = _L.ping_ms
        if ms is None:
            bui.screenmessage('No ping yet', color=(1, 1, 0))
            bui.getsound('error').play()
            return
        bs.chatmessage(f'PING >>> ({round(ms)} ms)')

    def _share_ip(self) -> None:
        info = bs.get_connection_to_host_info_2()
        if info and info.address and info.port:
            bui.textwidget(edit=self._text_field,
                           text=f'{info.address}:{info.port}')
        else:
            bui.getsound('error').play()

    def _copy_ip(self) -> None:
        if _L.connected and bui.clipboard_is_supported():
            bui.clipboard_set_text(f'{_L.addr}:{_L.port}')
            bui.screenmessage(babase.Lstr(resource='copyConfirmText'),
                              color=(0, 1, 0))

    def _save_server(self) -> None:
        if not _L.connected or not _L.addr:
            bui.screenmessage('Join a server first', color=(1, 1, 0))
            bui.getsound('error').play()
            return
        name = _L.name or _L.addr
        try:
            status, old = favorites_save(_L.addr, _L.port, name)
        except Exception:
            _print_exception('favorites_save failed')
            bui.getsound('error').play()
            return
        history_record(_L.addr, _L.port, name, joined=False)
        sc = (self._geo_center('save'))
        try:
            self._fx.pulse(*sc)
            if status != 'exists':
                self._fx.burst(*sc)
        except Exception:
            pass
        if status == 'added':
            bui.getsound('gunCocking').play()
            bui.screenmessage(f'Saved: {name}  ({_L.addr}:{_L.port})',
                              color=(0, 1, 0))
        elif status == 'renamed':
            bui.getsound('ding').play()
            bui.screenmessage(f'Renamed favorite: {old} -> {name}',
                              color=(0.4, 0.9, 1))
        else:
            bui.getsound('click01').play()
            bui.screenmessage(f'Already in favorites: {name}',
                              color=(1, 1, 0.4))

    def _dock_visible_keys(self) -> List[str]:
        in_game = bool(bs.get_game_roster())
        return [k for k in self._dock_order
                if in_game or k != 'ip']

    def _clear_dock(self) -> None:
        for key in list(self._dock_btns):
            btn = self._dock_btns.pop(key)
            if btn.exists():
                btn.delete()
            card = self._dock_cards.pop(key, None)
            if card is not None:
                card.delete()
            icon = self._dock_icons.pop(key, None)
            if icon is not None and icon.exists():
                icon.delete()

    def _rebuild_dock(self) -> None:
        want = self._dock_visible_keys()
        if want == self._dock_shown and self._dock_btns:
            return
        self._clear_dock()
        pal = self._skin.pal
        root = self._root_widget
        slot = 0
        for key in self._dock_order:
            if key not in want:
                continue
            y = self._dock_top - slot * self._dock_step
            self._dock_pos[key] = y
            card = _Card(root, self._dock_x, y, self._dock_w,
                         self._dock_h, 6)
            card.recolor(pal['edge'], pal['head'])
            self._dock_cards[key] = card
            spec = dict(self._dock_specs[key])
            tex = spec.pop('tex', None)
            self._dock_btns[key] = bui.buttonwidget(
                parent=root, position=(self._dock_x, y),
                size=(self._dock_w, self._dock_h),
                texture=(bui.gettexture(tex) if tex is not None
                         else bui.gettexture('empty')),
                autoselect=True, textcolor=pal['text'], **spec)
            slot += 1
        self._dock_shown = want
        cx = self._dock_x + self._dock_w / 2
        for idx, key in ((0, 'save'), (1, 'list')):
            y = self._dock_pos.get(key)
            if y is not None:
                self._skin.fx.set_halo(idx, cx, y + self._dock_h / 2)
        self._sync_dock_attrs()

    def _sync_dock_attrs(self) -> None:
        btns = self._dock_btns
        self._style_btn = btns.get('style')
        self._ip_btn = btns.get('ip')
        self._save_btn = btns.get('save')
        self._list_btn = btns.get('list')
        self._cmd_btn = btns.get('cmd')
        items = [self._close_btn, self._ids_btn, self._style_btn,
                 self._ip_btn, self._save_btn, self._list_btn, self._cmd_btn]
        self._accent_btns = [b for b in items if b is not None]
        self._dock_tex_btns = [btns[k] for k in ('style', 'save', 'list')
                               if k in btns]

    def _sync_ids_button(self, in_game: bool) -> None:
        if in_game and self._ids_btn is None:
            pal = self._skin.pal
            self._ids_card = _Card(self._root_widget, self._ids_x,
                                   self._ids_y, 160, 36, 10)
            self._ids_card.recolor(pal['edge'], pal['head'])
            self._ids_btn = bui.buttonwidget(
                parent=self._root_widget, position=(self._ids_x, self._ids_y),
                size=(160, 36), texture=bui.gettexture('empty'),
                label=get_lang_text('ServerManager.updatePlayerIds'),
                textcolor=pal['text'], text_scale=0.6, enable_sound=True,
                autoselect=True, on_activate_call=self._update_player_ids)
            return
        if not in_game and self._ids_btn is not None:
            try:
                if self._ids_btn.exists():
                    self._ids_btn.delete()
            except Exception:
                pass
            self._ids_btn = None
            try:
                if self._ids_card is not None:
                    self._ids_card.delete()
            except Exception:
                pass
            self._ids_card = None

    def _open_settings(self) -> None:
        self._popup(
            'settings', self._style_btn,
            ['theme', 'ids_cmd'],
            [get_lang_text('ServerManager.themeOption'),
             get_lang_text('ServerManager.idsCommandOption')],
            'theme', narrow=True)

    def _settings_choice(self, choice: str) -> None:
        if choice == 'theme':
            self._on_style_press()
        elif choice == 'ids_cmd':
            self._edit_ids_command()

    def _ids_command(self) -> str:
        value = str(babase.app.config.get(_CFG_IDS_COMMAND, '/list')).strip()
        return value or '/list'

    def _set_ids_command(self, value: str) -> None:
        name = str(value or '').strip()
        if not name:
            return
        babase.app.config[_CFG_IDS_COMMAND] = name
        babase.app.config.commit()
        bui.getsound('ding').play()
        bui.screenmessage(f'{get_lang_text("ServerManager.idsCommandOption")}: '
                          f'{name}', color=(0.4, 1.0, 0.6))

    def _edit_ids_command(self) -> None:
        _CategoryPopup(
            position=self._root_widget.get_screen_space_center(),
            title_key='ServerManager.idsCommandOption',
            hint_key='ServerManager.idsCommandHint',
            sub_key='ServerManager.idsCommandDesc',
            initial=self._ids_command(),
            on_value=self._set_ids_command)

    def _update_player_ids(self) -> None:
        try:
            self._ids_msgs: List[str] = []
            self._ids_start = time.time()
            self._ids_last = len(bs.get_chat_messages())
            bs.chatmessage(self._ids_command())
            bui.getsound('deek').play()
            bui.screenmessage(get_lang_text('ServerManager.updatePlayerIds'),
                              color=(0.6, 0.9, 1.0))
            self._ids_timer: Any = bui.AppTimer(
                0.4, bui.WeakCallStrict(self._poll_ids), repeat=True)
        except Exception:
            _print_exception('player id update failed')

    def _poll_ids(self) -> None:
        try:
            if (not self._root_widget.exists()
                    or time.time() - self._ids_start > 15.0):
                self._ids_timer = None
                return
            msgs = bs.get_chat_messages()
            if len(msgs) <= self._ids_last:
                return
            new = list(msgs[self._ids_last:])
            self._ids_last = len(msgs)
            done = False
            command = self._ids_command().lower()
            sentinels = (command, command.lstrip('/'))
            for msg in new:
                tail = (msg.split(': ')[1].strip().lower()
                        if ': ' in msg else '')
                if tail in sentinels:
                    done = True
                    break
                if ('Server' in msg or 'PLAYER-ID' in msg
                        or 'CLIENT-ID' in msg or '|' in msg):
                    self._ids_msgs.append(msg)
            if done:
                self._ids_timer = None
                update_player_ids_from_list('\n'.join(self._ids_msgs),
                                            self._player_ids)
                bui.getsound('ding').play()
                self._rebuild_roster()
        except Exception:
            self._ids_timer = None
            _print_exception('player id poll failed')

    def _geo_center(self, key: str):
        x = self._dock_x + self._dock_w / 2
        y = self._dock_pos.get(key)
        if y is None:
            return (x, self._geo['cy1'])
        return (x, y + self._dock_h / 2)

    def _remember_section(self, key: str) -> None:
        try:
            babase.app.config[_CFG_SECTION] = key
            babase.app.config.commit()
        except Exception:
            pass

    def _toggle_section(self, key: str) -> None:
        self._remember_section(key)
        self._open_section(key)

    def _open_section(self, key: str, profile: Optional[str] = None,
                      display: Optional[str] = None,
                      cid: Any = None, sound: bool = True) -> None:
        self._close_section()
        self._profile_name = profile
        self._profile_display = display or profile or ''
        self._profile_cid = cid
        g = self._geo
        self._sec_x = g['chat_x'] + 5
        self._sec_y = g['cy0'] + 5
        self._sec_w = g['chat_w'] - 10
        self._sec_h = g['ch'] - 10
        self._sec_var_state = None
        try:
            bui.scrollwidget(edit=self._scroll, position=(self._sec_x, -4000))
        except Exception:
            pass
        self._section_key = key
        if sound:
            bui.getsound('swish').play()
        try:
            getattr(self, '_build_section_' + key)()
        except Exception:
            _print_exception('section build failed')

    def _close_section(self) -> None:
        self._section_key = None
        if self._menu_popup is not None:
            try:
                self._menu_popup.on_popup_cancel()
            except Exception:
                pass
            self._menu_popup = None
        if self._cat_dd is not None:
            try:
                self._cat_dd.delete()
            except Exception:
                pass
            self._cat_dd = None
        for card, _kind in self._section_cards:
            try:
                card.delete()
            except Exception:
                pass
        for wdg in self._section_widgets:
            try:
                if wdg.exists():
                    wdg.delete()
            except Exception:
                pass
        try:
            g = self._geo
            bui.scrollwidget(edit=self._scroll,
                             position=(g['chat_x'] + 5, g['cy0'] + 5))
        except Exception:
            pass
        self._section_btns = []
        self._section_texts = []
        self._section_cards = []
        self._section_widgets = []
        self._sec_scrolls = []
        self._sec_hints = []
        self._sec_variant_btns = []
        self._sec_variant_cards = []
        self._name_field = None
        self._template_field = None
        self._ph_btn = None
        self._profile_name = None
        self._profile_display = ''
        self._profile_cid = None
        self._profile_img = None
        self._profile_line = None
        self._profile_line2 = None
        self._profile_line3 = None
        self._profile_line_xy = (0.0, 0.0)
        self._profile_spinner = None
        self._profile_copyables = []
        self._section_images = []
        self._edit_commands = []
        self._edit_order = []
        self._edit_rows = {}
        self._edit_scroll = None
        self._profile_token += 1

    def _section_panel(self, x: float, y: float, w: float, h: float,
                       kind: str, r: float = 8.0) -> _Card:
        card = _Card(self._root_widget, x, y, w, h, r)
        fill, edge = _kind_colors(self._skin.pal)[kind]
        card.recolor(edge, fill)
        self._section_cards.append((card, kind))
        return card

    def _section_button(self, label: str, x: float, y: float, bw: float,
                        bh: float, callback,
                        extra_cards: Optional[List[Any]] = None
                        ) -> bui.Widget:
        pal = self._skin.pal
        card = self._section_panel(x, y, bw, bh, 'head')
        if extra_cards is not None:
            extra_cards.append(card)
        btn = bui.buttonwidget(
            parent=self._root_widget, position=(x, y), size=(bw, bh),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7,
            on_activate_call=callback)
        self._section_widgets.append(btn)
        self._section_btns.append(btn)
        return btn

    def _section_field(self, x: float, y: float, w: float, hint: str,
                       max_chars: int) -> bui.Widget:
        self._section_panel(x, y, w, 30, 'field')
        fw = w - 8
        field = bui.textwidget(
            parent=self._root_widget, position=(x + 8, y), size=(fw, 30),
            editable=True, text='', maxwidth=fw - 36, max_chars=max_chars,
            h_align='left', v_align='center', autoselect=True,
            shadow=0.3, flatness=1.0, color=(1, 1, 1), description=hint)
        hint_w = bui.textwidget(
            parent=self._root_widget, position=(x + 12, y + 15), size=(0, 0),
            text=hint, scale=0.7, color=(0.8, 0.9, 1.0, 0.55),
            h_align='left', v_align='center')
        self._section_widgets.append(field)
        self._section_widgets.append(hint_w)
        self._sec_hints.append((hint_w, field, hint))
        return field

    def _section_refresh_hints(self) -> None:
        for hint, field, text in self._sec_hints:
            try:
                if not (hint.exists() and field.exists()):
                    continue
                has = bool(str(bui.textwidget(query=field) or ''))
                bui.textwidget(edit=hint, text='' if has else text)
            except Exception:
                pass

    def _section_label(self, section: str) -> str:
        return (get_lang_text(section)
                if section.startswith('ServerManager.section.') else section)

    def _build_section_commands(self) -> None:
        self._sec_section = 'ServerManager.section.custom'
        self._sec_variants = []
        self._sec_color_format = 'space'
        pal = self._skin.pal
        x0, y0 = self._sec_x, self._sec_y
        pad = 6
        cw = self._sec_w - 2 * pad
        cur = y0 + self._sec_h - 4

        def take(hh: float, gap: float = 4.0) -> float:
            nonlocal cur
            cur -= hh
            y = cur
            cur -= gap
            return y

        t = bui.textwidget(
            parent=self._root_widget, position=(x0 + pad, take(20)),
            size=(cw, 20), text=get_lang_text('ServerManager.addCommand'),
            scale=0.8, h_align='center', v_align='center',
            maxwidth=cw - 8, color=pal['text'])
        self._section_widgets.append(t)
        self._section_texts.append((t, 'text'))

        self._sec_sections = self._section_sections()
        if self._sec_section not in self._sec_sections:
            self._sec_section = self._sec_sections[0]
        self._cat_dd = _SectionDropdown(
            parent=self._root_widget, choices=self._section_dd_choices(),
            selected_index=self._sec_sections.index(self._sec_section),
            position=(x0 + pad, take(30)), size=(cw, 30),
            color=pal['card'], textcolor=pal['text'],
            accent_color=pal['accent'],
            on_value_change=self._section_pick_category)
        self._cat_dd.apply_theme(pal)

        self._name_field = self._section_field(
            x0 + pad, take(30), cw,
            get_lang_text('ServerManager.commandName'), 50)

        templ_w = cw - 42
        y_tpl = take(30)
        self._template_field = self._section_field(
            x0 + pad, y_tpl, templ_w,
            get_lang_text('ServerManager.commandCommand'), 100)
        self._ph_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(x0 + pad + cw - 34, y_tpl), size=(32, 30), label='',
            texture=bui.gettexture('ouyaYButton'), color=(1, 1, 1),
            autoselect=True, on_activate_call=self._section_show_placeholder)
        self._section_widgets.append(self._ph_btn)

        self._sec_slot_x = x0 + pad
        self._sec_slot_y = take(30)

        bw = (cw - 8) / 2
        self._section_button(get_lang_text('Replay.save'), x0 + pad, y0 + 6,
                             bw, 30, self._section_save)
        self._section_button(get_lang_text('Replay.cancel'),
                             x0 + pad + bw + 8, y0 + 6, bw, 30,
                             self._close_section)
        self._section_refresh_variants()

    def _build_section_list(self) -> None:
        pal = self._skin.pal
        x0, y0 = self._sec_x, self._sec_y
        pad = 6
        cw = self._sec_w - 2 * pad
        bottom = y0 + 6
        limit = y0 + self._sec_h - 6
        if self._profile_name:
            self._build_profile_header(x0 + pad, limit - self.PROFILE_HEAD_H, cw)
            limit -= self.PROFILE_HEAD_H
            bottom += 15
            bottom -= 10
            limit -= 10
        scroll = bui.scrollwidget(
            parent=self._root_widget, position=(x0 + pad - 9, bottom),
            size=(cw + 13, limit - bottom), color=pal['accent'],
            border_opacity=0.0, center_small_content_horizontally=False)
        self._section_widgets.append(scroll)
        self._sec_scrolls.append(scroll)
        col = bui.columnwidget(parent=scroll, border=0, left_border=0,
                               margin=0)
        if self._profile_name:
            bui.containerwidget(edit=col, position=(0, 15))
        row_w = cw - 6
        card_x = 15.0
        card_w = cw - 44
        by_section: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {}
        data = _load_commands_data()
        self._list_commands = data['commands']
        self._list_order = list(data['section_order'])
        for idx, cmd in enumerate(self._list_commands):
            key = cmd.get('section', 'ServerManager.section.custom')
            by_section.setdefault(key, []).append((idx, cmd))
        order = [s for s in data['section_order'] if s in by_section]
        order += [s for s in by_section if s not in order]

        for section in order:
            head = bui.containerwidget(parent=col, size=(row_w, 39),
                                       background=False)
            t = bui.textwidget(
                parent=head, position=(0, 11), size=(row_w, 18),
                text=self._section_label(section), scale=0.9,
                h_align='left', v_align='center', maxwidth=row_w - 6,
                color=pal['light'])
            self._section_texts.append((t, 'light'))
            for _idx, cmd in by_section[section]:
                card_row = bui.containerwidget(parent=col, size=(row_w, 50),
                                               background=False)
                tpl = bui.textwidget(
                    parent=card_row, position=(-55, 2), size=(row_w, 14),
                    text=cmd['template'], scale=0.55, h_align='left',
                    v_align='center', maxwidth=270,
                    color=(0.8, 0.9, 1.0, 0.55))
                self._section_widgets.append(tpl)
                card = _Card(card_row, card_x, 18, card_w, 30, 6)
                fill, edge = _kind_colors(pal)['head']
                card.recolor(edge, fill)
                self._section_cards.append((card, 'head'))
                btn = bui.buttonwidget(
                    parent=card_row, position=(card_x, 18),
                    size=(card_w, 30), texture=bui.gettexture('empty'),
                    label=cmd['name'], autoselect=True,
                    textcolor=pal['text'], text_scale=0.6,
                    on_activate_call=bui.CallStrict(self._run_command, cmd))
                self._section_btns.append(btn)

    def _build_profile_header(self, x: float, y: float, w: float) -> None:
        pal = self._skin.pal
        h = float(self.PROFILE_HEAD_H)
        card = _Card(self._root_widget, x, y, w, h, 10)
        fill, edge = _kind_colors(pal)['card']
        card.recolor(edge, fill)
        self._section_cards.append((card, 'card'))

        img_size = 60.0
        self._profile_img = bui.imagewidget(
            parent=self._root_widget,
            position=(x + 10, y + (h - img_size) / 2),
            size=(img_size, img_size), texture=bui.gettexture('neoSpazIcon'),
            tint_texture=bui.gettexture('neoSpazIconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=(1, 1, 1), tint2_color=(0.6, 0.6, 0.6))
        self._section_widgets.append(self._profile_img)

        tx = x + 10 + img_size + 12 - 30
        rows = [
            (tx + 40, y + 60, 0.62, 'text',
             self._profile_display or self._profile_name or '', False),
            (tx - 63, y + 43, 0.38, 'light', '', True),
            (tx - 63, y + 30, 0.38, 'light', '', True),
            (tx - 63, y + 16, 0.38, 'light', '', True),
        ]
        self._profile_line: Any = None
        self._profile_line2: Any = None
        self._profile_line3: Any = None
        self._profile_copyables: List[Tuple[bui.Widget, bool]] = []
        for i, (rx, ry, scale, role, text, has_label) in enumerate(rows):
            rw = w - (rx - x) - 12
            mw = 70.0 if i == 0 else rw
            t = bui.textwidget(
                parent=self._root_widget, position=(rx, ry),
                size=(rw, 16), text=text, scale=scale,
                h_align='left', v_align='center', maxwidth=mw,
                color=pal[role], selectable=True, click_activate=True)
            bui.textwidget(edit=t, on_activate_call=bui.CallStrict(
                self._copy_profile_row, len(self._profile_copyables)))
            self._profile_copyables.append((t, has_label))
            self._section_widgets.append(t)
            self._section_texts.append((t, role))
            if i == 1:
                self._profile_line = t
                self._profile_line_xy = (rx, ry)
            elif i == 2:
                self._profile_line2 = t
            elif i == 3:
                self._profile_line3 = t
        cid = '' if self._profile_cid is None else f'CID: {self._profile_cid}'
        t = bui.textwidget(
            parent=self._root_widget, position=(x + w - 100, y + 57),
            size=(120, 16), text=cid, scale=0.5, h_align='right',
            v_align='center', color=pal['light'], selectable=True,
            click_activate=True)
        bui.textwidget(edit=t, on_activate_call=bui.CallStrict(
            self._copy_profile_row, len(self._profile_copyables)))
        self._profile_copyables.append((t, True))
        self._section_widgets.append(t)
        self._section_texts.append((t, 'light'))
        pid = self._player_ids.get(str(self._profile_cid))
        pid = f'PID: {pid}' if pid is not None else ''
        pt = bui.textwidget(
            parent=self._root_widget, position=(x + w - 100, y + 43),
            size=(120, 16), text=pid, scale=0.5, h_align='right',
            v_align='center', color=pal['light'], selectable=True,
            click_activate=True)
        bui.textwidget(edit=pt, on_activate_call=bui.CallStrict(
            self._copy_profile_row, len(self._profile_copyables)))
        self._profile_copyables.append((pt, True))
        self._section_widgets.append(pt)
        self._section_texts.append((pt, 'light'))
        link = bui.textwidget(
            parent=self._root_widget, position=(x + w - 125, y + 9),
            size=(160, 16),
            text=get_lang_text('ServerManager.viewFullProfile'), scale=0.42,
            h_align='right', v_align='center', color=pal['accent'],
            selectable=True, click_activate=True,
            on_activate_call=self._open_full_profile)
        self._section_widgets.append(link)
        self._section_texts.append((link, 'accent'))
        divider = bui.imagewidget(
            parent=self._root_widget, position=(x + w - 88, y + 8),
            size=(76, 1), texture=bui.gettexture('white'),
            color=pal['accent'])
        self._section_widgets.append(divider)
        self._section_images.append((divider, 'accent'))
        self._profile_spinner = spinner(
            parent=self._root_widget, position=(tx + 56, y + 27),
            size=(22, 22), color=(1, 1, 1), visible=True)
        self._section_widgets.append(self._profile_spinner)
        self._fetch_profile_header()

    def _fetch_profile_header(self) -> None:
        name = self._profile_name
        if not name:
            return
        self._profile_token += 1
        token = self._profile_token

        def run() -> None:
            result: Any = None
            from ._network import api
            lookups: List[Tuple[str, Dict[str, Any]]] = [
                ('accounts_fetch', {'v2': name}),
                ('accounts_preview', {'pb': name}),
            ]
            for endpoint, params in lookups:
                label = f'{endpoint} {params}'
                parsed: Any = None
                status = 0
                try:
                    parsed, status = api(endpoint, params)
                except Exception:
                    _print_exception('profile header fetch failed')
                    continue
                payload = parsed if isinstance(parsed, dict) else {}
                result = None
                if status == 200:
                    if isinstance(payload.get('result'), dict):
                        result = payload['result']
                    elif payload.get('name'):
                        result = payload
                if result is not None:
                    break

            def apply() -> None:
                if token != self._profile_token:
                    return
                if not self._root_widget.exists():
                    return
                try:
                    if (self._profile_line is None
                            or not self._profile_line.exists()):
                        return
                    if result is None:
                        self._set_profile_spinner(False)
                        self._profile_data = None
                        lx, ly = self._profile_line_xy
                        bui.textwidget(
                            edit=self._profile_line,
                            position=(lx, ly - 10),
                            text=get_lang_text(
                                'ProfileSearchWindow.Error.accountNotFound'))
                        return
                    self._render_profile_header(result)
                except Exception:
                    _print_exception('profile header render failed')

            babase.pushcall(apply, from_other_thread=True)

        threading.Thread(target=run, daemon=True).start()

    def _set_profile_spinner(self, visible: bool) -> None:
        if self._profile_spinner is None or not self._profile_spinner.exists():
            return
        try:
            spinner_set_visible(self._profile_spinner, visible)
        except Exception:
            pass

    def _copy_profile_row(self, index: int) -> None:
        try:
            widget, has_label = self._profile_copyables[index]
            text = str(bui.textwidget(query=widget) or '').strip()
        except Exception:
            return
        if has_label and ':' in text:
            text = text.split(':', 1)[1].strip()
        if not text:
            return
        try:
            bui.clipboard_set_text(text)
            bui.screenmessage(get_lang_text('Global.copiedToClipboard'),
                              color=(0, 1, 0))
            bui.getsound('dingSmall').play()
        except Exception:
            _print_exception('profile copy failed')

    def _open_full_profile(self) -> None:
        if not self._profile_name:
            return
        from ._profile import ProfileSearchWindow
        bui.getsound('swish').play()
        ProfileSearchWindow(self._root_widget, v2=self._profile_name)

    def _render_profile_header(self, data: Dict[str, Any]) -> None:
        self._set_profile_spinner(False)
        ext = data.get('external_info') or {}
        gp = ext.get('gameProfile') or {}
        profile = (ext.get('bsAccountInfo') or {}).get('profile') or {}

        name = f'{V2_LOGO}{self._profile_name}' if self._profile_name else ''
        self._profile_data = data
        account_id = str(data.get('account_id') or 'Unknown')
        raw_pb = str(data.get('account_pb') or '')
        pb = raw_pb if raw_pb.startswith('pb-') else 'Unknown'
        bui.textwidget(edit=self._profile_line,
                       text=f'Name: {name}')
        if self._profile_line2 is not None and self._profile_line2.exists():
            bui.textwidget(edit=self._profile_line2,
                           text=f'ID: {account_id}')
        if self._profile_line3 is not None and self._profile_line3.exists():
            bui.textwidget(edit=self._profile_line3, text=f'PB: {pb}')

        if self._profile_img is None or not self._profile_img.exists():
            return
        from ._character import parse_color
        char_name = str(profile.get('character')
                         or gp.get('active_character') or 'Spaz')
        color = parse_color(profile.get('color')
                            or gp.get('active_color') or [1, 1, 1])
        highlight = parse_color(profile.get('highlight')
                                or gp.get('active_highlight') or [0.5, 0.5, 0.5])
        key = resolve_character_key(char_name)
        try:
            bui.imagewidget(
                edit=self._profile_img, texture=bui.gettexture(f'{key}Icon'),
                tint_texture=bui.gettexture(f'{key}IconColorMask'),
                mask_texture=bui.gettexture('characterIconMask'),
                tint_color=color, tint2_color=highlight)
        except Exception:
            _print_exception('profile header preview failed')

    def _run_command(self, cmd: Dict[str, Any]) -> None:
        template = str(cmd.get('template', ''))
        variants = _normalize_variants(cmd.get('variants', []))
        color_format = _normalize_color_format(
            cmd.get('color_format', 'space'))
        self._resolve_template(template, variants, color_format, cmd)

    def _profile_pb_id(self) -> str:
        data = self._profile_data or {}
        value = str(data.get('account_pb') or '').strip()
        if not value or value == 'Unknown' or not value.startswith('pb-'):
            return ''
        return value

    def _profile_ballistica_id(self) -> str:
        data = self._profile_data or {}
        value = str(data.get('account_id') or '').strip()
        if not value or value == 'Unknown':
            return ''
        return value

    def _resolve_template(self, template: str, variants, color_format,
                          cmd=None) -> None:
        needs_player = any(p in template for p in (
            '{client_id}', '{player_id}', '{account}', '{name}',
            '{pb_id}', '{ballistica_id}'))
        if needs_player:
            if self._profile_cid is None:
                bui.screenmessage(
                    get_lang_text('ServerManager.noPlayerSelected'),
                    color=(1.0, 0.5, 0.5))
                bui.getsound('error').play()
                return
            template = template.replace('{client_id}', str(self._profile_cid))
            pid = self._player_ids.get(str(self._profile_cid))
            template = template.replace(
                '{player_id}', str(pid) if pid is not None else '')
            template = template.replace('{account}',
                                        str(self._profile_name or ''))
            template = template.replace('{name}',
                                        str(self._profile_display or ''))
            pb = self._profile_pb_id()
            if pb:
                template = template.replace('{pb_id}', pb)
            bal_id = self._profile_ballistica_id()
            if bal_id:
                template = template.replace('{ballistica_id}', bal_id)
        if '{variant}' in template and variants:
            _VariantPickPopup(
                self, variants,
                bui.CallPartial(self._template_with_variant, template, variants,
                                color_format, cmd), cmd)
            return
        n_colors = template.count('{color}')
        n_reasons = template.count('{reason}')
        extras: List[Tuple[str, str]] = []
        if '{pb_id}' in template:
            extras.append(('pb_id', get_lang_text(
                'ServerManager.placeholder.pbId')))
        if '{ballistica_id}' in template:
            extras.append(('ballistica_id', get_lang_text(
                'ServerManager.placeholder.ballisticaId')))
        if n_colors + n_reasons + len(extras) > 1 or extras:
            _CommandArgsPopup(self, template, color_format,
                              self._insert_resolved, extras)
            return
        if n_colors == 1:
            _ColorPickPopup(
                self, color_format,
                bui.CallPartial(self._template_with_color, template,
                                variants, color_format, cmd))
            return
        if n_reasons == 1:
            _CategoryPopup(
                position=self._root_widget.get_screen_space_center(),
                title_key='ServerManager.reasonTitle',
                hint_key='ServerManager.reasonHint',
                sub_key='ServerManager.reasonDescription',
                on_value=bui.CallPartial(self._template_with_reason, template,
                                         variants, color_format, cmd))
            return
        self._insert_resolved(template)

    def _template_with_variant(self, template: str, variants, color_format,
                               cmd, value: str) -> None:
        text = template.replace('{variant}', str(value))
        self._resolve_template(text, variants, color_format, cmd)

    def _template_with_color(self, template: str, variants, color_format,
                             cmd, color_text: str) -> None:
        text = template.replace('{color}', color_text)
        self._resolve_template(text, variants, color_format, cmd)

    def _template_with_reason(self, template: str, variants, color_format,
                              cmd, value: str) -> None:
        text = template.replace('{reason}', str(value))
        self._resolve_template(text, variants, color_format, cmd)

    def _insert_resolved(self, text: str) -> None:
        if not lparty_config:
            load_lparty_config()
        direct = bool(lparty_config.get(
            CFG_NAME_SERVER_MANAGER_SEND_DIRECTLY, False))
        if direct:
            try:
                bs.chatmessage(text)
            except Exception:
                _print_exception('command send failed')
            bui.getsound('deek').play()
            bui.screenmessage(
                get_lang_text('ServerManager.commandApplied'),
                color=(0.3, 1.0, 0.6))
            return
        if self._text_field is None or not self._text_field.exists():
            return
        bui.textwidget(edit=self._text_field, text=text)
        bui.getsound('deek').play()
        bui.screenmessage(
            get_lang_text('ServerManager.commandInserted'),
            color=(0.3, 1.0, 0.6))

    def _build_section_edit(self) -> None:
        pal = self._skin.pal
        x0, y0 = self._sec_x, self._sec_y
        pad = 6
        cw = self._sec_w - 2 * pad
        bottom = y0 + 6
        limit = y0 + self._sec_h - 6
        scroll = bui.scrollwidget(
            parent=self._root_widget, position=(x0 + pad - 9, bottom),
            size=(cw + 13, limit - bottom), color=pal['accent'],
            border_opacity=0.0, center_small_content_horizontally=False)
        self._section_widgets.append(scroll)
        self._sec_scrolls.append(scroll)
        self._edit_scroll = scroll
        self._edit_rows = {}
        col = bui.columnwidget(parent=scroll, border=0, left_border=0,
                               margin=0)

        data = _load_commands_data()
        self._edit_commands = data['commands']
        self._edit_order = list(data['section_order'])
        by_section: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {}
        for idx, cmd in enumerate(self._edit_commands):
            key = cmd.get('section', 'ServerManager.section.custom')
            by_section.setdefault(key, []).append((idx, cmd))
        order = [s for s in self._edit_order if s in by_section]
        order += [s for s in by_section if s not in order]

        row_w = cw - 6
        card_x = 15.0
        act_w = 30.0
        gap = 6.0
        act_total = 2 * act_w + gap
        card_w = cw - 44 - act_total
        for section in order:
            head = bui.containerwidget(parent=col, size=(row_w, 39),
                                       background=False)
            t = bui.textwidget(
                parent=head, position=(0, 11), size=(row_w, 18),
                text=self._section_label(section), scale=0.9,
                h_align='left', v_align='center', maxwidth=row_w - 6,
                color=pal['light'])
            self._section_texts.append((t, 'light'))
            hbtn = bui.buttonwidget(
                parent=head, position=(0, 6), size=(row_w, 24),
                texture=bui.gettexture('empty'), label='', autoselect=True,
                enable_sound=True,
                on_activate_call=bui.CallStrict(self._edit_category, section))
            self._section_widgets.append(hbtn)
            items = by_section[section]
            for local_i, (idx, cmd) in enumerate(items):
                card_row = bui.containerwidget(parent=col, size=(row_w, 50),
                                               background=False)
                self._edit_rows[idx] = card_row
                tpl = bui.textwidget(
                    parent=card_row, position=(-55, 2), size=(row_w, 14),
                    text=cmd['template'], scale=0.55, h_align='left',
                    v_align='center', maxwidth=270,
                    color=(0.8, 0.9, 1.0, 0.55))
                self._section_widgets.append(tpl)
                card = _Card(card_row, card_x, 18, card_w, 30, 6)
                fill, edge = _kind_colors(pal)['head']
                card.recolor(edge, fill)
                self._section_cards.append((card, 'head'))
                btn = bui.buttonwidget(
                    parent=card_row, position=(card_x, 18),
                    size=(card_w, 30), texture=bui.gettexture('empty'),
                    label=cmd['name'], autoselect=True,
                    textcolor=pal['text'], text_scale=0.6,
                    on_activate_call=bui.CallStrict(self._edit_open, idx))
                self._section_btns.append(btn)
                ax = card_x + card_w + gap
                self._edit_action_btn(card_row, ax, bui.SpecialChar.UP_ARROW,
                                      local_i > 0, pal,
                                      bui.CallStrict(self._edit_move, idx, -1))
                ax += act_w + gap
                self._edit_action_btn(
                    card_row, ax, bui.SpecialChar.DOWN_ARROW,
                    local_i < len(items) - 1, pal,
                    bui.CallStrict(self._edit_move, idx, 1))

        bui.textwidget(parent=col, text='', size=(row_w, 12))
        div_row = bui.containerwidget(parent=col, size=(row_w, 11),
                                      background=False)
        div = bui.imagewidget(
            parent=div_row, texture=bui.gettexture('white'),
            size=(row_w - 20, 1), position=(10, 5), color=pal['accent'])
        self._section_images.append((div, 'accent'))
        r_row = bui.containerwidget(parent=col, size=(row_w, 46),
                                    background=False)
        self._edit_row_button(
            r_row, get_lang_text('ServerManager.restoreDefaults'), card_x, 8,
            cw - 44, 30, self._edit_restore_prompt, pal, danger=True)

        target = self._edit_focus
        self._edit_focus = None
        row = self._edit_rows.get(target) if target is not None else None
        if row is not None and row.exists():
            try:
                bui.containerwidget(edit=scroll, visible_child=row)
            except Exception:
                _print_exception('edit scroll failed')
            babase.apptimer(0.2, bui.WeakCallStrict(self._edit_scroll_fx, row))

    def _edit_scroll_fx(self, row) -> None:
        try:
            if row is None or not row.exists():
                return
            sc = row.get_screen_space_center()
            rc = self._root_widget.get_screen_space_center()
            lx = self._W / 2.0 + (sc[0] - rc[0]) / self._scale
            ly = self._H / 2.0 + (sc[1] - rc[1]) / self._scale
            self._fx.pulse(lx, ly)
            self._fx.burst(lx, ly)
        except Exception:
            pass

    def _edit_row_button(self, parent, label: str, x: float, y: float,
                         w: float, h: float, callback, pal,
                         danger: bool = False) -> bui.Widget:
        card = _Card(parent, x, y, w, h, 8)
        if danger:
            card.recolor((0.75, 0.18, 0.18), (0.42, 0.07, 0.07))
        else:
            fill, edge = _kind_colors(pal)['head']
            card.recolor(edge, fill)
            self._section_cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=parent, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label, autoselect=True,
            textcolor=pal['text'], text_scale=0.7, on_activate_call=callback)
        self._section_btns.append(btn)
        return btn

    def _edit_action_btn(self, parent, x: float, label, enabled: bool, pal,
                         callback) -> None:
        if not enabled:
            return
        card = _Card(parent, x, 18.0, 30.0, 30.0, 6)
        fill, edge = _kind_colors(pal)['head']
        card.recolor(edge, fill)
        self._section_cards.append((card, 'head'))
        btn = bui.buttonwidget(
            parent=parent, position=(x, 18), size=(30.0, 30.0),
            texture=bui.gettexture('empty'),
            label=(label if isinstance(label, str) else special_char(label)),
            autoselect=True, color=pal['accent'], textcolor=pal['text'],
            text_scale=0.7, on_activate_call=callback)
        self._section_btns.append(btn)

    def _edit_open(self, index: int) -> None:
        if not (0 <= index < len(self._edit_commands)):
            return
        _CommandEditPopup(self, index, self._edit_commands[index])

    def _edit_move(self, index: int, direction: int) -> None:
        if not (0 <= index < len(self._edit_commands)):
            return
        section = self._edit_commands[index].get(
            'section', 'ServerManager.section.custom')
        same = [i for i, c in enumerate(self._edit_commands)
                if c.get('section', 'ServerManager.section.custom') == section]
        local = same.index(index)
        target = local + direction
        if not (0 <= target < len(same)):
            return
        other = same[target]
        self._edit_commands[index], self._edit_commands[other] = (
            self._edit_commands[other], self._edit_commands[index])
        _save_commands(self._edit_commands, self._edit_order)
        bui.getsound('deek').play()
        self._edit_focus = other
        self._open_section('edit')

    def _edit_delete_confirm(self, index: int) -> None:
        if not (0 <= index < len(self._edit_commands)):
            return
        self._edit_commands.pop(index)
        _save_commands(self._edit_commands, self._edit_order)
        bui.getsound('shieldDown').play()
        self._open_section('edit')

    def _edit_category(self, section: str) -> None:
        _CategoryEditPopup(self, section)

    def _edit_rename_category(self, old: str, new: str) -> None:
        if not new or new == old:
            return
        for cmd in self._edit_commands:
            if cmd.get('section', 'ServerManager.section.custom') == old:
                cmd['section'] = new
        self._edit_order = [new if s == old else s
                            for s in self._edit_order]
        if new not in self._edit_order:
            self._edit_order.append(new)
        _save_commands(self._edit_commands, self._edit_order)
        bui.getsound('ding').play()
        self._open_section('edit')

    def _edit_delete_category(self, section: str) -> None:
        self._edit_commands = [
            c for c in self._edit_commands
            if c.get('section', 'ServerManager.section.custom') != section]
        self._edit_order = [s for s in self._edit_order if s != section]
        _save_commands(self._edit_commands, self._edit_order)
        bui.getsound('shieldDown').play()
        self._open_section('edit')

    def _edit_restore_prompt(self) -> None:
        message = '\n'.join(
            wrap_text(get_lang_text('ServerManager.confirmRestore'), 42))
        _ConfirmPopup(
            self, message, self._edit_reset,
            subtitle=get_lang_text('ServerManager.restoreDefaultsHint'))

    def _edit_reset(self) -> None:
        self._edit_commands = _default_commands()
        self._edit_order = _default_section_order()
        _save_commands(self._edit_commands, self._edit_order)
        bui.getsound('ding').play()
        self._open_section('edit')

    def _section_clear_variant_btns(self) -> None:
        for btn in self._sec_variant_btns:
            if btn in self._section_btns:
                self._section_btns.remove(btn)
            if btn in self._section_widgets:
                self._section_widgets.remove(btn)
            try:
                if btn.exists():
                    btn.delete()
            except Exception:
                pass
        self._sec_variant_btns = []
        for card in self._sec_variant_cards:
            if card in self._section_cards:
                self._section_cards.remove(card)
            try:
                card.delete()
            except Exception:
                pass
        self._sec_variant_cards = []

    def _section_refresh_variants(self) -> None:
        if self._section_key != 'commands':
            return
        template = str(bui.textwidget(query=self._template_field) or '')
        state = ('{variant}' in template, '{color}' in template)
        if state == self._sec_var_state:
            return
        self._sec_var_state = state
        self._section_clear_variant_btns()
        entries = []
        if state[0]:
            entries.append((get_lang_text('ServerManager.variants'),
                            self._section_show_variants))
        if state[1]:
            entries.append((get_lang_text('ServerManager.colorType'),
                            self._section_show_color))
        for i, (label, callback) in enumerate(entries):
            btn = self._section_button(
                label, self._sec_slot_x + i * 104, self._sec_slot_y, 96, 28,
                callback, extra_cards=self._sec_variant_cards)
            self._sec_variant_btns.append(btn)

    def _section_sections(self) -> List[str]:
        data = _load_commands_data()
        found = {c.get('section', 'ServerManager.section.custom')
                 for c in data['commands']}
        order = [s for s in data['section_order'] if s in found]
        order += sorted(found - set(order))
        return order or ['ServerManager.section.custom']

    def _section_dd_choices(self) -> List[str]:
        return ([self._section_label(s) for s in self._sec_sections] +
                [get_lang_text('ServerManager.newCategory')])

    def _section_pick_category(self, index: int, choice: str) -> None:
        del choice
        dd = self._cat_dd
        total = len(self._sec_sections)
        if index == total:
            _CategoryPopup(
                position=dd.root.get_screen_space_center(), delegate=self)
            if self._sec_section in self._sec_sections:
                dd.selected_index = self._sec_sections.index(self._sec_section)
                bui.textwidget(edit=dd.header_label,
                               text=dd.choices[dd.selected_index])
            return
        self._sec_section = self._sec_sections[index]

    def _set_section(self, section: str) -> None:
        if section and section not in self._sec_sections:
            self._sec_sections.append(section)
        self._sec_section = section
        dd = self._cat_dd
        if dd is None or not dd.exists():
            return
        dd.choices = self._section_dd_choices()
        dd.selected_index = self._sec_sections.index(section)
        dd.total_menu_h = dd.item_h * len(dd.choices) + dd.FOOT_PAD
        bui.textwidget(edit=dd.header_label,
                       text=dd.choices[dd.selected_index])

    def _section_show_placeholder(self) -> None:
        choices = ['player_id', 'client_id', 'pb_id', 'ballistica_id',
                   'account', 'name', 'color', 'variant', 'reason']
        keys = ['playerId', 'clientId', 'pbId', 'ballisticaId', 'account',
                'name', 'color', 'variant', 'reason']
        display = [get_lang_text('ServerManager.placeholder.' + k)
                   for k in keys]
        self._popup('sec_ph', self._ph_btn, choices, display, 'player_id')

    def _section_insert_placeholder(self, choice: str) -> None:
        template = str(bui.textwidget(query=self._template_field) or '')
        if '{}' in template:
            template = template.replace('{}', '{' + choice + '}')
        else:
            template = template + ' {' + choice + '}'
        bui.textwidget(edit=self._template_field, text=template)
        self._section_refresh_variants()
        bui.getsound('achievement').play()

    def _section_show_variants(self) -> None:
        template = ''
        try:
            template = str(bui.textwidget(query=self._template_field) or '')
        except Exception:
            pass
        _VariantNewPopup(self, {'template': template}, self._sec_variants,
                         self._section_variant_added, persist=False)

    def _section_variant_added(self, value: str) -> None:
        self._sec_variants = _normalize_variants(self._sec_variants)
        bui.screenmessage(
            f'{get_lang_text("ServerManager.variants")}: {value}',
            color=(0.4, 1.0, 0.6))

    def _set_variants(self, variants) -> None:
        self._sec_variants = _normalize_variants(variants)

    def _section_show_color(self) -> None:
        choices = ['space', 'comma_space', 'comma']
        display = [get_lang_text(_COLOR_FORMATS[c]) for c in choices]
        self._popup('sec_color', self._root_widget, choices, display,
                    self._sec_color_format)

    def _section_set_color_format(self, fmt: str) -> None:
        self._sec_color_format = _normalize_color_format(fmt)

    def _section_save(self) -> None:
        name = str(bui.textwidget(query=self._name_field) or '').strip()
        template = str(bui.textwidget(query=self._template_field) or '').strip()
        if not name or not template:
            bui.getsound('error').play()
            return
        data = _load_commands_data()
        data['commands'].append({
            'name': name, 'template': template, 'key': None,
            'section': self._sec_section,
            'variants': _normalize_variants(self._sec_variants),
            'color_format': _normalize_color_format(self._sec_color_format),
        })
        _save_commands(data['commands'], data['section_order'])
        bui.getsound('ding').play()
        bui.screenmessage(f'{get_lang_text("Replay.save")}: {name}',
                          color=(0.4, 1.0, 0.6))
        self._remember_section('list')
        self._open_section('list')

    def _popup(self, kind: str, widget, choices: List[str],
               display: List[str], current: str,
               narrow: bool = False) -> None:
        self._popup_type = kind
        pal = self._skin.pal
        extra = dict(width=175.0, maxwidth=175.0) if narrow else {}
        self._menu_popup = ThemedPopupMenu(
            position=widget.get_screen_space_center(), scale=_popup_scale(),
            choices=choices, choices_display=_creat_Lstr_list(display),
            current_choice=current, delegate=self, bg_color=pal['card'],
            text_color=pal['text'], scroll_color=pal['accent'], **extra)

    def popup_menu_closing(self, _popup_window) -> None:
        self._menu_popup = None

    def popup_menu_selected_choice(self, popup_window, choice: str) -> None:
        del popup_window
        t = self._popup_type
        try:
            if t == 'member':
                self._member_choice(choice)
            elif t in ('style', 'theme'):
                self._style_choice(choice)
            elif t == 'sec_ph':
                self._section_insert_placeholder(choice)
            elif t == 'sec_color':
                self._section_set_color_format(choice)
            elif t == 'settings':
                self._settings_choice(choice)
        except Exception:
            _print_exception('popup choice failed')

    def _on_member_press(self, cid, is_host: bool, widget, name: str) -> None:
        self._popup_cid = cid
        self._popup_is_host = is_host
        self._popup_name = name
        host_session = bs.get_foreground_host_session() is not None
        info = bs.get_connection_to_host_info_2()
        choices, disp = [], []
        if host_session or (info is not None and info.build_number >= 14248):
            choices.append('kick')
            disp.append('Kick' if host_session else 'Kick vote')
        for cmd in ('kick', 'ban', 'ipban', 'mute', 'kill'):
            choices.append('c_' + cmd)
            disp.append(f'Chat: /{cmd}')
        choices.append('copy')
        disp.append('Copy name')
        self._popup('member', widget, choices, disp, choices[0])

    def _member_choice(self, choice: str) -> None:
        cid = self._popup_cid
        if choice == 'kick':
            if self._popup_is_host:
                bui.getsound('error').play()
                bui.screenmessage(
                    babase.Lstr(resource='internal.cantKickHostError'),
                    color=(1, 0, 0))
            elif cid is not None:
                if not bs.disconnect_client(cid, ban_time=5 * 60):
                    bui.getsound('error').play()
                    bui.screenmessage(
                        babase.Lstr(resource='getTicketsWindow.unavailableText'),
                        color=(1, 0, 0))
        elif choice.startswith('c_') and cid is not None:
            bs.chatmessage(f'/{choice[2:]} {cid}')
        elif choice == 'copy' and bui.clipboard_is_supported():
            bui.clipboard_set_text(self._popup_name)
            bui.screenmessage(babase.Lstr(resource='copyConfirmText'),
                              color=(0, 1, 0))

    @staticmethod
    def _roster_name(entry: Dict[str, Any]) -> str:
        try:
            pl = entry['players']
            if pl:
                if len(pl) == 1:
                    return pl[0]['name_full']
                s = '/'.join(e['name'] for e in pl)
                return s[:25] + '...' if len(s) > 25 else s
            return entry['display_string']
        except Exception:
            return '???'

    def _rebuild_roster(self) -> None:
        for wd in self._roster_widgets:
            wd.delete()
        self._roster_widgets = []
        self._roster_dividers: List[bui.Widget] = []
        self._roster_div_map = {}
        self._roster_divider = None
        roster = self._roster or []
        focus = self._roster_focus_key
        bui.textwidget(
            edit=self._ros_title,
            text=(f"{get_lang_text('ServerManager.playersTitle')}  ({len(roster)})"
                  if roster else get_lang_text('ServerManager.playersTitle')))
        bui.textwidget(edit=self._empty_ros,
                       color=(1, 1, 1, 0.0 if roster else 0.45))
        me = self._my_name.lower()
        seen: List[Any] = []
        focus = self._roster_focus_key
        for i, ent in enumerate(roster):
            name = self._roster_name(ent)
            cid = ent.get('client_id')
            key = (cid, name)
            seen.append(key)
            is_host = (cid == -1) if cid is not None else (i == 0)
            col = ((0.5, 1.0, 0.6) if is_host else
                   (1.0, 0.86, 0.35) if me and me in name.lower() else
                   (0.94, 0.96, 1.0))
            row = bui.textwidget(
                parent=self._rcol, size=(self._ros_sx, 21), scale=0.62,
                maxwidth=self._ros_sx - 10,
                text=bui.Lstr(value=self._roster_label(ent, name)),
                h_align='left', v_align='center', selectable=True,
                autoselect=True, click_activate=True, color=col)
            bui.textwidget(edit=row, on_activate_call=bui.CallStrict(
                self._open_player_card, ent, is_host, row))
            div = bui.imagewidget(
                parent=self._rcol, size=(self._ros_sx - 10, 1),
                texture=bui.gettexture('white'),
                color=self._skin.pal['accent'],
                opacity=1.0 if key == focus else 0.0)
            self._roster_dividers.append(div)
            self._roster_div_map[key] = div
            if key == focus:
                self._roster_divider = div
            self._roster_widgets.append(row)
            self._roster_widgets.append(div)
        if focus is not None and focus not in seen:
            self._roster_focus_key = None

    def _roster_label(self, ent: Dict[str, Any], name: str) -> str:
        pid = self._player_ids.get(str(ent.get('client_id')))
        return f'{name}   [{pid}]' if pid is not None else name

    def _show_roster_divider(self, key) -> None:
        prev = self._roster_divider
        if prev is not None and prev.exists():
            bui.imagewidget(edit=prev, opacity=0.0)
        self._roster_divider = None
        div = self._roster_div_map.get(key)
        if div is not None and div.exists():
            bui.imagewidget(edit=div, opacity=1.0)
            self._roster_divider = div

    def _append_to_field(self, text: str) -> None:
        cur = bui.textwidget(query=self._text_field) or ''
        sep = '' if (not cur or cur.endswith(' ')) else ' '
        bui.textwidget(edit=self._text_field, text=cur + sep + text)
        try:
            bui.containerwidget(edit=self._root_widget,
                                selected_child=self._text_field)
        except Exception:
            pass

    def _open_player_card(self, ent: Dict[str, Any], is_host: bool,
                          anchor) -> None:
        del is_host, anchor
        players = ent.get('players') or []
        player_name = ''
        if players:
            player_name = str(players[0].get('name_full')
                              or players[0].get('name') or '').strip()
        account = str(ent.get('display_string') or '').strip()
        name = (account or player_name).replace(V2_LOGO, '').strip()
        display = player_name or account
        if not name:
            bui.getsound('error').play()
            return
        key = (ent.get('client_id'), self._roster_name(ent))
        self._roster_focus_key = key
        self._show_roster_divider(key)
        if self._profile_name == name and self._section_key == 'list':
            return
        self._remember_section('list')
        self._open_section('list', profile=name, display=display,
                           cid=ent.get('client_id'))

    def _apply_requested_client(self) -> None:
        cid = self._requested_client_id
        if cid is None:
            return
        ent = next((e for e in (self._roster or [])
                    if str(e.get('client_id')) == str(cid)), None)
        if ent is None:
            return
        self._requested_client_id = None
        self._open_player_card(ent, False, None)

    def _set_toast(self, text: str, color, secs: float = 4.0) -> None:
        self._toast = (text, color, time.time() + secs)

    def _on_style_press(self) -> None:
        sp = self._speed
        sname = self._speed_label(sp)
        self._popup(
            'style', self._style_btn,
            ['themes', 'custom', 'random', 'auto', 'fx', 'speed'],
            [f'{get_lang_text("ServerManager.optThemes")}  ({self._theme_name})',
             get_lang_text('ServerManager.optCustomColors'),
             get_lang_text('ServerManager.optRandomTheme'),
             f'{get_lang_text("ServerManager.optAutoTheme")}: '
             f'{self._on_off_label(self._auto)}',
             f'{get_lang_text("ServerManager.optEffects")}: '
             f'{self._fx_label(self._fx_level)}',
             f'{get_lang_text("ServerManager.optSpeed")}: {sname}'], 'themes')

    @staticmethod
    def _on_off_label(value: bool) -> str:
        return get_lang_text('ServerManager.on' if value else 'ServerManager.off')

    @staticmethod
    def _fx_label(level: int) -> str:
        keys = ['ServerManager.fxOff', 'ServerManager.fxLow', 'ServerManager.fxHigh']
        return get_lang_text(keys[level if 0 <= level < len(keys) else 0])

    @staticmethod
    def _speed_label(speed: float) -> str:
        keys = ['ServerManager.speedSlow', 'ServerManager.speedNormal',
                'ServerManager.speedFast']
        index = (_SPEED_VALUES.index(speed)
                 if speed in _SPEED_VALUES else 1)
        return get_lang_text(keys[index])

    def _style_choice(self, choice: str) -> None:
        cfg = babase.app.config
        if self._popup_type == 'theme':
            if choice == 'Custom':
                self._on_color_picker_press()
            else:
                self._apply_theme(choice)
            return
        if choice == 'themes':
            names = THEME_ORDER + ['Custom']
            labels = THEME_ORDER + [get_lang_text('ServerManager.themeCustom')]
            self._popup('theme', self._style_btn, names, labels,
                        self._theme_name if self._theme_name in names
                        else 'Aurora')
        elif choice == 'custom':
            self._on_color_picker_press()
        elif choice == 'random':
            self._apply_theme(random.choice(THEME_ORDER))
        elif choice == 'auto':
            self._auto = not self._auto
            self._auto_t = time.time()
            cfg[_CFG_AUTO] = self._auto
            cfg.commit()
            bui.screenmessage(
                f'{get_lang_text("ServerManager.optAutoTheme")}: '
                f'{self._on_off_label(self._auto)}',
                color=(0.8, 0.9, 1))
        elif choice == 'fx':
            self._fx_level = (self._fx_level + 1) % 3
            cfg[_CFG_FX] = self._fx_level
            cfg.commit()
            self._fx.set_level(self._fx_level)
            bui.screenmessage(
                f'{get_lang_text("ServerManager.optEffects")}: '
                f'{self._fx_label(self._fx_level)}',
                color=(0.8, 0.9, 1))
        elif choice == 'speed':
            i = ((_SPEED_VALUES.index(self._speed) + 1) % 3
                 if self._speed in _SPEED_VALUES else 1)
            self._speed = _SPEED_VALUES[i]
            cfg[_CFG_SPEED] = self._speed
            cfg.commit()
            bui.screenmessage(
                f'{get_lang_text("ServerManager.optSpeed")}: '
                f'{self._speed_label(self._speed)}',
                color=(0.8, 0.9, 1))

    def _apply_theme(self, name: str, quiet: bool = False) -> None:
        cfg = babase.app.config
        self._blend_from = self._color
        self._blend_t0 = time.time()
        self._theme_name = name
        self._theme = _get_theme(name)
        self._bg_color_a = self._theme['a']
        self._bg_color_b = self._theme['b']
        cfg[_CFG_THEME] = name
        cfg.commit()
        self._fx.set_theme(self._theme)
        self._fx.pulse()
        if not quiet:
            self._fx.burst()
            bui.getsound('ding').play()
            bui.screenmessage(f'Theme: {name}', color=_accent(self._color))

    def _on_color_picker_press(self) -> None:
        self._pending_wave_pick = 'wave1'
        ColorPickerExact(parent=self.get_root_widget(),
                         position=self.get_root_widget().get_screen_space_center(),
                         initial_color=self._bg_color_a, delegate=self,
                         tag='wave1')

    def color_picker_closing(self, picker) -> None:
        babase.app.config.commit()

    def color_picker_selected_color(self, picker, color) -> None:
        try:
            tag = picker.get_tag()
        except Exception:
            tag = self._pending_wave_pick
        if tag == 'wave1':
            self._bg_color_a = color
            self._pending_wave_pick = 'wave2'
            ColorPickerExact(parent=self.get_root_widget(),
                             position=self.get_root_widget().get_screen_space_center(),
                             initial_color=self._bg_color_b, delegate=self,
                             tag='wave2')
            return
        if tag == 'wave2':
            self._bg_color_b = color
            self._pending_wave_pick = None
            cfg = babase.app.config
            cfg['PartyWindow_Wave_Colors'] = [list(self._bg_color_a),
                                              list(self._bg_color_b)]
            cfg[_CFG_THEME] = 'Custom'
            cfg.commit()
            self._blend_from = self._color
            self._blend_t0 = time.time()
            self._theme_name = 'Custom'
            self._theme = _get_theme('Custom')
            self._fx.set_theme(self._theme)

    def _update(self) -> None:
        cfg = babase.app.config
        now = time.time()
        try:
            muted = cfg.resolve('Chat Muted')
            if muted != self._was_muted:
                self._was_muted = muted
                if not muted:
                    self._display_old = True
            bui.textwidget(edit=self._muted_text, color=(1, 1, 1, 0.0))
            if muted:
                self._clear_chat()
            elif self._display_old:
                self._display_old = False
        except Exception:
            pass

        info = bs.get_connection_to_host_info_2()
        connected = info is not None
        try:
            if connected != self._was_connected:
                self._was_connected = connected
                if connected:
                    self._fx.pulse()
                    self._fx.burst()
            title = (info.name if (info is not None and info.name)
                     else get_lang_text('PartyWindow.title'))
            if title != self._last_title:
                self._last_title = title
                bui.textwidget(edit=self._title, text=title)
        except Exception:
            pass

        try:
            roster = bs.get_game_roster()
            in_game = bool(roster)
            if in_game != self._ids_shown:
                self._ids_shown = in_game
                self._sync_ids_button(in_game)
                dx = -55.0 if in_game else 0.0
                hy = self._geo.get('hy', 0.0)
                try:
                    bui.textwidget(edit=self._title,
                                   position=(self._W / 2 + dx, hy + 37))
                    bui.textwidget(edit=self._sub,
                                   position=(self._W / 2 + dx, hy + 15))
                except Exception:
                    pass
            if roster != self._roster:
                old = self._roster
                self._roster = roster
                self._rebuild_roster()
                self._apply_requested_client()
                if old is not None:
                    a = {self._roster_name(e) for e in old}
                    b = {self._roster_name(e) for e in roster}
                    for n in sorted(b - a)[:2]:
                        self._set_toast(
                            get_lang_text('ServerManager.joined').format(name=n),
                            (0.5, 1.0, 0.6))
                        self._fx.pulse()
                    for n in sorted(a - b)[:2]:
                        self._set_toast(
                            get_lang_text('ServerManager.left').format(name=n),
                            (1.0, 0.6, 0.5))
        except Exception:
            pass

        try:
            n_players = len(self._roster or [])
            ms = _L.ping_ms
            if self._toast is not None and now < self._toast[2]:
                bui.textwidget(edit=self._sub, text=self._toast[0],
                               color=self._toast[1])
            else:
                self._toast = None
                if connected and _L.session_start:
                    sub = get_lang_text('ServerManager.subOnline').format(
                        time=_fmt_dur(now - _L.session_start), n=n_players)
                    if ms is not None:
                        sub += f'   |   {int(ms)} ms'
                elif connected:
                    sub = ''
                elif self._roster:
                    sub = get_lang_text('ServerManager.subHosting').format(
                        n=n_players)
                else:
                    sub = get_lang_text('PartyWindow.emptyStr')
                bui.textwidget(edit=self._sub, text=sub,
                               color=(0.85, 0.93, 1.0))
            now_tip = time.time()
            if now_tip >= self._tip_t:
                self._tip_t = now_tip + 12.0
                show_ip = bool(connected and _L.addr) and not self._tip_ip
                self._tip_ip = show_ip
                if show_ip:
                    text = (f'IP {_L.addr}    PORT {_L.port}    '
                            f'(tap to copy)')
                else:
                    self._tip_i = random.randrange(len(_TIP_KEYS))
                    text = get_lang_text(_TIP_KEYS[self._tip_i])
                bui.textwidget(edit=self._info, text=text)
            try:
                self._rebuild_dock()
            except Exception:
                pass
            hist = list(_L.ping_hist)
            hist = [None] * (24 - len(hist)) + hist
            for bar, val in zip(self._spark, hist):
                if val is None:
                    bui.imagewidget(edit=bar, opacity=0.0)
                    continue
                hgt = 3 + min(1.0, val / 300.0) * 27
                bui.imagewidget(
                    edit=bar, size=(3.2, hgt), opacity=0.9,
                    color=_get_ping_color(val) if val < 999 else (1, 0.2, 0.2))
        except Exception:
            pass

    def close(self) -> None:
        if get_save_chat_text():
            try:
                if self._text_field is not None and self._text_field.exists():
                    text = bui.textwidget(query=self._text_field) or ''
                    set_saved_chat_text(_SAVED_CHAT_KEY, text)
            except Exception:
                pass
        if self._menu_popup is not None:
            try:
                self._menu_popup.on_popup_cancel()
            except Exception:
                pass
        if not self._root_widget or self._root_widget.transitioning_out:
            return
        bui.containerwidget(edit=self._root_widget, transition='out_scale')

    def close_with_sound(self) -> None:
        if not self._root_widget or self._root_widget.transitioning_out:
            return
        bui.getsound('swish').play()
        self.close()

    def _close(self) -> None:
        self.close()