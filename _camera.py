# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import json
import logging
import math
import os
import random
from typing import Any

import _babase
import babase
import bascenev1 as bs
import bauiv1 as bui
from bauiv1lib import colorpicker
from bascenev1lib.mainmenu import MainMenuActivity

from ._constants import (
    special_char,
    CAMERA_FILE, CFG_NAME_CAMERA_LAST_USED,
    CFG_NAME_TINT_COLOR, CFG_NAME_TINT_DISCO, CFG_NAME_TINT_DISCO_INGAME,
    CFG_NAME_TINT_DISCO_SPEED, JSONS_DEFAULT_INDENT_FILE, MY_DIRECTORY,
)
from ._storage import get_lang_text, lparty_config, save_lparty_config
from ._theme import _theme
from ._misc import ThemedOverlayWindow

_LOG = logging.getLogger(__name__)

_CAMERA_MODES: list[tuple[str, str]] = [
    ('follow', 'Camera.mode.follow'),
    ('third_person', 'Camera.mode.thirdPerson'),
    ('orbit', 'Camera.mode.orbit'),
    ('third_person_orbit', 'Camera.mode.thirdPersonOrbit'),
]


def _load_camera_positions() -> list[dict[str, Any]]:
    try:
        if os.path.exists(CAMERA_FILE):
            with open(CAMERA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as exc:
        _LOG.exception('[camera] load failed: %s', exc)
    return []


def _save_camera_positions(positions: list[dict[str, Any]]) -> None:
    try:
        if not os.path.exists(MY_DIRECTORY):
            os.makedirs(MY_DIRECTORY)
        with open(CAMERA_FILE, 'w', encoding='utf-8') as f:
            json.dump(positions, f, indent=JSONS_DEFAULT_INDENT_FILE)
        _LOG.debug('[camera] saved %d positions', len(positions))
    except Exception as exc:
        _LOG.exception('[camera] save failed: %s', exc)


def get_camera_pose() -> tuple[
    tuple[float, float, float], tuple[float, float, float]
]:
    try:
        pos = tuple(_babase.get_camera_position())
        target = tuple(_babase.get_camera_target())
        return pos, target
    except Exception as exc:
        _LOG.debug('[camera] get_camera_pose failed: %s', exc)
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)


def _fov_for(dist: float) -> float:
    try:
        from ._character import VIEWER_TUNE_DEFAULT

        ref_fov = float(VIEWER_TUNE_DEFAULT['fov'])
        ref_dist = math.dist(
            VIEWER_TUNE_DEFAULT['camera'], VIEWER_TUNE_DEFAULT['target']
        )
        if dist <= 0.0:
            return ref_fov
        half_tan = math.tan(math.radians(ref_fov) * 0.5)
        return math.degrees(2.0 * math.atan(half_tan * ref_dist / dist))
    except Exception as exc:
        _LOG.debug('[camera] _fov_for failed: %s', exc)
        return 30.0


