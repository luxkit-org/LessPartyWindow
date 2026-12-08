# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import babase
import bascenev1 as bs
import bauiv1 as bui

from ._constants import (
    CFG_NAME_CHAT_MUTED,
    CFG_NAME_DM_NOTIFICATION_POSITION,
    CFG_NAME_PARTY_NOTIFICATION_POSITION,
    CFG_NAME_DM_NOTIFICATION_SOUND,
    CFG_NAME_PARTY_NOTIFICATION_SOUND,
)
from ._storage import get_lang_text

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Optional

_dm_notif_stack: list = []

_DEFAULT_NOTIF_SOUNDS = {
    'dm': 'ding',
    'party': 'tap',
}


def play_notification_sound(kind: str, choice: 'Optional[str]' = None) -> None:
    """Play the notification sound configured for 'dm' or 'party'.

    An empty/sentinel choice falls back to the game's built-in sound, and a
    failed asset load also falls back so a notification is never silent.
    """
    config_key = (
        CFG_NAME_DM_NOTIFICATION_SOUND if kind == 'dm'
        else CFG_NAME_PARTY_NOTIFICATION_SOUND
    )
    fallback = _DEFAULT_NOTIF_SOUNDS.get(kind, 'tap')
    if choice is None:
        from ._storage import lparty_config
        choice = str(lparty_config.get(config_key, ''))
    if choice:
        try:
            from . import _assets
            _assets.gts(choice).get().play()
            return
        except Exception:
            pass
    try:
        bui.getsound(fallback).play()
    except Exception:
        pass


_NOTIF_RADIUS = 10.0
_NOTIF_BW = 1.8


def _round_rect(parent, x, y, w, h, r, color, opacity=1.0) -> list:
    """Filled rounded rectangle (white bars + circle corners): same
    technique the Server Manager window uses for its header cards."""
    white = bui.gettexture('white')
    disc = bui.gettexture('circle')
    r = max(1.0, min(r, w / 2.0, h / 2.0))
    parts: list = []

    def add(px, py, pw, ph, tex):
        if pw <= 0 or ph <= 0:
            return
        parts.append(bui.imagewidget(
            parent=parent, position=(px, py), size=(pw, ph),
            texture=tex, color=color, opacity=opacity))

    add(x + r, y, w - 2 * r, h, white)
    add(x, y + r, r, h - 2 * r, white)
    add(x + w - r, y + r, r, h - 2 * r, white)
    tile = 2 * r / 0.97
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        add(cx - tile / 2, cy - tile / 2, tile, tile, disc)
    return parts


def _outline_color(accent) -> tuple:
    """Derive the Server Manager header 'edge' color from the accent."""
    import colorsys
    hue, sat, _val = colorsys.rgb_to_hsv(*accent)
    return colorsys.hsv_to_rgb(hue, min(1.0, 0.15 + sat * 0.8) * 0.65, 0.72)


def _panel_fill_color(accent) -> tuple:
    """Derive the Server Manager header 'head' card color from the accent."""
    import colorsys
    hue, sat, _val = colorsys.rgb_to_hsv(*accent)
    return colorsys.hsv_to_rgb(hue, min(1.0, 0.15 + sat * 0.8) * 0.8, 0.29)


def _add_notif_panel(parent, w: float, h: float,
                     bg_color, outlined: bool) -> list:
    """Notification background.

    'outlined' mirrors a Server Manager header card: an opaque rounded
    rim plus an opaque rounded interior, both built from overlapping
    pieces. Full opacity is what keeps those overlaps invisible."""
    parts = [bui.imagewidget(
        parent=parent, position=(0, 0), size=(w, h),
        texture=bui.gettexture('shadow'), color=bg_color, opacity=0.25)]
    if outlined:
        from ._theme import _global_theme
        accent = _global_theme.get_color('COLOR_ACCENT')
        parts.extend(_round_rect(parent, 0, 0, w, h, _NOTIF_RADIUS,
                                 _outline_color(accent), 1.0))
        parts.extend(_round_rect(
            parent, _NOTIF_BW, _NOTIF_BW, w - 2 * _NOTIF_BW,
            h - 2 * _NOTIF_BW, max(1.0, _NOTIF_RADIUS - _NOTIF_BW),
            _panel_fill_color(accent), 1.0))
    else:
        parts.append(bui.imagewidget(
            parent=parent, position=(2, 0), size=(w - 4, h - 2),
            texture=bui.gettexture('white'), color=bg_color, opacity=0.30))
    return parts


def _notif_duration(message: str) -> float:
    seconds = 2.0 + len(message) / 12.0
    return max(2.0, min(seconds, 10.0))


def _get_notif_position_config(key: str = CFG_NAME_DM_NOTIFICATION_POSITION) -> str:
    try:
        from ._storage import lparty_config
    except Exception:
        return 'top-left'
    return lparty_config.get(key, 'top-left')


