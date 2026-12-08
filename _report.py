# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import threading
from typing import Callable, Optional

import babase
import bauiv1 as bui

from ._storage import get_lang_text
from ._theme import _theme
from ._misc import popup_container_widget, back_button
from ._network import api

_CATEGORIES = [
    ('spam', 'ReportPopup.cat.spam'),
    ('harassment', 'ReportPopup.cat.harassment'),
    ('cheating', 'ReportPopup.cat.cheating'),
    ('exploiting', 'ReportPopup.cat.exploiting'),
    ('inappropriate_content', 'ReportPopup.cat.inappropriate_content'),
    ('other', 'ReportPopup.cat.other'),
]


class ReportPopup:
    """Popup to report a user with categories and an optional reason."""

    def __init__(self, reported_uid: str, reported_display: str = '?',
                 context: str = '',
                 on_done: Optional[Callable[[], None]] = None) -> None:
        self._reported_uid = reported_uid
        self._reported_display = reported_display
        self._context = context[:1000]
        self._on_done = on_done
        self._sending = False
        self._cats: dict[str, bool] = {key: False for key, _ in _CATEGORIES}

        uiscale = bui.app.ui_v1.uiscale
        self._width = 400
        self._height = 370

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 40),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('ReportPopup.title').format(
                nick=self._reported_display),
            scale=0.85,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width * 0.66,
        )

        bui.imagewidget(
            parent=self._root_widget,
            position=(self._width - 152, 324),
            size=(134, 134),
            texture=bui.gettexture('storeCharacter'),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(15, self._height - 50),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        col_w = 182
        y0 = 268
        for i, (key, lang_key) in enumerate(_CATEGORIES):
            col = i // 3
            row = i % 3
            self._add_checkbox(
                text=get_lang_text(lang_key),
                key=key,
                position=(14 + col * (col_w + 8), y0 - row * 38),
                width=col_w,
            )

        bui.textwidget(
            parent=self._root_widget,
            position=(14, 152),
            size=(0, 0),
            h_align='left',
            v_align='center',
            text=get_lang_text('ReportPopup.reason'),
            scale=0.68,
            color=_theme.get_color('COLOR_SECONDARY'),
        )

        fw = self._width - 28
        self._reason_field = bui.textwidget(
            parent=self._root_widget,
            position=(14, 88),
            size=(fw, 48),
            text='',
            h_align='left',
            v_align='center',
            editable=True,
            max_chars=500,
            maxwidth=fw - 10,
            color=(0.9, 0.9, 0.9, 1.0),
            padding=6,
        )

        btn_w = int(self._width * 0.42) - 7
        bui.buttonwidget(
            parent=self._root_widget,
            position=(24, 29),
            size=(btn_w, 43),
            label=get_lang_text('ReportPopup.cancel'),
            color=(0.6, 0.15, 0.15),
            textcolor=(1, 1, 1),
            enable_sound=True,
            on_activate_call=self._close,
        )
        bui.buttonwidget(
            parent=self._root_widget,
            position=(self._width - 24 - btn_w, 29),
            size=(btn_w, 43),
            label=get_lang_text('ReportPopup.send'),
            color=(0.2, 0.5, 0.2),
            textcolor=(0.5, 1, 0.5),
            enable_sound=True,
            on_activate_call=self._send,
        )

    def _add_checkbox(self, text: str, key: str,
                      position: tuple[float, float], width: int) -> None:
        w = bui.checkboxwidget(
            parent=self._root_widget,
            position=position,
            size=(width, 32),
            maxwidth=width - 10,
            text=text,
            scale=0.72,
            value=False,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
        )
        bui.checkboxwidget(
            edit=w,
            on_value_change_call=lambda v, _k=key: self._on_category_change(_k, v),
        )

    def _on_category_change(self, key: str, value: bool) -> None:
        self._cats[key] = bool(value)

    def _send(self) -> None:
        if self._sending:
            return
        reason = (bui.textwidget(query=self._reason_field) or '').strip()
        if not reason and not any(self._cats.values()):
            bui.screenmessage(get_lang_text('ReportPopup.selectOne'),
                              color=(1.0, 0.6, 0.3))
            bui.getsound('error').play()
            return

        self._sending = True
        reported_uid = self._reported_uid
        context = self._context
        cats = dict(self._cats)

        def _run() -> None:
            payload: dict = {'reportedUid': reported_uid, 'reason': reason[:500]}
            if context:
                payload['context'] = context
            payload.update(cats)
            body, status = api('reports_create', {}, payload)

            def _apply() -> None:
                if status == 201:
                    bui.screenmessage(get_lang_text('ReportPopup.sent'),
                                      color=(0.5, 1.0, 0.5))
                    bui.getsound('cashRegister').play()
                    self._close()
                    if self._on_done:
                        self._on_done()
                    return
                self._sending = False
                error_text = body.get('error') if isinstance(
                    body, dict) else str(body)
                bui.screenmessage(f'Error ({status}): {error_text}',
                                  color=(1.0, 0.3, 0.3))
                bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _close(self) -> None:
        if not self._root_widget.exists():
            return
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
