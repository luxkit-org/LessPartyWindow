# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from datetime import datetime
import json
import os
from typing import Any, Callable, Dict, Optional

import babase
import bauiv1 as bui
from bauiv1 import (
    getsound as gs,
)
from bauiv1lib.popup import PopupMenuWindow
from bascenev1 import chatmessage as CM

from ._constants import AUTORESPOND_FILE, JSONS_DEFAULT_INDENT_FILE, special_char
from ._info import _format_sender_global
from ._storage import get_lang_text
from ._misc import wrap_text, _get_popup_window_scale, ThemedPopupMenu as _ThemedPopupMenu
from ._theme import _theme

AR_STATE = 'ar_state'
AR_TIME = 'ar_time'
AR_TUNE0 = 'ar_tune0'
AR_TUNE1 = 'ar_tune1'
AR_TUNE2 = 'ar_tune2'
AR_TUNE3 = 'ar_tune3'
AR_TRIGGERS = 'ar_triggers'
AR_TRIGGERS_LC = 'ar_triggers_lc'

CHOICE_EDIT = 'edit'
CHOICE_DELETE = 'delete'
POPUP_WIDTH = 160

_ZERO_WIDTH = '\u200b'

_autorespond_data: Dict[str, Any] = {}


def _ensure_autorespond_dir() -> None:
    directory = os.path.dirname(AUTORESPOND_FILE)
    if directory and not os.path.exists(directory):
        os.makedirs(directory, exist_ok=True)


def _normalize_trigger_value(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_normalize_trigger_value(item) for item in value)
    if isinstance(value, dict):
        return {
            key: _normalize_trigger_value(item)
            for key, item in value.items()
        }
    return value


def load_autorespond() -> Dict[str, Any]:
    global _autorespond_data
    try:
        if os.path.exists(AUTORESPOND_FILE):
            with open(AUTORESPOND_FILE, 'r', encoding='utf-8') as file:
                loaded = json.load(file)
            _autorespond_data = _normalize_trigger_value(loaded)
            return _autorespond_data
    except Exception as e:
        print(f'[autorespond] load error: {e}')

    _ensure_autorespond_dir()
    _autorespond_data = {}
    save_autorespond()
    return _autorespond_data


def save_autorespond() -> None:
    try:
        _ensure_autorespond_dir()
        with open(AUTORESPOND_FILE, 'w', encoding='utf-8') as file:
            json.dump(_autorespond_data, file, indent=JSONS_DEFAULT_INDENT_FILE, ensure_ascii=False)
    except Exception as e:
        print(f'[autorespond] save error: {e}')


def _init_ar_defaults() -> None:
    if not _autorespond_data:
        load_autorespond()
    if AR_STATE not in _autorespond_data:
        _autorespond_data[AR_STATE] = True
    if AR_TIME not in _autorespond_data:
        _autorespond_data[AR_TIME] = '0.5'
    for i in range(3):
        key = f'ar_tune{i}'
        if key not in _autorespond_data:
            _autorespond_data[key] = True
    if AR_TUNE3 not in _autorespond_data:
        _autorespond_data[AR_TUNE3] = False
    if AR_TRIGGERS not in _autorespond_data:
        _autorespond_data[AR_TRIGGERS] = {}
    if AR_TRIGGERS_LC not in _autorespond_data:
        _autorespond_data[AR_TRIGGERS_LC] = {}
    save_autorespond()


def _get_my_name() -> str:
    try:
        plus = babase.app.plus
        if plus is not None:
            raw = plus.get_v1_account_display_string()
            if raw:
                return raw
    except Exception:
        pass
    return '???'


def _get_me() -> str:
    try:
        plus = babase.app.plus
        if plus is not None and plus.get_v1_account_state() == 'signed_in':
            return plus.get_v1_account_name()
    except Exception:
        pass
    return '???'


