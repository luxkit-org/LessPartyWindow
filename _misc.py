# Released under the MIT License. See LICENSE for details.
# pylint: disable=too-many-lines,line-too-long,too-many-locals
# pylint: disable=too-many-branches,too-many-positional-arguments
# pylint: disable=protected-access,global-statement
# pylint: disable=unused-argument,invalid-name

from __future__ import annotations

import colorsys
import json
import os
import builtins as _builtins
import random
import shutil
import weakref
from datetime import datetime
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Sequence

import _bauiv1
import _babase
import babase
import bascenev1 as bs
import bauiv1 as bui
from bauiv1 import (
    containerwidget as ocw,
    buttonwidget as obw,
    imagewidget as iw,
    textwidget as tw,
    gettexture as gt,
    screenmessage as push,
    get_special_widget as zw,
    apptime,
    apptimer as teck,
)
from bauiv1lib.confirm import ConfirmWindow
from bauiv1lib.popup import PopupMenuWindow, PopupWindow

from ._constants import (
    special_char,
    QUICK_RESPONDS_FILE, DISCORD_INVITE_URL, BUYMEACOFFEE_URL, PAYPAL_URL)
from ._storage import get_lang_text, format_ban_remaining
from ._info import is_blocked, load_blacklist, set_blocked
from ._theme import _theme, _language, ReactiveTheme
from . import _assets

class CreditsWindow:

    def __init__(self, source_widget) -> None:
        self.theme = _theme
        self.language = _language
        uiscale = bui.app.ui_v1.uiscale
        width, height = 500, 450
        scale = (
            1.1 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )
        bg = _theme.get_color('COLOR_BACKGROUND')
        btn_color = _theme.get_color('COLOR_BUTTON')
        text_color = _theme.get_color('COLOR_PRIMARY')
        accent_color = _theme.get_color('COLOR_ACCENT')

        self._root_widget = bui.containerwidget(
            parent=bui.get_special_widget('overlay_stack'),
            size=(width, height),
            scale=scale,
            color=bg,
            stack_offset=(0, 0),
            on_outside_click_call=self.close,
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(width / 2, height - 26),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=self.language.get_text('Global.credits'),
            scale=1.2,
            color=text_color,
            maxwidth=width - 80,
        )
        bui.imagewidget(
            parent=self._root_widget,
            position=(width / 2 + 105, height - 80),
            size=(150, 150),
            texture=bui.gettexture('storeCharacterEaster'),
        )
        bui.buttonwidget(
            parent=self._root_widget,
            position=(32, height - 42),
            size=(36, 36),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=btn_color,
            textcolor=text_color,
            on_activate_call=self.close,
        )

        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 20),
            size=(width - 60, height - 73),
            color=accent_color,
            capture_arrows=True,
        )
        content_h = 1100
        container_w = width - 60
        self._container = bui.containerwidget(
            parent=scroll,
            size=(container_w, content_h),
            background=False,
        )

        self._build_content(container_w, content_h)

        _assets.gts('surprised').get().play()

    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def _open_discord(self) -> None:
        bui.open_url(DISCORD_INVITE_URL)

    def _open_url(self, url: str) -> None:
        try:
            bui.open_url(url)
        except Exception:
            pass

    def _donate(self, url: str) -> None:
        bui.getsound('aww').play()
        self._open_url(url)

    def _build_content(self, width: float, total_h: float) -> None:
        y = total_h - 30
        line_h = 24
        sec_sp = 30

        def add(text, color_key, scale=0.75, maxwidth=420):
            nonlocal y
            bui.textwidget(
                parent=self._container,
                position=(width / 2 - 10, y),
                size=(0, 0),
                text=text,
                color=self.theme.get_color(color_key),
                scale=scale,
                h_align='center',
                v_align='center',
                maxwidth=maxwidth,
            )

        def add_wrapped(text, color_key, scale=0.7, maxwidth=420, line_h_extra=line_h):
            nonlocal y
            for line in wrap_text(text, 50):
                bui.textwidget(
                    parent=self._container,
                    position=(width / 2 - 10, y),
                    size=(0, 0),
                    text=line,
                    color=self.theme.get_color(color_key),
                    scale=scale,
                    h_align='center',
                    v_align='center',
                    maxwidth=maxwidth,
                )
                y -= line_h_extra

        add(self.language.get_text('CreditsWindow.motivation'), 'COLOR_PRIMARY')
        y -= line_h + 4
        add_wrapped(self.language.get_text('CreditsWindow.motivationDescription'), 'COLOR_TERTIARY')
        y -= sec_sp

        add(self.language.get_text('CreditsWindow.inspiration'), 'COLOR_PRIMARY')
        y -= line_h + 4
        add_wrapped(self.language.get_text('CreditsWindow.inspirationDescription'), 'COLOR_TERTIARY')
        y -= line_h + 10

        inspiration_data = {
            'FluffyPal': ['FluffyPartyWindow'],
            'BrotherBoard': ['autorespond', 'finder', 'bauiv1x'],
            'Drap, Nizar': ['Enhanced_PartyWindow'],
            'nintendo game': ['manual camera'],
        }
        for author, mods in inspiration_data.items():
            mods_list = ', '.join(mods)
            add(f'{author} -> mods: {mods_list}', 'COLOR_TERTIARY', scale=0.8)
            y -= line_h
        y -= sec_sp

        add_wrapped(self.language.get_text('CreditsWindow.extraCredits'),
                    'COLOR_TERTIARY', line_h_extra=line_h)
        y -= sec_sp

        add_wrapped(self.language.get_text('CreditsWindow.thanksMessage'), 'COLOR_PRIMARY', line_h_extra=line_h)
        y -= sec_sp

        bui.imagewidget(
            parent=self._container,
            position=(width / 2 - 200, y + 14),
            size=(400, 1),
            texture=bui.gettexture('white'),
            color=self.theme.get_color('COLOR_TERTIARY'),
        )
        y -= 8
        add_wrapped(self.language.get_text('CreditsWindow.donateMessage'),
                    'COLOR_PRIMARY', line_h_extra=line_h)
        y -= sec_sp

        for i, (icon_name, url, dx) in enumerate((
                ('buymeacoffe_ic', BUYMEACOFFEE_URL, -15),
                ('paypal_ic', PAYPAL_URL, 0))):
            bui.buttonwidget(
                parent=self._container,
                position=(width / 2 - 65 + i * 90 + dx, y - 20),
                size=(40, 40),
                label='',
                texture=_assets.gtt(icon_name).get(),
                button_type='square',
                color=(1, 1, 1),
                on_activate_call=bui.CallStrict(self._donate, url),
            )
        y -= sec_sp

        center_x = width / 2 + 51
        bui.textwidget(
            parent=self._container,
            position=(center_x - 5, y - 30),
            size=(0, 0),
            text=get_lang_text('CreditsWindow.community'),
            color=self.theme.get_color('COLOR_PRIMARY'),
            scale=0.75,
            h_align='right',
            v_align='center',
            maxwidth=180,
        )
        bui.buttonwidget(
            parent=self._container,
            position=(center_x + 5, y - 50),
            size=(40, 40),
            label='',
            texture=bui.gettexture('discordLogo'),
            button_type='square',
            color=(1, 1, 1),
            on_activate_call=self._open_discord,
        )


