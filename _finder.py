# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from threading import Thread
from typing import Any, Optional

import babase
import bauiv1 as bui
from bauiv1 import screenmessage

from ._network import api
from ._storage import get_lang_text


_POLL_INTERVAL = 3.0

_BUTTON_STYLES: dict[str, tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = {
    'stop': ((0.40, 0.09, 0.09), (0.95, 0.42, 0.38), (1.0, 1.0, 1.0)),
    'start': ((0.09, 0.34, 0.15), (0.42, 0.90, 0.52), (1.0, 1.0, 1.0)),
    'reload': ((0.44, 0.36, 0.07), (1.0, 0.88, 0.38), (1.0, 1.0, 1.0)),
    'update': ((0.06, 0.34, 0.42), (0.42, 0.88, 1.0), (1.0, 1.0, 1.0)),
}

_DISABLED_FILL = (0.16, 0.16, 0.19)
_DISABLED_EDGE = (0.38, 0.38, 0.44)
_DISABLED_TEXT = (0.55, 0.55, 0.6)


class FinderPopup:
    W = 360
    H = 320

    def __init__(self) -> None:
        from ._filter import _Modal, _Card

        self._running: Optional[bool] = None
        self._pending = 0
        self._busy = False
        self._polling = False
        self._buttons: dict[str, bui.Widget] = {}
        self._button_cards: dict[str, Any] = {}
        self._card_cls = _Card

        self._modal = _Modal(
            self.W, self.H, get_lang_text('Finder.title'),
            subtitle=get_lang_text('Finder.info'),
            on_tick=self._on_tick,
        )
        self._root = self._modal.root
        self._pal = self._modal.pal

        x0 = 18.0
        cw = self.W - 2 * x0
        cur = self._modal.content_top

        def take(hh: float, gap: float = 8.0) -> float:
            nonlocal cur
            cur -= hh
            y = cur
            cur -= gap
            return y

        status_y = take(46)
        self._status_card = self._modal.card(x0, status_y, cw, 46, 10, kind='field')
        self._status_text = bui.textwidget(
            parent=self._root,
            position=(x0 + cw * 0.5, status_y + 23),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('Finder.statusLoading'),
            color=self._pal['text'],
            scale=0.7,
        )

        half = (cw - 8) * 0.5
        row1 = take(42) - 25
        self._make_button('stop', get_lang_text('Finder.stop'), x0, row1, half, 42, self._do_stop)
        self._make_button('start', get_lang_text('Finder.start'), x0 + half + 8, row1, half, 42, self._do_start)

        row2 = take(42) - 25
        self._make_button('reload', get_lang_text('Finder.reload'), x0, row2, half, 42, self._do_reload)
        self._make_button('update', get_lang_text('Finder.update'), x0 + half + 8, row2, half, 42, self._do_update)

        self._timer = babase.AppTimer(
            _POLL_INTERVAL, babase.WeakCallStrict(self._refresh), repeat=True)
        self._refresh()

    def _make_button(self, key: str, label: str, x: float, y: float,
                     w: float, h: float, callback) -> None:
        card = self._card_cls(self._root, x, y, w, h, 10)
        self._button_cards[key] = card
        self._buttons[key] = bui.buttonwidget(
            parent=self._root, position=(x, y), size=(w, h),
            texture=bui.gettexture('empty'), label=label,
            autoselect=True, on_activate_call=callback,
            textcolor=(1.0, 1.0, 1.0), text_scale=0.6)

    def _is_enabled(self, key: str) -> bool:
        if self._busy:
            return False
        if key == 'start':
            return self._running is False
        if key == 'stop':
            return self._running is True
        return self._running is not None

    def _on_tick(self, pal: dict, *args: Any) -> None:
        self._pal = pal
        for key, btn in self._buttons.items():
            if not btn.exists():
                continue
            card = self._button_cards[key]
            if self._is_enabled(key):
                fill, edge, textcolor = _BUTTON_STYLES[key]
                card.recolor(edge, fill)
                bui.buttonwidget(edit=btn, textcolor=textcolor)
            else:
                card.recolor(_DISABLED_EDGE, _DISABLED_FILL)
                bui.buttonwidget(edit=btn, textcolor=_DISABLED_TEXT)
        if self._status_text.exists():
            text, color = self._status_display(pal)
            bui.textwidget(edit=self._status_text, text=text, color=color)

    def _status_display(self, pal: dict) -> tuple[str, tuple]:
        if self._running is None:
            return get_lang_text('Finder.statusUnknown'), pal['light']
        if self._running:
            label = get_lang_text('Finder.statusRunning')
            color = (0.35, 0.9, 0.4)
        else:
            label = get_lang_text('Finder.statusStopped')
            color = (0.9, 0.45, 0.4)
        if self._pending > 0:
            label = f'{label} ({self._pending})'
        return label, color

    def _refresh(self) -> None:
        if self._polling:
            return
        self._polling = True

        def _call() -> None:
            response, status = api('ballistica_finder_command_poll')

            def _on_result() -> None:
                self._polling = False
                if status == 200 and isinstance(response, dict):
                    self._running = bool(response.get('running'))
                    actions = response.get('actions')
                    self._pending = len(actions) if isinstance(actions, list) else 0
                else:
                    self._running = None
                    self._pending = 0

            babase.pushcall(_on_result, from_other_thread=True)

        Thread(target=_call, daemon=True).start()

    def _send(self, action: str) -> None:
        if self._busy:
            return
        self._busy = True

        def _call() -> None:
            response, status = api('ballistica_finder_command', body={'action': action})

            def _on_result() -> None:
                self._busy = False
                if status == 200:
                    screenmessage(
                        get_lang_text('Finder.success'),
                        color=(0.3, 1.0, 0.3),
                    )
                else:
                    error = 'unknown'
                    if isinstance(response, dict):
                        error = response.get('error') or response.get('code') or 'unknown'
                    screenmessage(
                        f'{get_lang_text("Finder.failed")}: {error}',
                        color=(1.0, 0.3, 0.3),
                    )
                self._refresh()

            babase.pushcall(_on_result, from_other_thread=True)

        Thread(target=_call, daemon=True).start()

    def _do_start(self) -> None:
        if self._is_enabled('start'):
            self._send('start')

    def _do_stop(self) -> None:
        if self._is_enabled('stop'):
            self._send('stop')

    def _do_reload(self) -> None:
        if self._is_enabled('reload'):
            self._send('restart')

    def _do_update(self) -> None:
        if self._is_enabled('update'):
            self._send('upload')
