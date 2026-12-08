# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from json import loads, dumps
from random import randint
import socket
from threading import Thread
import time
from typing import (
    Any
)
import uuid
import weakref

import babase
import bauiv1 as bui
from bauiv1 import (
    app as APP,
    get_ip_address_type as IPT,
)
from bauiv1lib.popup import PopupMenuWindow

from ._constants import (
    special_char,
    CFG_NAME_GATHER_CUSTOM_FILTERS, V2_LOGO,
)
from ._storage import (
    lparty_config, load_friends, get_lang_text, add_friend, remove_friend,
    load_saved_server_favorites,
)
from ._info import is_blocked, set_blocked, load_blacklist, find_friend_entry_by_name
from ._bauiv1x import Switch
from ._theme import _global_theme
from ._misc import hard_wrap_text, back_button, peek_button, join_button
from ._network import api
from ._gather import GatherModified
from ._servermanager import (
    _Card,
    _kind_colors,
    _palette,
    _theme_rgb,
    _get_theme,
    _CFG_THEME,
    _CFG_SPEED,
    _FX_T0,
    THEMES,
    _SectionDropdown,
)


def _modal_scale() -> float:
    ui = bui.app.ui_v1.uiscale
    return (1.7 if ui is babase.UIScale.SMALL else
            1.3 if ui is babase.UIScale.MEDIUM else 1.0)


class _Modal:
    HEADER_H = 66.0

    def __init__(self, w: float, h: float, title: str,
                 subtitle=None, sub_wrap: int = 46,
                 title_shift: float = 0.0, on_tick=None) -> None:
        self._w = w
        self._h = h
        self._on_tick = on_tick
        self._subtitle = subtitle
        self._sub_wrap = sub_wrap
        self._title_shift = title_shift
        self._header_h = 84.0 if subtitle else self.HEADER_H
        self._scale = _modal_scale()

        cfg = babase.app.config
        name = cfg.get(_CFG_THEME, 'Aurora')
        if name not in THEMES and name != 'Custom':
            name = 'Aurora'
        self._theme = _get_theme(name)
        self._speed = float(cfg.get(_CFG_SPEED, 1.0))
        self._color = _theme_rgb(self._theme, time.time() - _FX_T0,
                                 self._speed)
        self._pal = _palette(self._color)

        self.root = root = bui.containerwidget(
            size=(w, h), transition='in_scale', scale=self._scale,
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close, background=False)

        virt = bui.get_virtual_screen_size()
        dim_w = (virt[0] / self._scale) * 2.5
        dim_h = (virt[1] / self._scale) * 2.5
        self._dim_n = 0
        self._dimmer = bui.imagewidget(
            parent=root, texture=bui.gettexture('white'), size=(dim_w, dim_h),
            position=(w / 2 - dim_w / 2, h / 2 - dim_h / 2),
            color=(0.0, 0.0, 0.0), opacity=0.0)
        self._dim_timer = bui.AppTimer(
            1 / 60, bui.WeakCallStrict(self._dim_step), repeat=True)
        self._blocker = bui.buttonwidget(
            parent=root, position=(0, 0), size=(w, h),
            texture=bui.gettexture('empty'), label='', enable_sound=False)

        header_y = h - 12 - self._header_h
        self._cards: list[tuple[_Card, str]] = [
            (_Card(root, 0, 0, w, h, 16, bw=2.0), 'body'),
            (_Card(root, 12, header_y, w - 24, self._header_h, 12), 'head')]
        self._btns: list[bui.Widget] = []
        self._icon_btns: list[bui.Widget] = []
        self._texts: list[tuple[bui.Widget, str]] = []
        self._paint(self._pal)

        pal = self._pal
        title_dy = 14 if self._subtitle else 4
        self.title = bui.textwidget(
            parent=root,
            position=(w / 2 + 15, header_y + self._header_h / 2 + title_dy
                      + self._title_shift),
            size=(0, 0), scale=0.85, text=title, maxwidth=w - 96,
            h_align='center', v_align='center', color=pal['text'])
        self._texts.append((self.title, 'text'))

        self._sub = None
        if self._subtitle:
            self._sub = bui.textwidget(
                parent=root,
                position=(w / 2 + 15, header_y + self._header_h / 2 - 18),
                size=(0, 0), scale=0.45,
                text='\n'.join(hard_wrap_text(self._subtitle, self._sub_wrap)),
                maxwidth=w - 70, max_height=44, h_align='center',
                v_align='center', color=pal['light'])
            self._texts.append((self._sub, 'light'))

        close_size = 38.0
        close_y = header_y + (self._header_h - close_size) / 2
        self._close_card = _Card(root, 18, close_y, close_size, close_size, 8)
        self._cards.append((self._close_card, 'head'))
        self._close_btn = bui.buttonwidget(
            parent=root, position=(18, close_y), size=(close_size, close_size),
            texture=bui.gettexture('empty'),
            label=special_char(bui.SpecialChar.CLOSE), autoselect=True,
            textcolor=pal['text'], enable_sound=True,
            on_activate_call=self.close)
        bui.containerwidget(edit=root, cancel_button=self._close_btn)
        self._btns.append(self._close_btn)

        self._timer = bui.AppTimer(
            0.06, bui.WeakCallStrict(self._tick), repeat=True)

    @property
    def pal(self) -> dict:
        return self._pal

    @property
    def content_top(self) -> float:
        return self._h - 12 - self._header_h - 16

    def card(self, x, y, w, h, r, kind='card', danger=False) -> _Card:
        c = _Card(self.root, x, y, w, h, r)
        if danger:
            c.recolor((0.75, 0.18, 0.18), (0.42, 0.07, 0.07))
        else:
            self._cards.append((c, kind))
        return c

    def button(self, label, x, y, w, h, callback, texture=None,
               danger=False, track=True, text_scale=0.7) -> bui.Widget:
        pal = self._pal
        if texture is None:
            self.card(x, y, w, h, 10, kind='head', danger=danger)
        b = bui.buttonwidget(
            parent=self.root, position=(x, y), size=(w, h),
            texture=texture or bui.gettexture('empty'), label=label,
            autoselect=True, on_activate_call=callback,
            textcolor=pal['text'], text_scale=text_scale)
        if track:
            if texture is None:
                self._btns.append(b)
            else:
                self._icon_btns.append(b)
        return b

    def field(self, x, y, w, h, hint, on_return=None):
        fill, edge = _kind_colors(self._pal)['field']
        card = _Card(self.root, x, y, w, h, 8)
        card.recolor(edge, fill)
        self._cards.append((card, 'field'))
        fw = w - 8
        kw = dict(
            parent=self.root, position=(x + 8, y), size=(fw, h), editable=True,
            text='', maxwidth=fw - 36, h_align='left', v_align='center',
            autoselect=True, shadow=0.3, flatness=1.0, color=(1, 1, 1),
            description=hint)
        if on_return is not None:
            kw['on_submit_call'] = on_return
        field = bui.textwidget(**kw)
        hint_w = bui.textwidget(
            parent=self.root, position=(x + 12, y + h / 2), size=(0, 0),
            text=hint, scale=0.7, h_align='left', v_align='center',
            color=(0.8, 0.9, 1.0, 0.55))
        self._texts.append((hint_w, 'light'))
        return card, field, hint_w

    def _paint(self, pal) -> None:
        kinds = _kind_colors(pal)
        for card, kind in self._cards:
            fill, edge = kinds[kind]
            card.recolor(edge, fill)

    def _tick(self) -> None:
        try:
            if not self.root.exists():
                self._timer = None
                return
            el = time.time() - _FX_T0
            self._color = _theme_rgb(self._theme, el, self._speed)
            self._pal = _palette(self._color)
            pal = self._pal
            self._paint(pal)
            for b in self._btns:
                if b.exists():
                    bui.buttonwidget(edit=b, color=pal['accent'],
                                     textcolor=pal['text'])
            for b in self._icon_btns:
                if b.exists():
                    bui.buttonwidget(edit=b, color=pal['text'])
            for t, role in self._texts:
                if t.exists():
                    bui.textwidget(edit=t, color=pal[role])
            if self._on_tick is not None:
                self._on_tick(pal)
        except Exception:
            pass

    def _dim_step(self) -> None:
        try:
            if not self.root.exists() or not self._dimmer.exists():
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
            if self.root.exists() and not self.root.transitioning_out:
                bui.containerwidget(edit=self.root, transition='out_scale')
        except Exception:
            pass