def _check_and_send(sender: str, message_text: str) -> None:
    try:
        _init_ar_defaults()

        if not _autorespond_data.get(AR_STATE, True):
            return

        me = _get_me()
        v2_me = special_char(babase.SpecialChar.V2_LOGO) + me
        if sender in (me, v2_me) and not _autorespond_data.get(AR_TUNE2, True):
            return

        triggers: Dict[str, tuple] = _autorespond_data.get(AR_TRIGGERS, {})

        if _autorespond_data.get(AR_TUNE3, False):
            triggers_lc = {}
            for k, v in triggers.items():
                triggers_lc[k.lower()] = v
            msg_lower = message_text.lower()
            hit = triggers_lc.get(msg_lower)
            if hit is not None:
                _do_respond(hit, sender, message_text)
                return
            for trigger_key, trigger_val in triggers_lc.items():
                if trigger_key and trigger_val[2] and trigger_key in msg_lower:
                    _do_respond(trigger_val, sender, message_text)
                    return
        else:
            triggers_lc = _autorespond_data.get(AR_TRIGGERS_LC, {})
            msg_lower = message_text.lower()
            hit = triggers_lc.get(msg_lower)
            if hit is not None:
                _do_respond(hit, sender, message_text)
                return
            for trigger_key, trigger_val in triggers_lc.items():
                if trigger_key and trigger_val[2] and trigger_key in msg_lower:
                    _do_respond(trigger_val, sender, message_text)
                    return
    except Exception as e:
        print(f'[autorespond] check error: {e}')
        import traceback
        traceback.print_exc()


def _do_respond(trigger_data: tuple, sender: str, message_text: str) -> None:
    try:
        response_text, delay, _ = trigger_data
        delay = float(delay)
        parsed = _parse_response(response_text, sender)

        def _schedule_send() -> None:
            babase.apptimer(delay, babase.CallStrict(CM, parsed + _ZERO_WIDTH))

        babase.pushcall(_schedule_send, from_other_thread=True)

        if _autorespond_data.get(AR_TUNE0, True):
            def _show_notification(snd: str = sender) -> None:
                display_sender = _format_sender_global(snd)
                notify_msg = get_lang_text('AutoResponder.replySent').format(sender=display_sender)
                bui.screenmessage(notify_msg, color=(0, 0.8, 0.8))

            babase.pushcall(_show_notification, from_other_thread=True)

        if _autorespond_data.get(AR_TUNE1, True):
            babase.pushcall(
                lambda: gs('dingSmallHigh').play(),
                from_other_thread=True,
            )
    except Exception as e:
        print(f'[autorespond] respond error: {e}')
        import traceback
        traceback.print_exc()


def _parse_response(template: str, sender: str) -> str:
    me = _get_my_name()
    now = datetime.now().strftime('%H:%M:%S')
    return template.replace('%t', now).replace('%s', sender).replace('%m', me)


def _wrap_with_hyphens(text: str, max_len: int = 14) -> str:
    """Wrap text at max_len chars, adding '-' when splitting a word"""
    words = text.split(' ')
    lines: list[str] = []
    current = ''
    for word in words:
        if len(word) > max_len:
            if current:
                lines.append(current)
                current = ''
            for i in range(0, len(word), max_len):
                chunk = word[i:i + max_len]
                if i + max_len < len(word):
                    chunk += '-'
                lines.append(chunk)
        elif len(current) + len(word) + (1 if current else 0) > max_len:
            lines.append(current)
            current = word
        else:
            current = current + ' ' + word if current else word
    if current:
        lines.append(current)
    return '\n'.join(lines)