def _calc_stack_position(pos: str, w: float, h: float, base_y: float) -> tuple[float, float, float]:
    s = bui.get_virtual_screen_size()
    margin = 40
    gap = 10
    is_top = pos.startswith('top')

    if pos == 'top-left':
        x = margin
    elif pos == 'top-center':
        x = s[0] / 2 - w / 2
    elif pos == 'top-right':
        x = s[0] - w - margin
    elif pos == 'bottom-left':
        x = margin
    elif pos == 'bottom-center':
        x = s[0] / 2 - w / 2
    else:
        x = s[0] - w - margin

    stack_x = x - (s[0] - w) / 2
    if is_top:
        entry_y = base_y - h
        next_y = entry_y - gap
    else:
        entry_y = base_y
        next_y = entry_y + h + gap
    stack_y = entry_y - (s[1] - h) / 2
    return (stack_x, stack_y, next_y)


def _layout_dm_notifs() -> None:
    pos_cfg = _get_notif_position_config()
    is_top = pos_cfg.startswith('top')
    gap = 10
    s = bui.get_virtual_screen_size()

    if is_top:
        base_y = s[1] - gap
        entries = _dm_notif_stack
    else:
        base_y = gap
        entries = reversed(_dm_notif_stack)

    for entry in entries:
        h = entry['h']
        w = entry['w']
        sx, sy, base_y = _calc_stack_position(pos_cfg, w, h, base_y)
        try:
            bui.containerwidget(edit=entry['cnt'], stack_offset=(sx, sy))
        except Exception:
            pass


def _remove_dm_notif(entry: dict) -> None:
    if entry in _dm_notif_stack:
        _dm_notif_stack.remove(entry)
    for w in entry['widgets']:
        try:
            if w.exists():
                w.delete()
        except Exception as exc:
            print(f'[dm-notif] delete failed: {exc}')
    _layout_dm_notifs()


