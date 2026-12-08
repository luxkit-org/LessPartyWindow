# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import json
import logging
import math
import random
from typing import TYPE_CHECKING, Any

import _babase
import babase
import bascenev1 as bs
import bauiv1 as bui
from babase import InputType as _IT
from bauiv1 import (
    containerwidget as ocw,
    buttonwidget as obw,
    imagewidget as iw,
    textwidget as tw,
)
from bauiv1lib.popup import PopupWindow

from ._constants import (
    special_char,
    CHAR_API_ID_MAP,
    CHARACTER_MAP,
    resolve_character_key,
)
from ._theme import _theme
from ._storage import get_lang_text
from ._misc import back_button

if TYPE_CHECKING:
    from typing import Sequence

DEPICTION_KEY = 'lparty_dev_charviewer|viewer'
# The live viewer is kept under the widget key plus the depiction type
# id, which the native layer appends.
VIEWER_KEY = f'{DEPICTION_KEY}|cv'
VIEWER_KEY_PREFIXES = (
    DEPICTION_KEY, 'party-profile-', 'party-account-', 'party-friend-'
)


def viewer_key_for(key: str) -> str:
    """Return the id the live viewer is actually kept under."""
    return key if key.endswith('|cv') else f'{key}|cv'
STAND_HEIGHT = -0.58
HOME_ANGLE = 20.0
CAMERA_POSITION = (0.96, 1.5, 4.5)
TICK_TIME = 0.1
DEFAULT_MAP = 'football_stadium'
VIEWER_TUNE_DEFAULT: dict[str, Any] = {
    'usable': False,
    'stand': (0.0, STAND_HEIGHT, 0.0),
    'angle': HOME_ANGLE,
    'camera': CAMERA_POSITION,
    'target': (0.0, 0.85, 0.0),
    'fov': 30.0,
}
MAP_TUNE: dict[str, dict[str, Any]] = {
    'football_stadium': dict(VIEWER_TUNE_DEFAULT, usable=True),
    'hockey_stadium': dict(VIEWER_TUNE_DEFAULT, usable=True),
    'bridgit': {
        'usable': False,
        'stand': (-0.44, 4.0, -1.16),
        'angle': HOME_ANGLE,
        'camera': (-0.32, 4.15, 11.0),
        'target': (-0.45, 4.81, -1.47),
        'fov': 11.4,
    },
    'big_g': {
        'usable': True,
        'stand': (-7.51, 3.09, 0.59),
        'angle': HOME_ANGLE,
        'camera': (-5.93, 4.5, 9.0),
        'target': (-7.44, 3.51, 0.62),
        'fov': 16.5,
    },
    'roundabout': {
        'usable': True,
        'stand': (-1.65, 1.73, -0.59),
        'angle': HOME_ANGLE,
        'camera': (-0.71, 2.5, 11.0),
        'target': (-1.75, 2.3, -2.43),
        'fov': 10.6,
    },
    'monkey_face': {
        'usable': True,
        'stand': (-1.66, 3.59, -2.1),
        'angle': HOME_ANGLE,
        'camera': (-1.76, 4.5, 7.0),
        'target': (-1.57, 4.2, -2.05),
        'fov': 15.7,
    },
    'zig_zag': {
        'usable': True,
        'stand': (-1.49, 3.25, 0.01),
        'angle': HOME_ANGLE,
        'camera': (-1.46, 3.2, 9.0),
        'target': (-1.42, 4.01, -1.56),
        'fov': 13.4,
    },
    'the_pad': {
        'usable': True,
        'stand': (0.29, 3.52, -6.89),
        'angle': HOME_ANGLE,
        'camera': (0.32, 5.95, 1.0),
        'target': (0.25, 4.22, -6.67),
        'fov': 18.0,
    },
    'doom_shroom': {
        'usable': True,
        'stand': (0.68, 2.51, -4.38),
        'angle': HOME_ANGLE,
        'camera': (0.53, 6.5, 3.0),
        'target': (0.58, 2.45, -4.58),
        'fov': 16.5,
    },
    'lake_frigid': {
        'usable': True,
        'stand': (0.53, 2.76, 0.37),
        'angle': HOME_ANGLE,
        'camera': (0.59, 4.5, 9.0),
        'target': (0.57, 3.07, -1.37),
        'fov': 13.6,
    },
    'tip_top': {
        'usable': True,
        'stand': (-0.04, 9.02, -4.04),
        'angle': HOME_ANGLE,
        'camera': (-0.05, 8.85, 3.0),
        'target': (0.04, 9.02, -3.36),
        'fov': 22.2,
    },
    'crag_castle': {
        'usable': False,
        'stand': (-4.25, 9.55, -5.68),
        'angle': HOME_ANGLE,
        'camera': (-1.72, 10.5, 1.0),
        'target': (-3.61, 10.1, -3.86),
        'fov': 26.8,
    },
    'tower_d': {
        'usable': True,
        'stand': (0.13, 1.89, -2.07),
        'angle': HOME_ANGLE,
        'camera': (0.57, 7.2, 5.0),
        'target': (0.02, 2.99, -1.87),
        'fov': 17.5,
    },
    'happy_thoughts': {
        'usable': False,
        'stand': (0.58, 12.95, -5.52),
        'angle': HOME_ANGLE,
        'camera': (0.58, 13.5, 2.0),
        'target': (0.56, 13.64, -5.38),
        'fov': 19.2,
    },
    'step_right_up': {
        'usable': True,
        'stand': (0.27, 4.31, 0.57),
        'angle': HOME_ANGLE,
        'camera': (0.32, 7.5, 6.0),
        'target': (0.32, 4.14, -0.02),
        'fov': 20.5,
    },
    'courtyard': {
        'usable': True,
        'stand': (0.07, 2.99, -4.23),
        'angle': HOME_ANGLE,
        'camera': (0.11, 4.5, 6.0),
        'target': (-0.01, 3.94, -3.85),
        'fov': 14.4,
    },
    'rampage': {
        'usable': True,
        'stand': (0.29, 5.34, -4.33),
        'angle': HOME_ANGLE,
        'camera': (0.3, 6.5, 2.0),
        'target': (0.34, 5.8, -4.12),
        'fov': 22.8,
    },
}


def map_tune(map_id: str) -> dict[str, Any]:
    return {**VIEWER_TUNE_DEFAULT, **MAP_TUNE.get(map_id, {})}

MAPS: dict[str, dict[str, Any]] = {
    'football_stadium': {
        'name': 'Football Stadium',
        'mesh': ('meshes', 'football_stadium'),
        'collide': ('meshes', 'football_stadium_collide'),
        'tex': ('textures', 'football_stadium'),
    },
    'hockey_stadium': {
        'name': 'Hockey Stadium',
        'mesh': ('meshes', 'hockey_stadium_inner'),
        'collide': ('meshes', 'hockey_stadium_collide'),
        'tex': ('textures', 'hockey_stadium'),
    },
    'bridgit': {
        'name': 'Bridgit',
        'mesh': ('meshes', 'bridgit_level_top'),
        'collide': ('meshes', 'bridgit_level_collide'),
        'tex': ('textures', 'bridgit_level_color'),
        'bg_mesh': ('meshes', 'nature_background'),
        'bg_tex': ('textures', 'nature_background_color'),
    },
    'big_g': {
        'name': 'Big G',
        'mesh': ('meshes', 'big_g'),
        'collide': ('meshes', 'big_gcollide'),
        'tex': ('textures', 'big_g'),
        'bg_mesh': ('meshes', 'nature_background'),
        'bg_tex': ('textures', 'nature_background_color'),
    },
    'roundabout': {
        'name': 'Roundabout',
        'mesh': ('meshes', 'roundabout_level'),
        'collide': ('meshes', 'roundabout_level_collide'),
        'tex': ('textures', 'roundabout_level_color'),
        'bg_mesh': ('meshes', 'nature_background'),
        'bg_tex': ('textures', 'nature_background_color'),
    },
    'monkey_face': {
        'name': 'Monkey Face',
        'mesh': ('meshes', 'monkey_face_level'),
        'collide': ('meshes', 'monkey_face_level_collide'),
        'tex': ('textures', 'monkey_face_level_color'),
        'bg_mesh': ('meshes', 'nature_background'),
        'bg_tex': ('textures', 'nature_background_color'),
    },
    'zig_zag': {
        'name': 'Zigzag',
        'mesh': ('meshes', 'zig_zag_level'),
        'collide': ('meshes', 'zig_zag_level_collide'),
        'tex': ('textures', 'zig_zag_level_color'),
        'bg_mesh': ('meshes', 'nature_background'),
        'bg_tex': ('textures', 'nature_background_color'),
    },
    'the_pad': {
        'name': 'The Pad',
        'mesh': ('meshes', 'the_pad_level'),
        'collide': ('meshes', 'the_pad_level_collide'),
        'tex': ('textures', 'the_pad_level_color'),
        'bg_mesh': ('meshes', 'the_pad_bg'),
        'bg_tex': ('textures', 'menu_bg'),
    },
    'doom_shroom': {
        'name': 'Doom Shroom',
        'mesh': ('meshes', 'doom_shroom_level'),
        'collide': ('meshes', 'doom_shroom_level_collide'),
        'tex': ('textures', 'doom_shroom_level_color'),
        'bg_mesh': ('meshes', 'doom_shroom_bg'),
        'bg_tex': ('textures', 'doom_shroom_bgcolor'),
    },
    'lake_frigid': {
        'name': 'Lake Frigid',
        'mesh': ('meshes', 'lake_frigid'),
        'collide': ('meshes', 'lake_frigid_collide'),
        'tex': ('textures', 'lake_frigid'),
    },
    'tip_top': {
        'name': 'Tip Top',
        'mesh': ('meshes', 'tip_top_level'),
        'collide': ('meshes', 'tip_top_level_collide'),
        'tex': ('textures', 'tip_top_level_color'),
        'bg_mesh': ('meshes', 'tip_top_bg'),
        'bg_tex': ('textures', 'tip_top_bgcolor'),
    },
    'crag_castle': {
        'name': 'Crag Castle',
        'mesh': ('meshes', 'crag_castle_level'),
        'collide': ('meshes', 'crag_castle_level_collide'),
        'tex': ('textures', 'crag_castle_level_color'),
        'bg_mesh': ('meshes', 'the_pad_bg'),
        'bg_tex': ('textures', 'menu_bg'),
    },
    'tower_d': {
        'name': 'Tower D',
        'mesh': ('meshes', 'tower_dlevel'),
        'collide': ('meshes', 'tower_dlevel_collide'),
        'tex': ('textures', 'tower_dlevel_color'),
        'bg_mesh': ('meshes', 'the_pad_bg'),
        'bg_tex': ('textures', 'menu_bg'),
    },
    'happy_thoughts': {
        'name': 'Happy Thoughts',
        'mesh': ('meshes', 'always_land_level'),
        'collide': ('meshes', 'always_land_level_collide'),
        'tex': ('textures', 'always_land_level_color'),
        'bg_mesh': ('meshes', 'always_land_bg'),
        'bg_tex': ('textures', 'always_land_bgcolor'),
    },
    'step_right_up': {
        'name': 'Step Right Up',
        'mesh': ('meshes', 'step_right_up_level'),
        'collide': ('meshes', 'step_right_up_level_collide'),
        'tex': ('textures', 'step_right_up_level_color'),
        'bg_mesh': ('meshes', 'the_pad_bg'),
        'bg_tex': ('textures', 'menu_bg'),
    },
    'courtyard': {
        'name': 'Courtyard',
        'mesh': ('meshes', 'courtyard_level'),
        'collide': ('meshes', 'courtyard_level_collide'),
        'tex': ('textures', 'courtyard_level_color'),
        'bg_mesh': ('meshes', 'the_pad_bg'),
        'bg_tex': ('textures', 'menu_bg'),
    },
    'rampage': {
        'name': 'Rampage',
        'mesh': ('meshes', 'rampage_level'),
        'collide': ('meshes', 'rampage_level_collide'),
        'tex': ('textures', 'rampage_level_color'),
        'bg_mesh': ('meshes', 'rampage_bg'),
        'bg_tex': ('textures', 'rampage_bgcolor'),
    },
}

_VIEWER_MAPS: dict[str, str] = {}
_VIEWER_CHARS: dict[str, dict[str, Any]] = {}
_VIEWER_MASKS: dict[str, str] = {}
_VIEWER_LIGHTS: dict[str, bool] = {}
_VIEWER_DISCOS: dict[str, bool] = {}
_VIEWER_RAINBOWS: dict[str, bool] = {}
_VIEWER_LIGHT_LEVELS: dict[str, float] = {}
_VIEWER_EFFECTS: dict[str, str] = {}
DEFAULT_MASK = 'viewerMask'
VIEWER_MASKS: list[str] = [
    'viewerMask',
    'characterIconMask',
    'mapPreviewMask'
]
DEFAULT_CHARACTER = 'Spaz'
DEFAULT_COLOR: tuple[float, float, float] = (1.0, 1.0, 1.0)
DEFAULT_HIGHLIGHT: tuple[float, float, float] = (1.0, 1.0, 1.0)
DEFAULT_LIGHT_LEVEL = 0.5
DISCO_COLOR_MAX = 0.6


def character_choices() -> list[tuple[str, str]]:
    choices: list[tuple[str, str]] = []
    seen: set[str] = set()
    for name in CHARACTER_MAP:
        key = resolve_character_key(name)
        if key in seen:
            continue
        seen.add(key)
        choices.append((name, key))
    for api_name, key in CHAR_API_ID_MAP.items():
        if key in seen:
            continue
        seen.add(key)
        choices.append((_appearance_name(key) or api_name.title(), key))
    return choices


def _appearance_for(char_key: str) -> Any:
    classic = bui.app.classic
    if classic is not None:
        for name, appearance in classic.spaz_appearances.items():
            if resolve_character_key(name) == char_key:
                return appearance
    return None


def _appearance_name(char_key: str) -> str:
    appearance = _appearance_for(char_key)
    return '' if appearance is None else str(appearance.name)


def char_icon_textures(char_key: str) -> tuple[Any, Any]:
    from bascenev1lib.actor import spazappearance

    appearance = _appearance_for(char_key)
    if appearance is not None and appearance.icon_texture:
        return (
            spazappearance.ui_texture(appearance.icon_texture),
            spazappearance.ui_texture(appearance.icon_mask_texture),
        )
    return (
        bui.gettexture(f'{char_key}Icon'),
        bui.gettexture(f'{char_key}IconColorMask'),
    )


def mask_texture(mask_name: str) -> Any:
    if mask_name == DEFAULT_MASK:
        try:
            from bauiv1 import _classiccatalogassets

            return _classiccatalogassets.textures.viewer_mask.get()
        except Exception:
            return DEFAULT_MASK
    try:
        texture = bui.gettexture(mask_name)
        if texture is not None:
            return texture
    except Exception as e:
        print(f'Error loading mask {mask_name}: {e}')
    try:
        from bauiv1 import _classiccatalogassets

        return _classiccatalogassets.textures.viewer_mask.get()
    except Exception:
        return DEFAULT_MASK