class AutoResponderWindow(bui.Window):
    def __init__(self) -> None:
        _init_ar_defaults()
        uiscale = bui.app.ui_v1.uiscale
        self._width = 460
        self._height = 370

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=(
                    1.5 if uiscale is babase.UIScale.SMALL else
                    1.5 if uiscale is babase.UIScale.MEDIUM else 1.1
                ),
            )
        )

        bui.textwidget(
            parent=self._root_widget,
            text=get_lang_text('AutoResponder.title'),
            scale=1.2,
            h_align='center',
            position=(self._width * 0.5 - 50, self._height - 51),
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=220,
        )
        self._closed = False
        self._build_buttons()
        self._build_trigger_list()
        self._update_toggle()
        self._refresh_trigger_list()
        bui.AppTimer(
            0.5, bui.WeakCallStrict(self._refresh_trigger_list), repeat=True
        )
        bui.getsound('swish').play()

    def _build_buttons(self) -> None:
        title_y = self._height - 51
        btn_y = title_y - 3

        bui.buttonwidget(
            parent=self._root_widget,
            size=(35, 35),
            label='',
            texture=bui.gettexture('plusButton'),
            color=(1, 1, 1),
            position=(30, btn_y),
            button_type='square',
            on_activate_call=lambda: _AddWindow(self._root_widget, on_saved=self._refresh_trigger_list),
        )

        self._toggle_btn = bui.buttonwidget(
            parent=self._root_widget,
            size=(55, 35),
            position=(self._width - 80, btn_y),
            button_type='square',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=self._toggle,
        )
        bui.buttonwidget(
            parent=self._root_widget,
            size=(35, 35),
            label='',
            texture=bui.gettexture('settingsIcon'),
            color=(1, 1, 1),
            position=(self._width - 120, btn_y),
            button_type='square',
            on_activate_call=lambda: _TuneWindow(self._root_widget),
        )

    def _build_trigger_list(self) -> None:
        self._list_scroll = bui.scrollwidget(
            parent=self._root_widget,
            size=(180, 260),
            position=(40, 28),
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._list_col = bui.columnwidget(
            parent=self._list_scroll,
            border=2,
            margin=0,
            selection_loops_to_parent=True,
        )

        self._empty_list_text = bui.textwidget(
            parent=self._root_widget,
            position=(130, 158),
            size=(0, 0),
            text='',
            h_align='center',
            v_align='center',
            scale=0.7,
            maxwidth=160,
            color=_theme.get_color('COLOR_TERTIARY'),
        )

        seconds_color = (0.6, 1.0, 0.6)
        bui.textwidget(
            parent=self._root_widget,
            color=seconds_color,
            text=get_lang_text('AutoResponder.seconds') + ':',
            position=(240, 245),
            scale=0.75,
        )
        self._seconds_label = bui.textwidget(
            parent=self._root_widget,
            position=(246, 244),
            size=(0, 0),
            text='',
            scale=0.9,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        info_colors = [(0, 1, 1), (1, 1, 0), (1, 0, 1)]
        info_keys = [
            'AutoResponder.triggerLabel',
            'AutoResponder.responseLabel',
            'AutoResponder.parsedLabel',
        ]
        self._info_labels: list[bui.Widget] = []
        for i in range(3):
            bui.textwidget(
                parent=self._root_widget,
                color=info_colors[i],
                text=get_lang_text(info_keys[i]) + ':',
                position=(240, 190 - 70 * i),
                scale=0.75,
            )
            t = bui.textwidget(
                parent=self._root_widget,
                maxwidth=200,
                max_height=55,
                v_align='top',
                position=(240, 165 - 70 * i),
                scale=0.65,
                color=_theme.get_color('COLOR_PRIMARY'),
            )
            self._info_labels.append(t)

        self._list_kids: list[bui.Widget] = []
        self._list_selected: Optional[int] = None

    def _refresh_trigger_list(self) -> None:
        if getattr(self, '_closed', False):
            return
        if not getattr(self, '_list_scroll', None) or not self._list_scroll.exists():
            return
        if getattr(self, '_list_col', None) and self._list_col.exists():
            self._list_col.delete()
        self._list_col = bui.columnwidget(
            parent=self._list_scroll,
            border=2,
            margin=0,
            selection_loops_to_parent=True,
        )
        triggers = _autorespond_data.get(AR_TRIGGERS, {})
        items = list(triggers.keys())

        empty_text = getattr(self, '_empty_list_text', None)
        if empty_text and empty_text.exists():
            empty_msg = get_lang_text('AutoResponder.emptyList') if not items else ''
            bui.textwidget(
                edit=empty_text,
                text=_wrap_with_hyphens(empty_msg, 14) if empty_msg else '',
            )

        self._list_kids = []
        for i, key in enumerate(items):
            t = bui.textwidget(
                parent=self._list_col,
                text=key,
                size=(180, 30),
                selectable=True,
                click_activate=True,
                on_activate_call=bui.CallStrict(lambda idx=i: self._on_trigger_activated(idx)),
                color=_theme.get_color('COLOR_PRIMARY'),
                h_align='left',
                v_align='center',
                maxwidth=160,
            )
            self._list_kids.append(t)
        if self._list_selected is not None and 0 <= self._list_selected < len(items):
            self._highlight_trigger(self._list_selected)
        else:
            self._list_selected = None
            for label in self._info_labels:
                if label.exists():
                    bui.textwidget(edit=label, text='')
            seconds_label = getattr(self, '_seconds_label', None)
            if seconds_label and seconds_label.exists():
                bui.textwidget(edit=seconds_label, text='')

    def _on_trigger_activated(self, idx: int) -> None:
        self._highlight_trigger(idx)
        self._show_trigger_popup(idx)

    def _show_trigger_popup(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._list_kids):
            return
        widget = self._list_kids[idx]
        if not widget.exists():
            return
        from .party import _ThemedPopupMenu
        from ._misc import _creat_Lstr_list
        _ThemedPopupMenu(
            position=widget.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=[CHOICE_EDIT, CHOICE_DELETE],
            choices_display=_creat_Lstr_list([
                get_lang_text('AutoResponder.edit'),
                get_lang_text('AutoResponder.delete'),
            ]),
            current_choice=CHOICE_EDIT,
            width=POPUP_WIDTH,
            delegate=self,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
        )

    def popup_menu_selected_choice(self, _: PopupMenuWindow, choice: str) -> None:
        if self._list_selected is None:
            return
        if choice == CHOICE_EDIT:
            self._open_edit_window(self._list_selected)
        elif choice == CHOICE_DELETE:
            self._confirm_delete_trigger(self._list_selected)

    def popup_menu_closing(self, _: PopupMenuWindow) -> None:
        pass

    def _open_edit_window(self, idx: int) -> None:
        triggers = _autorespond_data.get(AR_TRIGGERS, {})
        items = list(triggers.keys())
        if idx < 0 or idx >= len(items):
            return
        _AddWindow(self._root_widget, edit_key=items[idx], on_saved=self._refresh_trigger_list)

    def _confirm_delete_trigger(self, idx: int) -> None:
        triggers = _autorespond_data.get(AR_TRIGGERS, {})
        items = list(triggers.keys())
        if idx < 0 or idx >= len(items):
            return
        key = items[idx]
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('AutoResponder.deleteConfirm').format(key=key),
            action=bui.CallStrict(self._delete_trigger, idx),
            ok_text=get_lang_text('AutoResponder.delete'),
            cancel_text=get_lang_text('AutoResponder.cancel'),
        )
        bui.containerwidget(
            edit=confirm.root_widget,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

    def _delete_trigger(self, idx: int) -> None:
        triggers = dict(_autorespond_data.get(AR_TRIGGERS, {}))
        triggers_lc = dict(_autorespond_data.get(AR_TRIGGERS_LC, {}))
        items = list(triggers.keys())
        if idx < 0 or idx >= len(items):
            return
        key = items[idx]
        triggers.pop(key)
        triggers_lc.pop(key.lower(), None)
        _autorespond_data[AR_TRIGGERS] = triggers
        _autorespond_data[AR_TRIGGERS_LC] = triggers_lc
        save_autorespond()
        self._list_selected = None
        self._refresh_trigger_list()
        _bye(get_lang_text('AutoResponder.removed'))

    def _highlight_trigger(self, idx: int) -> None:
        for t in self._list_kids:
            bui.textwidget(edit=t, color=_theme.get_color('COLOR_PRIMARY'))
        bui.textwidget(edit=self._list_kids[idx], color=(0, 1, 0))
        self._list_selected = idx
        triggers = _autorespond_data.get(AR_TRIGGERS, {})
        items = list(triggers.keys())
        key = items[idx]
        response_text, delay, wildcard = triggers[key]
        parsed = _parse_response(response_text, _get_my_name())
        info_data = [key, response_text, parsed]
        for i, label in enumerate(self._info_labels):
            if label.exists():
                wrapped = '\n'.join(wrap_text(str(info_data[i]), 30))
                bui.textwidget(edit=label, text=wrapped)
        seconds_label = getattr(self, '_seconds_label', None)
        if seconds_label and seconds_label.exists():
            bui.textwidget(edit=seconds_label, text=str(delay))

    def _update_toggle(self) -> None:
        state = _autorespond_data.get(AR_STATE, True)
        bui.buttonwidget(
            edit=self._toggle_btn,
            label=get_lang_text('AutoResponder.off' if not state else 'AutoResponder.on'),
            color=(0.35, 0, 0) if not state else (0, 0.45, 0),
            textcolor=(0.5, 0, 0) if not state else (0, 0.6, 0),
        )

    def _toggle(self) -> None:
        state = not _autorespond_data.get(AR_STATE, True)
        _autorespond_data[AR_STATE] = state
        save_autorespond()
        self._update_toggle()
        bui.getsound('deek').play()

    def _close(self) -> None:
        self._closed = True
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class _AddWindow:
    def __init__(self, source: bui.Widget, edit_key: Optional[str] = None,
                 on_saved: Optional[Callable[[], None]] = None) -> None:
        _init_ar_defaults()
        self._edit_key = edit_key
        self._on_saved = on_saved
        uiscale = bui.app.ui_v1.uiscale
        w = self._root = bui.containerwidget(
            parent=bui.get_special_widget('overlay_stack'),
            size=(320, 295),
            transition='in_scale',
            color=_theme.get_color('COLOR_BACKGROUND'),
            on_outside_click_call=lambda: self._close(),
            scale=(
                1.5 if uiscale is babase.UIScale.SMALL else
                1.5 if uiscale is babase.UIScale.MEDIUM else 1.1
            ),
        )
        self._fields: list[bui.Widget] = []

        existing = _autorespond_data.get(AR_TRIGGERS, {}).get(edit_key, ('', 0.5, False)) if edit_key else ('', 0.5, False)

        for i, label_key in enumerate(('AutoResponder.ifFound', 'AutoResponder.respondWith')):
            bui.textwidget(
                parent=w,
                text=get_lang_text(label_key) + ':',
                position=(30, 250 - 70 * i),
                color=_theme.get_color('COLOR_PRIMARY'),
            )
            t = bui.textwidget(
                parent=w,
                maxwidth=250,
                size=(250, 30),
                editable=True,
                v_align='center',
                color=(0.75, 0.75, 0.75),
                position=(30, 218 - 70 * i),
                allow_clear_button=False,
                text=edit_key if (i == 0 and edit_key) else existing[0],
            )
            self._fields.append(t)
            bui.buttonwidget(
                parent=w,
                size=(20, 30),
                iconscale=1.3,
                icon=bui.gettexture('file'),
                position=(285, 218 - 70 * i),
                color=_theme.get_color('COLOR_BUTTON'),
                textcolor=_theme.get_color('COLOR_TERTIARY'),
                on_activate_call=lambda field=t: self._paste(field),
            )

        for i, label_key in enumerate(('AutoResponder.after', 'AutoResponder.seconds')):
            bui.textwidget(
                parent=w,
                text=get_lang_text(label_key),
                position=(20 + 170 * i, 105),
                scale=0.8,
                color=_theme.get_color('COLOR_PRIMARY'),
            )

        self._time_field = bui.textwidget(
            parent=w,
            size=(51, 28),
            editable=True,
            text=str(existing[1]) if edit_key else _autorespond_data.get(AR_TIME, '0.5'),
            h_align='center',
            position=(137, 105),
            color=(0.75, 0.75, 0.75),
            allow_clear_button=False,
            padding=2,
        )
        self._cb_val = existing[2] if edit_key else False
        bui.checkboxwidget(
            parent=w,
            size=(270, 30),
            position=(25, 65),
            text=get_lang_text('AutoResponder.searchInMessage'),
            value=self._cb_val,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_value_change_call=lambda v: setattr(self, '_cb_val', v),
        )
        bui.textwidget(
            parent=w,
            scale=0.6,
            position=(20, 37.5),
            text=get_lang_text('AutoResponder.variablesHint'),
            maxwidth=190,
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        bui.buttonwidget(
            parent=w,
            label=get_lang_text('AutoResponder.edit' if edit_key else 'AutoResponder.add'),
            size=(50, 35),
            position=(250, 25),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            autoselect=True,
            on_activate_call=lambda: self._do_save() if edit_key else self._do_add(),
        )
        bui.getsound('swish').play()

    def _paste(self, field: bui.Widget) -> None:
        if not babase.clipboard_is_supported():
            _err(get_lang_text('AutoResponder.unsupported'))
            return
        if not babase.clipboard_has_text():
            _err(get_lang_text('AutoResponder.clipboardEmpty'))
            return
        text = babase.clipboard_get_text().replace('\n', ' ')
        bui.textwidget(edit=field, text=text, color=(0, 1, 0))
        bui.getsound('gunCocking').play()
        babase.apptimer(0.3, babase.CallStrict(lambda f=field: _set_color(f, (1, 1, 1))))
        _ok(get_lang_text('AutoResponder.pasted'))

    def _do_add(self) -> None:
        try:
            delay_val = float(bui.textwidget(query=self._time_field))
        except ValueError:
            _err(get_lang_text('AutoResponder.invalidTime'))
            return
        _autorespond_data[AR_TIME] = str(delay_val)

        texts = [bui.textwidget(query=f).strip().replace('\n', ' ') for f in self._fields]
        trigger_text, response_text = texts
        if not trigger_text or not response_text:
            _err(get_lang_text('AutoResponder.writeSomething'))
            return

        triggers = dict(_autorespond_data.get(AR_TRIGGERS, {}))
        triggers_lc = dict(_autorespond_data.get(AR_TRIGGERS_LC, {}))
        trigger_lower = trigger_text.lower()
        if trigger_lower in triggers_lc:
            _err(get_lang_text('AutoResponder.triggerExists'))
            return

        triggers[trigger_text] = (response_text, delay_val, self._cb_val)
        triggers_lc[trigger_lower] = (response_text, delay_val, self._cb_val)
        _autorespond_data[AR_TRIGGERS] = triggers
        _autorespond_data[AR_TRIGGERS_LC] = triggers_lc
        save_autorespond()

        for f in self._fields:
            bui.textwidget(edit=f, text='', color=(1, 1, 1))
        _ok(get_lang_text('AutoResponder.added'))
        if self._on_saved is not None:
            self._on_saved()

    def _do_save(self) -> None:
        if not self._edit_key:
            return
        try:
            delay_val = float(bui.textwidget(query=self._time_field))
        except ValueError:
            _err(get_lang_text('AutoResponder.invalidTime'))
            return
        _autorespond_data[AR_TIME] = str(delay_val)

        texts = [bui.textwidget(query=f).strip().replace('\n', ' ') for f in self._fields]
        trigger_text, response_text = texts
        if not trigger_text or not response_text:
            _err(get_lang_text('AutoResponder.writeSomething'))
            return

        triggers = dict(_autorespond_data.get(AR_TRIGGERS, {}))
        triggers_lc = dict(_autorespond_data.get(AR_TRIGGERS_LC, {}))
        old_lower = self._edit_key.lower()
        if trigger_text != self._edit_key:
            trigger_lower = trigger_text.lower()
            if trigger_lower in triggers_lc:
                _err(get_lang_text('AutoResponder.triggerExists'))
                return
            # Preserve dict order
            new_triggers = {}
            new_triggers_lc = {}
            for k, v in triggers.items():
                if k == self._edit_key:
                    new_triggers[trigger_text] = (response_text, delay_val, self._cb_val)
                else:
                    new_triggers[k] = v
            for k, v in triggers_lc.items():
                if k == old_lower:
                    new_triggers_lc[trigger_lower] = (response_text, delay_val, self._cb_val)
                else:
                    new_triggers_lc[k] = v
            triggers = new_triggers
            triggers_lc = new_triggers_lc
        else:
            triggers[self._edit_key] = (response_text, delay_val, self._cb_val)
            triggers_lc[old_lower] = (response_text, delay_val, self._cb_val)
        _autorespond_data[AR_TRIGGERS] = triggers
        _autorespond_data[AR_TRIGGERS_LC] = triggers_lc
        save_autorespond()
        _ok(get_lang_text('AutoResponder.edited'))
        if self._on_saved is not None:
            self._on_saved()
        self._close()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root, transition='out_scale')
        bui.getsound('swish').play()


class _NukeWindow:
    def __init__(self, source: bui.Widget) -> None:
        _init_ar_defaults()
        triggers = _autorespond_data.get(AR_TRIGGERS, {})
        if not triggers:
            _err(get_lang_text('AutoResponder.noTriggers'))
            return

        uiscale = bui.app.ui_v1.uiscale
        w = self._root = bui.containerwidget(
            parent=bui.get_special_widget('overlay_stack'),
            size=(260, 350),
            transition='in_scale',
            color=_theme.get_color('COLOR_BACKGROUND'),
            on_outside_click_call=lambda: self._close(),
            scale=(
                1.5 if uiscale is babase.UIScale.SMALL else
                1.5 if uiscale is babase.UIScale.MEDIUM else 1.1
            ),
        )
        scroll = bui.scrollwidget(
            parent=w,
            size=(220, 290),
            position=(20, 40),
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._col = bui.columnwidget(
            parent=scroll,
            background=False,
            selection_loops_to_parent=True,
        )
        self._kids: list[bui.Widget] = []
        self._selected: Optional[int] = None
        self._refresh_list()
        bui.buttonwidget(
            parent=w,
            label=get_lang_text('AutoResponder.nuke'),
            size=(60, 25),
            position=(180, 10),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            autoselect=True,
            on_activate_call=lambda: self._do_nuke(),
        )
        bui.getsound('swish').play()

    def _refresh_list(self) -> None:
        for k in self._kids:
            k.delete()
        self._kids.clear()
        triggers = _autorespond_data.get(AR_TRIGGERS, {})
        items = list(triggers.keys())
        for i, key in enumerate(items):
            t = bui.textwidget(
                parent=self._col,
                text=key,
                size=(220, 30),
                selectable=True,
                click_activate=True,
                on_activate_call=bui.CallStrict(lambda idx=i: self._highlight(idx)),
                color=_theme.get_color('COLOR_PRIMARY'),
                h_align='left',
                v_align='center',
                maxwidth=210,
            )
            self._kids.append(t)

    def _highlight(self, idx: int) -> None:
        for t in self._kids:
            bui.textwidget(edit=t, color=_theme.get_color('COLOR_PRIMARY'))
        bui.textwidget(edit=self._kids[idx], color=(0, 1, 0))
        self._selected = idx

    def _do_nuke(self) -> None:
        if self._selected is None:
            _err(get_lang_text('AutoResponder.selectSomething'))
            return
        triggers = dict(_autorespond_data.get(AR_TRIGGERS, {}))
        triggers_lc = dict(_autorespond_data.get(AR_TRIGGERS_LC, {}))
        key = list(triggers.keys())[self._selected]
        triggers.pop(key)
        triggers_lc.pop(key.lower(), None)
        _autorespond_data[AR_TRIGGERS] = triggers
        _autorespond_data[AR_TRIGGERS_LC] = triggers_lc
        save_autorespond()
        self._selected = None
        self._refresh_list()
        _bye(get_lang_text('AutoResponder.removed'))

    def _close(self) -> None:
        bui.containerwidget(edit=self._root, transition='out_scale')
        bui.getsound('swish').play()


class _TuneWindow:
    def __init__(self, source: bui.Widget) -> None:
        _init_ar_defaults()
        uiscale = bui.app.ui_v1.uiscale
        w = self._root = bui.containerwidget(
            parent=bui.get_special_widget('overlay_stack'),
            size=(350, 190),
            transition='in_scale',
            color=_theme.get_color('COLOR_BACKGROUND'),
            on_outside_click_call=lambda: self._close(),
            scale=(
                1.5 if uiscale is babase.UIScale.SMALL else
                1.5 if uiscale is babase.UIScale.MEDIUM else 1.1
            ),
        )
        settings = [
            (AR_TUNE0, 'AutoResponder.notifyOnReply'),
            (AR_TUNE1, 'AutoResponder.dingOnReply'),
            (AR_TUNE2, 'AutoResponder.respondToSelf'),
            (AR_TUNE3, 'AutoResponder.caseSensitive'),
        ]
        for i, (config_key, label_key) in enumerate(settings):
            bui.checkboxwidget(
                parent=w,
                text=get_lang_text(label_key),
                size=(290, 30),
                textcolor=_theme.get_color('COLOR_PRIMARY'),
                value=_autorespond_data.get(config_key, i < 3),
                position=(30, 20 + 40 * i),
                color=_theme.get_color('COLOR_BUTTON'),
                on_value_change_call=lambda v, k=config_key: self._set_tune(k, v),
            )
        bui.getsound('swish').play()

    def _set_tune(self, key: str, val: bool) -> None:
        _autorespond_data[key] = val
        save_autorespond()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root, transition='out_scale')
        bui.getsound('swish').play()


def _set_color(widget, color):
    if widget and bui.widgetstillaround(widget):
        bui.textwidget(edit=widget, color=color)


def _err(msg: str) -> None:
    bui.getsound('block').play()
    bui.screenmessage(msg, color=(1, 1, 0))


def _ok(msg: str) -> None:
    bui.getsound('dingSmallHigh').play()
    bui.screenmessage(msg, color=(0, 1, 0))


def _bye(msg: str) -> None:
    bui.getsound('laser').play()
    bui.screenmessage(msg, color=(0, 1, 0))


_init_ar_defaults()