def _show_dm_notification(sender_name: str, message: str,
                          sender_uid=None, on_click=None) -> Optional[dict]:
    entry = {'widgets': [], 'h': 0.0, 'w': 0.0, 'cnt': None, 'timer': None, 'icon': None, 'sender_uid': sender_uid, 'on_click': on_click}
    try:
        from ._theme import _global_theme
        bg = _global_theme.get_color('COLOR_BUTTON')
        bui.get_virtual_screen_size()
        dot_s = 88
        icon_s = 48
        off_x = 15
        text_x = dot_s + icon_s + 16
        msg_scale = 0.7
        msg_len = len(message)
        shift = 7 * ((msg_len - 28) // 8 + 1) if msg_len > 28 else 0
        if msg_len > 40:
            shift += 6
        msg_x = dot_s + 8 - 130 + icon_s + 4 - shift + off_x
        msg_w = bui.get_string_width(message, suppress_warning=True, suppress_logic_thread_warning=True) * msg_scale
        w = max(300, msg_x + msg_w + dot_s + 10)
        tw = w - text_x - dot_s - 8
        h = 96

        cnt = bui.containerwidget(
            parent=bui.get_special_widget("overlay_stack"),
            size=(w, h),
            stack_offset=(0, 0),
            background=False,
            transition="in_scale",
            scale=1.0,
            on_outside_click_call=babase.CallPartial(_remove_dm_notif, entry),
        )
        entry['cnt'] = cnt
        entry['h'] = h
        entry['w'] = w
        entry['sender_uid'] = sender_uid
        entry['sender_name'] = sender_name
        entry['widgets'].append(cnt)

        bui.imagewidget(
            parent=cnt,
            position=(0, 3),
            size=(w, h - 13),
            texture=bui.gettexture("white"),
            color=bg,
            opacity=1.0,
        )
        bui.imagewidget(
            parent=cnt,
            position=(-34, 0),
            size=(dot_s, dot_s),
            texture=bui.gettexture("circle"),
            color=bg,
            opacity=1.0,
        )
        bui.imagewidget(
            parent=cnt,
            position=(w - dot_s + 35, 0),
            size=(dot_s, dot_s),
            texture=bui.gettexture("circle"),
            color=bg,
            opacity=1.0,
        )

        icon_pos = (dot_s + 8 - 130 + off_x, (h - icon_s) / 2)
        entry['icon_pos'] = icon_pos
        entry['icon_size'] = (icon_s, icon_s)
        entry['icon_parent'] = cnt
        entry['icon'] = None

        name_x = text_x - 130 + off_x
        bui.textwidget(
            parent=cnt,
            position=(name_x, h - 16 - 40 + 20 - 5),
            size=(tw, 14),
            text=sender_name,
            h_align="left",
            v_align="center",
            color=(1.0, 0.85, 0.15),
            scale=1.0,
            maxwidth=tw,
        )
        msg_h = 18
        bui.textwidget(
            parent=cnt,
            position=(msg_x, 37 - 9),
            size=(tw, msg_h),
            text=message,
            h_align="left",
            v_align="center",
            color=(0.9, 0.92, 1.0),
            scale=0.7,
        )
        entry['widgets'].append(
            _make_notif_button(
                cnt, (w, h), babase.CallPartial(_on_dm_notification_pressed, entry)
            )
        )

        duration = _notif_duration(message)
        _dm_notif_stack.append(entry)
        _layout_dm_notifs()
        entry['timer'] = babase.AppTimer(
            duration, babase.CallPartial(_remove_dm_notif, entry), repeat=False
        )
        return entry
    except Exception:
        try:
            babase.screenmessage(f'{sender_name}: {message}', color=(0.5, 0.8, 1.0))
        except Exception:
            pass


def _on_dm_notification_pressed(entry: dict) -> None:
    try:
        _remove_dm_notif(entry)
    except Exception:
        pass
    try:
        bui.getsound('ding').play()
    except Exception:
        pass
    on_click = entry.get('on_click')
    if on_click is not None:
        try:
            on_click()
        except Exception:
            pass
        return
    sender_uid = entry.get('sender_uid')
    sender_name = entry.get('sender_name', '?')
    if sender_uid is None:
        return
    _open_dm_chat('friend', sender_uid, sender_name)


def _on_dm_ach_notification_pressed(entry: dict) -> None:
    try:
        _remove_dm_ach_notif(entry)
    except Exception:
        pass
    try:
        bui.getsound('ding').play()
    except Exception:
        pass
    on_click = entry.get('on_click')
    if on_click is not None:
        try:
            on_click()
        except Exception:
            pass
        return
    sender_uid = entry.get('sender_uid')
    sender_name = entry.get('sender_name', '?')
    if sender_uid is None:
        return
    _open_dm_chat('friend', sender_uid, sender_name)


def _on_party_notification_pressed(entry: dict) -> None:
    try:
        _remove_party_notif(entry)
    except Exception:
        pass
    try:
        bui.getsound('ding').play()
    except Exception:
        pass
    try:
        from ._misc import get_active_party_window
        from .party import LessPartyWindow
        if get_active_party_window() is None:
            LessPartyWindow()
    except Exception:
        pass


def _make_notif_button(parent, size, on_activate_call) -> bui.Widget:
    return bui.buttonwidget(
        parent=parent,
        position=(0, 0),
        size=size,
        texture=bui.gettexture('empty'),
        label='',
        enable_sound=False,
        on_activate_call=on_activate_call,
    )


_dm_ach_notif_stack: list[dict] = []


def _layout_dm_ach_notifs() -> None:
    pos_cfg = _get_notif_position_config()
    is_top = pos_cfg.startswith('top')
    gap = 10
    s = bui.get_virtual_screen_size()

    if is_top:
        base_y = s[1] - gap
        entries = _dm_ach_notif_stack
    else:
        base_y = gap
        entries = reversed(_dm_ach_notif_stack)

    for entry in entries:
        h = entry['h']
        w = entry['w']
        sx, sy, base_y = _calc_stack_position(pos_cfg, w, h, base_y)
        try:
            bui.containerwidget(edit=entry['cnt'], stack_offset=(sx, sy))
        except Exception:
            pass


def _remove_dm_ach_notif(entry: dict) -> None:
    if entry in _dm_ach_notif_stack:
        _dm_ach_notif_stack.remove(entry)
    for w in entry['widgets']:
        try:
            if w.exists():
                w.delete()
        except Exception:
            pass
    _layout_dm_ach_notifs()


def _show_dm_banner_3d(sender_name: str, message: str,
                       sender_uid=None, on_click=None,
                       is_global=False) -> Optional[dict]:
    try:
        activity = bs.getactivity(doraise=False)
        if activity is None:
            return _show_dm_notification_achievement(sender_name, message, sender_uid, on_click, is_global)

        with activity.context:
            from bascenev1lib.actor.image import Image
            from bascenev1lib.actor.text import Text

            in_time = 0.300
            out_time = 3.5
            base_vr_depth = 200

            Image(
                bs.gettexture('shadow'),
                position=(-30, 10),
                front=True,
                attach=Image.Attach.BOTTOM_CENTER,
                transition=Image.Transition.IN_BOTTOM,
                vr_depth=base_vr_depth - 100,
                transition_delay=in_time,
                transition_out_delay=out_time,
                color=(0.0, 0.05, 0.12, 1),
                scale=(1200, 200),
            ).autoretain()

            msg_lines = message.split('\n')
            truncated = msg_lines[0][:80]

            Text(
                babase.Lstr(value=sender_name),
                position=(-200, 42),
                front=True,
                v_attach=Text.VAttach.BOTTOM,
                transition=Text.Transition.IN_BOTTOM,
                vr_depth=base_vr_depth,
                flatness=0.5,
                transition_delay=in_time,
                transition_out_delay=out_time,
                flash=True,
                color=(0.3, 0.6, 1.0, 1.0),
                scale=1.3,
            ).autoretain()

            Text(
                babase.Lstr(value=truncated),
                position=(-200, 22),
                front=True,
                v_attach=Text.VAttach.BOTTOM,
                transition=Text.Transition.IN_BOTTOM,
                vr_depth=base_vr_depth + 10,
                flatness=1.0,
                transition_delay=in_time + 0.05,
                transition_out_delay=out_time,
                color=(0.7, 0.8, 1.0, 1.0),
                scale=0.58,
            ).autoretain()
    except Exception:
        import traceback
        traceback.print_exc()


def _notif_ach_duration() -> float:
    return 4.0


def _show_dm_notification_achievement(sender_name: str, message: str,
                                      sender_uid=None, on_click=None,
                                      is_global=False,
                                      outlined: bool = False) -> Optional[dict]:
    entry = {'widgets': [], 'h': 0.0, 'w': 0.0, 'cnt': None, 'timer': None, 'icon': None, 'on_click': on_click}
    try:
        from ._theme import _global_theme
        bg_color = _global_theme.get_color('COLOR_BACKGROUND')
        icon_s = 64
        bg_gap = 9
        pad_left = 0
        pad_right = 32
        pad_top = 0
        pad_bottom = 0
        icon_text_gap = 16
        name_scale = 1.1
        msg_scale = 0.58

        name_w = bui.get_string_width(sender_name, suppress_warning=True, suppress_logic_thread_warning=True) * name_scale
        msg_w = bui.get_string_width(message, suppress_warning=True, suppress_logic_thread_warning=True) * msg_scale
        text_w = max(name_w, msg_w, 200.0)

        content_w = icon_s + icon_text_gap + text_w
        w = pad_left + content_w + pad_right
        icon_area_h = icon_s + bg_gap * 2
        text_area_h = name_scale * 24 + 4 + msg_scale * 16 + 15
        h = pad_top + max(icon_area_h, text_area_h + pad_top) + pad_bottom

        cnt = bui.containerwidget(
            parent=bui.get_special_widget("overlay_stack"),
            size=(w, h),
            stack_offset=(0, 0),
            background=False,
            transition="in_bottom",
            scale=1.0,
            on_outside_click_call=babase.CallPartial(_remove_dm_ach_notif, entry),
        )
        entry['cnt'] = cnt
        entry['h'] = h
        entry['w'] = w
        entry['sender_uid'] = sender_uid
        entry['sender_name'] = sender_name
        entry['widgets'].append(cnt)

        entry['widgets'].extend(_add_notif_panel(cnt, w, h, bg_color, outlined))

        icon_x = pad_left + bg_gap
        icon_y = (h - icon_s) / 2
        entry['icon_pos'] = (icon_x, icon_y)
        entry['icon_size'] = (icon_s, icon_s)
        entry['icon_parent'] = cnt
        entry['icon'] = None

        text_x = pad_left + icon_s + bg_gap + icon_text_gap
        name_y = h - pad_top - name_scale * 12 - 4 - name_scale * 12
        bui.textwidget(
            parent=cnt,
            position=(text_x, name_y),
            size=(0, 0),
            text=sender_name,
            h_align="left",
            v_align="center",
            scale=name_scale,
            color=_global_theme.get_color('COLOR_ACCENT'),
            maxwidth=text_w,
        )

        if is_global:
            bui.textwidget(
                parent=cnt,
                position=(w - 4, h - 12),
                size=(0, 0),
                text=get_lang_text('GlobalChatMenu.notifLabel'),
                h_align="right",
                v_align="top",
                scale=0.45,
                color=_global_theme.get_color('COLOR_PRIMARY'),
            )

        msg_y = name_y - 4 - msg_scale * 10 - 15
        bui.textwidget(
            parent=cnt,
            position=(text_x, msg_y),
            size=(0, 0),
            text=message,
            h_align="left",
            v_align="center",
            scale=msg_scale,
            color=(1.0, 1.0, 1.0),
            maxwidth=text_w,
        )
        entry['widgets'].append(
            _make_notif_button(
                cnt, (w, h), babase.CallPartial(_on_dm_ach_notification_pressed, entry)
            )
        )

        duration = _notif_ach_duration()
        _dm_ach_notif_stack.append(entry)
        _layout_dm_ach_notifs()
        entry['timer'] = babase.AppTimer(
            duration, babase.CallPartial(_remove_dm_ach_notif, entry), repeat=False
        )
        return entry
    except Exception:
        try:
            babase.screenmessage(f'{sender_name}: {message}', color=(0.5, 0.8, 1.0))
        except Exception:
            pass


_toast_stack: list = []


def _layout_toasts() -> None:
    """Reposition all active toasts in a vertical stack"""
    virt = bui.get_virtual_screen_size()
    gap = 10

    alive = []
    for t in _toast_stack:
        try:
            if t.exists() and not t.transitioning_out:
                alive.append(t)
        except Exception:
            pass
    _toast_stack.clear()
    _toast_stack.extend(alive)

    for i, toast in enumerate(alive):
        h = toast.size[1]
        try:
            if toast.use_stack:
                virt = bui.get_virtual_screen_size()
                gap = 10
                entry_y = gap + i * (h + gap)
                stack_y = entry_y - (virt[1] - h) / 2
                bui.containerwidget(edit=toast.root, stack_offset=(0, stack_y))
            else:
                pos_y = 10 + i * (h + gap)
                bui.containerwidget(edit=toast.root, position=(toast.root_x, pos_y))
        except Exception:
            pass


def _show_toast(
    text: str,
    text_color: tuple[float, float, float] | None = None,
    on_activate_call: 'Callable | None' = None,
) -> None:
    """Show a toast at the bottom of the screen, stacked with other toasts"""
    from ._bauiv1x import Toast
    from ._misc import get_active_party_window
    pw = get_active_party_window()
    if pw is not None and pw._root_widget.exists():
        parent = pw._root_widget
        y_offset = 0.0
        outside_call = None
    else:
        parent = bui.get_special_widget('overlay_stack')
        y_offset = 1.0
        outside_call = babase.CallPartial(_dismiss_toast)

    toast = Toast(
        parent=parent,
        text=text,
        y_offset=y_offset,
        text_color=text_color,
        on_activate_call=on_activate_call,
        on_outside_click_call=outside_call,
    )
    _toast_stack.append(toast)
    _layout_toasts()
    _start_toast_relayout()


_toast_relayout_running = False


def _start_toast_relayout() -> None:
    """Keep compacting toast positions while any toast is alive."""
    global _toast_relayout_running
    if _toast_relayout_running:
        return
    _toast_relayout_running = True

    def _tick() -> None:
        global _toast_relayout_running
        if _toast_stack:
            _layout_toasts()
            babase.apptimer(0.1, _tick)
        else:
            _toast_relayout_running = False

    babase.apptimer(0.1, _tick)


def _dismiss_toast() -> None:
    """Dismiss the topmost toast."""
    for t in reversed(_toast_stack):
        try:
            if t.exists() and not t.transitioning_out:
                t.dismiss()
                break
        except Exception:
            pass


def _open_dm_chat(target_type: str, uid=None, nickname=None) -> None:
    """Open the DM window, reusing it if already open, and switch to the target chat"""
    try:
        from ._network import set_dm_chat_target, get_active_dm_window
        from ._dm import DMWindow
        dm = get_active_dm_window()
        if dm is not None and getattr(dm, '_root_widget', None) is not None and dm._root_widget.exists():
            if target_type == 'global':
                dm._switch_to_global()
            else:
                dm._switch_to_friend({
                    'friend_uid': str(uid),
                    'friend_nickname': nickname,
                })
            return
        if target_type == 'global':
            set_dm_chat_target({'type': 'global'})
        else:
            set_dm_chat_target({
                'type': 'friend',
                'friend_uid': str(uid),
                'friend_nickname': nickname,
            })
        DMWindow()
    except Exception:
        pass


def _on_dm_toast_pressed(sender_uid, sender_name) -> None:
    """Open DM chat when toast is clicked"""
    if sender_uid is None:
        return
    _open_dm_chat('friend', sender_uid, sender_name)


def _on_global_toast_pressed() -> None:
    """Open the global chat when a global chat notification is clicked"""
    _open_dm_chat('global')


def _on_party_toast_pressed() -> None:
    """Open party window when toast is clicked"""
    try:
        bui.getsound('ding').play()
    except Exception:
        pass
    try:
        from ._misc import get_active_party_window
        from .party import LessPartyWindow
        if get_active_party_window() is None:
            LessPartyWindow()
    except Exception:
        pass


def notify_dm_received(sender_name: str, content: str, sender_uid, on_click=None, is_global=False) -> None:
    from ._storage import lparty_config
    from ._constants import CFG_NAME_DM_NOTIFICATION_TYPE

    try:
        play_notification_sound('dm')
    except Exception:
        pass
    notif_type = lparty_config.get(CFG_NAME_DM_NOTIFICATION_TYPE, 'transparent')
    if notif_type in ('window', 'solid'):
        notif_type = 'solid'
    elif notif_type == 'achievement':
        notif_type = 'transparent'
    label = get_lang_text('GlobalChatMenu.notifLabel') if is_global else ''
    if notif_type == 'default':
        try:
            color = (0.4, 0.7, 1.0)
            if sender_uid is not None:
                from ._network import get_friend_icon_data
                icon_data = get_friend_icon_data(sender_uid)
                if icon_data is not None:
                    color = icon_data.get('color', color)
            bui.screenmessage(
                f'{sender_name}{label}: {content}', color=color
            )
        except Exception:
            pass
    elif notif_type == 'toast':
        try:
            color = (0.4, 0.7, 1.0)
            if sender_uid is not None:
                from ._network import get_friend_icon_data
                icon_data = get_friend_icon_data(sender_uid)
                if icon_data is not None:
                    color = icon_data.get('color', color)
            if on_click is None:
                on_click = babase.CallPartial(_on_dm_toast_pressed, sender_uid, sender_name)
            _show_toast(f'{sender_name}{label}: {content}', text_color=color, on_activate_call=on_click)
        except Exception:
            pass
    elif notif_type == 'transparent':
        entry = _show_dm_banner_3d(sender_name, content, sender_uid, on_click, is_global)
        if entry is not None and sender_uid is not None:
            from ._network import _watch_dm_notification_icon
            _watch_dm_notification_icon(entry, sender_uid)
    elif notif_type == 'outlined':
        entry = _show_dm_notification_achievement(
            sender_name, content, sender_uid, on_click, is_global,
            outlined=True)
        if entry is not None and sender_uid is not None:
            from ._network import _watch_dm_notification_icon
            _watch_dm_notification_icon(entry, sender_uid)
    else:
        entry = _show_dm_notification(sender_name, content, sender_uid, on_click)
        if entry is not None and sender_uid is not None:
            from ._network import _watch_dm_notification_icon
            _watch_dm_notification_icon(entry, sender_uid)


def notify_global_chat_received(sender_name: str, content: str, sender_uid) -> None:
    """Notify a global chat message with a click that opens the global chat"""
    notify_dm_received(sender_name, content, sender_uid, on_click=_on_global_toast_pressed, is_global=True)


_party_notif_stack: list = []


def _layout_party_notifs() -> None:
    pos_cfg = _get_notif_position_config(CFG_NAME_PARTY_NOTIFICATION_POSITION)
    is_top = pos_cfg.startswith('top')
    gap = 10
    s = bui.get_virtual_screen_size()

    if is_top:
        base_y = s[1] - gap
        entries = _party_notif_stack
    else:
        base_y = gap
        entries = reversed(_party_notif_stack)

    for entry in entries:
        h = entry['h']
        w = entry['w']
        sx, sy, base_y = _calc_stack_position(pos_cfg, w, h, base_y)
        try:
            bui.containerwidget(edit=entry['cnt'], stack_offset=(sx, sy))
        except Exception:
            pass


def _remove_party_notif(entry: dict) -> None:
    if entry in _party_notif_stack:
        _party_notif_stack.remove(entry)
    for w in entry['widgets']:
        try:
            if w.exists():
                w.delete()
        except Exception:
            pass
    _layout_party_notifs()


def _show_party_notification_solid(
    sender_name: str,
    message: str,
    char_key: str = 'neoSpaz',
    color: tuple[float, float, float] = (1.0, 1.0, 1.0),
    highlight: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> None:

    """
        I might delete this; I didn't like how it looked
        As the message grew, it messed up the notification
        and it looked bad even with a max-width set.
    """
    entry = {'widgets': [], 'h': 0.0, 'w': 0.0, 'cnt': None, 'timer': None}
    try:
        from ._theme import _global_theme
        bg = _global_theme.get_color('COLOR_BUTTON')
        dot_s = 88
        icon_s = 48
        off_x = 15
        text_x = dot_s + icon_s + 16
        msg_scale = 0.7
        msg_len = len(message)
        shift = 7 * ((msg_len - 28) // 8 + 1) if msg_len > 28 else 0
        if msg_len > 40:
            shift += 6
        msg_x = dot_s + 8 - 130 + icon_s + 4 - shift + off_x
        msg_w = bui.get_string_width(message, suppress_warning=True, suppress_logic_thread_warning=True) * msg_scale
        w = max(300, msg_x + msg_w + dot_s + 10)
        tw = w - text_x - dot_s - 8
        h = 96

        cnt = bui.containerwidget(
            parent=bui.get_special_widget("overlay_stack"),
            size=(w, h),
            stack_offset=(0, 0),
            background=False,
            transition="in_scale",
            scale=1.0,
            on_outside_click_call=babase.CallPartial(_remove_party_notif, entry),
        )
        entry['cnt'] = cnt
        entry['h'] = h
        entry['w'] = w
        entry['widgets'].append(cnt)

        bui.imagewidget(
            parent=cnt, position=(0, 3), size=(w, h - 13),
            texture=bui.gettexture("white"), color=bg, opacity=1.0,
        )
        bui.imagewidget(
            parent=cnt, position=(-34, 0), size=(dot_s, dot_s),
            texture=bui.gettexture("circle"), color=bg, opacity=1.0,
        )
        bui.imagewidget(
            parent=cnt, position=(w - dot_s + 35, 0), size=(dot_s, dot_s),
            texture=bui.gettexture("circle"), color=bg, opacity=1.0,
        )

        icon_pos = (dot_s + 8 - 130 + off_x, (h - icon_s) / 2)
        entry['icon_parent'] = cnt
        entry['icon_pos'] = icon_pos
        entry['icon_size'] = (icon_s, icon_s)
        entry['icon'] = None

        name_x = text_x - 130 + off_x
        bui.textwidget(
            parent=cnt,
            position=(name_x, h - 16 - 40 + 20 - 5),
            size=(tw, 14),
            text=sender_name,
            h_align="left",
            v_align="center",
            color=(1.0, 0.85, 0.15),
            scale=1.0,
            maxwidth=tw,
        )
        bui.textwidget(
            parent=cnt,
            position=(msg_x, 37 - 9),
            size=(tw, 18),
            text=message,
            h_align="left",
            v_align="center",
            color=(0.9, 0.92, 1.0),
            scale=0.7,
        )
        entry['widgets'].append(
            _make_notif_button(
                cnt, (w, h), babase.CallPartial(_on_party_notification_pressed, entry)
            )
        )

        duration = _notif_duration(message)
        _party_notif_stack.append(entry)
        _layout_party_notifs()
        entry['timer'] = babase.AppTimer(
            duration, babase.CallPartial(_remove_party_notif, entry), repeat=False
        )
        return entry
    except Exception:
        try:
            babase.screenmessage(f'{sender_name}: {message}', color=(0.5, 0.8, 1.0))
        except Exception:
            pass
    return None


def _show_party_notification_transparent(
    sender_name: str,
    message: str,
    char_key: str = 'neoSpaz',
    color: tuple[float, float, float] = (1.0, 1.0, 1.0),
    highlight: tuple[float, float, float] = (1.0, 1.0, 1.0),
    outlined: bool = False,
) -> None:
    entry = {'widgets': [], 'h': 0.0, 'w': 0.0, 'cnt': None, 'timer': None}
    try:
        from ._theme import _global_theme
        bg_color = _global_theme.get_color('COLOR_BACKGROUND')
        icon_s = 64
        bg_gap = 9
        pad_left = 0
        pad_right = 32
        pad_top = 0
        pad_bottom = 0
        icon_text_gap = 16
        name_scale = 1.1
        msg_scale = 0.58

        name_w = bui.get_string_width(sender_name, suppress_warning=True, suppress_logic_thread_warning=True) * name_scale
        msg_w = bui.get_string_width(message, suppress_warning=True, suppress_logic_thread_warning=True) * msg_scale
        text_w = max(name_w, msg_w, 200.0)

        content_w = icon_s + icon_text_gap + text_w
        w = pad_left + content_w + pad_right
        icon_area_h = icon_s + bg_gap * 2
        text_area_h = name_scale * 24 + 4 + msg_scale * 16 + 15
        h = pad_top + max(icon_area_h, text_area_h + pad_top) + pad_bottom

        cnt = bui.containerwidget(
            parent=bui.get_special_widget("overlay_stack"),
            size=(w, h),
            stack_offset=(0, 0),
            background=False,
            transition="in_bottom",
            scale=1.0,
            on_outside_click_call=babase.CallPartial(_remove_party_notif, entry),
        )
        entry['cnt'] = cnt
        entry['h'] = h
        entry['w'] = w
        entry['widgets'].append(cnt)

        entry['widgets'].extend(_add_notif_panel(cnt, w, h, bg_color, outlined))

        icon_x = pad_left + bg_gap
        icon_y = (h - icon_s) / 2
        entry['icon_parent'] = cnt
        entry['icon_pos'] = (icon_x, icon_y)
        entry['icon_size'] = (icon_s, icon_s)
        entry['icon'] = None

        text_x = pad_left + icon_s + bg_gap + icon_text_gap
        name_y = h - pad_top - name_scale * 12 - 4 - name_scale * 12
        bui.textwidget(
            parent=cnt,
            position=(text_x, name_y),
            size=(0, 0),
            text=sender_name,
            h_align="left",
            v_align="center",
            scale=name_scale,
            color=(1.0, 0.85, 0.15),
            maxwidth=text_w,
        )
        msg_y = name_y - 4 - msg_scale * 10 - 15
        bui.textwidget(
            parent=cnt,
            position=(text_x, msg_y),
            size=(0, 0),
            text=message,
            h_align="left",
            v_align="center",
            scale=msg_scale,
            color=(1.0, 1.0, 1.0),
            maxwidth=text_w,
        )
        entry['widgets'].append(
            _make_notif_button(
                cnt, (w, h), babase.CallPartial(_on_party_notification_pressed, entry)
            )
        )

        duration = _notif_ach_duration()
        _party_notif_stack.append(entry)
        _layout_party_notifs()
        entry['timer'] = babase.AppTimer(
            duration, babase.CallPartial(_remove_party_notif, entry), repeat=False
        )
        return entry
    except Exception:
        try:
            babase.screenmessage(f'{sender_name}: {message}', color=(0.5, 0.8, 1.0))
        except Exception:
            pass
    return None


def _apply_party_notification_icon(entry: dict) -> None:
    """Apply a fixed neoSpaz icon to a party notification entry."""
    try:
        parent = entry.get('icon_parent')
        if parent is None or not parent.exists():
            return
        pos = entry.get('icon_pos', (0, 0))
        size = entry.get('icon_size', (48, 48))
        existing = entry.get('icon')
        if existing is not None and existing.exists():
            existing.delete()
        icon_widget = bui.imagewidget(
            parent=parent,
            position=pos,
            size=size,
            texture=bui.gettexture('neoSpazIcon'),
            tint_texture=bui.gettexture('neoSpazIconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=(1.0, 1.0, 1.0),
            tint2_color=(1.0, 1.0, 1.0),
            opacity=1,
        )
        entry['icon'] = icon_widget
        entry['widgets'].append(icon_widget)
    except Exception as e:
        print(f'[party-notif] icon apply failed: {e}')


def _on_auto_replay_reminder_pressed() -> None:
    try:
        bui.getsound('ding').play()
    except Exception:
        pass
    try:
        from ._replays import AutoReplaysWindow
        AutoReplaysWindow()
    except Exception:
        pass


def _wrap_notif_text(text: str, max_chars: int = 40) -> str:
    words = text.split()
    lines = []
    current = ''
    for w in words:
        if current and len(current) + 1 + len(w) > max_chars:
            lines.append(current)
            current = w
        else:
            current = f'{current} {w}'.strip() if current else w
    if current:
        lines.append(current)
    return '\n'.join(lines)


def _show_auto_replay_reminder() -> None:
    """Show a Notification widget for auto-saved replays at bottom-right."""
    try:
        from ._bauiv1x import Notification

        virt = bui.get_virtual_screen_size()
        size = (360, 150)
        margin = 40
        sx = (virt[0] - size[0]) / 2 - margin
        sy = -(virt[1] - size[1]) / 2 + margin

        Notification(
            parent=bui.get_special_widget('overlay_stack'),
            title=get_lang_text('Notification.autoReplays'),
            text=_wrap_notif_text(get_lang_text('AutoReplays.reminderText')),
            duration=6,
            action_label=get_lang_text('Notification.dismiss'),
            action_callback=None,
            secondary_label=get_lang_text('Menu.lastAutoReplays'),
            secondary_callback=babase.CallPartial(_on_auto_replay_reminder_pressed),
            stack_offset=(sx, sy),
        )
    except Exception:
        pass


def notify_party_chat(
    sender_name: str,
    content: str,
    color: tuple[float, float, float] = (1.0, 1.0, 1.0),
    sender_uid: str | None = None,
) -> None:
    """Show a party-window chat notification according to user settings."""
    del sender_uid  # kept for API compatibility but icon is always neoSpaz
    if bui.app.config.get(CFG_NAME_CHAT_MUTED, False):
        return
    from ._storage import lparty_config
    from ._constants import CFG_NAME_PARTY_NOTIFICATION_TYPE

    notif_type = lparty_config.get(CFG_NAME_PARTY_NOTIFICATION_TYPE, 'default')
    entry = None
    try:
        play_notification_sound('party')
    except Exception:
        pass
    if notif_type == 'transparent':
        entry = _show_party_notification_transparent(sender_name, content)
    elif notif_type == 'outlined':
        entry = _show_party_notification_transparent(
            sender_name, content, outlined=True)
    elif notif_type == 'toast':
        try:
            on_click = babase.CallPartial(_on_party_toast_pressed)
            _show_toast(f'{sender_name}: {content}', text_color=color, on_activate_call=on_click)
        except Exception:
            pass
    else:
        try:
            babase.screenmessage(f'{sender_name}: {content}', color=color)
        except Exception:
            pass

    if entry is not None:
        _apply_party_notification_icon(entry)