class FilterWindow:
    MAX_FILTERS_PER_ROW = 3

    W = 340
    H = 340

    def __init__(self, tab: object) -> None:
        from bauiv1lib.gather.publictab import PublicGatherTab
        self._tab: PublicGatherTab = tab  # type: ignore[assignment]

        self._custom_filters: list[str] = list(
            lparty_config.get(CFG_NAME_GATHER_CUSTOM_FILTERS, []))
        self._filter_tags: list[str] = ['FFA', 'TEAMS'] + self._custom_filters

        w, h = self.W, self.H
        self._w = w
        self._modal = _Modal(
            w, h, get_lang_text('gatherFilterTitle'),
            subtitle=get_lang_text('gatherFilterInfo'),
            on_tick=self._on_modal_tick)
        self._root = self._modal.root
        pal = self._modal.pal

        x0 = 18.0
        cw = w - 2 * x0
        cur = self._modal.content_top

        def take(hh: float, gap: float = 8.0) -> float:
            nonlocal cur
            cur -= hh
            y = cur
            cur -= gap
            return y

        row_y = take(30, 12)
        half = (cw - 8) / 2
        self._modal.button(
            get_lang_text('ServerBlock.title'), x0, row_y, half, 30,
            self._show_blocked_servers, danger=True, text_scale=0.5)
        self._filter_dd = _SectionDropdown(
            parent=self._root, choices=self._dd_choices(),
            selected_index=self._active_index(),
            position=(x0 + half + 8, row_y), size=(half, 30),
            color=pal['card'], textcolor=pal['text'],
            accent_color=pal['accent'], on_value_change=self._pick_filter)
        self._filter_dd.apply_theme(pal)

        self._freeze_switch = self._switch_row(
            get_lang_text('gatherFilterFreeze'), take(28) - 12,
            GatherModified._filter_frozen, self._toggle_freeze)
        self._full_switch = self._switch_row(
            get_lang_text('gatherFilterHideFull'), take(28) - 12,
            GatherModified._filter_hide_full, self._toggle_hide_full)
        self._empty_switch = self._switch_row(
            get_lang_text('gatherFilterHideEmpty'), take(28) - 12,
            GatherModified._filter_hide_empty, self._toggle_hide_empty)
        self._only_empty_switch = self._switch_row(
            get_lang_text('gatherFilterOnlyEmpty'), take(28) - 12,
            GatherModified._filter_only_empty, self._toggle_only_empty)

    def _dd_choices(self) -> list[str]:
        return ([get_lang_text('gatherFilterNone')] + self._filter_tags +
                [get_lang_text('gatherFilterEdit')])

    def _active_index(self) -> int:
        tags = self._filter_tags
        if GatherModified._filter_ffa and 'FFA' in tags:
            return 1 + tags.index('FFA')
        if GatherModified._filter_teams and 'TEAMS' in tags:
            return 1 + tags.index('TEAMS')
        for tag in GatherModified._active_custom_filters:
            if tag in tags:
                return 1 + tags.index(tag)
        return 0

    def _switch_row(self, text: str, y: float, value: bool,
                    callback) -> Switch:
        pal = self._modal.pal
        lbl = bui.textwidget(
            parent=self._root, position=(22, y + 14), size=(0, 0), scale=0.65,
            text=text, h_align='left', v_align='center', color=pal['light'],
            maxwidth=self._w - 120)
        self._modal._texts.append((lbl, 'light'))
        return Switch(
            parent=self._root, position=(self._w - 22 - 52, y),
            size=(52, 28), value=value, color=pal['accent'],
            on_value_change=callback)

    def _on_modal_tick(self, pal) -> None:
        dd = self._filter_dd
        if dd is not None and dd.exists():
            dd.apply_theme(pal)
        for sw in (self._freeze_switch, self._full_switch,
                   self._empty_switch, self._only_empty_switch):
            try:
                sw.set_color(pal['accent'])
            except Exception:
                pass

    def _pick_filter(self, index: int, choice: str) -> None:
        del choice
        dd = self._filter_dd
        if index >= len(self._filter_tags) + 1:
            self._open_edit_filters()
            dd.selected_index = self._active_index()
            bui.textwidget(edit=dd.header_label,
                           text=dd.choices[dd.selected_index])
            return
        GatherModified._filter_ffa = False
        GatherModified._filter_teams = False
        GatherModified._active_custom_filters.clear()
        if index >= 1:
            tag = self._filter_tags[index - 1]
            if tag == 'FFA':
                GatherModified._filter_ffa = True
            elif tag == 'TEAMS':
                GatherModified._filter_teams = True
            else:
                GatherModified._active_custom_filters.add(tag)
        self._refresh_search_ui()

    def _sync_dropdown(self) -> None:
        self._custom_filters = list(
            lparty_config.get(CFG_NAME_GATHER_CUSTOM_FILTERS, []))
        self._filter_tags = ['FFA', 'TEAMS'] + self._custom_filters
        dd = self._filter_dd
        if dd is None or not dd.exists():
            return
        dd.choices = self._dd_choices()
        dd.selected_index = self._active_index()
        dd.total_menu_h = dd.item_h * len(dd.choices) + dd.FOOT_PAD
        bui.textwidget(edit=dd.header_label,
                       text=dd.choices[dd.selected_index])

    def _open_edit_filters(self) -> None:
        _EditFiltersPopup(self)

    def _show_blocked_servers(self) -> None:
        from ._servers import BlockedServersWindow, _load_blocked
        if not _load_blocked():
            bui.screenmessage(
                get_lang_text('ServerBlock.noServers'),
                color=(1.0, 0.5, 0.0),
            )
            return
        BlockedServersWindow()

    def _refresh_search_ui(self) -> None:
        search_ui = getattr(self._tab, '_join_search_ui', None)
        if search_ui is not None:
            search_ui._refresh_with_filters()

    def _set_switch(self, sw: Switch, value: bool) -> None:
        if sw.value != value:
            sw.value = value
            sw.anim_t = 1.0 if value else 0.0
            sw.anim_apply()

    def _toggle_freeze(self, val: bool) -> None:
        GatherModified._filter_frozen = val
        self._refresh_search_ui()

    def _toggle_hide_full(self, val: bool) -> None:
        GatherModified._filter_hide_full = val
        self._tab._party_lists_dirty = True
        self._refresh_search_ui()

    def _toggle_hide_empty(self, val: bool) -> None:
        GatherModified._filter_hide_empty = val
        if val:
            GatherModified._filter_only_empty = False
            self._set_switch(self._only_empty_switch, False)
        self._tab._party_lists_dirty = True
        self._refresh_search_ui()

    def _toggle_only_empty(self, val: bool) -> None:
        GatherModified._filter_only_empty = val
        if val:
            GatherModified._filter_hide_empty = False
            self._set_switch(self._empty_switch, False)
        self._tab._party_lists_dirty = True
        self._refresh_search_ui()

    def _close(self) -> None:
        self._modal.close()