class MuteUsersWindow:
    def __init__(self, origin_widget: bui.Widget) -> None:
        load_blacklist()

        uiscale = bui.app.ui_v1.uiscale
        roster = bs.get_game_roster() or []

        plus = babase.app.plus
        own_display = (
            plus.get_v1_account_display_string()
            if plus is not None and plus.get_v1_account_state() == 'signed_in'
            else None
        )

        # Collect roster entries
        entries: list[dict] = []
        seen: set[str] = set()
        for entry in roster:
            if entry.get('client_id') == -1:
                continue
            acc = entry.get('display_string', '')
            if not acc or acc in seen:
                continue
            if own_display and acc == own_display:
                continue
            profiles = [
                p.get('name_full') or p.get('name', '')
                for p in entry.get('players', [])
                if p.get('name_full') or p.get('name')
            ]
            entries.append({
                'account': acc,
                'client_id': entry.get('client_id', '?'),
                'profiles': profiles,
            })
            seen.add(acc)

        n = len(entries)
        row_h = 52
        self._width = 400
        self._height = min(90 + n * row_h, 460) if n else 130

        bg_color = _theme.get_color('COLOR_BACKGROUND')
        btn_color = _theme.get_color('COLOR_BUTTON')
        primary_color = _theme.get_color('COLOR_PRIMARY')

        self._root_widget = bui.containerwidget(
            size=(self._width, self._height),
            color=bg_color,
            transition='in_scale',
            toolbar_visibility='menu_minimal_no_back',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self._close,
            scale=(
                1.68 if uiscale is babase.UIScale.SMALL else
                1.5 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 27),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('MuteUsersWindow.title'),
            scale=1.0,
            color=primary_color,
        )

        back_btn = bui.buttonwidget(
            parent=self._root_widget,
            autoselect=True,
            position=(15, self._height - 50),
            size=(30, 30),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=btn_color,
            textcolor=primary_color,
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        if not entries:
            bui.textwidget(
                parent=self._root_widget,
                position=(self._width * 0.5, self._height * 0.5 - 10),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text=get_lang_text('MuteUsersWindow.noPlayers'),
                scale=0.85,
                color=(0.7, 0.7, 0.7),
            )
            return

        scroll_w = self._width - 35
        scroll_h = self._height - 65 - 30
        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=((self._width - scroll_w) / 2, 25),
            size=(scroll_w, scroll_h),
            simple_culling_v=50,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        sub_h = max(n * row_h, scroll_h)
        sub = bui.containerwidget(
            parent=scroll,
            size=(scroll_w - 10, sub_h),
            background=False,
        )

        y = sub_h - row_h
        for entry in entries:
            account = entry['account']
            client_id = entry['client_id']
            profiles = entry['profiles']
            profile_str = profiles[0] if profiles else ''
            blocked = is_blocked(account)
            name_color = (1.0, 0.3, 0.3) if blocked else (0.9, 0.9, 0.9)

            label = f'{client_id}) {account}'
            if profile_str:
                label += f' | {profile_str}'

            w = bui.checkboxwidget(
                parent=sub,
                size=(scroll_w - 30, row_h - 8),
                maxwidth=scroll_w - 40,
                text=babase.Lstr(value=label),
                scale=0.72,
                position=(0, y + 4),
                value=blocked,
                textcolor=name_color,
            )
            bui.checkboxwidget(
                edit=w,
                on_value_change_call=bui.CallPartial(self._on_toggle, account, w),
            )

            y -= row_h

    def _on_toggle(self, account: str, widget: bui.Widget, value: bool) -> None:
        set_blocked(account, value)
        bui.checkboxwidget(
            edit=widget,
            textcolor=(1.0, 0.3, 0.3) if value else (0.9, 0.9, 0.9),
        )
        pw = get_active_party_window()
        if pw is not None:
            pw._roster = None

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class ReplayNameSavingPopup(PopupWindow):
    def __init__(self) -> None:
        width = 600
        height = 250
        uiscale = bui.app.ui_v1.uiscale
        bg = _theme.get_color('COLOR_BACKGROUND')
        color_primary = _theme.get_color('COLOR_PRIMARY')
        color_secondary = _theme.get_color('COLOR_SECONDARY')
        btn_color = _theme.get_color('COLOR_BUTTON')

        super().__init__(
            position=(0.0, 0.0),
            size=(width, height),
            scale=(
                1.8 if uiscale is babase.UIScale.SMALL else
                1.5 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
            bg_color=bg,
        )

        cancel_btn = bui.buttonwidget(
            parent=self.root_widget,
            position=(40, height - 48),
            size=(30, 30),
            label='X',
            button_type='square',
            color=btn_color,
            textcolor=color_primary,
            enable_sound=False,
            on_activate_call=self._on_cancel_press,
        )

        # Title
        bui.textwidget(
            parent=self.root_widget,
            text=get_lang_text('saveReplayTitle'),
            position=(width * 0.5, height - 45),
            maxwidth=width * 0.85,
            color=color_primary,
            scale=0.8,
            size=(0, 0),
            h_align='center',
            v_align='center',
            selectable=True,
            click_activate=True,
            on_activate_call=self._insert_default_name,
        )

        enter_text = get_lang_text('saveReplayEnter')
        b_width = min(len(enter_text) * 13.5, 300) + 15
        enter_btn = bui.buttonwidget(
            parent=self.root_widget,
            position=(width * 0.5 - b_width * 0.5, 20),
            size=(b_width, 53),
            scale=1.0,
            label=enter_text,
            on_activate_call=self._do_enter,
            enable_sound=False,
        )

        tf_y = height - 121
        self._text_field = bui.textwidget(
            parent=self.root_widget,
            position=(width * 0.025 + 25, tf_y),
            size=(width * 0.95 - 50, 46),
            text='',
            h_align='left',
            v_align='center',
            max_chars=100,
            maxwidth=width * 0.9,
            color=color_primary,
            editable=True,
            padding=4,
            on_submit_call=enter_btn.activate,
        )
        bui.widget(edit=cancel_btn, down_widget=self._text_field)
        bui.containerwidget(
            edit=self.root_widget,
            cancel_button=cancel_btn,
            start_button=enter_btn,
            selected_child=self._text_field,
        )

        info_items = [
            ('$date', get_lang_text('saveReplayInfoDate').format('$date')),
            ('$time', get_lang_text('saveReplayInfoTime').format('$time')),
        ]
        info_y = tf_y - 22.5
        for placeholder, text in info_items:
            bui.textwidget(
                parent=self.root_widget,
                text=text,
                position=(-30, info_y),
                color=color_secondary,
                size=(width * 0.9, 30),
                scale=0.75,
                h_align='left',
                v_align='center',
                selectable=True,
                click_activate=True,
                on_activate_call=bui.CallStrict(self._append_placeholder, placeholder),
            )
            info_y -= 22.5

    def _append_placeholder(self, placeholder: str) -> None:
        current = bui.textwidget(query=self._text_field)
        if placeholder not in current:
            bui.textwidget(edit=self._text_field, text=current + placeholder)

    def _insert_default_name(self) -> None:
        current = bui.textwidget(query=self._text_field)
        default = 'My Replay $date $time'
        if not current or not current.strip():
            bui.textwidget(edit=self._text_field, text=default)
        else:
            text = get_lang_text('saveReplayConfirmReplaceDefault')
            tf = self._text_field

            def _do_replace() -> None:
                bui.textwidget(edit=tf, text=default)

            ConfirmWindow(
                origin_widget=self.root_widget,
                text=f'{text}?',
                width=min(len(text) * 13.5, 600),
                height=125,
                action=_do_replace,
                cancel_is_selected=True,
            )

    def on_popup_cancel(self) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')

    def _on_cancel_press(self) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')
        bui.getsound('swish').play()

    def _do_enter(self) -> None:
        name = bui.textwidget(query=self._text_field)
        if not name or not name.strip():
            babase.screenmessage(
                get_lang_text('saveReplayEmptyName'), color=(1.0, 0.3, 0.3))
            bui.getsound('error').play()
            bui.containerwidget(
                edit=self.root_widget, selected_child=self._text_field)
            return
        self._save_replay(name.strip())

    def _save_replay(self, custom_name: str) -> None:

        try:
            replay_dir = _babase.get_replays_dir()
            name = custom_name.replace(
                '$date', datetime.now().strftime('%Y-%m-%d')
            ).replace(
                '$time', datetime.now().strftime('%H-%M-%S')
            )
            dest = os.path.join(replay_dir, f'{name}.brp')

            if os.path.exists(dest):
                text = get_lang_text('saveReplayOverwriteConfirm')
                ConfirmWindow(
                    text=f'{text}?',
                    width=min(len(text) * 13.5, 600),
                    height=120,
                    action=bui.CallStrict(self._do_save, dest),
                    cancel_is_selected=True,
                    origin_widget=self.root_widget,
                )
            else:
                self._do_save(dest)
        except Exception:
            babase.screenmessage(
                get_lang_text('Menu.replaySaveFailed'), color=(1.0, 0.3, 0.3))

    def _do_save(self, dest: str) -> None:

        try:
            src = os.path.join(_babase.get_replays_dir(), '__lastReplay.brp')
            if not os.path.exists(src):
                babase.screenmessage(
                    get_lang_text('Menu.replayNoLastReplay'), color=(1.0, 0.3, 0.3))
                bui.getsound('error').play()
                return
            shutil.copy2(src, dest)
            babase.screenmessage(
                get_lang_text('Menu.replaySaved'), color=(0.0, 1.0, 0.5))
            bui.getsound('gunCocking').play()
        except Exception:
            babase.screenmessage(
                get_lang_text('Menu.replaySaveFailed'), color=(1.0, 0.3, 0.3))

        bui.containerwidget(edit=self.root_widget, transition='out_scale')


def fmt_ban_msg(ban: dict) -> str:
    reason = (ban.get('reason') or '').strip()
    time_str = format_ban_remaining(ban)
    msg = get_lang_text('Chat.bannedFor').format(time=time_str)
    if reason:
        ban_reason = get_lang_text('Chat.banReason').format(reason=reason)
        msg += f' | {ban_reason}'
    return msg


def _name_colors_from_primary(primary: tuple) -> tuple[list, list]:
    r, g, b = float(primary[0]), float(primary[1]), float(primary[2])
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    s = min(1.0, max(s, 0.9))
    v = 1.0
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    text = [
        min(1.0, max(0.0, r)),
        min(1.0, max(0.0, g)),
        min(1.0, max(0.0, b)),
    ]
    return text, [text[0], text[1], text[2], 1.0]


def account_name_depiction(
    nick: str,
    hide_icon: bool = True,
    drop_icon: bool = False,
    plain: bool = False,
    color: tuple | None = None,
    blank_text: bool = False,
    blank_len: int = 20,
) -> str:

    classic = bui.app.classic
    raw = '' if classic is None else classic.account_name_depiction
    if not raw:
        return raw
    try:
        wrap = json.loads(raw)
        block = json.loads(wrap['j'])
        basic = block.get('b')
        if isinstance(basic, dict):
            if blank_text:
                basic['t'] = ' ' * blank_len
            elif nick:
                basic['t'] = nick
        capsule = block.get('c')
        if color is not None:
            col = [float(color[0]), float(color[1]), float(color[2])]
        else:
            col = _name_colors_from_primary(
                _theme.get_color('COLOR_ACCENT')
            )[0]
        if isinstance(basic, dict):
            basic['c'] = col
        if isinstance(capsule, dict):
            capsule['cc'] = [col[0], col[1], col[2], 1.0]
        if isinstance(capsule, dict) and not plain:
            if drop_icon:
                for k in ('it', 'ic', 'is', 'ie'):
                    capsule.pop(k, None)
                capsule['r'] = round(float(capsule.get('r', 2.3)) + 2.0, 2)
            else:
                if hide_icon and 'it' in capsule:
                    capsule['ic'] = [0.0, 0.0, 0.0, 0.0]
                capsule['r'] = round(float(capsule.get('r', 2.3)) + 2.0, 2)
                capsule['ie'] = round(float(capsule.get('ie', 0.9)) + 0.2, 2)
        wrap['j'] = json.dumps(block, separators=(',', ':'))
        return json.dumps(wrap, separators=(',', ':'))
    except Exception as e:
        print(f'Error patching name depiction: {e}')
        return raw


def short_account_name(name: str, limit: int = 8) -> str:
    return name if len(name) <= limit else f'{name[:limit]}...'


def bw(*, oac=None, **k) -> _bauiv1.Widget:
    return obw(
        texture=gt('white'),
        on_activate_call=oac,
        enable_sound=False,
        **k
    )


def cw(*, size=None, oac=None, **k):
    p = ocw(
        parent=zw('overlay_stack'),
        background=False,
        transition='in_scale',
        size=size,
        on_outside_click_call=oac,
        **k
    )
    x, y = babase.get_virtual_screen_size()
    iw(
        parent=p,
        texture=gt('white'),
        size=(x * 2, y * 2),
        position=(-x * 0.5, 0 - 200),
        opacity=0.55,
        color=(0, 0, 0)
    )
    iw(parent=p, size=size)
    return (p,)


def simple_popup_container(
    width: float,
    height: float,
    uiscale: babase.UIScale,
    color: Sequence[float] | None = None,
    transition: str = 'in_scale',
    toolbar_visibility: str = 'menu_minimal_no_back',
) -> _bauiv1.Widget:
    if color is None:
        color = _theme.get_color('COLOR_BACKGROUND')
    return ocw(
        size=(width, height),
        color=color,
        transition=transition,
        toolbar_visibility=toolbar_visibility,
        parent=zw('overlay_stack'),
        scale=(
            2.1 if uiscale is babase.UIScale.SMALL else
            1.5 if uiscale is babase.UIScale.MEDIUM else 1.0
        ),
    )


def popup_container_widget(
    width: float,
    height: float,
    uiscale: babase.UIScale,
    on_outside_click_call: Callable[[], Any],
    color: Sequence[float],
    scale: float | None = None,
    transition: str = 'in_scale',
    toolbar_visibility: str = 'menu_minimal_no_back',
    scale_origin_stack_offset: Sequence[float] | None = None,
) -> _bauiv1.Widget:
    if scale is None:
        scale = (
            2.1 if uiscale is babase.UIScale.SMALL else
            1.5 if uiscale is babase.UIScale.MEDIUM else 1.0
        )
    kwargs: dict = {
        'size': (width, height),
        'color': color,
        'transition': transition,
        'toolbar_visibility': toolbar_visibility,
        'parent': zw('overlay_stack'),
        'on_outside_click_call': on_outside_click_call,
        'scale': scale,
    }
    if scale_origin_stack_offset is not None:
        kwargs['scale_origin_stack_offset'] = scale_origin_stack_offset
    return ocw(**kwargs)


def overlay_container_widget(
    width: float,
    height: float,
    scale: float,
    color: Sequence[float],
    on_outside_click_call: Callable[[], Any],
    stack_offset: Sequence[float] = (0, 0),
) -> _bauiv1.Widget:
    return ocw(
        parent=zw('overlay_stack'),
        size=(width, height),
        scale=scale,
        color=color,
        stack_offset=stack_offset,
        on_outside_click_call=on_outside_click_call,
    )

class ThemedPopupMenu(PopupMenuWindow):

    def __init__(
        self,
        *args,
        bg_color: tuple,
        text_color: tuple,
        scroll_color: tuple | None = None,
        scroll_threshold: int | None = None,
        scroll_height_offset: int = 0,
        highlight_choices: dict | None = None,
        intercept_scrollwidget: bool = False,
        **kwargs,
    ):

        _orig_tw = bui.textwidget
        _text_widgets: list[bui.Widget] = []
        _orig_sw = bui.scrollwidget
        _scroll_widgets: list[bui.Widget] = []

        def _intercept_tw(*a, **kw):
            result = _orig_tw(*a, **kw)
            if kw.get('parent') is not None and 'size' in kw:
                _text_widgets.append(result)
            return result

        def _intercept_sw(*a, **kw):
            result = _orig_sw(*a, **kw)
            if kw.get('parent') is not None:
                _scroll_widgets.append(result)
            return result

        _choices_ref = kwargs.get('choices') or (args[1] if len(args) > 1 else None)
        _orig_len = None
        if (
            scroll_threshold is not None
            and _choices_ref is not None
            and _builtins.len(_choices_ref) > scroll_threshold
        ):
            _orig_len = _builtins.len
            def _patched_len(x: object) -> int:
                if x is _choices_ref:
                    return 9
                return _orig_len(x)
            _builtins.len = _patched_len

        try:
            bui.textwidget = _intercept_tw
            if intercept_scrollwidget:
                bui.scrollwidget = _intercept_sw
            super().__init__(*args, **kwargs)
        finally:
            bui.textwidget = _orig_tw
            if intercept_scrollwidget:
                bui.scrollwidget = _orig_sw
            if _orig_len is not None:
                _builtins.len = _orig_len

        ocw(edit=self.root_widget, color=bg_color)
        for i, w in enumerate(_text_widgets):
            if w.exists():
                if highlight_choices and i in highlight_choices:
                    tw(edit=w, color=highlight_choices[i])
                else:
                    tw(edit=w, color=text_color)

        if intercept_scrollwidget:
            for w in _scroll_widgets:
                if w.exists():
                    sw = bui.scrollwidget
                    sw(edit=w, color=scroll_color or bg_color)

        if hasattr(self, '_scrollwidget') and self._scrollwidget.exists():
            sw_kw: dict = {}
            if scroll_color:
                sw_kw['color'] = scroll_color
            if scroll_height_offset:
                sw_kw['size'] = (
                    self._width - 40,
                    self._height - 40 - scroll_height_offset,
                )
            if sw_kw:
                bui.scrollwidget(edit=self._scrollwidget, **sw_kw)


class ThemedPopupWindow(PopupWindow):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ocw(
            edit=self.root_widget,
            color=_theme.get_color('COLOR_BACKGROUND'),
            on_outside_click_call=self._close,
        )


class ThemedOverlayWindow(bui.Window):

    def __init__(
        self,
        width: float,
        height: float,
        scale: float,
        close_call: Callable[[], Any],
    ):
        bg = _theme.get_color('COLOR_BACKGROUND')
        self._btn_color = _theme.get_color('COLOR_BUTTON')
        self._text_color = _theme.get_color('COLOR_PRIMARY')
        super().__init__(
            root_widget=overlay_container_widget(
                width=width,
                height=height,
                scale=scale,
                color=bg,
                on_outside_click_call=close_call,
            ),
            prevent_main_window_auto_recreate=False,
        )
        self._width = width
        self._height = height


def back_button(
    parent: _bauiv1.Widget,
    position: Sequence[float],
    size: Sequence[float] = (28, 28),
    on_activate_call: Callable[[], Any] | None = None,
    color: Sequence[float] | None = None,
    text_color: Sequence[float] | None = None,
) -> _bauiv1.Widget:
    if color is None:
        color = _theme.get_color('COLOR_BUTTON')
    if text_color is None:
        text_color = _theme.get_color('COLOR_PRIMARY')
    return obw(
        parent=parent,
        position=position,
        size=size,
        label=special_char(babase.SpecialChar.BACK),
        button_type='backSmall',
        color=color,
        textcolor=text_color,
        on_activate_call=on_activate_call,
    )


def peek_button(
    parent: _bauiv1.Widget,
    position: Sequence[float],
    size: Sequence[float],
    on_activate_call: Callable[[], Any] | None = None,
) -> _bauiv1.Widget:
    btn = obw(
        parent=parent,
        size=size,
        position=position,
        label='',
        texture=gt('cuteSpaz'),
        color=(1.0, 1.0, 1.0),
        autoselect=True,
        scale=0.85,
    )
    if on_activate_call is not None:
        obw(edit=btn, on_activate_call=on_activate_call)
    return btn


def join_button(
    parent: _bauiv1.Widget,
    position: Sequence[float],
    size: Sequence[float],
    on_activate_call: Callable[[], Any],
) -> _bauiv1.Widget:
    return obw(
        parent=parent,
        size=size,
        position=position,
        label=get_lang_text('RecentServers.join'),
        button_type='square',
        color=(0.2, 0.5, 0.2),
        textcolor=(1.0, 1.0, 1.0),
        autoselect=True,
        scale=0.85,
        on_activate_call=on_activate_call,
    )


def build_popup_window(
    width: float,
    height: float,
    title: str | None = None,
    close_call: Callable[[], Any] | None = None,
    title_y_offset: float = 0.0,
) -> _bauiv1.Widget:
    root = popup_container_widget(
        width=width,
        height=height,
        uiscale=bui.app.ui_v1.uiscale,
        on_outside_click_call=close_call,
        color=_theme.get_color('COLOR_BACKGROUND'),
    )
    if title is not None:
        tw(
            parent=root,
            position=(width * 0.5, height - 22 - title_y_offset),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=title,
            scale=0.9,
            color=(1, 1, 1),
        )
    return root


def popup_header(
    root_widget: _bauiv1.Widget,
    width: float,
    height: float,
    title: str,
    text_color: Sequence[float],
    btn_color: Sequence[float],
    close_call: Callable[[], Any],
    offset_y: float = 0.0,
) -> _bauiv1.Widget:
    tw(
        parent=root_widget,
        position=(width / 2, height - 26 - offset_y),
        size=(0, 0),
        text=title,
        scale=0.85,
        color=text_color,
        h_align='center',
        v_align='center',
        maxwidth=width - 80,
    )
    return back_button(
        parent=root_widget,
        position=(27, height - 42 - offset_y),
        size=(36, 36),
        on_activate_call=close_call,
        color=btn_color,
        text_color=text_color,
    )


def right_arrow_button(
    parent: _bauiv1.Widget,
    position: Sequence[float],
    size: Sequence[float] = (40, 40),
    on_activate_call: Callable[[], Any] | None = None,
    color: Sequence[float] = (1, 1, 1),
    autoselect: bool = True,
    **kwargs,
) -> _bauiv1.Widget:
    return obw(
        parent=parent,
        position=position,
        size=size,
        label='',
        texture=gt('rightButton'),
        color=color,
        autoselect=autoselect,
        on_activate_call=on_activate_call,
        **kwargs,
    )

# This could be removed in future versions
def TIP(text: str, color: tuple | None = None, sound: str | None = 'ding') -> None:
    if color is None:
        try:
                        color = ReactiveTheme().get_color('COLOR_TERTIARY')
        except Exception:
            color = (1.0, 1.0, 1.0)
    push(text, color)
    if sound:
        bui.getsound(sound).play()


# Spinner animation state keyed by widget id
_spinner_states: Dict[int, Any] = {}


def spinner(
    *,
    edit: _bauiv1.Widget | None = None,
    parent: _bauiv1.Widget | None = None,
    size: Optional[Sequence[float]] = None,
    position: Optional[Sequence[float]] = None,
    color: Optional[Sequence[float]] = None,
    opacity: float | None = None,
    style: str = 'bomb',
    fade: bool = True,
    visible: bool = True
) -> _bauiv1.Widget:
    if size is None:
        size = (50, 50)
    if color is None:
        color = (1, 1, 1)

    if edit is not None:
        widget_id = id(edit)
        if widget_id in _spinner_states:
            _spinner_states[widget_id]['visible'] = visible
        return edit

    image_widget = iw(
        parent=parent,
        size=size,
        position=position,
        color=color,
        opacity=1.0 if visible else 0.0,
        texture=gt('spinner0'),
        has_alpha_channel=True
    )
    main_widget = image_widget
    widget_id = id(main_widget)

    def update_spinner() -> None:
        if not main_widget.exists():
            _spinner_states.pop(widget_id, None)
            return
        if widget_id not in _spinner_states:
            return
        state = _spinner_states[widget_id]
        current_time = apptime()
        elapsed = current_time - state['last_update']

        if state['visible']:
            state['presence'] = (min(1.0, state['presence'] + elapsed * 1.0)
                                 if state['fade'] else 1.0)
        else:
            state['presence'] = (max(0.0, state['presence'] - elapsed * 2.0)
                                 if state['fade'] else 0.0)

        alpha = max(0.0, min(1.0, state['presence'] * 2.0 - 1.0))
        frame = int(current_time * 24) % 12
        state['current_frame'] = frame

        if state['image_widget'].exists():
            iw(edit=state['image_widget'],
               texture=gt(f'spinner{frame}'),
               opacity=alpha)

        state['last_update'] = current_time
        if state['visible'] or state['presence'] > 0:
            teck(0.016, update_spinner)

    _spinner_states[widget_id] = {
        'style': style,
        'fade': fade,
        'visible': visible,
        'presence': 1.0 if visible else 0.0,
        'current_frame': 0,
        'last_update': apptime(),
        'image_widget': image_widget,
        'update': update_spinner,
    }

    teck(0.016, update_spinner)
    return main_widget


def spinner_set_visible(spinner_widget: _bauiv1.Widget, visible: bool) -> None:
    """Set spinner visibility (triggers fade if fade=True)"""
    widget_id = id(spinner_widget)
    if widget_id in _spinner_states:
        state = _spinner_states[widget_id]
        state['visible'] = visible
        if visible:
            teck(0.016, state['update'])


def spinner_set_fade(spinner_widget: _bauiv1.Widget, fade: bool) -> None:
    widget_id = id(spinner_widget)
    if widget_id in _spinner_states:
        _spinner_states[widget_id]['fade'] = fade


# Error display animation state keyed by widget id
_error_states: Dict[int, Any] = {}


def error_display(
    *,
    edit: _bauiv1.Widget | None = None,
    parent: _bauiv1.Widget | None = None,
    size: Optional[Sequence[float]] = None,
    position: Optional[Sequence[float]] = None,
    color: Optional[Sequence[float]] = None,
    opacity: float | None = None,
    error_text: str = '',
    text_color: Optional[Sequence[float]] = None,
    text_scale: float = 1.2,
    text_maxwidth: float = 600,
    icon_texture: str | Any = 'cuteSpaz',
    icon_size: Optional[Sequence[float]] = None,
    fade: bool = True,
    visible: bool = True
) -> _bauiv1.Widget:
    if size is None:
        size = (180, 200)
    if color is None:
        color = (1, 1, 1)
    if text_color is None:
        try:
                        text_color = ReactiveTheme().get_color('COLOR_PRIMARY')
        except Exception:
            text_color = (1, 1, 1)

    if edit is not None:
        widget_id = id(edit)
        if widget_id in _error_states:
            state = _error_states[widget_id]
            state['visible'] = visible
            state['error_text'] = error_text
            if state['text_widget'] and state['text_widget'].exists():
                tw(edit=state['text_widget'], text=error_text)
            if visible and state.get('presence', 1.0) <= 0.0:
                state['presence'] = 0.01
                update_fn = state.get('update_fn')
                if update_fn is not None:
                    update_fn()
        return edit

    container = ocw(parent=parent, size=size, position=position,
                    background=False)
    if icon_size is None:
        icon_size = (size[0], size[1] * 0.7)
    text_height = size[1] * 0.3
    icon_x = (size[0] - icon_size[0]) * 0.5

    try:
        icon_widget = iw(
            parent=container,
            size=icon_size,
            position=(icon_x, text_height),
            color=color,
            opacity=1.0 if visible else 0.0,
            texture=gt(icon_texture) if isinstance(icon_texture, str)
            else icon_texture,
            has_alpha_channel=True
        )
    except Exception as e:
        print(f'Error creating error icon: {e}')
        try:
            icon_widget = iw(
                parent=container,
                size=(size[0] * 0.55, size[1] * 0.55),
                position=(size[0] * 0.225, text_height + size[1] * 0.15),
                color=color,
                opacity=1.0 if visible else 0.0,
                texture=gt('neoSpazIcon'),
                has_alpha_channel=True
            )
        except Exception as e2:
            print(f'Fallback also failed: {e2}')
            icon_widget = iw(
                parent=container, size=(1, 1), position=(0, 0),
                texture=gt('white'), opacity=0.0
            )

    text_widget = tw(
        parent=container,
        text=error_text,
        color=text_color,
        position=(size[0] * 0.2 - 30, text_height * 0.2 - 20),
        h_align='center',
        v_align='center',
        scale=text_scale,
        maxwidth=text_maxwidth,
        size=(size[0], text_height)
    )

    widget_id = id(container)

    def update_error_display() -> None:
        if not container.exists():
            _error_states.pop(widget_id, None)
            return
        if widget_id not in _error_states:
            return
        state = _error_states[widget_id]
        current_time = apptime()
        elapsed = current_time - state['last_update']

        if state['visible']:
            state['presence'] = (min(1.0, state['presence'] + elapsed * 2.0)
                                 if state['fade'] else 1.0)
        else:
            state['presence'] = (max(0.0, state['presence'] - elapsed * 3.0)
                                 if state['fade'] else 0.0)

        alpha = max(0.0, min(1.0, state['presence']))

        if state['icon_widget'] and state['icon_widget'].exists():
            iw(edit=state['icon_widget'], opacity=alpha)

        if state['text_widget'] and state['text_widget'].exists():
            r, g, b = text_color[:3]
            tw(edit=state['text_widget'], color=(r, g, b, alpha))

        state['last_update'] = current_time
        if state['visible'] or state['presence'] > 0:
            teck(0.016, update_error_display)

    _error_states[widget_id] = {
        'fade': fade,
        'visible': visible,
        'presence': 1.0 if visible else 0.0,
        'icon_widget': icon_widget,
        'text_widget': text_widget,
        'container': container,
        'error_text': error_text,
        'last_update': apptime(),
        'update_fn': update_error_display,
    }

    teck(0.016, update_error_display)
    return container


def error_display_set_visible(error_widget: _bauiv1.Widget,
                               visible: bool) -> None:
    """Set visibility for an error display (triggers fade)"""
    widget_id = id(error_widget)
    if widget_id in _error_states:
        _error_states[widget_id]['visible'] = visible


def error_display_set_fade(error_widget: _bauiv1.Widget, fade: bool) -> None:
    widget_id = id(error_widget)
    if widget_id in _error_states:
        _error_states[widget_id]['fade'] = fade


def error_display_set_text(error_widget: _bauiv1.Widget, text: str) -> None:
    widget_id = id(error_widget)
    if widget_id in _error_states:
        state = _error_states[widget_id]
        state['error_text'] = text
        if state['text_widget'] and state['text_widget'].exists():
            tw(edit=state['text_widget'], text=text)


def error_display_get_text(error_widget: _bauiv1.Widget) -> str:
    widget_id = id(error_widget)
    if widget_id in _error_states:
        return _error_states[widget_id].get('error_text', '')
    return ''


def error_display_set_icon(error_widget: _bauiv1.Widget,
                            icon_texture: str) -> None:
    widget_id = id(error_widget)
    if widget_id in _error_states:
        state = _error_states[widget_id]
        if state['icon_widget'] and state['icon_widget'].exists():
            try:
                iw(edit=state['icon_widget'], texture=gt(icon_texture))
            except Exception:
                print(f"Error: Texture '{icon_texture}' not found")


def wrap_text(text: str, max_line_length: int = 80) -> List[str]:
    words = text.split()
    broken_words: List[str] = []
    for word in words:
        if len(word) > max_line_length:
            for i in range(0, len(word), max_line_length):
                broken_words.append(word[i:i + max_line_length])
        else:
            broken_words.append(word)

    lines: List[str] = []
    current_line: List[str] = []
    current_length = 0

    for word in broken_words:
        new_length = (current_length + 1 + len(word)
                      if current_line else len(word))
        if new_length <= max_line_length:
            current_line.append(word)
            current_length = new_length
        else:
            if current_line:
                lines.append(' '.join(current_line))
            current_line = [word]
            current_length = len(word)

    if current_line:
        lines.append(' '.join(current_line))
    return lines


def hard_wrap_text(text: str, max_line_length: int) -> List[str]:
    lines: List[str] = []
    i = 0
    while i < len(text):
        end = min(i + max_line_length, len(text))
        chunk = text[i:end]
        if end < len(text) and len(chunk) == max_line_length:
            if text[end - 1] != ' ' and text[end] != ' ':
                chunk = chunk[:-1] + '-'
                end = i + len(chunk)
        lines.append(chunk)
        i = end
    return lines


def list_row_text_pair(
    parent: _bauiv1.Widget,
    y: float,
    row_h: float,
    primary_text: str,
    secondary_text: str,
    text_color: Sequence[float],
    width: float,
) -> None:
    tw(
        parent=parent,
        position=(10, y + row_h * 0.65),
        size=(0, 0),
        text=primary_text,
        scale=0.68,
        color=text_color,
        h_align='left',
        v_align='center',
        maxwidth=180,
    )
    tw(
        parent=parent,
        position=(10, y + row_h * 0.28),
        size=(0, 0),
        text=secondary_text,
        scale=0.58,
        color=(0.55, 0.55, 0.55),
        h_align='left',
        v_align='center',
        maxwidth=width - 170,
    )


def empty_list_message(
    parent: _bauiv1.Widget,
    width: float,
    text: str,
) -> None:
    tw(
        parent=parent,
        position=((width - 36) / 2, 30),
        size=(0, 0),
        text=text,
        scale=0.72,
        color=(0.5, 0.5, 0.5),
        h_align='center',
        v_align='center',
    )


def selectable_chat_text(
    parent: _bauiv1.Widget,
    text: str,
    color: Sequence[float],
    scale: float,
    size: Sequence[float],
    maxwidth: float,
    on_activate_call: Callable[[], Any] | None = None,
) -> _bauiv1.Widget:

    txt = tw(
        parent=parent,
        h_align='left',
        v_align='center',
        scale=scale,
        size=size,
        text=text,
        color=color,
        maxwidth=maxwidth,
        shadow=0.3,
        flatness=1.0,
        selectable=True,
        click_activate=True,
        literal=True,
    )
    if on_activate_call is not None:
        tw(edit=txt, on_activate_call=on_activate_call)
    return txt


def _get_popup_window_scale() -> float:
    uiscale = bui.app.ui_v1.uiscale
    if uiscale is babase.UIScale.SMALL:
        return 2.1
    if uiscale is babase.UIScale.MEDIUM:
        return 1.65
    return 1.23


def _creat_Lstr_list(string_list: List[str]) -> List[babase.Lstr]:
    return [babase.Lstr(value=s) for s in string_list]


_DEFAULT_QUICK_RESPONDS: List[str] = [
    'Good Game!',
    'Lux is Good!',
    'Let\'s go!',
]


def load_quick_responds() -> List[str]:
    try:
        if os.path.exists(QUICK_RESPONDS_FILE):
            with open(QUICK_RESPONDS_FILE, 'r', encoding='utf-8') as f:
                lines = [l for l in f.read().splitlines() if l.strip()]
                return lines if lines else list(_DEFAULT_QUICK_RESPONDS)
        save_quick_responds(_DEFAULT_QUICK_RESPONDS)
        return list(_DEFAULT_QUICK_RESPONDS)
    except Exception:
        return list(_DEFAULT_QUICK_RESPONDS)


def save_quick_responds(data: List[str]) -> None:
    try:
        os.makedirs(os.path.dirname(QUICK_RESPONDS_FILE), exist_ok=True)
        with open(QUICK_RESPONDS_FILE, 'w', encoding='utf-8') as f:
            f.write('\n'.join(data))
    except Exception:
        pass


_uiscale_subscribers: list[Callable[[babase.UIScale], None]] = []
_uiscale_last_scale: babase.UIScale | None = None
_uiscale_monitor_started: bool = False


def get_uiscale() -> babase.UIScale:
    return bui.app.ui_v1.uiscale

def get_uiscale_name() -> str:
    scale = get_uiscale()
    if scale is babase.UIScale.SMALL:
        return 'SMALL'
    if scale is babase.UIScale.MEDIUM:
        return 'MEDIUM'
    return 'LARGE'


def log_uiscale(tag: str = '') -> None:
    pass


# I used this in earlier versions
def _uiscale_subscribe(callback: Callable[[babase.UIScale], None]) -> None:
    if callback not in _uiscale_subscribers:
        _uiscale_subscribers.append(callback)


def _uiscale_unsubscribe(callback: Callable[[babase.UIScale], None]) -> None:
    if callback in _uiscale_subscribers:
        _uiscale_subscribers.remove(callback)

def _uiscale_poll() -> None:
    global _uiscale_last_scale
    current = get_uiscale()
    if current is not _uiscale_last_scale:
        _uiscale_last_scale = current
        log_uiscale('scale_changed')
        for cb in list(_uiscale_subscribers):
            try:
                cb(current)
            except Exception:
                babase.print_exception()
    babase.apptimer(1.0, _uiscale_poll)


def _uiscale_start_monitor() -> None:
    global _uiscale_last_scale, _uiscale_monitor_started
    if _uiscale_monitor_started:
        return
    _uiscale_monitor_started = True
    _uiscale_last_scale = get_uiscale()
    log_uiscale('monitor_start')
    babase.apptimer(1.0, _uiscale_poll)


_CHAT_EMPTY_STARTER_KEYS: List[str] = [
    'DM.starterHeyEveryone',
    'DM.starterReady',
    'DM.starterHelloFrom',
]

_HELLO_COUNTRIES: List[str] = [
    'Colombia', 'Peru', 'Mexico', 'Argentina', 'Chile', 'Brazil',
    'Spain', 'Portugal', 'France', 'Italy', 'Germany', 'United States',
    'Canada', 'United Kingdom', 'Japan', 'South Korea', 'China', 'India',
    'Australia', 'Russia', 'Turkey', 'Egypt', 'Nigeria', 'South Africa',
    'Morocco', 'Netherlands', 'Sweden', 'Norway', 'Poland', 'Ukraine',
    'Thailand', 'Indonesia',
]

_states: Dict[int, dict] = {}


def _labels(country: str) -> List[str]:
    """Build starter labels; add new texts by appending keys."""

    labels: List[str] = []
    for key in _CHAT_EMPTY_STARTER_KEYS:
        text = get_lang_text(key)
        labels.append(text.format(country=country) if '{country}' in text else text)
    return labels


def _clear(state: dict) -> None:
    for widget in state.get('children', []):
        try:
            if widget.exists():
                widget.delete()
        except Exception:
            pass
    state['children'] = []


def _pick(state: dict, text: str) -> None:
    on_pick = state.get('on_pick')
    if on_pick is not None:
        on_pick(text)


def _render(state: dict) -> None:


    container = state['container']
    if not container.exists():
        return
    _clear(state)

    width, height = state['size']
    labels = (
        list(state['starters'])
        if state.get('starters')
        else _labels(random.choice(_HELLO_COUNTRIES))
    )
    primary = _theme.get_color('COLOR_PRIMARY')
    children: List[_bauiv1.Widget] = []

    icon_size = 56.0
    icon_y = height - icon_size - 6.0
    children.append(iw(
        parent=container,
        size=(icon_size, icon_size),
        position=((width - icon_size) * 0.5, icon_y),
        texture=gt('quoteBubble'),
        opacity=1.0,
    ))

    title_y = icon_y - 14.0
    children.append(tw(
        parent=container,
        position=(width * 0.5, title_y),
        size=(0, 0),
        h_align='center',
        v_align='center',
        text=get_lang_text('DM.emptyChatTitle'),
        scale=0.85,
        color=primary,
    ))

    subtitle_y = title_y - 18.0
    children.append(tw(
        parent=container,
        position=(width * 0.5, subtitle_y),
        size=(0, 0),
        h_align='center',
        v_align='center',
        text=get_lang_text('DM.emptyChatSubtitle'),
        scale=0.6,
        color=(0.6, 0.6, 0.6),
        maxwidth=width - 16,
    ))

    btn_w = width - 20.0
    btn_h = 30.0
    gap = 8.0
    bottom = 6.0
    for index, label in enumerate(labels):
        y = bottom + index * (btn_h + gap)
        children.append(obw(
            parent=container,
            position=((width - btn_w) * 0.5, y),
            size=(btn_w, btn_h),
            label=label,
            button_type='square',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=primary,
            text_scale=0.6,
            enable_sound=True,
            on_activate_call=lambda t=label, s=state: _pick(s, t),
        ))

    state['children'] = children


def render_list_empty_state(
    parent: _bauiv1.Widget,
    width: float,
    height: float,
    *,
    text: str,
    button_label: str,
    on_pick: Optional[Callable[[], Any]] = None,
    texture: str = 'storeCharacterXmas',
    x_ratio: float = 0.5,
) -> List[_bauiv1.Widget]:
    """Text, image and action button centered inside a list area.

    The image is drawn last so it overlaps the button.
    """

    cx = width * x_ratio
    cy = height * 0.5
    text_h = 16.0
    img_size = 84.0
    btn_size = (150.0, 42.0)
    gap = 6.0
    group_h = text_h + gap + img_size + gap + btn_size[1]
    top = cy + group_h * 0.5
    img_bottom = top - text_h - gap - img_size
    btn_y = img_bottom - gap - btn_size[1] + 22

    widgets: List[_bauiv1.Widget] = [
        tw(
            parent=parent,
            position=(cx, top - text_h * 0.5),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=text,
            scale=0.75,
            color=(0.5, 0.5, 0.5),
        ),
        obw(
            parent=parent,
            position=(cx - btn_size[0] * 0.5, btn_y),
            size=btn_size,
            label=button_label,
            button_type='square',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.7,
            on_activate_call=on_pick,
        ),
        iw(
            parent=parent,
            position=(cx - img_size * 0.5, img_bottom),
            size=(img_size, img_size),
            texture=gt(texture),
            opacity=1.0,
        ),
    ]
    return widgets


def chat_empty_state(
    *,
    edit: _bauiv1.Widget | None = None,
    parent: _bauiv1.Widget | None = None,
    size: Optional[Sequence[float]] = None,
    position: Optional[Sequence[float]] = None,
    starters: Optional[Sequence[str]] = None,
    on_pick: Optional[Callable[[str], Any]] = None,
    visible: bool = True,
) -> _bauiv1.Widget:
    """Chat empty state: icon, title, subtitle and starter buttons.

    Call with ``visible=True`` to (re)build it, ``visible=False`` to clear it.
    Each rebuild picks a new random country for the 'Hello from' starter.
    """
    if edit is not None:
        state = _states.get(id(edit))
        if state is None:
            return edit
        if visible:
            _render(state)
        else:
            _clear(state)
        return edit

    if size is None:
        size = (180, 250)
    container = ocw(
        parent=parent,
        size=size,
        position=position,
        background=False,
    )
    state = {
        'container': container,
        'size': (float(size[0]), float(size[1])),
        'starters': list(starters) if starters is not None else None,
        'on_pick': on_pick,
        'children': [],
    }
    _states[id(container)] = state
    if visible:
        _render(state)
    return container


if TYPE_CHECKING:
    from .party import LessPartyWindow

_active_party_window_ref: 'weakref.ref[LessPartyWindow] | None' = None


def get_active_party_window() -> 'LessPartyWindow | None':
    """Return the active party window"""
    return _active_party_window_ref() if _active_party_window_ref is not None else None


def insert_into_chat_field(text: str) -> None:
    w = get_active_party_window()
    if w is None:
        return
    try:
        if w._text_field and w._text_field.exists():
            bui.textwidget(edit=w._text_field, text=text)
    except Exception:
        pass


def set_active_party_window(window: 'LessPartyWindow') -> None:
    """Set the active party window weak reference."""
    global _active_party_window_ref
    _active_party_window_ref = weakref.ref(window)


def clear_active_party_window(window: 'LessPartyWindow') -> None:
    """Clear the active party window reference if it points to window"""
    global _active_party_window_ref
    if _active_party_window_ref is not None:
        try:
            if _active_party_window_ref() is window:
                _active_party_window_ref = None
        except Exception:
            pass


def _create_depiction_icon(
    parent: Any,
    depiction_json: str,
    position: tuple[float, float],
    size: tuple[float, float],
) -> Any | None:
    try:
        widget = iw(parent=parent, position=position, size=size, depiction='')
        bui.imagewidget(edit=widget, depiction=depiction_json)
        return widget
    except Exception as exc:
        print(f'[lparty stats] icon widget failed: '
              f'{type(exc).__name__}: {exc}')
        return None


def _create_image_icon(
    parent: Any,
    image: dict[str, Any],
    position: tuple[float, float],
    size: tuple[float, float],
) -> Any | None:
    try:
        kwargs: dict[str, Any] = {
            'parent': parent,
            'position': position,
            'size': size,
            'texture': bui.texture_from_ref(image['texture']),
        }
        for key in ('tint_texture', 'mask_texture'):
            ref = image.get(key)
            if ref:
                kwargs[key] = bui.texture_from_ref(ref)
        for key in ('color', 'tint_color', 'tint2_color', 'tint3_color'):
            value = image.get(key)
            if value is not None:
                kwargs[key] = tuple(value)
        return iw(**kwargs)
    except Exception as exc:
        print(f'[lparty stats] icon widget failed: '
              f'{type(exc).__name__}: {exc}')
        return None


def _create_fallback_icon(
    parent: Any,
    position: tuple[float, float],
    size: tuple[float, float],
) -> Any | None:
    """A plain white spaz, for players whose icon can't be resolved."""
    try:
        return iw(
            parent=parent,
            position=position,
            size=size,
            texture=bui.gettexture('neoSpazIcon'),
            tint_texture=bui.gettexture('neoSpazIconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=(1.0, 1.0, 1.0),
            tint2_color=(1.0, 1.0, 1.0),
        )
    except Exception:
        return None


def create_player_icon(
    parent: Any,
    player: dict[str, Any],
    position: tuple[float, float],
    size: tuple[float, float],
) -> Any | None:
    """Draw a parser row's player icon (depiction or legacy image)."""
    icon = player.get('_icon')
    if icon:
        widget = _create_depiction_icon(parent, icon, position, size)
        if widget is not None:
            return widget
    image = player.get('_icon_image')
    if image:
        widget = _create_image_icon(parent, image, position, size)
        if widget is not None:
            return widget
    return _create_fallback_icon(parent, position, size)


def apply_player_icon_to_button(button: Any, player: dict[str, Any]) -> None:
    """Draw a player's icon on a button's face, keeping its hover."""
    icon = player.get('_icon')
    if icon:
        try:
            bui.buttonwidget(edit=button, depiction=icon)
            return
        except Exception as exc:
            print(f'[lparty stats] icon button failed: '
                  f'{type(exc).__name__}: {exc}')
    image = player.get('_icon_image')
    if image:
        try:
            kwargs: dict[str, Any] = {
                'texture': bui.texture_from_ref(image['texture']),
            }
            for key in ('tint_texture', 'mask_texture'):
                ref = image.get(key)
                if ref:
                    kwargs[key] = bui.texture_from_ref(ref)
            for key in ('color', 'tint_color', 'tint2_color', 'tint3_color'):
                value = image.get(key)
                if value is not None:
                    kwargs[key] = tuple(value)
            bui.buttonwidget(edit=button, **kwargs)
            return
        except Exception as exc:
            print(f'[lparty stats] icon button failed: '
                  f'{type(exc).__name__}: {exc}')
    try:
        bui.buttonwidget(
            edit=button,
            texture=bui.gettexture('neoSpazIcon'),
            tint_texture=bui.gettexture('neoSpazIconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=(1.0, 1.0, 1.0),
            tint2_color=(1.0, 1.0, 1.0),
        )
    except Exception:
        pass