# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import time
from typing import (
    Callable, List
)

import babase
import bauiv1 as bui
from ._constants import special_char

from ._storage import get_lang_text, format_relative_time
from ._theme import _theme

class SortMessagesList:

    def __init__(
        self,
        data: List[str],
        write_data_func: Callable[[List[str]], None],
        label: str,
    ) -> None:
        uiscale = bui.app.ui_v1.uiscale
        bg_color = _theme.get_color('COLOR_BACKGROUND')
        btn_color = _theme.get_color('COLOR_BUTTON')
        title_color = _theme.get_color('COLOR_PRIMARY')
        accent_color = _theme.get_color('COLOR_ACCENT')

        self._width = (600 if uiscale is babase.UIScale.SMALL else
                       750 if uiscale is babase.UIScale.MEDIUM else 825)
        self._height = (325 if uiscale is babase.UIScale.SMALL else
                        375 if uiscale is babase.UIScale.MEDIUM else 425)

        self._root_widget = bui.containerwidget(
            size=(self._width, self._height),
            transition='in_right',
            on_outside_click_call=self._save,
            color=bg_color,
            parent=bui.get_special_widget('overlay_stack'),
            scale=(2.0 if uiscale is babase.UIScale.SMALL else
                   1.3 if uiscale is babase.UIScale.MEDIUM else 1.0),
            stack_offset=(0, -16) if uiscale is babase.UIScale.SMALL else (0, 0),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.25, self._height - 50),
            size=(self._width * 0.5, 25),
            text=label,
            color=title_color,
            scale=1.05,
            h_align='center',
            v_align='center',
            maxwidth=270,
        )

        _btn_sz = int(75 * 0.7)
        _gap = 8
        _scroll_cy = 65 + (self._height - 130) // 2
        _down_y = _scroll_cy - (_btn_sz * 2 + _gap) // 2
        _up_y = _down_y + _btn_sz + _gap

        bui.buttonwidget(
            parent=self._root_widget,
            position=(10, _up_y),
            size=(_btn_sz, _btn_sz),
            on_activate_call=self._move_up,
            label=special_char(babase.SpecialChar.UP_ARROW),
            button_type='square',
            color=btn_color,
            textcolor=title_color,
            autoselect=True,
            repeat=True,
        )
        bui.buttonwidget(
            parent=self._root_widget,
            position=(10, _down_y),
            size=(_btn_sz, _btn_sz),
            on_activate_call=self._move_down,
            label=special_char(babase.SpecialChar.DOWN_ARROW),
            button_type='square',
            color=btn_color,
            textcolor=title_color,
            autoselect=True,
            repeat=True,
        )
        _is_small = uiscale is babase.UIScale.SMALL
        _back_sz = 40 if _is_small else 50
        _back_x = self._width * 0.0025 + (18 if _is_small else 13)
        bui.buttonwidget(
            parent=self._root_widget,
            position=(_back_x, self._height * 0.825 + 5),
            size=(_back_sz, _back_sz),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            on_activate_call=self._save,
            color=btn_color,
            textcolor=title_color,
            iconscale=1.2,
        )

        self._scroll_width = self._width - 200
        self._scroll_height = self._height - 145
        self._scrollwidget = bui.scrollwidget(
            parent=self._root_widget,
            size=(self._scroll_width, self._scroll_height),
            color=accent_color,
            position=(83, 75),
        )
        self._columnwidget = bui.columnwidget(
            parent=self._scrollwidget,
            border=2,
            margin=0,
        )

        _tf_y = self._height * 0.055 + 7
        self._attribute_text_field = bui.textwidget(
            parent=self._root_widget,
            editable=True,
            size=(self._scroll_width - 60, 33),
            position=(93, _tf_y),
            text='',
            maxwidth=300,
            shadow=0.3,
            flatness=1.0,
            description='Enter message here',
            autoselect=True,
            v_align='center',
        )

        _rbtn_x = self._width * 0.9375 - 40 - (15 if _is_small else 0)
        _rbtn_gap = 10
        _rbtn_cy = self._height // 2
        _rbtn_add_y = _rbtn_cy - (50 * 3 + _rbtn_gap * 2) // 2
        _rbtn_reload_y = _rbtn_add_y + 50 + _rbtn_gap
        _rbtn_delete_y = _rbtn_reload_y + 50 + _rbtn_gap

        delete_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(_rbtn_x, _rbtn_delete_y),
            size=(50, 50),
            icon=bui.gettexture('crossOut'),
            iconscale=1.2,
            on_activate_call=self._delete_attribute,
            button_type='square',
            color=btn_color,
            textcolor=(1, 0.3, 0.3),
            enable_sound=False,
            autoselect=True,
        )
        _ = delete_btn

        bui.buttonwidget(
            parent=self._root_widget,
            position=(_rbtn_x, _rbtn_reload_y),
            size=(50, 50),
            icon=bui.gettexture('replayIcon'),
            iconscale=1.25,
            button_type='square',
            color=btn_color,
            textcolor=title_color,
            enable_sound=False,
            on_activate_call=self._edit_attribute,
            autoselect=True,
        )

        add_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(_rbtn_x, _rbtn_add_y),
            size=(50, 50),
            icon=bui.gettexture('powerupHealth'),
            iconscale=1.25,
            button_type='square',
            color=btn_color,
            textcolor=accent_color,
            enable_sound=False,
            on_activate_call=self._add_attribute,
            autoselect=True,
        )
        bui.textwidget(edit=self._attribute_text_field, on_submit_call=add_btn.activate)

        bui.buttonwidget(
            parent=self._root_widget,
            position=(97 + self._scroll_width - 60 + 12, _tf_y + (33 - 25) // 2),
            size=(25, 25),
            label='©',
            button_type='backSmall',
            color=btn_color,
            textcolor=accent_color,
            on_activate_call=self._copy_text,
            autoselect=True,
        )

        self.msgs = data
        self.original_msgs = list(data)
        self.save = write_data_func
        self._msg_selected: tuple = ()
        self.text_widgets_dict: dict[str, bui.Widget] = {}

        self._refresh()
        bui.containerwidget(edit=self._root_widget, on_cancel_call=self._save)

    def _refresh(self) -> None:
        for child in self._columnwidget.get_children():
            child.delete()
        self.text_widgets_dict.clear()
        for msg in enumerate(self.msgs):
            txt = bui.textwidget(
                parent=self._columnwidget,
                size=(self._scroll_width - 10, 30),
                selectable=True,
                always_highlight=True,
                on_select_call=babase.CallPartial(self._on_msg_select, msg),
                text=msg[1],
                h_align='left',
                v_align='center',
                maxwidth=self._scroll_width,
                color=_theme.get_color('COLOR_PRIMARY'),
            )
            self.text_widgets_dict[msg[1]] = txt
            if msg == self._msg_selected:
                bui.columnwidget(edit=self._columnwidget, selected_child=txt, visible_child=txt)

    def _on_msg_select(self, msg: tuple) -> None:
        self._msg_selected = msg
        index = msg[0]
        if 0 <= index < len(self.msgs):
            bui.textwidget(edit=self._attribute_text_field, text=self.msgs[index])
        else:
            self._refresh()
            self._msg_selected = ()
            bui.textwidget(edit=self._attribute_text_field, text='')

    def _move_up(self) -> None:
        if not self._msg_selected:
            return
        index, msg = self._msg_selected[0], self._msg_selected[1]
        if index > 0:
            self.msgs.insert(index - 1, self.msgs.pop(index))
            self._msg_selected = (index - 1, msg)
            self._refresh()

    def _move_down(self) -> None:
        if not self._msg_selected:
            return
        index, msg = self._msg_selected[0], self._msg_selected[1]
        if index + 1 < len(self.msgs):
            self.msgs.insert(index + 1, self.msgs.pop(index))
            self._msg_selected = (index + 1, msg)
            self._refresh()

    def _add_attribute(self) -> None:
        text: str = bui.textwidget(query=self._attribute_text_field)
        text = text.strip()
        if not text:
            bui.screenmessage(get_lang_text('Global.fieldEmpty'), (1, 0, 0))
            bui.getsound('error').play()
            return
        if text in self.msgs:
            bui.screenmessage(get_lang_text('Global.fieldEmpty'), (1, 0.5, 0))
            bui.getsound('error').play()
            return
        self.msgs.append(text)
        bui.textwidget(edit=self._attribute_text_field, text='')
        self._refresh()
        bui.getsound('shieldUp').play()

    def _edit_attribute(self) -> None:
        if not self._msg_selected:
            return
        new_text: str = bui.textwidget(query=self._attribute_text_field)
        new_text = new_text.strip()
        if not new_text:
            bui.getsound('error').play()
            return
        index = self._msg_selected[0]
        old_msg = self._msg_selected[1]
        if new_text == old_msg:
            return
        self.msgs[index] = new_text
        widget = self.text_widgets_dict.get(old_msg)
        if widget and widget.exists():
            bui.textwidget(edit=widget, text=new_text)
            self.text_widgets_dict[new_text] = widget
            del self.text_widgets_dict[old_msg]
        else:
            self._refresh()
        self._msg_selected = (index, new_text)
        bui.getsound('shieldUp').play()

    def _delete_attribute(self) -> None:
        if not self._msg_selected or not self.msgs:
            bui.getsound('error').play()
            return
        index = self._msg_selected[0]
        msg = self.msgs.pop(index)
        widget = self.text_widgets_dict.pop(msg, None)
        if widget and widget.exists():
            widget.delete()
        if index > 0:
            self._msg_selected = (index - 1, self.msgs[index - 1])
        else:
            self._msg_selected = ()
        bui.getsound('shieldDown').play()

    def _copy_text(self) -> None:
        text = bui.textwidget(query=self._attribute_text_field)
        if text and bui.clipboard_is_supported():
            bui.clipboard_set_text(text)
            bui.screenmessage(get_lang_text('Global.copiedToClipboard'), color=(0.6, 1.0, 0.6))

    def _save(self) -> None:
        try:
            self.save(self.msgs)
        except Exception:
            pass
        if self.original_msgs != self.msgs:
            bui.getsound('gunCocking').play()
        bui.containerwidget(edit=self._root_widget, transition='out_right')
        bui.getsound('swish').play()


_PAGE_SIZE = 10