class _EditFiltersPopup:
    W = 320
    H = 330

    def __init__(self, parent: FilterWindow) -> None:
        self._parent = weakref.ref(parent)
        w, h = self.W, self.H
        self._modal = _Modal(
            w, h, get_lang_text('gatherFilterEdit'),
            subtitle=get_lang_text('gatherFilterEditHint'),
            sub_wrap=39, title_shift=6.0)
        root = self._root = self._modal.root
        pal = self._modal.pal

        x0 = 18.0
        cw = w - 2 * x0
        sx = 12.0
        sw = w - 24
        self._modal.card(sx, 64, sw, 144, 10, kind='field')
        self._scroll = bui.scrollwidget(
            parent=root, position=(sx, 64), size=(sw, 144),
            color=pal['accent'], border_opacity=0.0, background=False,
            center_small_content_horizontally=False)
        self._col = bui.columnwidget(
            parent=self._scroll, border=0, left_border=0, margin=0)

        field_w = cw - 86
        _card, self._input, self._hint = self._modal.field(
            x0, 19, field_w, 30, get_lang_text('gatherFilterAdd'),
            on_return=self._add)
        self._hint_timer = bui.AppTimer(
            0.2, bui.WeakCallStrict(self._refresh_hint), repeat=True)
        self._modal.button(
            get_lang_text('gatherFilterAdd'), x0 + cw - 78, 19, 78, 30,
            self._add, text_scale=0.6)

        self._rows: list[bui.Widget] = []
        self._build_rows()

    def _custom(self) -> list[str]:
        return list(lparty_config.get(CFG_NAME_GATHER_CUSTOM_FILTERS, []))

    def _refresh_hint(self) -> None:
        try:
            if not self._root.exists():
                self._hint_timer = None
                return
            if not (self._hint.exists() and self._input.exists()):
                return
            has = bool(str(bui.textwidget(query=self._input) or ''))
            bui.textwidget(
                edit=self._hint,
                text='' if has else get_lang_text('gatherFilterAdd'))
        except Exception:
            pass

    def _build_rows(self) -> None:
        pal = self._modal.pal
        row_w = self.W - 2 * 18 - 6
        for tag in ['FFA', 'TEAMS'] + self._custom():
            row = bui.containerwidget(parent=self._col, size=(row_w, 34),
                                      background=False)
            self._rows.append(row)
            fixed = tag in ('FFA', 'TEAMS')
            bui.textwidget(
                parent=row, position=(-14, 9), size=(row_w - 90, 16), text=tag,
                scale=0.7, h_align='left', v_align='center', maxwidth=120,
                color=pal['light'] if fixed else pal['text'])
            if not fixed:
                card = _Card(row, row_w - 86, 3, 78, 26, 8)
                card.recolor((0.75, 0.18, 0.18), (0.42, 0.07, 0.07))
                bui.buttonwidget(
                    parent=row, position=(row_w - 86, 3), size=(78, 26),
                    texture=bui.gettexture('empty'),
                    label=get_lang_text('gatherFilterDelete'),
                    textcolor=(1, 1, 1), text_scale=0.55, autoselect=True,
                    on_activate_call=bui.CallStrict(self._delete, tag))

    def _reopen(self) -> None:
        parent = self._parent()
        self._modal.close()
        if parent is not None:
            _EditFiltersPopup(parent)

    def _add(self) -> None:
        parent = self._parent()
        text = ''
        if self._input.exists():
            text = bui.textwidget(query=self._input).strip().upper()
        custom = self._custom()
        if text and text not in ('FFA', 'TEAMS') and text not in custom:
            custom.append(text)
            lparty_config[CFG_NAME_GATHER_CUSTOM_FILTERS] = list(custom)
            from ._storage import save_lparty_config
            save_lparty_config(lparty_config)
            if self._input.exists():
                bui.textwidget(edit=self._input, text='')
        if parent is not None:
            parent._sync_dropdown()
        self._reopen()

    def _delete(self, tag: str) -> None:
        parent = self._parent()
        custom = self._custom()
        if tag in custom:
            custom.remove(tag)
            GatherModified._active_custom_filters.discard(tag)
            lparty_config[CFG_NAME_GATHER_CUSTOM_FILTERS] = list(custom)
            from ._storage import save_lparty_config
            save_lparty_config(lparty_config)
        if parent is not None:
            parent._sync_dropdown()
        self._reopen()