def resolve_map_asset(spec: Any) -> Any:
    if spec is None:
        return None
    from bascenev1 import _classicmapassets as cma

    group, attr = spec
    return getattr(getattr(cma, group), attr).get()


def _map_preview_texture(map_id: str) -> Any:
    desc = MAPS.get(map_id, MAPS[DEFAULT_MAP])
    try:
        classic = bui.app.classic
        if classic is None:
            raise RuntimeError('classic unavailable')
        mapclass = classic.maps[desc['name']]
        texture = mapclass.get_preview_texture()
        if texture is not None:
            return texture
    except Exception:
        pass
    return bui.gettexture('empty')


def _audio(name: str) -> Any:
    from bascenev1 import _classicassets

    return getattr(_classicassets.audio, name).get()

#: Named action scripts, run from the viewer's Variants button so a
#: whole spawn sequence can be tried in the scene. Each step is a dict:
#:
#:   {'wait': seconds}            pause before the next step
#:   {'map': id}                  switch the scene's map
#:   {'effect': id}               fire a spawn effect
#:   {'effect': id, 'rainbow': True}
#:   {'effect': 'show', 'hold': True}   keep the ring (no fade-out)
#:   {'effect': 'ripple', 'count': 12}
#:   {'name': True | 'text'}      (re)start the name animation
#:   {'name_static': True}        show the name with no typing loop
#:   {'name_grow': True}          type the name in once, then keep it
#:   {'name_rainbow': bool}       cycle the name text's colors
#:   {'light': bool}              toggle the static glow
#:   {'light': True, 'level': 0.25}   ...at a given intensity
#:   {'disco': bool}              toggle the color-cycling glow
#:   {'jump': True}               one jump
#:   {'face': True}               turn to face the camera
#:   {'move': 'back', 'times': 1}  nudge (left/right/back/forward)
#:   {'greet': True}              celebration + spin
#:   {'spin': True}               spin only (default 10 turns)
#:   {'spin': 5}                  spin only, 5 turns
#:   {'celebrate': True}          celebration only
#:   {'dance': True}              quick left-right shuffle
#:

SPAWN_EFFECTS: list[tuple[str, str]] = [
    ('none', 'None'),
    ('in', 'Circles In'),
    ('out', 'Circles Out'),
    ('xplode', 'Circle Explode'),
    ('show', 'Show Circle'),
    ('confetti', 'Confetti Burst'),
    ('lightning', 'Lightning Flash'),
    ('ripple', 'Ripple Rings'),
]

VARIANTS: dict[str, list[dict[str, Any]]] = {
    'OWNER': [
        {'map': 'lake_frigid'},
        {'wait': 0.5},
        {'effect': 'confetti'},
        {'wait': 1.0},
        {'effect': 'ripple', 'rainbow': True, 'count': 12},
        {'wait': 0.3},
        {'jump': True},
        {'wait': 1.8},
        {'name_rainbow': True},
        {'name': True},
        {'light': True, 'level': 0.25},
        {'celebrate': True},
        {'wait': 2.5},
        {'move': 'forward', 'times': 1, 'amount': 0.4},
        {'wait': 0.7},
        {'move': 'back', 'times': 1, 'amount': 0.3},
        {'wait': 0.7},
        {'effect': 'show', 'hold': True},
    ],
    'MANAGER': [
        {'map': 'the_pad'},
        {'wait': 0.5},
        {'effect': 'out'},
        {'name_rainbow': True},
        {'wait': 0.65},
        {'effect': 'show', 'spin': 5},
        {'wait': 2.15},
        {'effect': 'in'},
        {'name': True},
        {'wait': 2.5},
        {'move': 'forward', 'times': 1, 'amount': 0.4},
        {'wait': 0.7},
        {'move': 'back', 'times': 1, 'amount': 0.3},
    ],
    'USER': [
        {'map': 'football_stadium'},
        {'celebrate': True},
        {'wait': 1.5},
        {'name_grow': True},
        {'wait': 1.0},
        {'effect': 'out', 'light': True, 'level': 0.65},
    ],
    'ADMIN': [
        {'map': 'courtyard'},
        {'wait': 0.5},
        {'effect': 'confetti'},
        {'wait': 1.0},
        {'name_rainbow': True},
        {'disco': True},
        {'dance': True},
        {'wait': 1.6},
        {'disco': False},
        {'wait': 2.5},
        {'move': 'forward', 'times': 1, 'amount': 0.4},
        {'wait': 0.7},
        {'move': 'back', 'times': 1, 'amount': 0.3},
        {'effect': 'out', 'celebrate': True, 'name': True,
         'light': True, 'level': 0.25},
    ],
}


def _viewer_animate(
    node: Any, attr: str, keys: dict[float, float], globalsnode: Any
) -> Any:
    import _bascenev1

    items = sorted(keys.items())
    times = [int(1000 * t) for t, _ in items]
    values = [value for _, value in items]
    curve = _bascenev1.animcurve(
        node,
        attr,
        globalsnode,
        times,
        values,
        int(_bascenev1.time() * 1000.0),
        False,
        'Viewer effect ' + attr,
    )
    bs.timer((times[-1] + 1000) / 1000.0, curve.delete)
    return curve

def _viewer_animate_array(
    node: Any,
    attr: str,
    size: int,
    keys: dict[float, Any],
    globalsnode: Any,
) -> None:

    combine = bs.newnode('combine', owner=node, attrs={'size': size})
    items = sorted(keys.items())
    curves = []
    for i in range(size):
        curve = bs.newnode('animcurve', owner=node)
        globalsnode.connectattr('time', curve, 'in')
        curve.times = [int(1000 * t) for t, _ in items]
        curve.values = [value[i] for _, value in items]
        curve.offset = int(bs.time() * 1000.0)
        curve.loop = False
        curve.connectattr('out', combine, 'input' + str(i))
        curves.append(curve)
    combine.connectattr('output', node, attr)
    delay = (int(1000 * items[-1][0]) + 1000) / 1000.0
    for curve in curves:
        bs.timer(delay, curve.delete)
    bs.timer(delay, combine.delete)


def _rainbow_color() -> tuple[float, float, float]:
    return (random.random(), random.random(), random.random())


def _apply_random_color(node: Any) -> None:
    try:
        if node.exists():
            node.color = (random.random(), random.random(), random.random())
    except Exception:
        pass

def _recolor_random(node: Any, times: int, interval: float = 0.06) -> None:

    for i in range(times):
        bs.timer(i * interval, bs.CallStrict(_apply_random_color, node))


def _do_ring(
    spaz_node: Any,
    ring_type: str,
    globalsnode: Any,
    *,
    use_color: bool = True,
    rainbow: bool = False,
    hold: bool = False,
) -> Any:

    if not spaz_node:
        return None
    try:
        p = spaz_node.position
    except Exception:
        return None
    pos = (p[0], p[1] - 0.3, p[2])
    if rainbow:
        color = _rainbow_color()
    elif use_color:
        color = tuple(spaz_node.color)
    else:
        color = (5, 5, 5)
    m = bs.newnode(
        'math',
        owner=spaz_node,
        attrs={'input1': (0, 0, 0), 'operation': 'add'},
    )
    spaz_node.connectattr('position', m, 'input2')
    ring = bs.newnode(
        'locator',
        attrs={
            'shape': 'circleOutline', 'position': pos, 'color': color,
            'opacity': 1.0, 'draw_beauty': ring_type in ('xplode', 'shockwave'),
            'additive': False, 'size': [2.0],
        },
    )
    m.connectattr('output', ring, 'position')
    if rainbow:
        _recolor_random(ring, 14, 0.05)
    if ring_type == 'in':
        _viewer_animate_array(
            ring, 'size', 1, {0: [5.0], 0.3: [0.0]}, globalsnode
        )
        _viewer_animate(ring, 'opacity', {0: 0, 0.16: 1}, globalsnode)
        bs.timer(0.3, ring.delete)
    elif ring_type == 'out':
        _viewer_animate_array(
            ring, 'size', 1, {0: [0.0], 0.5: [4.0]}, globalsnode
        )
        _viewer_animate(ring, 'opacity', {0: 1, 0.5: 0}, globalsnode)
        bs.timer(0.5, ring.delete)
    elif ring_type == 'show':
        if hold:
            _viewer_animate_array(ring, 'size', 1, {
                0: [0.0], 0.2: [2.2], 0.3: [1.8],
            }, globalsnode)
        else:
            _viewer_animate_array(ring, 'size', 1, {
                0: [0.0], 0.2: [2.2], 0.3: [1.8],
                1.7: [1.8], 1.8: [2.2], 2.0: [0.0],
            }, globalsnode)
            bs.timer(2.0, ring.delete)
    elif ring_type == 'xplode':
        _viewer_animate_array(
            ring, 'size', 1, {0: [0.0], 0.7: [100.0]}, globalsnode
        )
        _viewer_animate(ring, 'opacity', {0: 1, 0.6: 0}, globalsnode)
        bs.timer(0.7, ring.delete)
    else:
        bs.timer(0.2, ring.delete)
    return ring


def _do_ring_burst(
    spaz_node: Any,
    ring_type: str,
    globalsnode: Any,
    *,
    count: int = 5,
    use_color: bool = True,
    rainbow: bool = False,
) -> None:

    delay = 0.0
    for _ in range(count):
        bs.timer(
            delay,
            bs.CallStrict(
                _do_ring,
                spaz_node,
                ring_type,
                globalsnode,
                use_color=use_color,
                rainbow=rainbow,
            ),
        )
        delay += 0.3


def _spawn_effect_confetti(
    spaz_node: Any, globalsnode: Any, use_color: bool = True
) -> None:

    if not spaz_node:
        return
    try:
        pos = spaz_node.position
    except Exception:
        return
    for _ in range(3):
        try:
            bs.emitfx(
                position=pos,
                velocity=(
                    random.uniform(-4, 4),
                    random.uniform(4, 10),
                    random.uniform(-4, 4),
                ),
                count=random.randint(15, 30),
                scale=1.2,
                spread=0.7,
                chunk_type='spark',
            )
        except Exception:
            pass
    light = bs.newnode(
        'light',
        attrs={
            'position': pos,
            'color': tuple(spaz_node.color) if use_color else (1, 0.8, 0.2),
            'intensity': 1.5,
            'height_attenuated': False,
            'radius': 0.3,
        },
    )
    _viewer_animate(light, 'intensity', {0: 2.0, 0.3: 0.5, 0.6: 0}, globalsnode)
    bs.timer(0.7, light.delete)


def _spawn_effect_lightning(
    spaz_node: Any, globalsnode: Any, use_color: bool = True
) -> None:

    if not spaz_node:
        return
    try:
        pos = spaz_node.position
    except Exception:
        return
    color = tuple(spaz_node.color) if use_color else (0.4, 0.6, 1.0)
    light = bs.newnode(
        'light',
        attrs={
            'position': pos, 'color': color, 'intensity': 3.0,
            'height_attenuated': False, 'radius': 0.5,
        },
    )
    _viewer_animate(
        light, 'intensity', {0: 4.0, 0.05: 0.5, 0.15: 3.0, 0.2: 0},
        globalsnode,
    )
    _viewer_animate(
        light, 'radius', {0: 0.1, 0.05: 0.5, 0.15: 0.3, 0.2: 0},
        globalsnode,
    )
    bs.timer(0.3, light.delete)
    try:
        bs.emitfx(
            position=pos, velocity=(0, 3, 0), count=20, scale=0.8,
            spread=1.5, chunk_type='spark',
        )
        bs.emitfx(position=pos, emit_type='distortion', spread=1.0)
    except Exception:
        pass


def _spawn_effect_ripple(
    spaz_node: Any,
    globalsnode: Any,
    use_color: bool = True,
    rainbow: bool = False,
    count: int = 4,
) -> None:

    if not spaz_node:
        return
    color = tuple(spaz_node.color) if use_color else (3, 3, 3)

    for i in range(count):
        def _make_ring(index: int = i) -> None:
            if not spaz_node.exists():
                return
            try:
                p = spaz_node.position
            except Exception:
                return
            ring = bs.newnode(
                'locator',
                attrs={
                    'shape': 'circleOutline',
                    'position': (p[0], p[1] - 0.3, p[2]),
                    'color': _rainbow_color() if rainbow else color,
                    'opacity': 0.8,
                    'draw_beauty': False, 'additive': True, 'size': [0.0],
                },
            )
            m2 = bs.newnode(
                'math',
                owner=spaz_node,
                attrs={'input1': (0, 0, 0), 'operation': 'add'},
            )
            spaz_node.connectattr('position', m2, 'input2')
            m2.connectattr('output', ring, 'position')
            max_size = 2.0 + (index % 4) * 0.8
            _viewer_animate_array(
                ring, 'size', 1, {0: [0.0], 0.5: [max_size]}, globalsnode
            )
            _viewer_animate(
                ring, 'opacity', {0: 0.8, 0.3: 0.4, 0.5: 0}, globalsnode
            )
            if rainbow:
                _recolor_random(ring, 10, 0.05)
            bs.timer(0.55, ring.delete)

        bs.timer(i * 0.12, bs.CallStrict(_make_ring))


def _look_json(
    char_name: str,
    color: tuple[float, float, float],
    highlight: tuple[float, float, float],
) -> str:
    return json.dumps(
        {
            'c': char_name,
            'cl': [float(c) for c in color[:3]],
            'hl': [float(c) for c in highlight[:3]],
        },
        separators=(',', ':'),
    )


def _engine_for_depiction(key: str, depiction_json: str) -> Any:
    from bascenev1lib.characterviewer import CharacterViewer as _Engine

    return _Engine.for_depiction(key, depiction_json)


def _for_depiction(key: str, depiction_json: str) -> Any:
    # engine character viewer and gets delegated untouched
    if not key or not key.startswith(VIEWER_KEY_PREFIXES):
        return _engine_for_depiction(key, depiction_json)
    import bacommon.depiction as bdep
    from efro.dataclassio import dataclass_from_json

    key = viewer_key_for(key)
    depiction = dataclass_from_json(bdep.Depiction, depiction_json)
    spaz_json = getattr(depiction, 'spaz', None)
    viewer = CharacterViewer.get(key)
    map_id = _VIEWER_MAPS.get(key)
    if map_id is None:
        map_id = _VIEWER_MAPS.get(VIEWER_KEY, DEFAULT_MAP)
    if viewer.map_id != map_id:
        viewer.set_map(map_id)
    viewer.set_spaz_def(spaz_json or None)
    viewer.set_light_level(_VIEWER_LIGHT_LEVELS.get(key, DEFAULT_LIGHT_LEVEL))
    viewer.set_light_enabled(_VIEWER_LIGHTS.get(key, False))
    viewer.set_disco_enabled(_VIEWER_DISCOS.get(key, False))
    viewer.set_name_rainbow(_VIEWER_RAINBOWS.get(key, False))
    return viewer