class CameraPositionsWindow(ThemedOverlayWindow):

    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def __init__(self) -> None:
        width, height = 380, 420
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.35 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )

        super().__init__(width=width, height=height, scale=scale, close_call=self.close)
        self._positions: list[dict[str, Any]] = _load_camera_positions()

        bui.textwidget(
            parent=self._root_widget,
            position=(width * 0.45, height - 28),
            size=(0, 0),
            text=get_lang_text('Camera.positions.title'),
            scale=1.4,
            color=self._text_color,
            h_align='center',
            v_align='center',
            maxwidth=width * 0.53,
        )

        back_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(25, height - 41),
            size=(28, 28),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=self._btn_color,
            textcolor=self._text_color,
            enable_sound=False,
            on_activate_call=self.close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        bui.buttonwidget(
            parent=self._root_widget,
            position=(width - 38 - 60, height - 46),
            size=(60, 32),
            label=get_lang_text('Camera.overlay.reset'),
            button_type='square',
            color=self._btn_color,
            textcolor=self._text_color,
            autoselect=True,
            on_activate_call=self._reset,
        )

        scroll_height = height - 55
        scroll_w = int((width - 20) * 0.9)
        scroll_h = int(scroll_height * 0.88) - 3
        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=((width - scroll_w) // 2, height - 63 - scroll_h),
            size=(scroll_w, scroll_h),
            capture_arrows=True,
        )
        self._list_container = bui.containerwidget(
            parent=self._scroll,
            size=(width - 36, max(60, len(self._positions) * 46 + 10)),
            background=False,
        )

        self._build_list()

    def _build_list(self) -> None:
        for child in self._list_container.get_children():
            child.delete()

        if not self._positions:
            bui.textwidget(
                parent=self._list_container,
                position=((self._width - 36) / 2, 30),
                size=(0, 0),
                text=get_lang_text('Camera.positions.noPositions'),
                scale=0.7,
                color=(0.5, 0.5, 0.5),
                h_align='center',
                v_align='center',
            )
            return

        row_h = 40
        gap = 6
        btn_w = 75
        for i, entry in enumerate(reversed(self._positions)):
            idx = len(self._positions) - 1 - i
            y = (len(self._positions) - 1 - i) * (row_h + gap) + 6

            bui.textwidget(
                parent=self._list_container,
                position=(10, y + row_h / 2),
                size=(0, 0),
                text=entry.get('name', '?'),
                scale=0.72,
                color=self._text_color,
                h_align='left',
                v_align='center',
                maxwidth=self._width - 267,
            )
            bui.buttonwidget(
                parent=self._list_container,
                size=(btn_w, row_h - 4),
                position=(self._width - 247, y + 2),
                label=get_lang_text('Camera.positions.apply'),
                button_type='square',
                color=(0.2, 0.6, 0.2),
                textcolor=(1.0, 1.0, 1.0),
                autoselect=True,
                on_activate_call=lambda e=entry: self._apply(e),
            )
            bui.buttonwidget(
                parent=self._list_container,
                size=(btn_w, row_h - 4),
                position=(self._width - 163, y + 2),
                label=get_lang_text('Camera.positions.delete'),
                button_type='square',
                color=(0.6, 0.15, 0.15),
                textcolor=(1.0, 1.0, 1.0),
                autoselect=True,
                on_activate_call=lambda ix=idx: self._delete(ix),
            )

    def _reset(self) -> None:
        try:
            _babase.set_camera_manual(False)
            set_camera_mode = getattr(_babase, 'set_camera_mode', None)
            if set_camera_mode is not None:
                set_camera_mode('follow')
            lparty_config[CFG_NAME_CAMERA_LAST_USED] = None
            save_lparty_config(lparty_config)
            _LOG.debug('[camera] reset: manual mode off, mode follow, last cleared')
        except Exception as exc:
            _LOG.exception('[camera] _reset failed: %s', exc)

    def _apply(self, entry: dict[str, Any]) -> None:
        try:
            _babase.set_camera_manual(True)
            _babase.set_camera_position(*entry['pos'])
            _babase.set_camera_target(*entry['target'])
            _LOG.debug('[camera] applied "%s"', entry.get('name'))
            babase.screenmessage(
                f"{get_lang_text('Camera.positions.applied')}: {entry.get('name', '')}",
                color=(0.5, 0.8, 1.0),
            )
            lparty_config[CFG_NAME_CAMERA_LAST_USED] = {
                'name': entry.get('name', ''),
                'pos': entry['pos'],
                'target': entry['target'],
            }
            save_lparty_config(lparty_config)
        except Exception as exc:
            _LOG.exception('[camera] apply failed: %s', exc)

    def _delete(self, idx: int) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        entry = self._positions[idx] if 0 <= idx < len(self._positions) else None
        if entry is None:
            return
        name = entry.get('name', '?')
        confirm = ConfirmWindow(
            text=get_lang_text('Camera.positions.deleteConfirm').format(name=name),
            action=lambda: self._do_delete(idx),
            ok_text=get_lang_text('Camera.positions.delete'),
            cancel_text=bui.Lstr(resource='cancelText'),
            color=(1, 0.7, 0.7),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_delete(self, idx: int) -> None:
        if 0 <= idx < len(self._positions):
            removed = self._positions.pop(idx)
            _save_camera_positions(self._positions)
            _LOG.debug('[camera] deleted "%s"', removed.get('name'))
            if not self._positions:
                self.close()
                return
            new_h = max(60, len(self._positions) * 46 + 10)
            bui.containerwidget(edit=self._list_container, size=(self._width - 36, new_h))
            self._build_list()


class CameraOverlay(bui.Window):
    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def __init__(self) -> None:
        btn_color = _theme.get_color('COLOR_BUTTON')
        text_color = _theme.get_color('COLOR_PRIMARY')

        super().__init__(
            root_widget=bui.containerwidget(
                parent=bui.get_special_widget('overlay_stack'),
                size=(0, 0),
                on_outside_click_call=self.close,
            ),
            prevent_main_window_auto_recreate=False,
        )

        self._btn_color = btn_color
        self._text_color = text_color
        arrow_sz = (75, 75)
        arrow_half = arrow_sz[0] / 2
        arrow_gap = 5
        pos_center_x = 420
        ang_center_x = -420
        arrow_y_up = 140
        arrow_y_down = -20
        arrow_y_side = 60

        bui.textwidget(
            parent=self._root_widget,
            position=(pos_center_x, 231), size=(0, 0),
            text=get_lang_text('Camera.overlay.position'),
            scale=0.85, color=text_color,
            h_align='center', v_align='center',
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.LEFT_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(pos_center_x - arrow_half - arrow_sz[0] - arrow_gap, arrow_y_side),
            on_activate_call=lambda: self._move_pos('x', -1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.RIGHT_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(pos_center_x + arrow_half + arrow_gap, arrow_y_side),
            on_activate_call=lambda: self._move_pos('x', 1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.UP_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(pos_center_x - arrow_half, arrow_y_up),
            on_activate_call=lambda: self._move_pos('y', 1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.DOWN_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(pos_center_x - arrow_half, arrow_y_down),
            on_activate_call=lambda: self._move_pos('y', -1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=(100, 30),
            label=get_lang_text('Camera.overlay.zoomIn'),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(-550, -60),
            on_activate_call=lambda: self._move_pos('z', -1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=(100, 30),
            label=get_lang_text('Camera.overlay.zoomOut'),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(-550, -100),
            on_activate_call=lambda: self._move_pos('z', 1),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(ang_center_x, 231), size=(0, 0),
            text=get_lang_text('Camera.overlay.angle'),
            scale=0.85, color=text_color,
            h_align='center', v_align='center',
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.LEFT_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(ang_center_x - arrow_half - arrow_sz[0] - arrow_gap, arrow_y_side),
            on_activate_call=lambda: self._move_target('x', -1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.RIGHT_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(ang_center_x + arrow_half + arrow_gap, arrow_y_side),
            on_activate_call=lambda: self._move_target('x', 1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.UP_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(ang_center_x - arrow_half, arrow_y_up),
            on_activate_call=lambda: self._move_target('y', 1),
        )
        bui.buttonwidget(
            parent=self._root_widget, size=arrow_sz,
            label=special_char(babase.SpecialChar.DOWN_ARROW),
            repeat=True, button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(ang_center_x - arrow_half, arrow_y_down),
            on_activate_call=lambda: self._move_target('y', -1),
        )

        # name field
        field_w = 310
        field_x = -110
        btn_w, btn_h = 80, 30
        btn_gap = 10
        btn_total_w = btn_w * 3 + btn_gap * 2
        btn_start_x = -btn_total_w // 2

        bui.textwidget(
            parent=self._root_widget, position=(0, -30), size=(0, 0),
            text=get_lang_text('Camera.overlay.nameCam'),
            scale=0.9, color=text_color,
            h_align='center', v_align='center',
        )
        self._name_field = bui.textwidget(
            parent=self._root_widget, editable=True,
            size=(field_w, 45), position=(field_x, -80),
            text='', maxwidth=300, flatness=1.0,
            autoselect=True, v_align='center', corner_scale=0.7,
        )

        bui.buttonwidget(
            parent=self._root_widget, size=(btn_w, btn_h),
            label=get_lang_text('Camera.overlay.save'),
            button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(btn_start_x, -120), on_activate_call=self._save,
        )
        bui.buttonwidget(
            parent=self._root_widget, size=(btn_w, btn_h),
            label=get_lang_text('Camera.overlay.reset'),
            button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(btn_start_x + btn_w + btn_gap, -120), on_activate_call=self._reset,
        )
        bui.buttonwidget(
            parent=self._root_widget, size=(btn_w, btn_h),
            label=get_lang_text('Camera.overlay.done'),
            button_type='square', autoselect=True,
            color=btn_color, textcolor=text_color,
            position=(btn_start_x + (btn_w + btn_gap) * 2, -120), on_activate_call=self._done,
        )

    def _done(self) -> None:
        try:
            pos = _babase.get_camera_position()
            tgt = _babase.get_camera_target()
        except Exception as exc:
            _LOG.exception('[camera] get position failed: %s', exc)
            pos, tgt = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        babase.screenmessage(
            f'Camera: {pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f}',
            color=(0.5, 0.8, 1.0),
        )
        self.close()

    def _set_mode(self, mode: str) -> None:
        try:
            set_camera_mode = getattr(_babase, 'set_camera_mode', None)
            if set_camera_mode is None:
                babase.screenmessage(
                    get_lang_text('Camera.mode.unavailable'),
                    color=(1.0, 0.5, 0.4),
                )
                return
            _babase.set_camera_manual(False)
            set_camera_mode(mode)
            label_key = dict(_CAMERA_MODES).get(mode, mode)
            babase.screenmessage(
                f"{get_lang_text('Camera.mode.applied')}: "
                f"{get_lang_text(label_key)}",
                color=(0.5, 0.8, 1.0),
            )
            _LOG.debug('[camera] mode set to %s', mode)
        except Exception as exc:
            _LOG.exception('[camera] _set_mode failed: %s', exc)

    def _move_pos(self, axis: str, sign: int) -> None:
        try:
            x, y, z = _babase.get_camera_position()
            _LOG.debug('[camera] pos before: (%s, %s, %s)', x, y, z)
            d = float(sign)
            if axis == 'x':
                x += d
            elif axis == 'y':
                y += d
            elif axis == 'z':
                z += d
            _babase.set_camera_manual(True)
            _babase.set_camera_position(x, y, z)
            _LOG.debug('[camera] pos after: (%s, %s, %s)', x, y, z)
        except Exception as exc:
            _LOG.exception('[camera] _move_pos failed: %s', exc)

    def _move_target(self, axis: str, sign: int) -> None:
        try:
            x, y, z = _babase.get_camera_target()
            _LOG.debug('[camera] target before: (%s, %s, %s)', x, y, z)
            d = float(sign)
            if axis == 'x':
                x += d
            elif axis == 'y':
                y += d
            _babase.set_camera_manual(True)
            _babase.set_camera_target(x, y, z)
            _LOG.debug('[camera] target after: (%s, %s, %s)', x, y, z)
        except Exception as exc:
            _LOG.exception('[camera] _move_target failed: %s', exc)

    def _save(self) -> None:
        name = str(bui.textwidget(query=self._name_field)).strip()
        if not name:
            name = f'Cam {len(_load_camera_positions()) + 1}'
        try:
            pos = list(_babase.get_camera_position())
            tgt = list(_babase.get_camera_target())
        except Exception as exc:
            _LOG.exception('[camera] get position failed: %s', exc)
            return
        positions = _load_camera_positions()
        positions.append({'name': name, 'pos': pos, 'target': tgt})
        _save_camera_positions(positions)
        bui.textwidget(edit=self._name_field, text='')
        babase.screenmessage(
            f"{get_lang_text('Camera.positions.saved')}: {name}",
            color=(0.5, 1.0, 0.5),
        )
        _LOG.debug('[camera] saved "%s" pos=%s tgt=%s', name, pos, tgt)

    def _reset(self) -> None:
        try:
            _babase.set_camera_manual(False)
            set_camera_mode = getattr(_babase, 'set_camera_mode', None)
            if set_camera_mode is not None:
                set_camera_mode('follow')
            lparty_config[CFG_NAME_CAMERA_LAST_USED] = None
            save_lparty_config(lparty_config)
            _LOG.debug('[camera] reset: manual mode off, mode follow, last cleared')
        except Exception as exc:
            _LOG.exception('[camera] _reset failed: %s', exc)




_LOG = logging.getLogger(__name__)

_disco_timer: babase.AppTimer | None = None


def _apply_tint(color: tuple) -> None:
    try:
        activity = bs.get_foreground_host_activity()
        if activity is not None:
            activity.globalsnode.tint = color
    except Exception as exc:
        _LOG.debug('[tint] apply failed: %s', exc)


def _disco_tick() -> None:
    if not lparty_config.get(CFG_NAME_TINT_DISCO, False):
        return
    activity = bs.get_foreground_host_activity()
    if activity is None:
        return
    in_main = isinstance(activity, MainMenuActivity)
    in_game = isinstance(activity, bs.GameActivity)
    if not (in_main or in_game):
        return
    if in_game and not lparty_config.get(CFG_NAME_TINT_DISCO_INGAME, False):
        return
    color = (
        random.uniform(0.0, 0.6),
        random.uniform(0.0, 0.6),
        random.uniform(0.0, 0.6),
    )
    _apply_tint(color)


def _start_disco(speed: float) -> None:
    global _disco_timer
    _stop_disco()
    _disco_timer = babase.AppTimer(max(0.1, speed), _disco_tick, repeat=True)


def _stop_disco() -> None:
    global _disco_timer
    _disco_timer = None


def apply_saved_tint() -> None:
    if lparty_config.get(CFG_NAME_TINT_DISCO, False):
        speed = float(lparty_config.get(CFG_NAME_TINT_DISCO_SPEED, 1.0))
        _start_disco(speed)
    else:
        color = lparty_config.get(CFG_NAME_TINT_COLOR, (1.0, 1.0, 1.0))
        if tuple(color) != (1.0, 1.0, 1.0):
            _apply_tint(tuple(color))


class TintWindow(bui.Window):

    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def __init__(self) -> None:
        width, height = 360, 360
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.8 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )

        bg = _theme.get_color('COLOR_BACKGROUND')
        btn_color = _theme.get_color('COLOR_BUTTON')
        text_color = _theme.get_color('COLOR_PRIMARY')

        super().__init__(
            root_widget=bui.containerwidget(
                parent=bui.get_special_widget('overlay_stack'),
                size=(width, height),
                scale=scale,
                color=bg,
                stack_offset=(0, 0),
                on_outside_click_call=self.close,
            ),
            prevent_main_window_auto_recreate=False,
        )

        self._width = width
        self._height = height
        self._btn_color = btn_color
        self._text_color = text_color
        self._current_color = tuple(
            lparty_config.get(CFG_NAME_TINT_COLOR, (1.0, 1.0, 1.0))
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(width / 2, height - 26),
            size=(0, 0),
            text=get_lang_text('Tint.title'),
            scale=0.85,
            color=text_color,
            h_align='center',
            v_align='center',
            maxwidth=width - 40,
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(17, height - 42),
            size=(36, 36),
            label=special_char(babase.SpecialChar.CLOSE),
            button_type='square',
            color=btn_color,
            textcolor=text_color,
            scale=0.8,
            on_activate_call=self.close,
        )

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(20, 54),
            size=(width - 40, height - 104),
            color=_theme.get_color('COLOR_ACCENT'),
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=((width - 90) * 0.5, 10),
            size=(90, 36),
            label=get_lang_text('Tint.reset'),
            button_type='square',
            color=btn_color,
            textcolor=text_color,
            autoselect=True,
            on_activate_call=self._reset,
        )

        self._rebuild_content()

    def _rebuild_content(self) -> None:
        if hasattr(self, '_col') and self._col.exists():
            self._col.delete()

        disco_val = bool(lparty_config.get(CFG_NAME_TINT_DISCO, False))
        self._disco_val = disco_val

        item_h = 52
        total_h = 180
        if disco_val:
            total_h += item_h + 50

        col_w = self._width - 40
        self._col = bui.containerwidget(
            parent=self._scroll,
            size=(col_w, total_h),
            background=False,
        )

        y = total_h - 20

        # Color row
        y -= 30
        bui.textwidget(
            parent=self._col,
            position=(10, y),
            size=(0, 0),
            text=get_lang_text('Tint.colorLabel'),
            scale=0.75,
            color=self._text_color,
            h_align='left',
            v_align='center',
        )
        self._color_btn = bui.buttonwidget(
            parent=self._col,
            position=(col_w - 115, y - 16),
            size=(90, 32),
            label='',
            button_type='square',
            color=self._current_color,
            autoselect=True,
            on_activate_call=self._open_color_picker,
        )

        y -= item_h

        # In-game checkbox
        ingame_val = bool(lparty_config.get(CFG_NAME_TINT_DISCO_INGAME, False))
        self._ingame_val = ingame_val
        bui.checkboxwidget(
            parent=self._col,
            position=(10, y),
            size=(col_w - 20, 32),
            maxwidth=(col_w - 20) * 0.9,
            text=get_lang_text('Tint.discoInGame'),
            scale=0.82,
            value=ingame_val,
            textcolor=(0, 1, 0) if ingame_val else (0.95, 0.65, 0),
            on_value_change_call=self._on_disco_ingame_change,
        )

        y -= item_h

        # Disco checkbox
        self._disco_checkbox = bui.checkboxwidget(
            parent=self._col,
            position=(10, y),
            size=(col_w - 20, 32),
            maxwidth=(col_w - 20) * 0.9,
            text=get_lang_text('Tint.disco'),
            scale=0.82,
            value=disco_val,
            textcolor=(0, 1, 0) if disco_val else (0.95, 0.65, 0),
            on_value_change_call=self._on_disco_change,
        )

        if disco_val:
            y -= item_h - 15

            # Disco speed
            bui.textwidget(
                parent=self._col,
                position=(10, y + 7),
                size=(0, 0),
                text=get_lang_text('Tint.discoSpeed'),
                scale=0.75,
                color=self._text_color,
                h_align='left',
                v_align='center',
            )
            speed_val = lparty_config.get(CFG_NAME_TINT_DISCO_SPEED, 1.0)
            self._speed_field = bui.textwidget(
                parent=self._col,
                editable=True,
                size=(83, 38),
                position=(col_w - 90, y - 7),
                text=str(round(float(speed_val), 2)),
                maxwidth=78,
                flatness=1.0,
                autoselect=True,
                v_align='center',
                corner_scale=0.7,
                description='0.1-60',
            )

            y -= 50

            bui.buttonwidget(
                parent=self._col,
                position=(10, y),
                size=(90, 36),
                label=get_lang_text('Tint.apply'),
                button_type='square',
                color=(0.2, 0.5, 0.2),
                textcolor=(1, 1, 1),
                autoselect=True,
                on_activate_call=self._apply,
            )

    def _open_color_picker(self) -> None:
        colorpicker.ColorPicker(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height * 0.5),
            initial_color=self._current_color,
            delegate=self,
            tag='tint',
        )

    def color_picker_selected_color(self, picker: Any, color: tuple) -> None:
        self._current_color = tuple(color)
        if hasattr(self, '_color_btn') and self._color_btn.exists():
            bui.buttonwidget(edit=self._color_btn, color=self._current_color)
        lparty_config[CFG_NAME_TINT_COLOR] = list(self._current_color)
        save_lparty_config(lparty_config)
        _apply_tint(self._current_color)

    def color_picker_closing(self, picker: Any) -> None:
        pass

    def _on_disco_change(self, val: bool) -> None:
        self._disco_val = val
        lparty_config[CFG_NAME_TINT_DISCO] = val
        if val:
            speed = float(lparty_config.get(CFG_NAME_TINT_DISCO_SPEED, 1.0))
            _start_disco(speed)
        else:
            _stop_disco()
            _apply_tint(self._current_color)
        save_lparty_config(lparty_config)
        babase.pushcall(self._rebuild_content)

    def _on_disco_ingame_change(self, val: bool) -> None:
        self._ingame_val = val
        lparty_config[CFG_NAME_TINT_DISCO_INGAME] = val
        save_lparty_config(lparty_config)

    def _apply(self) -> None:
        try:
            speed = float(str(bui.textwidget(query=self._speed_field)).strip())
            speed = max(0.1, min(60.0, speed))
        except (ValueError, TypeError):
            speed = 1.0
        lparty_config[CFG_NAME_TINT_DISCO_SPEED] = speed
        if self._disco_val:
            _start_disco(speed)
        save_lparty_config(lparty_config)
        self.close()

    def _reset(self) -> None:
        _stop_disco()
        lparty_config[CFG_NAME_TINT_DISCO] = False
        lparty_config[CFG_NAME_TINT_DISCO_INGAME] = False
        lparty_config[CFG_NAME_TINT_COLOR] = [1.0, 1.0, 1.0]
        save_lparty_config(lparty_config)
        _apply_tint((1.0, 1.0, 1.0))
        self.close()