class FavoriteServersWindow:

    def __init__(self) -> None:
        self._row_widgets: list[bui.Widget] = []
        width, height = 400, 380
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.8 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )
        bg = _global_theme.get_color('COLOR_BACKGROUND')
        btn_color = _global_theme.get_color('COLOR_BUTTON')
        text_color = _global_theme.get_color('COLOR_PRIMARY')
        accent_color = _global_theme.get_color('COLOR_ACCENT')

        self._width = width
        self._height = height
        self._btn_color = btn_color
        self._text_color = text_color

        self._root = bui.containerwidget(
            parent=bui.get_special_widget('overlay_stack'),
            size=(width, height),
            scale=scale,
            color=bg,
            stack_offset=(0, 0),
            on_outside_click_call=self.close,
        )

        self._title_widget = bui.textwidget(
            parent=self._root,
            position=(40, height - 36),
            size=(width - 80, 20),
            text=get_lang_text('FavoriteServers.title'),
            scale=0.85,
            color=text_color,
            h_align='center',
            v_align='center',
            maxwidth=width - 80,
            selectable=True,
            click_activate=True,
            glow_type='uniform',
            always_highlight=True,
            on_activate_call=self._open_remove_menu,
        )

        back_button(
            parent=self._root,
            position=(27, height - 42),
            size=(36, 36),
            on_activate_call=self.close,
            color=btn_color,
            text_color=text_color,
        )

        scroll_width = width - 65
        scroll_height = height - 73
        self._scroll = bui.scrollwidget(
            parent=self._root,
            position=((width - scroll_width) / 2, 20),
            size=(scroll_width, scroll_height),
            color=accent_color,
            capture_arrows=True,
        )
        self._container = bui.containerwidget(
            parent=self._scroll,
            size=(width - 71, 10),
            background=False,
        )
        self._build_list()

    def _load_favorites(self) -> list[dict]:
        return load_saved_server_favorites()

    def _build_list(self) -> None:
        for w in self._row_widgets:
            if w.exists():
                w.delete()
        self._row_widgets.clear()
        servers = self._load_favorites()
        if not servers:
            content_h = 60
            bui.containerwidget(
                edit=self._container, size=(self._width - 71, content_h)
            )
            w = bui.textwidget(
                parent=self._container,
                position=((self._width - 36) / 2, 30),
                size=(0, 0),
                text=get_lang_text('FavoriteServers.noServers'),
                scale=0.72,
                color=(0.5, 0.5, 0.5),
                h_align='center',
                v_align='center',
            )
            self._row_widgets.append(w)
            return

        row_h = 50
        gap = 6
        total = len(servers)
        content_h = total * (row_h + gap) + 10
        bui.containerwidget(
            edit=self._container, size=(self._width - 71, content_h)
        )
        for i, entry in enumerate(servers):
            y = (total - 1 - i) * (row_h + gap) + 6
            name = entry['name']
            addr = entry['address']
            port = entry['port']

            w = bui.textwidget(
                parent=self._container,
                position=(-18, y + row_h * 0.65 - 10),
                size=(180, 20),
                text=name,
                scale=0.68,
                color=self._text_color,
                h_align='left',
                v_align='center',
                maxwidth=180,
                selectable=True,
                click_activate=True,
                glow_type='uniform',
                on_activate_call=bui.CallStrict(self._confirm_remove_favorite, entry),
            )
            self._row_widgets.append(w)
            w = bui.textwidget(
                parent=self._container,
                position=(10, y + row_h * 0.28),
                size=(0, 0),
                text=f'{addr}:{port}' if port >= 0 else addr,
                scale=0.58,
                color=(0.55, 0.55, 0.55),
                h_align='left',
                v_align='center',
                maxwidth=self._width - 170,
            )
            self._row_widgets.append(w)

            peek_btn = peek_button(
                parent=self._container,
                size=(row_h - 8, row_h - 8),
                position=(self._width - 188, y + 4),
            )
            bui.buttonwidget(
                edit=peek_btn,
                on_activate_call=lambda a=addr, p=port, n=name, b=peek_btn: self._peek(a, p, n, b),
            )
            self._row_widgets.append(peek_btn)

            join_btn = join_button(
                parent=self._container,
                size=(58, row_h - 8),
                position=(self._width - 142, y + 4),
                on_activate_call=lambda a=addr, p=port: self._join(a, p),
            )
            self._row_widgets.append(join_btn)

    def _peek(self, address: str, port: int, name: str, btn: bui.Widget) -> None:
        if port < 0:
            return
        if btn.exists():
            ServerViewOverlay(
                address=address, port=port, source_widget=btn, name=name,
                on_blocked_call=self._build_list,
            )

    def _join(self, address: str, port: int) -> None:
        if port < 0:
            bui.screenmessage(
                get_lang_text('RecentServers.joinFailed'),
                color=(1.0, 0.3, 0.3),
            )
            return
        try:
            from bascenev1 import connect_to_party
            self.close()
            connect_to_party(address, int(port), False)
        except Exception:
            bui.screenmessage(
                get_lang_text('RecentServers.joinFailed'),
                color=(1.0, 0.3, 0.3),
            )

    def _open_remove_menu(self) -> None:
        servers = self._load_favorites()
        if not servers:
            bui.screenmessage(
                get_lang_text('FavoriteServers.noServers'),
                color=(0.5, 0.5, 0.5),
            )
            return
        if not self._title_widget.exists():
            return
        pos = self._title_widget.get_screen_space_center()
        popup = PopupMenuWindow(
            position=pos,
            choices=[s['key'] for s in servers],
            choices_display=[babase.Lstr(value=s['name']) for s in servers],
            current_choice=servers[0]['key'],
            delegate=self,
        )
        bui.containerwidget(
            edit=popup.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def popup_menu_selected_choice(self, popup_window, choice: str) -> None:
        entry = next(
            (s for s in self._load_favorites() if s['key'] == choice), None
        )
        if entry is not None:
            self._confirm_remove_favorite(entry)

    def _confirm_remove_favorite(self, entry: dict) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('FavoriteServers.deleteConfirm').format(
                name=entry['name']
            ),
            action=bui.CallStrict(self._remove_favorite, entry['key']),
            ok_text=get_lang_text('FavoriteServers.remove'),
            cancel_text=get_lang_text('gatherFilterCancel'),
        )
        bui.containerwidget(
            edit=confirm.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _remove_favorite(self, key: str) -> None:
        config = babase.app.config
        saved = config.get('Saved Servers', {})
        if isinstance(saved, dict) and key in saved:
            data = saved[key]
            name = data.get('name', key) if isinstance(data, dict) else key
            del saved[key]
            config['Saved Servers'] = saved
            config.commit()
            bui.getsound('gunCocking').play()
            msg = get_lang_text('FavoriteServers.removed').replace('{name}', name)
            bui.screenmessage(msg, color=(1, 0.7, 0.2))
        self._build_list()

    def close(self) -> None:
        if self._root.exists():
            bui.containerwidget(edit=self._root, transition='out_scale')


class ServerViewOverlay:
    def __init__(
        self,
        address: str,
        port: int,
        source_widget: bui.Widget,
        name: str = '',
        on_blocked_call=None,
    ) -> None:
        self._address = address
        self._port = port
        self._name = name
        self._on_blocked_call = on_blocked_call
        self._scanning = False
        self._row_widgets: list[bui.Widget] = []
        self._players: list[dict] = []
        self._action_popup_open = False
        self._action_player: str | None = None

        bg = _global_theme.get_color('COLOR_BACKGROUND')
        btn_color = _global_theme.get_color('COLOR_BUTTON')
        text_color = _global_theme.get_color('COLOR_PRIMARY')
        secondary_color = _global_theme.get_color('COLOR_SECONDARY')
        accent_color = _global_theme.get_color('COLOR_ACCENT')

        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.3 if uiscale is bui.UIScale.SMALL else
            1.0 if uiscale is bui.UIScale.MEDIUM else 0.85
        )

        self._w, self._h = 360, 290

        self._root = bui.containerwidget(
            size=(self._w, self._h),
            transition='in_scale',
            toolbar_visibility='menu_minimal_no_back',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self._close,
            scale=scale,
            color=bg,
            scale_origin_stack_offset=source_widget.get_screen_space_center(),
        )

        # Server name title
        bui.textwidget(
            parent=self._root,
            position=(self._w * 0.5, self._h - 20),
            size=(0, 0),
            text=name or address,
            scale=1.0,
            color=text_color,
            h_align='center',
            v_align='center',
            maxwidth=self._w - 25,
        )

        bui.textwidget(
            parent=self._root,
            position=(self._w * 0.5, self._h - 44),
            size=(0, 0),
            text=f'{address}:{port}',
            scale=0.7,
            color=secondary_color,
            h_align='center',
            v_align='center',
        )

        # Status
        self._status_txt = bui.textwidget(
            parent=self._root,
            position=(self._w * 0.5, self._h - 66),
            size=(0, 0),
            text=get_lang_text('RecentServers.scanning'),
            scale=0.72,
            color=secondary_color,
            h_align='center',
            v_align='center',
            maxwidth=self._w - 25,
        )

        # Player list scroll
        scroll_h = self._h - 130
        self._scroll = bui.scrollwidget(
            parent=self._root,
            position=(20, 42),
            size=(self._w - 40, scroll_h),
            border_opacity=0.3,
            color=accent_color,
        )
        self._container = bui.containerwidget(
            parent=self._scroll,
            size=(self._w - 60, 10),
            background=False,
        )

        # Connect button
        self._connect_btn = bui.buttonwidget(
            parent=self._root,
            position=(self._w * 0.5 - 55, 6),
            size=(120, 32),
            label=get_lang_text('RecentServers.join'),
            text_scale=0.75,
            autoselect=True,
            color=(0.2, 0.8, 0.2),
            textcolor=(1, 1, 1),
            on_activate_call=self._do_connect,
        )

        self._block_btn = bui.buttonwidget(
            parent=self._root,
            position=(self._w * 0.5 - 115, 6),
            size=(48, 32),
            label='',
            texture=bui.gettexture('lock'),
            color=(0.8, 0.25, 0.25),
            autoselect=True,
            on_activate_call=self._confirm_block,
        )

        self._start_scan()

    def _start_scan(self) -> None:
        if self._scanning:
            return
        self._scanning = True
        self._clear_rows()
        Thread(target=self._scan_thread, daemon=True).start()

    def _scan_thread(self) -> None:
        body, status = api('ballistica_server_detail', {
            'address': self._address,
            'port': self._port,
        })
        babase.pushcall(
            lambda: self._on_scan_done(body, status),
            from_other_thread=True,
        )

    def _on_scan_done(self, body, status) -> None:
        if not self._root.exists():
            return
        self._scanning = False
        if status != 200 or not isinstance(body, dict):
            bui.textwidget(
                edit=self._status_txt,
                text=get_lang_text('RecentServers.noResponse'),
                color=(1.0, 0.4, 0.4),
            )
            return
        players = [
            p for p in body.get('players', [])
            if isinstance(p, dict) and p.get('name')
        ]
        self._players = players
        count = len(players)
        bui.textwidget(
            edit=self._status_txt,
            text=f'{count} player{"s" if count != 1 else ""}',
            color=(0.4, 1.0, 0.5),
        )
        self._build_rows(players)

    def _player_label(self, entry: dict) -> str:
        v2 = str(entry.get('name', '') or '')
        profile = str(entry.get('profile', '') or '')
        return profile or v2

    def _build_rows(self, players: list[dict]) -> None:
        self._clear_rows()
        if not players:
            scroll_h = self._h - 130
            w = bui.textwidget(
                parent=self._root,
                position=(self._w * 0.5, 42 + scroll_h * 0.4),
                size=(0, 0),
                text=get_lang_text('RecentServers.noPlayers'),
                scale=0.85,
                color=(1.0, 0.8, 0.3),
                h_align='center',
                v_align='center',
            )
            self._row_widgets.append(w)
            return
        row_h = 38
        icon_size = 26
        ctn_h = max(len(players) * row_h + 10, 10)
        bui.containerwidget(edit=self._container, size=(self._w - 30, ctn_h))
        y = ctn_h - row_h - 4
        for entry in players:
            name = str(entry.get('name', '') or '')
            icon = bui.imagewidget(
                parent=self._container,
                position=(3, y + (row_h - icon_size) / 2 + 5),
                size=(icon_size, icon_size),
                texture=bui.gettexture('cuteSpaz'),
            )
            self._row_widgets.append(icon)
            name_widget = bui.textwidget(
                parent=self._container,
                position=(15, y + row_h / 2 - 14),
                size=(self._w - 50, row_h),
                text=self._player_label(entry),
                maxwidth=self._w - 70,
                scale=0.9,
                h_align='left',
                v_align='center',
                color=self._row_name_color(name),
                selectable=True,
                click_activate=True,
                autoselect=True,
            )
            bui.textwidget(
                edit=name_widget,
                on_activate_call=bui.CallStrict(
                    self._show_player_actions, name, name_widget
                ),
            )
            self._row_widgets.append(name_widget)
            y -= row_h

    def _row_name_color(self, player_name: str) -> tuple:
        clean = player_name.replace(V2_LOGO, '').strip().lower()
        if not clean:
            return (1.0, 1.0, 1.0)
        for f in load_friends():
            fname = f.get('name', '').replace(V2_LOGO, '').strip().lower()
            if fname and fname == clean:
                return (0.4, 1.0, 0.5)
        for b in load_blacklist():
            bname = b.replace(V2_LOGO, '').strip().lower()
            if bname and bname == clean:
                return (1.0, 0.3, 0.3)
        return (1.0, 1.0, 1.0)

    def _add_local_friend(self, name: str) -> None:
        clean = name.replace(V2_LOGO, '').strip()
        prefixed = clean if clean.startswith(V2_LOGO) else f'{V2_LOGO}{clean}'
        friends = load_friends()
        for f in friends:
            if f.get('name', '') == prefixed:
                bui.screenmessage(get_lang_text('Global.alreadyInFriendsList'), color=(1, 0.5, 0))
                bui.getsound('error').play()
                return
        existing_ids = [int(f['id']) for f in friends if str(f.get('id', '')).isdigit()]
        new_id = str(max(existing_ids) + 1 if existing_ids else 0).zfill(2)
        add_friend(name=prefixed, friend_id=new_id)
        bui.screenmessage(get_lang_text('Global.addedToFriendsList'), color=(0, 1, 0))
        bui.getsound('ding').play()

    def _add_account_blocked(self, name: str) -> None:
        clean = name.replace(V2_LOGO, '')
        if not clean:
            return
        if is_blocked(clean):
            bui.screenmessage(get_lang_text('Global.alreadyInList'), color=(1, 0.5, 0))
            bui.getsound('error').play()
            return
        set_blocked(clean, True)
        bui.screenmessage(get_lang_text('PlayerFinder.blockAdded'), color=(0, 1, 0))
        bui.getsound('ding').play()

    def _show_player_actions(self, name: str, source_widget) -> None:
        clean = name.replace(V2_LOGO, '').strip()
        if not clean:
            return
        self._action_popup_open = True
        self._action_player = clean

        friend_entry = find_friend_entry_by_name(clean)
        blocked = is_blocked(clean)

        block_choice = 'remove_blacklist' if blocked else 'add_blacklist'
        block_label = get_lang_text('PartyWindow.unblockUser' if blocked else 'PartyWindow.addBlacklist')
        friend_choice = 'remove_friend' if friend_entry else 'add_friend'
        friend_label = get_lang_text('PartyWindow.removeFriend' if friend_entry else 'PartyWindow.addFriend')

        choices = [
            'view_profile',
            friend_choice,
            block_choice,
        ]
        labels = [
            get_lang_text('FriendsWindow.viewProfile'),
            friend_label,
            block_label,
        ]

        popup = PopupMenuWindow(
            position=source_widget.get_screen_space_center(),
            choices=choices,
            choices_display=[babase.Lstr(value=l) for l in labels],
            current_choice='view_profile',
            width=160,
            delegate=self,
        )
        bui.containerwidget(
            edit=popup.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _handle_player_action(self, choice: str, name: str) -> None:
        if choice == 'view_profile':
            clean = name.replace(V2_LOGO, '')
            if clean:
                from ._profile import ProfileSearchWindow
                ProfileSearchWindow(self._root, v2=clean)
        elif choice == 'add_friend':
            self._add_local_friend(name)
            if is_blocked(name.replace(V2_LOGO, '')):
                set_blocked(name.replace(V2_LOGO, ''), False)
            self._build_rows(self._players)
        elif choice == 'remove_friend':
            entry = find_friend_entry_by_name(name)
            if entry:
                remove_friend(str(entry.get('id', '')))
            self._build_rows(self._players)
        elif choice == 'add_blacklist':
            self._add_account_blocked(name)
            friend_entry = find_friend_entry_by_name(name)
            if friend_entry:
                remove_friend(str(friend_entry.get('id', '')))
            self._build_rows(self._players)
        elif choice == 'remove_blacklist':
            set_blocked(name.replace(V2_LOGO, ''), False)
            self._build_rows(self._players)

    def popup_menu_selected_choice(self, popup_window, choice: str) -> None:
        if self._action_popup_open:
            self._action_popup_open = False
            name = self._action_player
            self._action_player = None
            self._handle_player_action(choice, name)

    def popup_menu_closing(self, popup_window) -> None:
        self._action_popup_open = False

    def _do_connect(self) -> None:
        self._close()
        from ._friends import _open_invite_queue
        _open_invite_queue(self._address, self._port)

    def _confirm_block(self) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        name = self._name or self._address
        text = '\n'.join(
            hard_wrap_text(
                get_lang_text('ServerBlock.blockConfirm').format(name=name),
                55,
            )
        )
        confirm = ConfirmWindow(
            text=text,
            action=bui.CallStrict(self._do_block),
            ok_text=get_lang_text('ServerBlock.block'),
            cancel_text=get_lang_text('gatherFilterCancel'),
        )
        bui.containerwidget(
            edit=confirm.root_widget,
            color=_global_theme.get_color('COLOR_BACKGROUND'),
        )

    def _do_block(self) -> None:
        from ._servers import block_server
        if not self._address:
            return
        block_server(self._name, self._address, self._port)
        bui.screenmessage(
            get_lang_text('ServerBlock.blocked'), color=(1.0, 0.5, 0.0)
        )
        bui.getsound('gunCocking').play()
        self._close()
        if self._on_blocked_call is not None:
            try:
                self._on_blocked_call()
            except Exception:
                pass

    def _clear_rows(self) -> None:
        for w in self._row_widgets:
            if w.exists():
                w.delete()
        self._row_widgets.clear()
        bui.containerwidget(edit=self._container, size=(self._w - 30, 10))

    def _close(self) -> None:
        if self._root.exists():
            bui.containerwidget(edit=self._root, transition='out_scale')


def ping_and_get_roster(
    address: str,
    port: int,
    ping_wait: float = 0.3,
    timeout: float = 3.5,
    pro: list | None = None,
    dex=None,
) -> tuple:
    """Returns (ping_ms, roster_list). Returns (999, []) on failure"""
    if pro is None:
        pro = []

    ping_result = None
    roster_result = None
    sock = None

    try:
        sock = socket.socket(IPT(address), socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        ping_start = time.time()
        ping_ok = False
        for _ in range(3):
            try:
                sock.sendto(b'\x0b', (address, port))
                data, addr = sock.recvfrom(10)
                if data == b'\x0c' and addr[0] == address:
                    ping_ok = True
                    break
            except Exception:
                break
            time.sleep(ping_wait)

        if not ping_ok:
            pro.append((dex, 999))
            return (999, [])

        ping_result = (time.time() - ping_start) * 1000

        json_enc = lambda h: dumps(h).encode('utf-8')
        hex_bytes = lambda h: bytes.fromhex(h.replace(' ', ''))
        send = lambda h, e=b'': sock.sendto(hex_bytes(h) + e, (address, port))
        recv = lambda b: sock.recvfrom(b)[0]

        my_hs = f'{(71 + randint(0, 150)):02x}'
        send(f'18 21 00 {my_hs}', str(uuid.uuid4()).encode())
        srv_hs = f'{recv(3)[1]:02x}'
        recv(1024)

        _finder_spec = {'s': '{"n":"Finder","a":"","sn":""}', 'd': '69' * 20}
        _finder_auth = {'b': APP.env.engine_build_number, 'tk': '', 'ph': ''}
        send(f'24 {srv_hs} 10 21 00', json_enc(_finder_spec))
        send(f'24 {srv_hs} 11 f0 ff f0 ff 00 12', json_enc(_finder_auth))
        send(f'24 {srv_hs} 11 f1 ff f0 ff 00 15', json_enc({}))
        send(f'24 {srv_hs} 11 f2 ff f0 ff 00 03')

        recv(1024)
        recv(9)

        SRM = 0x25
        BSP = 0x11
        MMP = 0x0d
        MME = 0x0e
        MPR = 0x09

        parts = bytearray()
        collecting = False
        listen_start = time.time()

        while time.time() - listen_start < timeout / 2:
            pkt = recv(2048)
            if not pkt or len(pkt) < 9:
                continue
            if pkt[0] == SRM and pkt[2] == BSP:
                ptype = pkt[8]
                pdata = pkt[9:]
                if ptype == MPR:
                    roster_result = loads(pdata.rstrip(b'\x00').decode('utf-8'))
                    break
                elif ptype == MMP:
                    if pdata and pdata[0] == MPR:
                        collecting = True
                        parts = bytearray(pdata[1:])
                    elif collecting:
                        parts.extend(pdata)
                elif ptype == MME and collecting:
                    parts.extend(pdata)
                    roster_result = loads(parts.rstrip(b'\x00').decode('utf-8'))
                    break

        send(f'20 {srv_hs}')

    except Exception:
        pass
    finally:
        if sock is not None:
            sock.close()

    pro.append((dex, ping_result))
    return (ping_result, roster_result or [])