def register_live_depiction() -> None:
    try:
        import bacommon.depiction as bdep

        live = bui.app.ui_v1.live_depictions
        type_id = bdep.DepictionTypeID.CHARACTER_VIEWER.value
        live[type_id] = _for_depiction
    except Exception as e:
        print(f'[CharViewer] register error: {e}')


def show_character(
    widget: Any,
    key: str,
    char_name: str,
    color: tuple[float, float, float],
    highlight: tuple[float, float, float],
    *,
    style: str = 'USER',
    name: str | None = None,
) -> bool:
    register_live_depiction()
    look = _look_json(char_name, color, highlight)
    if not set_viewer_depiction(widget, look):
        return False
    if not _apply_style(key, style, name):
        bui.apptimer(0.1, bui.CallStrict(_apply_style, key, style, name))
    return True


def _apply_style(key: str, style: str, name: str | None) -> bool:
    register_live_depiction()
    viewer = CharacterViewer.get(viewer_key_for(key))
    if name:
        viewer.set_name(name)
    if style in VARIANTS:
        viewer.run_variant(style)
    return True


class SpazPlay:

    def __init__(self, viewer: Any) -> None:

        self._viewer = viewer
        self._map_id: str = DEFAULT_MAP
        self._spaz: Any = None
        self._walking = False
        self._settle_until = 0.0
        self._home_since: float | None = None
        self._faced = True
        self._nudge_until: float | None = None
        self._scripting = False
        self._script: list[Any] = []
        self._script_gen = 0
        self._script_timer: Any = None
        with viewer.context:
            self._timer: Any = bs.Timer(
                TICK_TIME, bui.WeakCallStrict(self._tick), repeat=True
            )

    def shutdown(self) -> None:
        self._script_gen += 1
        self._scripting = False
        self._script = []
        self._script_timer = None
        self._timer = None
        self._spaz = None

    def set_spaz(self, spaz: Any) -> None:
        self._script_gen += 1
        self._scripting = False
        self._script = []
        self._script_timer = None
        self._spaz = spaz
        self._walking = False
        self._settle_until = 0.0
        self._home_since = None
        self._faced = True
        self._nudge_until = None

    def set_map(self, map_id: str) -> None:
        self._map_id = map_id

    def press(self, x: float, y: float) -> None:

        del x, y
        spaz = self._spaz
        if not spaz or self._scripting:
            return
        with self._viewer.context:
            self._stop(spaz)
            spaz.jump_pressed = True
            self._walking = False
            self._settle_until = bs.time() + 1.2
            self._home_since = None
            self._nudge_until = None
            self._faced = False

    def _release_jump(self) -> None:
        spaz = self._spaz
        if spaz is not None:
            with self._viewer.context:
                spaz.jump_pressed = False

    def release(self) -> None:
        if self._spaz:
            self._spaz.jump_pressed = False

    def hop(self) -> None:

        spaz = self._spaz
        if spaz is None or self._scripting:
            return
        with self._viewer.context:
            self._stop(spaz)
            spaz.jump_pressed = True
            self._walking = False
            self._settle_until = bs.time() + 1.0
            self._home_since = None
            self._nudge_until = None
            self._faced = False
            bs.timer(0.15, bui.WeakCallStrict(self._release_jump))

    def face_camera(self) -> None:
        spaz = self._spaz
        if spaz is None or self._scripting:
            return
        tune = map_tune(self._map_id)
        with self._viewer.context:
            self._stop(spaz)
            spaz.handlemessage('stand', *tune['stand'], tune['angle'])
        self._walking = False
        self._settle_until = 0.0
        self._home_since = None
        self._nudge_until = None
        self._faced = True

    def _tick(self) -> None:
        # pylint: disable=too-many-return-statements
        spaz = self._spaz
        if not spaz:
            return
        tune = map_tune(self._map_id)
        home = tune['stand']
        if self._scripting:
            self._watch_greeting(spaz, tune)
            return
        now = bs.time()
        pos = spaz.position
        to_x = home[0] - pos[0]
        to_z = home[2] - pos[2]
        dist = math.hypot(to_x, to_z)

        if dist > 8.0 or pos[1] < home[1] - 3.0:
            self._stop(spaz)
            spaz.handlemessage('stand', *home, tune['angle'])
            self.set_spaz(spaz)
            return

        if now < self._settle_until:
            return

        if not self._walking and dist > 0.35:
            self._walking = True
        if self._walking:
            if dist < 0.12:
                self._walking = False
                self._stop(spaz)
            else:
                speed = max(0.3, min(1.0, dist / 0.6))
                spaz.move_left_right = speed * to_x / dist
                spaz.move_up_down = -speed * to_z / dist
                self._home_since = None
                return

        if self._faced:
            return
        if self._nudge_until is not None:
            if now >= self._nudge_until:
                self._stop(spaz)
                self._nudge_until = None
                self._faced = True
            return
        if self._home_since is None:
            self._home_since = now
        elif now - self._home_since > 0.6:
            cam = tune['camera']
            cam_x = cam[0] - pos[0]
            cam_z = cam[2] - pos[2]
            cam_dist = math.hypot(cam_x, cam_z)
            if cam_dist > 0.0:
                spaz.move_left_right = 0.2 * cam_x / cam_dist
                spaz.move_up_down = -0.2 * cam_z / cam_dist
            self._nudge_until = now + 0.12

    def _stop(self, spaz: Any) -> None:
        spaz.move_left_right = 0.0
        spaz.move_up_down = 0.0

    def celebrate(self, message: str, duration: int) -> None:
        spaz = self._spaz
        if spaz is None:
            return
        with self._viewer.context:
            spaz.handlemessage(message, duration)

    def set_move(self, x: float, y: float) -> None:
        spaz = self._spaz
        if spaz is None:
            return
        with self._viewer.context:
            spaz.move_left_right = x
            spaz.move_up_down = y

    def set_move_lr(self, x: float) -> None:
        spaz = self._spaz
        if spaz is not None:
            with self._viewer.context:
                spaz.move_left_right = x

    def set_move_ud(self, y: float) -> None:
        spaz = self._spaz
        if spaz is not None:
            with self._viewer.context:
                spaz.move_up_down = y

    def greet(self) -> None:
        self._play_script(build_greeting())

    def cheer(self) -> None:
        self._play_script(build_celebration())

    def spin(self, turns: int = 10) -> None:
        self._play_script(build_spin(turns))

    def dance(self, times: int = 5) -> None:
        self._play_script(build_dance(times))

    def move(self, direction: str, times: int = 1, amount: float = 0.4) -> None:
        self._play_script(build_move(direction, times, amount))

    def _play_script(self, script: list[Any]) -> None:
        if self._spaz is None:
            return
        self._script_gen += 1
        self._script = script
        self._scripting = True
        self._walking = False
        self._settle_until = 0.0
        self._home_since = None
        self._run_next(self._script_gen)

    def _run_next(self, gen: int) -> None:

        if gen != self._script_gen or not self._scripting:
            return
        while self._script:
            entry = self._script.pop(0)
            try:
                result = entry.run(self)
            except Exception as e:
                print(f'[CharViewer] greeting error: {e}')
                result = None
            if result is not None:
                with self._viewer.context:
                    self._script_timer = bs.Timer(
                        result / 1000.0,
                        bui.WeakCallStrict(self._run_next, gen),
                    )
                return
        self._end_script()

    def _end_script(self) -> None:
        self._scripting = False
        self._script = []
        self._script_timer = None
        self._walking = False
        self._settle_until = 0.0
        self._home_since = None
        spaz = self._spaz
        if spaz is None:
            return
        with self._viewer.context:
            self._stop(spaz)
        self._faced = False

    def _watch_greeting(self, spaz: Any, tune: Any) -> None:
        home = tune['stand']
        pos = spaz.position
        if (
            math.hypot(home[0] - pos[0], home[2] - pos[2]) <= 8.0
            and pos[1] >= home[1] - 3.0
        ):
            return
        self._end_script()
        spaz.handlemessage('stand', *home, tune['angle'])
        self._faced = True


class CharacterViewer(bui.Viewer):
    # pylint: disable=too-many-public-methods

    def __init__(self) -> None:

        self._viewer = bs.SceneViewer(256, 256)
        self._char_name = DEFAULT_CHARACTER
        self._color = DEFAULT_COLOR
        self._highlight = DEFAULT_HIGHLIGHT
        self._spaz: Any = None
        self._terrain: Any = None
        self._background: Any = None
        self._map_id: str = DEFAULT_MAP
        self._play: SpazPlay | None = None
        self._light: Any = None
        self._light_enabled = False
        self._disco_enabled = False
        self._disco_timer: Any = None
        self._glow_mode = 'off'
        self._light_level = DEFAULT_LIGHT_LEVEL
        self._name = ''
        self._name_gen = 0
        self._name_state: dict[str, Any] = {'len': 0, 'phase': 'growing'}
        self._name_rainbow = False
        self._rainbow_timer: Any = None
        self._effect = 'none'
        self._variant_gen = 0
        self._held_rings: list[Any] = []

        with self._viewer.context:
            gnode = bs.newnode('globals')
            self._globals = gnode
            gnode.tint = (1.3, 1.2, 1.0)
            gnode.ambient_color = (1.3, 1.2, 1.0)
            gnode.vignette_outer = (0.57, 0.57, 0.57)
            gnode.vignette_inner = (0.9, 0.9, 0.9)

            footing = bs.Material()
            self._roller_material = bs.Material()
            self._spaz_material = bs.Material()
            for mat in (self._roller_material, self._spaz_material):
                mat.add_actions(
                    conditions=('they_have_material', footing),
                    actions=(
                        ('message', 'our_node', 'at_connect', 'footing', 1),
                        ('message', 'our_node', 'at_disconnect', 'footing', -1),
                    ),
                )
            self._footing_material = footing

            foot_impacts = (
                _audio('foot_impact01'),
                _audio('foot_impact02'),
                _audio('foot_impact03'),
            )
            self._roller_material.add_actions(
                conditions=('they_have_material', footing),
                actions=(
                    ('impact_sound', foot_impacts, 1, 0.2),
                    ('skid_sound', _audio('skid01'), 20, 0.3),
                    ('roll_sound', _audio('scamper01'), 20, 3.0),
                ),
            )
            gravel_skid = _audio('gravel_skid')
            self._spaz_material.add_actions(
                conditions=('they_have_material', footing),
                actions=(
                    ('impact_sound', foot_impacts, 20, 6),
                    ('skid_sound', gravel_skid, 2.0, 1),
                    ('roll_sound', gravel_skid, 2.0, 1),
                ),
            )

            self._build_terrain()

        self._frame_camera()
        self._viewer.set_camera_shake(
            strength=1.3,
            stiffness=100.0,
            damping=2.0,
            poke_interval_min=0.15,
            poke_interval_max=1.0,
        )
        self._viewer.set_sound(True, volume=0.6, pan_scale=1.0)
        self._play = SpazPlay(self._viewer)
        self._play.set_map(self._map_id)
        self.set_spaz_def(None)

    def _build_terrain(self) -> None:

        desc = MAPS.get(self._map_id, MAPS[DEFAULT_MAP])
        for node_attr in ('_terrain', '_background'):
            node = getattr(self, node_attr)
            if node is not None:
                try:
                    node.delete()
                except Exception:
                    pass
                setattr(self, node_attr, None)

        attrs: dict[str, Any] = {
            'mesh': resolve_map_asset(desc.get('mesh')),
            'materials': [self._footing_material],
        }
        collide = resolve_map_asset(desc.get('collide'))
        if collide is not None:
            attrs['collision_mesh'] = collide
        tex = resolve_map_asset(desc.get('tex'))
        if tex is not None:
            attrs['color_texture'] = tex
        self._terrain = bs.newnode('terrain', attrs=attrs)

        bg_mesh = resolve_map_asset(desc.get('bg_mesh'))
        if bg_mesh is not None:
            bg_attrs: dict[str, Any] = {
                'mesh': bg_mesh,
                'lighting': False,
                'background': True,
            }
            bg_tex = resolve_map_asset(desc.get('bg_tex'))
            if bg_tex is not None:
                bg_attrs['color_texture'] = bg_tex
            self._background = bs.newnode('terrain', attrs=bg_attrs)

    def set_map(self, map_id: str) -> None:
        if map_id not in MAPS:
            map_id = DEFAULT_MAP
        changed = map_id != self._map_id
        tune = map_tune(map_id)
        self._map_id = map_id
        if self._play is not None:
            self._play.set_map(map_id)
        with self._viewer.context:
            if changed:
                self._build_terrain()
                self._clear_held_rings()
            self._frame_camera()
            if changed and self._spaz is not None:
                self._spaz.handlemessage(
                    'stand', *tune['stand'], tune['angle']
                )
            if changed:
                self._refresh_glow()

    def _frame_camera(self) -> None:
        tune = map_tune(self._map_id)
        cam = tune['camera']
        target = tune['target']
        dist = math.dist(cam, target)
        self._viewer.set_camera(
            position=cam,
            target=target,
            field_of_view=tune['fov'],
            near_clip=0.5,
            far_clip=80.0,
            min_horizontal_field_of_view=min(20.0, tune['fov']),
        )
        self._viewer.set_depth_of_field(
            focus=(dist * 0.84, dist * 1.16),
            blur=(dist * 0.55, dist * 1.7),
        )

    @classmethod
    def get(cls, viewer_id: str) -> CharacterViewer:
        viewers = bui.app.ui_v1.viewers
        viewer = viewers.get(viewer_id, cls)
        if viewer is None:
            viewer = cls()
            viewers.add(viewer_id, viewer)
        return viewer

    @property
    def source(self) -> bui.ViewerSource:
        return self._viewer.source

    @property
    def map_id(self) -> str:
        return self._map_id

    def shutdown(self) -> None:
        self._name_gen += 1
        self._variant_gen += 1
        self._rainbow_timer = None
        with self._viewer.context:
            self._remove_light()
            self._clear_held_rings()
        self._play.shutdown()
        self._spaz = None
        self._viewer.shutdown()

    def wants_presses(self) -> bool:
        return True

    def handle_press(self, x: float, y: float) -> None:
        self._play.press(x, y)

    def handle_release(self) -> None:
        self._play.release()

    def greet(self) -> None:
        if self._play is not None:
            self._play.greet()

    def cheer(self) -> None:
        if self._play is not None:
            self._play.cheer()

    def spin(self, turns: int = 10) -> None:
        if self._play is not None:
            self._play.spin(turns)

    def dance(self, times: int = 5) -> None:
        if self._play is not None:
            self._play.dance(times)

    def move(self, direction: str, times: int = 1, amount: float = 0.4) -> None:
        if self._play is not None:
            self._play.move(direction, times, amount)

    def hop(self) -> None:
        if self._play is not None:
            self._play.hop()

    def face_camera(self) -> None:
        if self._play is not None:
            self._play.face_camera()

    def _appearance(self, char_name: str) -> Any:
        appearances = bui.app.classic.spaz_appearances
        appearance = appearances.get(char_name)
        if appearance is not None:
            return appearance
        key = resolve_character_key(char_name)
        for name, candidate in appearances.items():
            if resolve_character_key(name) == key:
                return candidate
        return appearances[DEFAULT_CHARACTER]

    def _spaz_attrs(self) -> dict[str, Any]:
        from bascenev1lib.actor import spazappearance

        app = self._appearance(self._char_name)
        attrs: dict[str, Any] = {
            'behavior_version': 2,
            'color': self._color,
            'highlight': self._highlight,
            'materials': [self._spaz_material],
            'roller_materials': [self._roller_material],
            'is_area_of_interest': False,
        }

        character = getattr(app, 'character', None)
        if character is not None:
            attrs['spaz_def'] = character.get_spaz_def()
            return attrs
        attrs.update({
            'jump_sounds': [
                spazappearance.scene_sound(s) for s in app.jump_sounds
            ],
            'attack_sounds': [
                spazappearance.scene_sound(s) for s in app.attack_sounds
            ],
            'impact_sounds': [
                spazappearance.scene_sound(s) for s in app.impact_sounds
            ],
            'death_sounds': [
                spazappearance.scene_sound(s) for s in app.death_sounds
            ],
            'pickup_sounds': [
                spazappearance.scene_sound(s) for s in app.pickup_sounds
            ],
            'fall_sounds': [
                spazappearance.scene_sound(s) for s in app.fall_sounds
            ],
            'color_texture': spazappearance.scene_texture(app.color_texture),
            'color_mask_texture': spazappearance.scene_texture(
                app.color_mask_texture
            ),
            'head_mesh': spazappearance.scene_mesh(app.head_mesh),
            'torso_mesh': spazappearance.scene_mesh(app.torso_mesh),
            'pelvis_mesh': spazappearance.scene_mesh(app.pelvis_mesh),
            'upper_arm_mesh': spazappearance.scene_mesh(app.upper_arm_mesh),
            'forearm_mesh': spazappearance.scene_mesh(app.forearm_mesh),
            'hand_mesh': spazappearance.scene_mesh(app.hand_mesh),
            'upper_leg_mesh': spazappearance.scene_mesh(app.upper_leg_mesh),
            'lower_leg_mesh': spazappearance.scene_mesh(app.lower_leg_mesh),
            'toes_mesh': spazappearance.scene_mesh(app.toes_mesh),
            'style': app.style,
        })
        return attrs

    def _make_spaz(self) -> None:

        if self._spaz is not None:
            try:
                self._spaz.delete()
            except Exception:
                pass
            self._spaz = None
        self._spaz = bs.newnode('spaz', attrs=self._spaz_attrs())
        tune = map_tune(self._map_id)
        self._spaz.handlemessage('stand', *tune['stand'], tune['angle'])

    def _remove_light(self) -> None:
        self._disco_timer = None
        if self._light is not None:
            try:
                self._light.delete()
            except Exception:
                pass
            self._light = None

    def _clear_held_rings(self) -> None:
        for ring in self._held_rings:
            try:
                if ring.exists():
                    ring.delete()
            except Exception:
                pass
        self._held_rings = []

    def _disco_tick(self) -> None:
        if not self._disco_enabled or self._light is None:
            return
        self._light.color = (
            random.uniform(0.0, DISCO_COLOR_MAX),
            random.uniform(0.0, DISCO_COLOR_MAX),
            random.uniform(0.0, DISCO_COLOR_MAX),
        )

    def _refresh_glow(self) -> None:
        self._remove_light()
        if self._spaz is None:
            return
        if not (self._light_enabled or self._disco_enabled):
            return

        tune = map_tune(self._map_id)
        stand = tune['stand']
        camera = tune['camera']
        target = tune['target']
        to_cam_x = camera[0] - target[0]
        to_cam_z = camera[2] - target[2]
        span = math.hypot(to_cam_x, to_cam_z) or 1.0
        position = (
            stand[0] + (to_cam_x / span) * 0.7,
            stand[1] + 0.2,
            stand[2] + (to_cam_z / span) * 0.7,
        )
        if self._light_enabled:
            color = tuple(self._color)
            radius = 1.3
            intensity = self._light_level
        else:
            color = (
                random.uniform(0.0, DISCO_COLOR_MAX),
                random.uniform(0.0, DISCO_COLOR_MAX),
                random.uniform(0.0, DISCO_COLOR_MAX),
            )
            radius = 1.6
            intensity = 0.9
        light = bs.newnode(
            'light',
            attrs={
                'color': color,
                'radius': radius,
                'intensity': intensity,
                'position': position,
            },
        )
        self._light = light
        try:
            _viewer_animate(
                light,
                'intensity',
                {0.0: 0.0, 0.6: intensity},
                self._globals,
            )
        except Exception:
            light.intensity = intensity
        if self._disco_enabled:
            self._disco_timer = bs.Timer(
                0.3, bs.WeakCallStrict(self._disco_tick), repeat=True
            )

    def set_light_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled:
            self._disco_enabled = False
        new_mode = (
            'light' if enabled else ('disco' if self._disco_enabled else 'off')
        )
        self._light_enabled = enabled
        if new_mode == self._glow_mode:
            return
        self._glow_mode = new_mode
        with self._viewer.context:
            self._refresh_glow()

    def set_light_level(self, level: float) -> None:
        level = max(0.0, min(1.0, float(level)))
        if level == self._light_level:
            return
        self._light_level = level
        if self._light_enabled and self._light is not None:
            self._light.intensity = level

    def set_disco_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled:
            self._light_enabled = False
        new_mode = (
            'disco' if enabled else ('light' if self._light_enabled else 'off')
        )
        self._disco_enabled = enabled
        if new_mode == self._glow_mode:
            return
        self._glow_mode = new_mode
        with self._viewer.context:
            self._refresh_glow()

    def set_name(self, name: str) -> None:
        self._name_gen += 1
        self._name = name
        spaz = self._spaz
        if spaz is None:
            return
        try:
            spaz.name = name
        except Exception:
            pass

    def set_name_animation(self, name: str) -> None:
        self._start_name(name, loop=True)

    def set_name_grow(self, name: str) -> None:
        self._start_name(name, loop=False)

    def _start_name(self, name: str, loop: bool) -> None:

        self._name_gen += 1
        gen = self._name_gen
        self._name = name
        self._name_state = {'len': 0, 'phase': 'growing', 'loop': loop}
        spaz = self._spaz
        if spaz is None:
            return
        try:
            spaz.name = ''
        except Exception:
            pass
        with self._viewer.context:
            bs.timer(0.5, bs.WeakCallStrict(self._run_name_anim, gen))

    def _run_name_anim(self, gen: int) -> None:

        if gen != self._name_gen:
            return
        spaz = self._spaz
        if spaz is None or not spaz.exists():
            return
        name = self._name
        state = self._name_state
        phase = state['phase']
        if phase == 'growing':
            if state['len'] < len(name):
                state['len'] += 1
                spaz.name = name[: state['len']]
                delay = 0.05
            elif not state.get('loop', True):
                return
            else:
                state['phase'] = 'full_pause'
                delay = 5.0
        elif phase == 'full_pause':
            state['phase'] = 'shrinking'
            delay = 0.05
        elif phase == 'shrinking':
            if state['len'] > 0:
                state['len'] -= 1
                spaz.name = name[: state['len']]
                delay = 0.05
            else:
                state['phase'] = 'empty_pause'
                delay = 3.0
        else:
            state['phase'] = 'growing'
            delay = 0.05
        with self._viewer.context:
            bs.timer(delay, bs.WeakCallStrict(self._run_name_anim, gen))

    def set_name_rainbow(self, enabled: bool) -> None:

        enabled = bool(enabled)
        if enabled == self._name_rainbow and self._rainbow_timer is not None:
            return
        self._name_rainbow = enabled
        self._rainbow_timer = None
        if enabled:
            with self._viewer.context:
                self._rainbow_timer = bs.Timer(
                    0.2, bs.WeakCallStrict(self._rainbow_tick), repeat=True
                )
        elif self._spaz is not None:
            try:
                self._spaz.name_color = (1.0, 1.0, 1.0)
            except Exception:
                pass

    def _rainbow_tick(self) -> None:
        if not self._name_rainbow or self._spaz is None:
            return
        self._spaz.name_color = (
            random.random(), random.random(), random.random()
        )

    def play_spawn_effect(
        self,
        effect: str,
        rainbow: bool = False,
        count: int | None = None,
        hold: bool = False,
    ) -> None:
        self._effect = effect
        spaz = self._spaz
        if effect == 'none' or spaz is None:
            return
        globalsnode = self._globals
        with self._viewer.context:
            if effect == 'confetti':
                _spawn_effect_confetti(spaz, globalsnode)
            elif effect == 'lightning':
                _spawn_effect_lightning(spaz, globalsnode)
            elif effect == 'ripple':
                _spawn_effect_ripple(
                    spaz,
                    globalsnode,
                    rainbow=rainbow,
                    count=count if count is not None else 4,
                )
            elif effect in ('in', 'out', 'show', 'xplode'):
                ring = _do_ring(
                    spaz, effect, globalsnode, rainbow=rainbow, hold=hold
                )
                if hold and ring is not None:
                    self._held_rings.append(ring)
            else:
                _do_ring_burst(
                    spaz, effect, globalsnode, count=5, rainbow=rainbow
                )

    def run_variant(self, key: str) -> None:

        steps = VARIANTS.get(key)
        if not steps:
            return
        self._variant_gen += 1
        gen = self._variant_gen
        self.set_name_rainbow(False)
        self.set_light_enabled(False)
        self.set_disco_enabled(False)
        self._name_gen += 1
        with self._viewer.context:
            self._clear_held_rings()
            self._make_spaz()
            self._refresh_glow()
        self._play.set_spaz(self._spaz)
        with self._viewer.context:
            bs.timer(
                0.0,
                bs.WeakCallStrict(self._run_variant_step, gen, steps, 0),
            )

    def _run_variant_step(
        self, gen: int, steps: list[Any], index: int
    ) -> None:
        # pylint: disable=too-many-branches

        if gen != self._variant_gen or index >= len(steps):
            return
        step = steps[index]
        if 'map' in step:
            self.set_map(str(step['map']))
        if 'effect' in step:
            self.play_spawn_effect(
                str(step['effect']),
                rainbow=bool(step.get('rainbow', False)),
                count=step.get('count'),
                hold=bool(step.get('hold', False)),
            )
        if 'name_rainbow' in step:
            self.set_name_rainbow(bool(step['name_rainbow']))
        if 'name' in step:
            value = step['name']
            name = self._name if value is True else str(value)
            self.set_name_animation(name)
        if 'name_static' in step:
            value = step['name_static']
            name = self._name if value is True else str(value)
            self.set_name(name)
        if 'name_grow' in step:
            value = step['name_grow']
            name = self._name if value is True else str(value)
            self.set_name_grow(name)
        if 'light' in step:
            if 'level' in step:
                self.set_light_level(float(step['level']))
            self.set_light_enabled(bool(step['light']))
        if 'disco' in step:
            self.set_disco_enabled(bool(step['disco']))
        if step.get('jump'):
            self.hop()
        if step.get('face'):
            self.face_camera()
        if 'move' in step:
            self.move(
                str(step['move']),
                int(step.get('times', 1)),
                float(step.get('amount', 0.4)),
            )
        if step.get('greet'):
            self.greet()
        if step.get('spin'):
            value = step['spin']
            self.spin(10 if value is True else int(value))
        if step.get('celebrate'):
            self.cheer()
        if step.get('dance'):
            value = step['dance']
            self.dance(5 if value is True else int(value))
        delay = float(step.get('wait', 0.0))
        with self._viewer.context:
            bs.timer(
                delay,
                bs.WeakCallStrict(
                    self._run_variant_step, gen, steps, index + 1
                ),
            )

    def set_spaz_def(self, spaz_json: str | None) -> None:
        if not spaz_json:
            look: dict[str, Any] = {}
        else:
            try:
                look = json.loads(spaz_json)
            except ValueError:
                look = {}
        char_name = str(look.get('c') or DEFAULT_CHARACTER)
        color = tuple(look.get('cl') or DEFAULT_COLOR)
        highlight = tuple(look.get('hl') or DEFAULT_HIGHLIGHT)

        if self._spaz is not None and char_name == self._char_name:
            if color == self._color and highlight == self._highlight:
                return
            self._color = color
            self._highlight = highlight
            with self._viewer.context:
                self._spaz.color = color
                self._spaz.highlight = highlight
                if self._light is not None and self._light_enabled:
                    self._light.color = color
            return

        self._char_name = char_name
        self._color = color
        self._highlight = highlight
        with self._viewer.context:
            self._clear_held_rings()
            self._make_spaz()
            self._refresh_glow()
        self._play.set_spaz(self._spaz)


class MapPickerPopup(PopupWindow):
    def __init__(self, window: CharacterViewerWindow) -> None:
        register_live_depiction()
        self._window = window

        cols = 3
        button_width = 140
        button_height = button_width * 0.5
        buffer_h = 14
        buffer_v = 18
        rows = (len(MAPS) + cols - 1) // cols
        sub_w = cols * (button_width + 2 * buffer_h)
        sub_h = rows * (button_height + 2 * buffer_v) + 10
        w = float(sub_w + 90)
        h = 440.0
        scroll_h = h - 110

        mesh_opaque = bui.getmesh('level_select_button_opaque')
        mesh_transparent = bui.getmesh('level_select_button_transparent')
        mask_tex = bui.gettexture('mapPreviewMask')

        bounds = bui.uibounds()
        super().__init__(
            position=(
                (bounds[0] + bounds[1]) * 0.5,
                (bounds[2] + bounds[3]) * 0.5,
            ),
            size=(w, h),
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            toolbar_visibility='menu_minimal_no_back',
            darken_behind=True,
        )

        tw(
            parent=self.root_widget,
            position=(w * 0.5, h - 44),
            size=(0, 0),
            text=get_lang_text('CharViewer.maps'),
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=w - 80, max_height=30,
        )

        self._close_btn = obw(
            parent=self.root_widget,
            position=(23, h - 58),
            size=(44, 44),
            scale=0.8,
            label=special_char(bui.SpecialChar.CLOSE),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self.on_popup_cancel,
        )
        bui.widget(edit=self._close_btn, autoselect=True)

        self._scroll = bui.scrollwidget(
            parent=self.root_widget,
            position=(30, 30),
            size=(w - 60, scroll_h),
            border_opacity=0.4,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        bui.containerwidget(
            edit=self.root_widget,
            cancel_button=self._close_btn,
            selected_child=self._scroll,
        )
        bui.containerwidget(edit=self._scroll, claims_left_right=True)

        sub = bui.containerwidget(
            parent=self._scroll, size=(sub_w, sub_h), background=False
        )

        index = 0
        for row in range(rows):
            for col in range(cols):
                if index >= len(MAPS):
                    break
                map_id = list(MAPS)[index]
                x = col * (button_width + 2 * buffer_h) + buffer_h
                y = sub_h - (row + 1) * (button_height + 2 * buffer_v) + 10
                btn = obw(
                    parent=sub,
                    position=(x, y),
                    size=(button_width, button_height),
                    button_type='square',
                    texture=_map_preview_texture(map_id),
                    mesh_opaque=mesh_opaque,
                    mesh_transparent=mesh_transparent,
                    mask_texture=mask_tex,
                    color=(1.0, 1.0, 1.0),
                    label='',
                    autoselect=True,
                    extra_touch_border_scale=0.0,
                    on_activate_call=bui.CallStrict(self._select, map_id),
                )
                bui.widget(edit=btn, allow_preserve_selection=False)
                tw(
                    parent=sub,
                    position=(x + button_width * 0.5, y - 12),
                    size=(0, 0),
                    text=MAPS[map_id]['name'],
                    color=_theme.get_color('COLOR_PRIMARY'),
                    draw_controller=btn,
                    h_align='center', v_align='center',
                    scale=0.6, maxwidth=button_width + 20,
                )
                if map_id == window.map_id:
                    bui.containerwidget(
                        edit=sub, selected_child=btn, visible_child=btn
                    )
                index += 1

    def _select(self, map_id: str) -> None:
        self._window.select_map(map_id)
        self.on_popup_cancel()

    def on_popup_cancel(self) -> None:
        if self.root_widget.exists():
            bui.containerwidget(
                edit=self.root_widget, transition='out_scale'
            )


class CharacterPickerPopup(PopupWindow):
    def __init__(self, window: CharacterViewerWindow) -> None:
        # pylint: disable=too-many-locals
        register_live_depiction()
        self._window = window
        self._choices = character_choices()

        cols = 3
        button_width = 92
        button_height = 92
        buffer_h = 14
        buffer_v = 34
        rows = (len(self._choices) + cols - 1) // cols
        sub_w = cols * (button_width + 2 * buffer_h)
        sub_h = rows * (button_height + 2 * buffer_v) + 10
        w = float(sub_w + 90)
        h = 440.0
        scroll_h = h - 110
        mask_tex = bui.gettexture('characterIconMask')

        bounds = bui.uibounds()
        super().__init__(
            position=(
                (bounds[0] + bounds[1]) * 0.5,
                (bounds[2] + bounds[3]) * 0.5,
            ),
            size=(w, h),
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            toolbar_visibility='menu_minimal_no_back',
            darken_behind=True,
        )

        tw(
            parent=self.root_widget,
            position=(w * 0.5, h - 44),
            size=(0, 0),
            text=get_lang_text('CharViewer.characters'),
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=w - 80, max_height=30,
        )

        self._close_btn = obw(
            parent=self.root_widget,
            position=(23, h - 58),
            size=(44, 44),
            scale=0.8,
            label=special_char(bui.SpecialChar.CLOSE),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self.on_popup_cancel,
        )
        bui.widget(edit=self._close_btn, autoselect=True)

        self._scroll = bui.scrollwidget(
            parent=self.root_widget,
            position=(30, 30),
            size=(w - 60, scroll_h),
            border_opacity=0.4,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        bui.containerwidget(
            edit=self.root_widget,
            cancel_button=self._close_btn,
            selected_child=self._scroll,
        )
        bui.containerwidget(edit=self._scroll, claims_left_right=True)

        sub = bui.containerwidget(
            parent=self._scroll, size=(sub_w, sub_h), background=False
        )

        index = 0
        for row in range(rows):
            for col in range(cols):
                if index >= len(self._choices):
                    break
                name, char_key = self._choices[index]
                x = col * (button_width + 2 * buffer_h) + buffer_h
                y = sub_h - (row + 1) * (button_height + 2 * buffer_v) + 10
                icon, icon_mask = char_icon_textures(char_key)
                btn = obw(
                    parent=sub,
                    position=(x, y),
                    size=(button_width, button_height),
                    button_type='square',
                    texture=icon,
                    tint_texture=icon_mask,
                    mask_texture=mask_tex,
                    color=(1.0, 1.0, 1.0),
                    tint_color=window.char_color,
                    tint2_color=window.char_highlight,
                    label='',
                    autoselect=True,
                    extra_touch_border_scale=0.0,
                    on_activate_call=bui.CallStrict(self._select, name),
                )
                bui.widget(edit=btn, allow_preserve_selection=False)
                tw(
                    parent=sub,
                    position=(x + button_width * 0.5, y - 12),
                    size=(0, 0),
                    text=name,
                    color=_theme.get_color('COLOR_PRIMARY'),
                    draw_controller=btn,
                    h_align='center', v_align='center',
                    scale=0.6, maxwidth=button_width + 20,
                )
                if name == window.char_name:
                    bui.containerwidget(
                        edit=sub, selected_child=btn, visible_child=btn
                    )
                index += 1

    def _select(self, char_name: str) -> None:
        self._window.select_character(char_name)
        self.on_popup_cancel()

    def on_popup_cancel(self) -> None:
        if self.root_widget.exists():
            bui.containerwidget(
                edit=self.root_widget, transition='out_scale'
            )


class MaskPickerPopup(PopupWindow):

    def __init__(self, window: CharacterViewerWindow) -> None:
        register_live_depiction()
        self._window = window
        self._choices = list(VIEWER_MASKS)

        cols = 2
        button_width = 250
        button_height = 44
        buffer_h = 12
        buffer_v = 10
        rows = (len(self._choices) + cols - 1) // cols
        sub_w = cols * (button_width + 2 * buffer_h)
        sub_h = rows * (button_height + 2 * buffer_v) + 10
        w = float(sub_w + 90)
        h = 440.0
        scroll_h = h - 110

        bounds = bui.uibounds()
        super().__init__(
            position=(
                (bounds[0] + bounds[1]) * 0.5,
                (bounds[2] + bounds[3]) * 0.5,
            ),
            size=(w, h),
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            toolbar_visibility='menu_minimal_no_back',
            darken_behind=True,
        )

        tw(
            parent=self.root_widget,
            position=(w * 0.5, h - 44),
            size=(0, 0),
            text=get_lang_text('CharViewer.mask'),
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=w - 80, max_height=30,
        )

        self._close_btn = obw(
            parent=self.root_widget,
            position=(23, h - 58),
            size=(44, 44),
            scale=0.8,
            label=special_char(bui.SpecialChar.CLOSE),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self.on_popup_cancel,
        )
        bui.widget(edit=self._close_btn, autoselect=True)

        self._scroll = bui.scrollwidget(
            parent=self.root_widget,
            position=(30, 30),
            size=(w - 60, scroll_h),
            border_opacity=0.4,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        bui.containerwidget(
            edit=self.root_widget,
            cancel_button=self._close_btn,
            selected_child=self._scroll,
        )
        bui.containerwidget(edit=self._scroll, claims_left_right=True)

        sub = bui.containerwidget(
            parent=self._scroll, size=(sub_w, sub_h), background=False
        )

        index = 0
        for row in range(rows):
            for col in range(cols):
                if index >= len(self._choices):
                    break
                name = self._choices[index]
                x = col * (button_width + 2 * buffer_h) + buffer_h
                y = sub_h - (row + 1) * (button_height + 2 * buffer_v) + 10
                btn = obw(
                    parent=sub,
                    position=(x, y),
                    size=(button_width, button_height),
                    label=name,
                    text_scale=0.55,
                    color=_theme.get_color('COLOR_BUTTON'),
                    textcolor=_theme.get_color('COLOR_PRIMARY'),
                    autoselect=True,
                    extra_touch_border_scale=0.0,
                    on_activate_call=bui.CallStrict(self._select, name),
                )
                bui.widget(edit=btn, allow_preserve_selection=False)
                if name == window.mask_id:
                    bui.containerwidget(
                        edit=sub, selected_child=btn, visible_child=btn
                    )
                index += 1

    def _select(self, mask_name: str) -> None:
        self._window.select_mask(mask_name)
        self.on_popup_cancel()

    def on_popup_cancel(self) -> None:
        if self.root_widget.exists():
            bui.containerwidget(
                edit=self.root_widget, transition='out_scale'
            )


class EffectPickerPopup(PopupWindow):

    def __init__(self, window: CharacterViewerWindow) -> None:
        register_live_depiction()
        self._window = window
        self._choices = list(SPAWN_EFFECTS)

        cols = 2
        button_width = 250
        button_height = 44
        buffer_h = 12
        buffer_v = 10
        rows = (len(self._choices) + cols - 1) // cols
        sub_w = cols * (button_width + 2 * buffer_h)
        sub_h = rows * (button_height + 2 * buffer_v) + 10
        w = float(sub_w + 90)
        h = 440.0
        scroll_h = h - 110

        bounds = bui.uibounds()
        super().__init__(
            position=(
                (bounds[0] + bounds[1]) * 0.5,
                (bounds[2] + bounds[3]) * 0.5,
            ),
            size=(w, h),
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            toolbar_visibility='menu_minimal_no_back',
            darken_behind=True,
        )

        tw(
            parent=self.root_widget,
            position=(w * 0.5, h - 44),
            size=(0, 0),
            text=get_lang_text('CharViewer.effects'),
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=w - 80, max_height=30,
        )

        self._close_btn = obw(
            parent=self.root_widget,
            position=(23, h - 58),
            size=(44, 44),
            scale=0.8,
            label=special_char(bui.SpecialChar.CLOSE),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self.on_popup_cancel,
        )
        bui.widget(edit=self._close_btn, autoselect=True)

        self._scroll = bui.scrollwidget(
            parent=self.root_widget,
            position=(30, 30),
            size=(w - 60, scroll_h),
            border_opacity=0.4,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        bui.containerwidget(
            edit=self.root_widget,
            cancel_button=self._close_btn,
            selected_child=self._scroll,
        )
        bui.containerwidget(edit=self._scroll, claims_left_right=True)

        sub = bui.containerwidget(
            parent=self._scroll, size=(sub_w, sub_h), background=False
        )

        index = 0
        for row in range(rows):
            for col in range(cols):
                if index >= len(self._choices):
                    break
                effect_id, label = self._choices[index]
                x = col * (button_width + 2 * buffer_h) + buffer_h
                y = sub_h - (row + 1) * (button_height + 2 * buffer_v) + 10
                btn = obw(
                    parent=sub,
                    position=(x, y),
                    size=(button_width, button_height),
                    label=label,
                    text_scale=0.55,
                    color=_theme.get_color('COLOR_BUTTON'),
                    textcolor=_theme.get_color('COLOR_PRIMARY'),
                    autoselect=True,
                    extra_touch_border_scale=0.0,
                    on_activate_call=bui.CallStrict(self._select, effect_id),
                )
                bui.widget(edit=btn, allow_preserve_selection=False)
                if effect_id == window.effect_id:
                    bui.containerwidget(
                        edit=sub, selected_child=btn, visible_child=btn
                    )
                index += 1

    def _select(self, effect_id: str) -> None:
        self.on_popup_cancel()
        self._window.select_effect(effect_id)

    def on_popup_cancel(self) -> None:
        if self.root_widget.exists():
            bui.containerwidget(
                edit=self.root_widget, transition='out_scale'
            )


class VariantPickerPopup(PopupWindow):
    def __init__(self, window: CharacterViewerWindow) -> None:
        register_live_depiction()
        self._window = window
        self._choices = list(VARIANTS)

        cols = 2
        button_width = 250
        button_height = 44
        buffer_h = 12
        buffer_v = 10
        rows = (len(self._choices) + cols - 1) // cols
        sub_w = cols * (button_width + 2 * buffer_h)
        sub_h = rows * (button_height + 2 * buffer_v) + 10
        w = float(sub_w + 90)
        h = 440.0
        scroll_h = h - 110

        bounds = bui.uibounds()
        super().__init__(
            position=(
                (bounds[0] + bounds[1]) * 0.5,
                (bounds[2] + bounds[3]) * 0.5,
            ),
            size=(w, h),
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            toolbar_visibility='menu_minimal_no_back',
            darken_behind=True,
        )

        tw(
            parent=self.root_widget,
            position=(w * 0.5, h - 44),
            size=(0, 0),
            text=get_lang_text('CharViewer.variants'),
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=w - 80, max_height=30,
        )

        self._close_btn = obw(
            parent=self.root_widget,
            position=(23, h - 58),
            size=(44, 44),
            scale=0.8,
            label=special_char(bui.SpecialChar.CLOSE),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self.on_popup_cancel,
        )
        bui.widget(edit=self._close_btn, autoselect=True)

        self._scroll = bui.scrollwidget(
            parent=self.root_widget,
            position=(30, 30),
            size=(w - 60, scroll_h),
            border_opacity=0.4,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        bui.containerwidget(
            edit=self.root_widget,
            cancel_button=self._close_btn,
            selected_child=self._scroll,
        )
        bui.containerwidget(edit=self._scroll, claims_left_right=True)

        sub = bui.containerwidget(
            parent=self._scroll, size=(sub_w, sub_h), background=False
        )

        index = 0
        for row in range(rows):
            for col in range(cols):
                if index >= len(self._choices):
                    break
                variant = self._choices[index]
                x = col * (button_width + 2 * buffer_h) + buffer_h
                y = sub_h - (row + 1) * (button_height + 2 * buffer_v) + 10
                btn = obw(
                    parent=sub,
                    position=(x, y),
                    size=(button_width, button_height),
                    label=variant,
                    text_scale=0.55,
                    color=_theme.get_color('COLOR_BUTTON'),
                    textcolor=_theme.get_color('COLOR_PRIMARY'),
                    autoselect=True,
                    extra_touch_border_scale=0.0,
                    on_activate_call=bui.CallStrict(self._select, variant),
                )
                bui.widget(edit=btn, allow_preserve_selection=False)
                index += 1

    def _select(self, variant: str) -> None:
        self.on_popup_cancel()
        self._window.select_variant(variant)

    def on_popup_cancel(self) -> None:
        if self.root_widget.exists():
            bui.containerwidget(
                edit=self.root_widget, transition='out_scale'
            )


class CharacterViewerWindow(bui.Window):
    def __init__(self) -> None:
        register_live_depiction()

        w, h = 700, 550
        self._title_x = w * 0.45
        self._key = VIEWER_KEY
        self._map_id = _VIEWER_MAPS.get(self._key, DEFAULT_MAP)
        _VIEWER_MAPS[self._key] = self._map_id
        char_state = _VIEWER_CHARS.get(self._key, {})
        self._char_name = str(char_state.get('name', DEFAULT_CHARACTER))
        self._char_key = resolve_character_key(self._char_name)
        self._char_color = tuple(char_state.get('color', DEFAULT_COLOR))
        self._char_highlight = tuple(
            char_state.get('highlight', DEFAULT_HIGHLIGHT)
        )
        self._mask_id = _VIEWER_MASKS.get(self._key, DEFAULT_MASK)
        _VIEWER_MASKS[self._key] = self._mask_id
        self._light_enabled = _VIEWER_LIGHTS.get(self._key, False)
        _VIEWER_LIGHTS[self._key] = self._light_enabled
        self._disco_enabled = _VIEWER_DISCOS.get(self._key, False)
        _VIEWER_DISCOS[self._key] = self._disco_enabled
        self._light_level = _VIEWER_LIGHT_LEVELS.get(
            self._key, DEFAULT_LIGHT_LEVEL
        )
        _VIEWER_LIGHT_LEVELS[self._key] = self._light_level
        self._name_rainbow = _VIEWER_RAINBOWS.get(self._key, False)
        _VIEWER_RAINBOWS[self._key] = self._name_rainbow
        self._effect_id = _VIEWER_EFFECTS.get(self._key, 'none')
        _VIEWER_EFFECTS[self._key] = self._effect_id
        self._picker: Any = None

        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.1 if uiscale is babase.UIScale.SMALL
            else 1.0 if uiscale is babase.UIScale.MEDIUM else 0.85
        )

        super().__init__(
            root_widget=ocw(
                size=(w, h),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=scale,
            )
        )

        is_small = uiscale is babase.UIScale.SMALL
        self._back_btn = back_button(
            parent=self._root_widget,
            position=(46 if is_small else 65, h - 73),
            on_activate_call=self._close,
        )
        bui.containerwidget(
            edit=self._root_widget, cancel_button=self._back_btn
        )

        tw(
            parent=self._root_widget,
            position=(self._title_x, h - 65),
            text=get_lang_text('CharViewer.title'),
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=400, max_height=32,
        )

        self._variants_btn = obw(
            parent=self._root_widget,
            position=(600, h - 73),
            size=(95, 40),
            label=get_lang_text('CharViewer.variants'),
            text_scale=0.6,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            autoselect=True,
            on_activate_call=self._show_variants,
        )

        self._spaz_json = _look_json(
            self._char_name,
            self._char_color,
            self._char_highlight,
        )
        self._depiction_widget = iw(
            parent=self._root_widget,
            position=(40, 90),
            size=(360, 380),
            depiction='',
            depiction_key=DEPICTION_KEY,
            depiction_take_input=True,
            mask_texture=mask_texture(self._mask_id),
            depiction_frame_color=_theme.get_color('COLOR_SECONDARY'),
            depiction_backing_color=_theme.get_color('COLOR_BACKGROUND'),
        )
        self._apply_depiction()

        mesh_opaque = bui.getmesh('level_select_button_opaque')
        mesh_transparent = bui.getmesh('level_select_button_transparent')
        mask_tex = bui.gettexture('mapPreviewMask')
        self._map_btn = obw(
            parent=self._root_widget,
            position=(425, 387),
            size=(124, 45),
            button_type='square',
            texture=_map_preview_texture(self._map_id),
            mesh_opaque=mesh_opaque,
            mesh_transparent=mesh_transparent,
            mask_texture=mask_tex,
            color=(1.0, 1.0, 1.0),
            label='',
            autoselect=True,
            on_activate_call=self._show_maps,
        )
        self._map_label = tw(
            parent=self._root_widget,
            position=(487, 375),
            size=(0, 0),
            text=MAPS[self._map_id]['name'],
            color=_theme.get_color('COLOR_PRIMARY'),
            draw_controller=self._map_btn,
            h_align='center', v_align='center',
            scale=0.6, maxwidth=220,
        )

        self._create_btn = obw(
            parent=self._root_widget,
            position=(560, 387),
            size=(110, 45),
            label='Crear posicion',
            text_scale=0.5,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._on_create_position,
        )

        icon, icon_mask = char_icon_textures(self._char_key)
        self._char_btn = obw(
            parent=self._root_widget,
            position=(425, 285),
            size=(74, 74),
            button_type='square',
            texture=icon,
            tint_texture=icon_mask,
            mask_texture=bui.gettexture('characterIconMask'),
            color=(1.0, 1.0, 1.0),
            tint_color=self._char_color,
            tint2_color=self._char_highlight,
            label='',
            autoselect=True,
            on_activate_call=self._show_characters,
        )
        self._char_label = tw(
            parent=self._root_widget,
            position=(462, 273),
            size=(0, 0),
            text=self._char_name,
            color=_theme.get_color('COLOR_PRIMARY'),
            draw_controller=self._char_btn,
            h_align='center', v_align='center',
            scale=0.6, maxwidth=200,
        )

        self._color_btn = obw(
            parent=self._root_widget,
            position=(425, 170),
            size=(56, 56),
            button_type='square',
            color=self._char_color,
            label='',
            autoselect=True,
            on_activate_call=bui.CallStrict(self._pick_color, 'color'),
        )
        self._color_label = tw(
            parent=self._root_widget,
            position=(453, 158),
            size=(0, 0),
            text=get_lang_text('CharViewer.color'),
            color=_theme.get_color('COLOR_PRIMARY'),
            draw_controller=self._color_btn,
            h_align='center', v_align='center',
            scale=0.6, maxwidth=120,
        )

        self._highlight_btn = obw(
            parent=self._root_widget,
            position=(560, 170),
            size=(56, 56),
            button_type='square',
            color=self._char_highlight,
            label='',
            autoselect=True,
            on_activate_call=bui.CallStrict(self._pick_color, 'highlight'),
        )
        self._highlight_label = tw(
            parent=self._root_widget,
            position=(588, 158),
            size=(0, 0),
            text=get_lang_text('CharViewer.highlight'),
            color=_theme.get_color('COLOR_PRIMARY'),
            draw_controller=self._highlight_btn,
            h_align='center', v_align='center',
            scale=0.6, maxwidth=120,
        )

        self._light_checkbox = bui.checkboxwidget(
            parent=self._root_widget,
            position=(425, 95),
            size=(100, 40),
            text=get_lang_text('CharViewer.light'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            color=_theme.get_color('COLOR_BUTTON'),
            maxwidth=90,
            scale=0.8,
            value=self._light_enabled,
            on_value_change_call=self._on_light_toggle,
        )
        self._disco_checkbox = bui.checkboxwidget(
            parent=self._root_widget,
            position=(535, 95),
            size=(160, 40),
            text=get_lang_text('CharViewer.disco'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            color=_theme.get_color('COLOR_BUTTON'),
            maxwidth=145,
            scale=0.8,
            value=self._disco_enabled,
            on_value_change_call=self._on_disco_toggle,
        )

        self._name_field = bui.textwidget(
            parent=self._root_widget,
            position=(405, 40),
            size=(120, 40),
            text='',
            h_align='left',
            v_align='center',
            editable=True,
            autoselect=True,
            max_chars=20,
            maxwidth=112,
            padding=4,
            color=(0.9, 0.9, 0.9, 1.0),
            description=get_lang_text('CharViewer.name'),
            on_submit_call=bui.WeakCallStrict(self._on_name_apply),
        )
        self._name_btn = obw(
            parent=self._root_widget,
            position=(528, 40),
            size=(52, 40),
            label=get_lang_text('Global.apply'),
            text_scale=0.55,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._on_name_apply,
        )
        self._rainbow_checkbox = bui.checkboxwidget(
            parent=self._root_widget,
            position=(586, 40),
            size=(111, 40),
            text=get_lang_text('CharViewer.rainbow'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            color=_theme.get_color('COLOR_BUTTON'),
            maxwidth=100,
            scale=0.75,
            value=self._name_rainbow,
            on_value_change_call=self._on_name_rainbow_toggle,
        )

        tw(
            parent=self._root_widget,
            position=(45, 50),
            size=(75, 30),
            text=get_lang_text('CharViewer.intensity'),
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='left', v_align='center',
            scale=0.6, maxwidth=75,
        )
        self._light_slider = bui.sliderwidget(
            parent=self._root_widget,
            position=(122, 46),
            size=(196, 28),
            min_value=0.0,
            max_value=1.0,
            increment=0.05,
            value=self._light_level,
            autoselect=True,
            on_drag_call=self._on_light_drag,
            on_change_call=self._on_light_change,
        )
        self._light_save_btn = obw(
            parent=self._root_widget,
            position=(326, 46),
            size=(64, 28),
            label=get_lang_text('CharViewer.save'),
            text_scale=0.6,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._on_light_save,
        )

        self._mask_btn = obw(
            parent=self._root_widget,
            position=(560, 285),
            size=(110, 45),
            label='',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            autoselect=True,
            on_activate_call=self._show_masks,
        )
        self._mask_label = tw(
            parent=self._root_widget,
            position=(615, 273),
            size=(0, 0),
            text=self._mask_id,
            color=_theme.get_color('COLOR_PRIMARY'),
            draw_controller=self._mask_btn,
            h_align='center', v_align='center',
            scale=0.6, maxwidth=200,
        )

        self._effect_btn = obw(
            parent=self._root_widget,
            position=(560, 338),
            size=(110, 45),
            label=dict(SPAWN_EFFECTS).get(self._effect_id, 'None'),
            text_scale=0.5,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            autoselect=True,
            on_activate_call=self._show_effects,
        )

    def _apply_depiction(self) -> None:
        if self._depiction_widget.exists():
            set_viewer_depiction(self._depiction_widget, self._spaz_json)

    @property
    def map_id(self) -> str:
        return self._map_id

    def _viewer(self) -> CharacterViewer | None:
        register_live_depiction()
        viewer = bui.app.ui_v1.viewers.get(self._key, CharacterViewer)
        if viewer is None:
            viewer = CharacterViewer.get(self._key)
            self._apply_depiction()
        return viewer

    def _show_maps(self) -> None:
        if self._picker is not None and self._picker.root_widget.exists():
            return
        register_live_depiction()
        self._picker = MapPickerPopup(self)

    @property
    def char_name(self) -> str:
        return self._char_name

    @property
    def char_color(self) -> tuple[float, float, float]:
        return self._char_color

    @property
    def char_highlight(self) -> tuple[float, float, float]:
        return self._char_highlight

    @property
    def mask_id(self) -> str:
        return self._mask_id

    def _show_characters(self) -> None:
        if self._picker is not None and self._picker.root_widget.exists():
            return
        register_live_depiction()
        self._picker = CharacterPickerPopup(self)

    def select_character(self, choice: str) -> None:
        choices = dict(character_choices())
        if choice not in choices:
            return
        changed = choice != self._char_name
        self._char_name = choice
        self._char_key = choices[choice]
        self._refresh_character()
        if changed:
            viewer = self._viewer()
            if viewer is not None:
                viewer.greet()

    def _pick_color(self, tag: str) -> None:
        from bauiv1lib.colorpicker import ColorPicker

        btn = self._color_btn if tag == 'color' else self._highlight_btn
        initial = self._char_color if tag == 'color' else self._char_highlight
        ColorPicker(
            parent=self._root_widget,
            position=btn.get_screen_space_center(),
            initial_color=initial,
            delegate=self,
            tag=tag,
        )

    def color_picker_selected_color(self, picker: Any, color: Any) -> None:
        rgb = tuple(float(c) for c in list(color)[:3])
        if picker.get_tag() == 'color':
            self._char_color = rgb
            if self._color_btn.exists():
                bui.buttonwidget(edit=self._color_btn, color=rgb)
        else:
            self._char_highlight = rgb
            if self._highlight_btn.exists():
                bui.buttonwidget(edit=self._highlight_btn, color=rgb)
        self._refresh_character()

    def color_picker_closing(self, picker: Any) -> None:
        del picker  # Focus stays where the user left it.

    def _refresh_character(self) -> None:
        _VIEWER_CHARS[self._key] = {
            'name': self._char_name,
            'color': self._char_color,
            'highlight': self._char_highlight,
        }
        self._spaz_json = _look_json(
            self._char_name,
            self._char_color,
            self._char_highlight,
        )

        icon, icon_mask = char_icon_textures(self._char_key)
        if self._char_btn.exists():
            bui.buttonwidget(
                edit=self._char_btn,
                texture=icon,
                tint_texture=icon_mask,
                tint_color=self._char_color,
                tint2_color=self._char_highlight,
            )
        if self._char_label.exists():
            tw(edit=self._char_label, text=self._char_name)

        viewer = self._viewer()
        if viewer is not None:
            viewer.set_spaz_def(self._spaz_json or None)
        self._apply_depiction()

    def _on_create_position(self) -> None:
        map_name = MAPS[self._map_id]['name']
        self._close()
        bui.apptimer(0.1, bui.CallStrict(enter_spawn_mode, map_name))

    def select_map(self, choice: str) -> None:
        if choice not in MAPS:
            return
        changed = choice != self._map_id
        self._map_id = choice
        _VIEWER_MAPS[self._key] = choice
        bui.buttonwidget(
            edit=self._map_btn, texture=_map_preview_texture(choice)
        )
        tw(edit=self._map_label, text=MAPS[choice]['name'])
        viewer = self._viewer()
        viewer.set_map(choice)
        if changed:
            viewer.greet()

    def _show_masks(self) -> None:
        if self._picker is not None and self._picker.root_widget.exists():
            return
        register_live_depiction()
        self._picker = MaskPickerPopup(self)

    def select_mask(self, choice: str) -> None:
        if choice not in VIEWER_MASKS:
            return
        self._mask_id = choice
        _VIEWER_MASKS[self._key] = choice
        if self._mask_label.exists():
            tw(edit=self._mask_label, text=choice)
        if self._depiction_widget.exists():
            bui.imagewidget(
                edit=self._depiction_widget,
                mask_texture=mask_texture(choice),
            )

    @property
    def effect_id(self) -> str:
        return self._effect_id

    def _show_effects(self) -> None:
        if self._picker is not None and self._picker.root_widget.exists():
            return
        register_live_depiction()
        self._picker = EffectPickerPopup(self)

    def select_effect(self, choice: str) -> None:
        if choice not in [effect[0] for effect in SPAWN_EFFECTS]:
            return
        self._effect_id = choice
        _VIEWER_EFFECTS[self._key] = choice
        if self._effect_btn.exists():
            obw(edit=self._effect_btn,
                label=dict(SPAWN_EFFECTS).get(choice, 'None'))
        self._viewer().play_spawn_effect(choice)

    def _show_variants(self) -> None:
        if self._picker is not None and self._picker.root_widget.exists():
            return
        register_live_depiction()
        self._picker = VariantPickerPopup(self)

    def select_variant(self, key: str) -> None:
        steps = VARIANTS.get(key)
        if steps is None:
            return
        for step in steps:
            if 'map' in step:
                self._sync_map(str(step['map']))
                break
        self._viewer().run_variant(key)

    def _sync_map(self, map_id: str) -> None:
        if map_id not in MAPS:
            return
        self._map_id = map_id
        _VIEWER_MAPS[self._key] = map_id
        if self._map_btn.exists():
            bui.buttonwidget(
                edit=self._map_btn, texture=_map_preview_texture(map_id)
            )
        if self._map_label.exists():
            tw(edit=self._map_label, text=MAPS[map_id]['name'])

    def _on_light_toggle(self, value: bool) -> None:
        self._light_enabled = bool(value)
        if self._light_enabled:
            self._disco_enabled = False
            if self._disco_checkbox.exists():
                bui.checkboxwidget(edit=self._disco_checkbox, value=False)
        _VIEWER_LIGHTS[self._key] = self._light_enabled
        _VIEWER_DISCOS[self._key] = self._disco_enabled
        viewer = self._viewer()
        if viewer is not None:
            viewer.set_light_enabled(self._light_enabled)
            viewer.set_disco_enabled(self._disco_enabled)

    def _on_disco_toggle(self, value: bool) -> None:
        self._disco_enabled = bool(value)
        if self._disco_enabled:
            self._light_enabled = False
            if self._light_checkbox.exists():
                bui.checkboxwidget(edit=self._light_checkbox, value=False)
        _VIEWER_LIGHTS[self._key] = self._light_enabled
        _VIEWER_DISCOS[self._key] = self._disco_enabled
        viewer = self._viewer()
        if viewer is not None:
            viewer.set_disco_enabled(self._disco_enabled)
            viewer.set_light_enabled(self._light_enabled)

    def _on_light_drag(self, value: float) -> None:
        self._set_light_level(value)

    def _on_light_change(self, value: float) -> None:
        self._set_light_level(value)

    def _set_light_level(self, value: float) -> None:
        self._light_level = max(0.0, min(1.0, float(value)))
        _VIEWER_LIGHT_LEVELS[self._key] = self._light_level
        viewer = self._viewer()
        if viewer is not None:
            viewer.set_light_level(self._light_level)

    def _on_light_save(self) -> None:
        print(
            f'[CharViewer] light level: {self._light_level:.2f}'
            f' ({int(round(self._light_level * 100))}%)'
        )

    def _on_name_apply(self) -> None:
        text = ''
        if self._name_field.exists():
            text = (bui.textwidget(query=self._name_field) or '').strip()
        self._viewer().set_name_animation(text)

    def _on_name_rainbow_toggle(self, value: bool) -> None:
        self._name_rainbow = bool(value)
        _VIEWER_RAINBOWS[self._key] = self._name_rainbow
        viewer = self._viewer()
        if viewer is not None:
            viewer.set_name_rainbow(self._name_rainbow)

    def _close(self) -> None:
        if self._picker is not None and self._picker.root_widget.exists():
            self._picker.on_popup_cancel()
        bui.containerwidget(edit=self._root_widget, transition='out_scale')


def parse_color(val: Any) -> tuple[float, float, float]:
    if isinstance(val, str):
        import ast
        try:
            val = ast.literal_eval(val)
        except Exception:
            return (1.0, 1.0, 1.0)
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        return (float(val[0]), float(val[1]), float(val[2]))
    return (1.0, 1.0, 1.0)


def build_spaz_json(
    char_name: str,
    char_key: str,
    color: tuple,
    highlight: tuple,
) -> Optional[str]:
    try:

        classic = bui.app.classic
        if classic is None:
            return None

        appearances = classic.spaz_appearances
        character_json = None
        appearance = appearances.get(char_name)
        if appearance is not None and appearance.character_json:
            character_json = appearance.character_json
        if character_json is None:
            for name, app in appearances.items():
                if (
                    app.character_json
                    and resolve_character_key(name) == char_key
                ):
                    character_json = app.character_json
                    break
        if character_json is None:
            return None

        spaz = bs.split_character(character_json).spaz
        if not spaz:
            return None

        definition = json.loads(spaz)
        basic = definition.get('b')
        if isinstance(basic, dict):
            basic['cl'] = [float(c) for c in color]
            basic['hl'] = [float(c) for c in highlight]
        return json.dumps(definition, separators=(',', ':'))
    except Exception as e:
        print(f'Error building spaz json: {e}')
        return None


def set_viewer_depiction(widget: Any, spaz_json: str) -> bool:
    try:
        from efro.dataclassio import dataclass_to_json
        import bacommon.depiction as bdep

        bui.imagewidget(
            edit=widget,
            depiction=dataclass_to_json(
                bdep.CharacterViewerDepiction(spaz=spaz_json)
            ),
        )
        return True
    except Exception as e:
        print(f'Error showing character viewer: {e}')
        return False


def clear_viewer_depiction(widget: Any) -> None:
    try:
        bui.imagewidget(edit=widget, depiction='')
    except Exception:
        pass

CELEBRATE_MESSAGES: dict[str, str] = {
    'left': 'celebrate_l',
    'right': 'celebrate_r',
    'both': 'celebrate',
}

class Celebrate:
    def __init__(
        self,
        celebrate_type: str = 'both',
        duration: int = 1000,
    ) -> None:
        self._celebrate_type = celebrate_type
        self._duration = duration

    def run(self, play: Any) -> None:
        play.celebrate(
            CELEBRATE_MESSAGES.get(self._celebrate_type, 'celebrate'),
            self._duration,
        )


class DelayOld:
    def __init__(self, time: int) -> None:
        self._time = time

    def run(self, play: Any) -> int:
        del play
        return int(0.9 * self._time)


class Move:

    def __init__(self, x: float, y: float) -> None:
        self._x = float(x)
        self._y = float(y)

    def run(self, play: Any) -> None:
        play.set_move(self._x, self._y)


class MoveLR:
    def __init__(self, x: float) -> None:
        self._x = float(x)

    def run(self, play: Any) -> None:
        play.set_move_lr(self._x)


class MoveUD:
    def __init__(self, y: float) -> None:
        self._y = float(y)

    def run(self, play: Any) -> None:
        play.set_move_ud(self._y)

SPIN_TURNS = 10

def build_greeting() -> list[Any]:
    return [Celebrate('left'), DelayOld(2000), *SCRIPT]


def build_spin(turns: int = SPIN_TURNS) -> list[Any]:
    # pylint: disable=protected-access
    if turns <= 0:
        return []
    if turns >= SPIN_TURNS:
        return list(SCRIPT)
    total = sum(
        0.9 * entry._time
        for entry in SCRIPT
        if isinstance(entry, DelayOld)
    )
    target = total * (turns / SPIN_TURNS)
    out: list[Any] = []
    acc = 0.0
    for entry in SCRIPT:
        out.append(entry)
        if isinstance(entry, DelayOld):
            acc += 0.9 * entry._time
        if acc >= target:
            break
    return out


def build_celebration() -> list[Any]:
    return [Celebrate('left'), DelayOld(2000)]


_MOVE_DIRECTIONS: dict[str, tuple[str, float]] = {
    'left': ('lr', -1.0),
    'right': ('lr', 1.0),
    'back': ('ud', -1.0),
    'forward': ('ud', 1.0),
}


def build_move(
    direction: str, times: int = 1, amount: float = 0.4
) -> list[Any]:
    axis, sign = _MOVE_DIRECTIONS.get(direction, ('lr', 1.0))
    step = MoveLR if axis == 'lr' else MoveUD
    script: list[Any] = []
    for _ in range(times):
        script.append(step(sign * amount))
        script.append(DelayOld(300))
        script.append(step(0))
        script.append(DelayOld(300))
    return script


def build_dance(times: int = 5, amount: float = 0.4) -> list[Any]:
    script: list[Any] = []
    for _ in range(times):
        script.append(MoveLR(-amount))
        script.append(DelayOld(150))
        script.append(MoveLR(amount))
        script.append(DelayOld(150))
    script.append(MoveLR(0))
    script.append(DelayOld(150))
    return script

SCRIPT: list[Any] = [
    DelayOld(20),
    MoveUD(0),
    DelayOld(60),
    MoveLR(0),
    DelayOld(10),
    MoveLR(0),
    MoveUD(0),
    DelayOld(10),
    MoveLR(0),
    MoveUD(0),
    DelayOld(20),
    MoveUD(-0.0575579),
    DelayOld(10),
    MoveUD(-0.207831),
    DelayOld(30),
    MoveUD(-0.309793),
    DelayOld(10),
    MoveUD(-0.474502),
    DelayOld(10),
    MoveLR(0.00390637),
    MoveUD(-0.647053),
    DelayOld(20),
    MoveLR(-0.0745262),
    MoveUD(-0.819605),
    DelayOld(10),
    MoveLR(-0.168645),
    MoveUD(-0.937254),
    DelayOld(30),
    MoveLR(-0.294137),
    MoveUD(-1),
    DelayOld(10),
    MoveLR(-0.411786),
    DelayOld(10),
    MoveLR(-0.639241),
    DelayOld(30),
    MoveLR(-0.75689),
    DelayOld(10),
    MoveLR(-0.905911),
    DelayOld(20),
    MoveLR(-1),
    DelayOld(50),
    MoveUD(-0.960784),
    DelayOld(20),
    MoveUD(-0.819605),
    MoveUD(-0.61568),
    DelayOld(20),
    MoveUD(-0.427442),
    DelayOld(20),
    MoveUD(-0.231361),
    DelayOld(10),
    MoveUD(-0.00390637),
    DelayOld(30),
    MoveUD(0.333354),
    MoveUD(0.584338),
    DelayOld(20),
    MoveUD(0.764733),
    DelayOld(30),
    MoveLR(-0.803949),
    MoveUD(0.913755),
    DelayOld(10),
    MoveLR(-0.647084),
    MoveUD(0.992187),
    DelayOld(20),
    MoveLR(-0.435316),
    MoveUD(1),
    DelayOld(20),
    MoveLR(-0.168645),
    MoveUD(0.976501),
    MoveLR(0.0744957),
    MoveUD(0.905911),
    DelayOld(20),
    MoveLR(0.270577),
    MoveUD(0.843165),
    DelayOld(20),
    MoveLR(0.435286),
    MoveUD(0.780419),
    DelayOld(10),
    MoveLR(0.66274),
    MoveUD(0.647084),
    DelayOld(30),
    MoveLR(0.803919),
    MoveUD(0.458846),
    MoveLR(0.929411),
    MoveUD(0.223548),
    DelayOld(20),
    MoveLR(0.95294),
    MoveUD(0.137272),
    DelayOld(20),
    MoveLR(1),
    MoveUD(-0.0509659),
    DelayOld(20),
    MoveUD(-0.247047),
    DelayOld(20),
    MoveUD(-0.443129),
    DelayOld(20),
    MoveUD(-0.694113),
    MoveUD(-0.921567),
    DelayOld(30),
    MoveLR(0.858821),
    MoveUD(-1),
    DelayOld(10),
    MoveLR(0.68627),
    DelayOld(10),
    MoveLR(0.364696),
    DelayOld(20),
    MoveLR(0.0509659),
    DelayOld(20),
    MoveLR(-0.223548),
    DelayOld(10),
    MoveLR(-0.600024),
    MoveUD(-0.913724),
    DelayOld(30),
    MoveLR(-0.858852),
    MoveUD(-0.717643),
    MoveLR(-1),
    MoveUD(-0.474502),
    DelayOld(20),
    MoveUD(-0.396069),
    DelayOld(20),
    MoveUD(-0.286264),
    DelayOld(20),
    MoveUD(-0.137242),
    DelayOld(20),
    MoveUD(0.0353099),
    DelayOld(10),
    MoveUD(0.32551),
    DelayOld(20),
    MoveUD(0.592181),
    DelayOld(10),
    MoveUD(0.851009),
    DelayOld(10),
    MoveUD(1),
    DelayOld(30),
    MoveLR(-0.764733),
    DelayOld(20),
    MoveLR(-0.403943),
    MoveLR(-0.145116),
    DelayOld(30),
    MoveLR(0.0901822),
    MoveLR(0.32548),
    DelayOld(30),
    MoveLR(0.560778),
    MoveUD(0.929441),
    DelayOld(20),
    MoveLR(0.709799),
    MoveUD(0.73336),
    MoveLR(0.803919),
    MoveUD(0.545122),
    DelayOld(20),
    MoveLR(0.882351),
    MoveUD(0.356883),
    DelayOld(10),
    MoveLR(0.968627),
    MoveUD(0.113742),
    DelayOld(20),
    MoveLR(0.992157),
    MoveUD(-0.0823389),
    DelayOld(30),
    MoveUD(-0.309793),
    DelayOld(10),
    MoveUD(-0.545091),
    DelayOld(20),
    MoveLR(0.882351),
    MoveUD(-0.874508),
    DelayOld(20),
    MoveLR(0.756859),
    MoveUD(-1),
    DelayOld(10),
    MoveLR(0.576464),
    DelayOld(20),
    MoveLR(0.254891),
    DelayOld(10),
    MoveLR(-0.0274667),
    DelayOld(10),
    MoveLR(-0.356883),
    DelayOld(30),
    MoveLR(-0.592181),
    MoveLR(-0.827479),
    MoveUD(-0.921567),
    DelayOld(20),
    MoveLR(-1),
    MoveUD(-0.749016),
    DelayOld(20),
    MoveUD(-0.61568),
    DelayOld(10),
    MoveUD(-0.403912),
    DelayOld(20),
    MoveUD(-0.207831),
    DelayOld(10),
    MoveUD(0.121586),
    DelayOld(30),
    MoveUD(0.34904),
    DelayOld(10),
    MoveUD(0.560808),
    DelayOld(10),
    MoveUD(0.827479),
    DelayOld(30),
    MoveUD(1),
    DelayOld(20),
    MoveLR(-0.976501),
    MoveLR(-0.670614),
    DelayOld(20),
    MoveLR(-0.239235),
    DelayOld(20),
    MoveLR(0.160772),
    DelayOld(20),
    MoveLR(0.443129),
    DelayOld(10),
    MoveLR(0.68627),
    MoveUD(0.976501),
    DelayOld(30),
    MoveLR(0.929411),
    MoveUD(0.73336),
    MoveLR(1),
    MoveUD(0.482376),
    DelayOld(20),
    MoveUD(0.34904),
    DelayOld(10),
    MoveUD(0.160802),
    DelayOld(30),
    MoveUD(-0.0744957),
    DelayOld(10),
    MoveUD(-0.333323),
    DelayOld(20),
    MoveUD(-0.647053),
    DelayOld(20),
    MoveUD(-0.937254),
    DelayOld(10),
    MoveLR(0.858821),
    MoveUD(-1),
    DelayOld(10),
    MoveLR(0.576464),
    DelayOld(30),
    MoveLR(0.184301),
    DelayOld(10),
    MoveLR(-0.121586),
    DelayOld(10),
    MoveLR(-0.474532),
    DelayOld(30),
    MoveLR(-0.670614),
    MoveLR(-0.851009),
    DelayOld(30),
    MoveLR(-1),
    MoveUD(-0.968627),
    DelayOld(20),
    MoveUD(-0.843135),
    DelayOld(10),
    MoveUD(-0.631367),
    DelayOld(20),
    MoveUD(-0.403912),
    MoveUD(-0.176458),
    DelayOld(20),
    MoveUD(0.0902127),
    DelayOld(20),
    MoveUD(0.380413),
    DelayOld(10),
    MoveUD(0.717673),
    DelayOld(30),
    MoveUD(1),
    DelayOld(10),
    MoveLR(-0.741203),
    DelayOld(20),
    MoveLR(-0.458846),
    DelayOld(10),
    MoveLR(-0.145116),
    DelayOld(10),
    MoveLR(0.0980255),
    DelayOld(20),
    MoveLR(0.294107),
    DelayOld(30),
    MoveLR(0.466659),
    MoveLR(0.717643),
    MoveUD(0.796106),
    DelayOld(20),
    MoveLR(0.921567),
    MoveUD(0.443159),
    DelayOld(20),
    MoveLR(1),
    MoveUD(0.145116),
    DelayOld(10),
    MoveUD(-0.0274361),
    DelayOld(30),
    MoveUD(-0.223518),
    MoveUD(-0.427442),
    DelayOld(20),
    MoveUD(-0.874508),
    DelayOld(20),
    MoveUD(-1),
    DelayOld(10),
    MoveLR(0.929411),
    DelayOld(20),
    MoveLR(0.68627),
    DelayOld(20),
    MoveLR(0.364696),
    DelayOld(20),
    MoveLR(0.0431227),
    DelayOld(10),
    MoveLR(-0.333354),
    DelayOld(20),
    MoveLR(-0.639241),
    DelayOld(20),
    MoveLR(-0.968657),
    MoveUD(-0.968627),
    DelayOld(20),
    MoveLR(-1),
    MoveUD(-0.890194),
    MoveUD(-0.866665),
    DelayOld(20),
    MoveUD(-0.749016),
    DelayOld(20),
    MoveUD(-0.529405),
    DelayOld(20),
    MoveUD(-0.30195),
    DelayOld(10),
    MoveUD(-0.00390637),
    DelayOld(10),
    MoveUD(0.262764),
    DelayOld(30),
    MoveLR(-0.600024),
    MoveUD(0.458846),
    DelayOld(10),
    MoveLR(-0.294137),
    MoveUD(0.482376),
    DelayOld(20),
    MoveLR(-0.200018),
    MoveUD(0.505905),
    DelayOld(10),
    MoveLR(-0.145116),
    MoveUD(0.545122),
    DelayOld(20),
    MoveLR(-0.0353099),
    MoveUD(0.584338),
    DelayOld(20),
    MoveLR(0.137242),
    MoveUD(0.592181),
    DelayOld(20),
    MoveLR(0.30195),
    DelayOld(10),
    MoveLR(0.490188),
    DelayOld(10),
    MoveLR(0.599994),
    MoveUD(0.529435),
    DelayOld(30),
    MoveLR(0.66274),
    MoveUD(0.3961),
    DelayOld(20),
    MoveLR(0.670583),
    MoveUD(0.231391),
    MoveLR(0.68627),
    MoveUD(0.0745262),
    Move(0, -0.01),
    DelayOld(100),
    Move(0, 0),
    DelayOld(1000),
]

LEVEL_NAME = 'Spawn Tool'


class Player(bs.Player['Team']):
    """Player for the spawn tool."""


class Team(bs.Team[Player]):
    """Team for the spawn tool."""


class SpawnToolActivity(bs.CoopGameActivity[Player, Team]):
    name = 'SpawnTool'
    tips: list[str | bs.GameTip] = []
    default_music = bs.MusicType.GRAND_ROMP

    _orig_refresh_in_game = None

    def get_score_type(self) -> str:
        return 'time'

    def get_instance_display_string(self, *, langstr: bool = False) -> Any:
        if langstr:
            return babase.Lstr(value='Spawn Tool')
        return 'Spawn Tool'

    def get_instance_scoreboard_display_string(
        self, *, langstr: bool = False
    ) -> Any:
        if langstr:
            return babase.Lstr(value='Spawn Tool')
        return 'Spawn Tool'

    def get_instance_description(self) -> str | Sequence:
        return 'Spawn capture'

    def get_instance_description_short(self) -> str | Sequence:
        return 'Spawn capture'

    @classmethod
    def _ensure_refresh_patch(cls) -> None:
        # pylint: disable=protected-access
        if cls._orig_refresh_in_game is not None:
            return
        from bauiv1lib.ingamemenu import InGameMenuWindow as igm

        cls._orig_refresh_in_game = igm._refresh_in_game

        def spawn_refresh(menu: Any, positions: Any) -> Any:
            session = bs.get_foreground_host_session()
            activity = None
            if session is not None:
                try:
                    activity = session.getactivity()
                except Exception:
                    activity = None
            if not isinstance(activity, SpawnToolActivity):
                return cls._orig_refresh_in_game(menu, positions)
            try:
                entries = getattr(session, '_custom_menu_ui', None)
                if entries:
                    entries[0] = {
                        'label': 'Spawn Tool',
                        'call': bs.WeakCallStrict(activity._open_toolbar),
                    }
            except Exception:
                pass
            return cls._orig_refresh_in_game(menu, positions)

        igm._refresh_in_game = spawn_refresh

    def __init__(self, settings: dict):
        self._toolbar: SpawnToolbar | None = None
        super().__init__(settings)

    def on_begin(self) -> None:
        super().on_begin()
        self._ensure_refresh_patch()
        bs.timer(0.3, bs.WeakCallStrict(self._open_toolbar))

    def _open_toolbar(self) -> None:
        if self._toolbar is not None:
            try:
                self._toolbar.close()
            except Exception:
                pass
            self._toolbar = None
        bui.pushcall(bui.CallStrict(self._create_toolbar))

    def _create_toolbar(self) -> None:
        map_name = ''
        try:
            if self.map:
                map_name = self.map.name
        except Exception:
            pass
        with _babase.ContextRef.empty():
            self._toolbar = SpawnToolbar(map_name=map_name, activity=self)

    def spawn_player(self, player: Player) -> bs.Actor:
        return self.spawn_player_spaz(
            player, position=self.map.get_start_position(player.team.id)
        )

    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.PlayerDiedMessage):
            super().handlemessage(msg)
            player = msg.getplayer(Player)
            player.respawn_timer = bs.Timer(
                2.0, bs.CallStrict(self.spawn_player_if_exists, player)
            )
            return None
        return super().handlemessage(msg)

    def on_end(self) -> None:
        if self._toolbar is not None:
            try:
                self._toolbar.close()
            except Exception:
                pass
            self._toolbar = None
        super().on_end()


class SpawnToolbar(bui.Window):
    def __init__(self, map_name: str, activity: SpawnToolActivity) -> None:
        self._map_name = map_name
        self._activity = activity
        self._picker: SpawnPicker | None = None
        self._row_y = 60

        screen_width, screen_height = bui.get_virtual_screen_size()
        bar_height = 120.0
        root = bui.containerwidget(
            size=(screen_width, bar_height),
            stack_offset=(0, -screen_height / 2 + bar_height / 2),
            background=False,
            transition='in_scale',
        )
        super().__init__(root_widget=root)

        self._expanded_panel = root

        bui.imagewidget(
            parent=self._expanded_panel,
            texture=bui.gettexture('black'),
            size=(screen_width + 3, bar_height + 5),
            position=(0, -2),
            opacity=0.45,
        )

        self._add_btn = bui.buttonwidget(
            parent=self._expanded_panel,
            label='Add Spawn',
            position=(15, self._row_y),
            size=(85, 24),
            color=(0.2, 0.6, 0.2),
            textcolor=(1, 1, 1),
            button_type='square',
            enable_sound=False,
            on_activate_call=self._start_capture,
        )

        self._close_btn = bui.buttonwidget(
            parent=self._expanded_panel,
            label='X',
            position=(15, self._row_y + 34),
            size=(40, 26),
            color=(0.5, 0, 0),
            textcolor=(1, 0, 0),
            button_type='square',
            enable_sound=False,
            on_activate_call=self.close,
        )

        self._camera_btn = bui.buttonwidget(
            parent=self._expanded_panel,
            label='Camera',
            position=(110, self._row_y),
            size=(85, 24),
            color=(0.2, 0.4, 0.7),
            textcolor=(1, 1, 1),
            button_type='square',
            enable_sound=False,
            on_activate_call=self._open_camera,
        )
        self._camera_overlay: CameraOverlay | None = None

        bui.containerwidget(
            edit=self._expanded_panel, cancel_button=self._close_btn
        )

    def _open_camera(self) -> None:
        from ._camera import CameraOverlay

        if self._camera_overlay is not None and (
            self._camera_overlay.get_root_widget().exists()
        ):
            return
        self._camera_overlay = CameraOverlay()

    def _start_capture(self) -> None:
        self.close()
        activity = bs.get_foreground_host_activity()
        if activity is None:
            bui.screenmessage('No active game', color=(1, 0, 0))
            return
        with activity.context:
            self._picker = SpawnPicker(
                map_name=self._map_name,
                on_done=self._on_picked,
                activity=activity,
            )

    def _on_picked(self, _pos: list[float]) -> None:
        # pylint: disable=protected-access
        self._picker = None
        self._activity._open_toolbar()

    def close(self) -> None:
        if self._root_widget is not None and self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_scale')


class SpawnPicker:
    _STEP = 0.1

    def __init__(self, map_name: str, on_done: Any, activity: Any) -> None:
        self._map_name = map_name
        self._on_done = on_done
        self._llr = 0.0
        self._lud = 0.0
        self._vdir = 0
        self._nodes: list[Any] = []
        self._node: Any = None

        player = None
        for p in activity.players:
            if p.sessionplayer.inputdevice.client_id == -1:
                player = p
                break
        if player is None:
            bui.screenmessage('Join the game first!', color=(1, 0, 0))
            return
        self._player = player

        print(f'[SpawnPicker] Starting for map={map_name}')

        with activity.context:
            mat = bs.Material()
            mat.add_actions(
                conditions=('they_are_older_than', 0),
                actions=(
                    ('modify_part_collision', 'collide', False),
                    ('modify_part_collision', 'physical', False),
                    ('modify_part_collision', 'friction', 0),
                    ('modify_part_collision', 'stiffness', 0),
                    ('modify_part_collision', 'damping', 0),
                ),
            )

            try:
                pos = tuple(player.actor.node.position)
            except Exception:
                pos = (0.0, 1.0, -3.0)

            self._node = bs.newnode(
                'prop',
                delegate=self,
                attrs={
                    'mesh': bs.getmesh('tnt'),
                    'color_texture': bs.gettexture('achievementCrossHair'),
                    'body': 'crate',
                    'density': 4.0,
                    'reflection': 'soft',
                    'reflection_scale': [1.5],
                    'shadow_size': 0.6,
                    'position': pos,
                    'gravity_scale': 0,
                    'materials': [mat],
                    'is_area_of_interest': True,
                },
            )
            bs.getsound('powerup01').play(position=pos)

            guide = bs.newnode(
                'text',
                attrs={
                    'text': (
                        'Arrows: Move | Pick Up: Up | Jump: Down'
                        ' | Punch: Confirm'
                    ),
                    'host_only': True,
                    'scale': 1.2,
                    'shadow': 1.0,
                    'flatness': 1.0,
                    'in_world': False,
                    'h_align': 'center',
                    'v_align': 'center',
                    'position': (400, 560),
                    'color': (1, 1, 0.6),
                    'opacity': 1.0,
                },
            )
            self._nodes.append(guide)

        player.assigninput(_IT.UP_DOWN, self._set_ud)
        player.assigninput(_IT.LEFT_RIGHT, self._set_lr)
        player.assigninput(_IT.JUMP_PRESS, lambda: self._set_vdir(-1))
        player.assigninput(_IT.JUMP_RELEASE, lambda: self._set_vdir(0))
        player.assigninput(_IT.PICK_UP_PRESS, lambda: self._set_vdir(1))
        player.assigninput(_IT.PICK_UP_RELEASE, lambda: self._set_vdir(0))
        player.assigninput(_IT.PUNCH_PRESS, self._confirm)

        self._move()

    def _set_lr(self, val: float) -> None:
        self._llr = val

    def _set_ud(self, val: float) -> None:
        self._lud = val

    def _set_vdir(self, direction: int) -> None:
        self._vdir = direction

    def _move(self) -> None:
        if not self._node or not self._node.exists():
            return
        x, y, z = self._node.position
        x += self._llr * self._STEP
        z -= self._lud * self._STEP
        y += self._vdir * self._STEP
        self._node.position = (x, y, z)
        bui.apptimer(0.01, self._move)

    def _confirm(self) -> None:
        if not self._node or not self._node.exists():
            return
        pos = tuple(self._node.position)
        try:
            char_pos = tuple(self._player.actor.node.position)
        except Exception:
            char_pos = (0.0, 0.0, 0.0)
        from ._camera import get_camera_pose

        cam_pos, cam_target = get_camera_pose()

        print(f'[SpawnPicker] map={self._map_name}')
        print(
            '[SpawnPicker] character='
            f'({char_pos[0]:.2f}, {char_pos[1]:.2f}, {char_pos[2]:.2f})'
        )
        print(
            '[SpawnPicker] camera='
            f'({cam_pos[0]:.2f}, {cam_pos[1]:.2f}, {cam_pos[2]:.2f})'
            ' target='
            f'({cam_target[0]:.2f}, {cam_target[1]:.2f},'
            f' {cam_target[2]:.2f})'
        )
        bui.screenmessage(
            f'Spawn: {pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f}',
            color=(0, 1, 1),
        )

        self._cleanup()
        if self._on_done is not None:
            self._on_done(list(pos))

    def _cleanup(self) -> None:
        try:
            self._player.resetinput()
            if self._player.actor is not None:
                self._player.actor.connect_controls_to_player()
        except Exception:
            pass

        for node in self._nodes:
            try:
                if node and node.exists():
                    node.delete()
            except Exception:
                pass
        self._nodes.clear()

        try:
            if self._node and self._node.exists():
                self._node.delete()
        except Exception:
            pass
        self._node = None

    def handlemessage(self, msg: Any) -> Any:
        if isinstance(msg, bs.OutOfBoundsMessage):
            try:
                pos = tuple(self._player.actor.node.position)
            except Exception:
                pos = (0.0, 1.0, -3.0)
            if self._node and self._node.exists():
                self._node.position = pos
            return None
        if isinstance(msg, bs.DieMessage):
            self._cleanup()
            if self._on_done is not None:
                self._on_done([0.0, 0.0, 0.0])
            return None
        return None


def enter_spawn_mode(map_name: str) -> None:
    # pylint: disable=protected-access
    classic = bui.app.classic
    if classic is None:
        bui.screenmessage('Classic unavailable', color=(1, 0, 0))
        return

    from bascenev1 import Level, get_map_class

    try:
        campaign = classic.campaigns['Challenges']
        campaign._levels = [
            level
            for level in campaign._levels
            if level.name != LEVEL_NAME
        ]
        classic.custom_coop_practice_games = [
            game
            for game in classic.custom_coop_practice_games
            if game != f'Challenges:{LEVEL_NAME}'
        ]
    except Exception:
        logging.exception('[SpawnTool] Failed to clear stale level')

    settings = {'map': map_name}
    level: Any = None
    try:
        preview_texture = get_map_class(map_name).get_preview_texture_spec()
    except Exception:
        preview_texture = None

    if preview_texture is not None:
        try:
            level = Level(
                name=LEVEL_NAME,
                gametype=SpawnToolActivity,
                settings=settings,
                preview_texture=preview_texture,
            )
        except Exception:
            logging.exception('[SpawnTool] preview_texture rejected')

    if level is None:
        level = Level(
            name=LEVEL_NAME,
            gametype=SpawnToolActivity,
            settings=settings,
            preview_texture_name='',
        )

    classic.add_coop_practice_level(level)
    classic.launch_coop_game(f'Challenges:{LEVEL_NAME}', force=True)
