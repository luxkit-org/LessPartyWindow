# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Optional

import babase
import bauiv1 as bui

from . import _assets
from ._constants import LUX_WEB_URL
from ._theme import _global_theme as _theme
from ._network import ensure_online_presence, log_active_accounts
from ._storage import get_lang_text


def _short_url(url: str, max_len: int = 6) -> str:
    address = url.removeprefix("https://")
    parts = address.rpartition("/")
    token = parts[2]
    if len(token) > max_len:
        return f"{parts[0]}/{token[:max_len]}"
    return address


class LoginProxyWindow(bui.Window):
    def __init__(
        self,
        mode: str,
        origin_widget: Optional[bui.Widget] = None,
    ) -> None:
        self._mode = mode
        self._complete = False
        self._cancelled = False
        self._token: Optional[str] = None
        self._ws: Optional[object] = None
        self._timer: Optional[babase.AppTimer] = None
        self._spinner: Optional[bui.Widget] = None
        self._state_text: Optional[bui.Widget] = None
        self._overlay_open = False
        self._content_widgets: list[bui.Widget] = []

        uiscale = bui.app.ui_v1.uiscale
        self._width = 600
        self._height = 550

        scale_origin = None
        if origin_widget is not None:
            scale_origin = origin_widget.get_screen_space_center()

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                transition="in_scale",
                scale_origin_stack_offset=scale_origin,
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._done,
                color=_theme.get_color('COLOR_BACKGROUND'),
                scale=(
                    1.16
                    if uiscale is babase.UIScale.SMALL
                    else 1.0 if uiscale is babase.UIScale.MEDIUM else 0.9
                ),
            ),
            prevent_main_window_auto_recreate=False,
        )

        self._spinner = bui.spinnerwidget(
            parent=self._root_widget,
            position=(self._width * 0.5 - 30, self._height * 0.5 - 6),
            size=60,
            style="bomb",
        )

        self._state_text = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height * 0.5 - 37),
            h_align="center",
            v_align="center",
            size=(0, 0),
            scale=1.3,
            maxwidth=int(0.85 * self._width),
            text=get_lang_text('Login.connecting'),
            color=(1, 1, 1),
        )

        self._cancel_button = bui.buttonwidget(
            parent=self._root_widget,
            position=(30, self._height - 65),
            size=(130, 50),
            scale=0.8,
            label=get_lang_text('Replay.cancel'),
            on_activate_call=self._done,
            autoselect=True,
        )
        bui.containerwidget(
            edit=self._root_widget, cancel_button=self._cancel_button
        )

        threading.Thread(target=self._init_proxy, daemon=True).start()

    def _init_proxy(self) -> None:
        from ._api import Cloud, get_device_uuid

        try:
            ws = Cloud()
            ws.connect(timeout=10.0)
            self._ws = ws

            request = {
                "t": 10,
                "m": {
                    "mode": "login" if self._mode == "login" else "register",
                    "device_uuid": get_device_uuid(),
                    "device_name": "LessPartyWindow",
                },
            }
            ws.send_json(request)

            response = ws.recv_json()
            if response is None:
                raise ConnectionError("No response from server")

            response_m = response.get("m", {})
            token = response_m.get("token")
            url = response_m.get("url")
            code = response_m.get("code")

            if not token or not url:
                raise ConnectionError(
                    f"Invalid response: {json.dumps(response)}"
                )

            self._token = token

            def _show() -> None:
                if self._complete or not self._root_widget.exists():
                    return
                self._show_ui(url, code or "----")

            babase.pushcall(_show, from_other_thread=True)

        except Exception as _exc:
            _err_msg = str(_exc)

            def _error() -> None:
                if self._complete or not self._root_widget.exists():
                    return
                self._show_error(_err_msg)

            babase.pushcall(_error, from_other_thread=True)

    def _show_error(self, msg: str) -> None:
        if self._spinner is not None and self._spinner.exists():
            self._spinner.delete()
        for widget in self._content_widgets:
            if widget.exists():
                widget.delete()
        self._content_widgets.clear()
        if self._state_text is not None and self._state_text.exists():
            self._state_text.delete()
            self._state_text = None
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height * 0.5),
            size=(0, 0),
            h_align="center",
            v_align="center",
            text=get_lang_text('Login.connectionFailed').format(msg=msg),
            color=(1, 0.3, 0.3),
            scale=1.0,
            maxwidth=int(self._width * 0.9),
        )

    def _show_ui(self, proxy_url: str, code: str) -> None:
        if self._spinner is not None and self._spinner.exists():
            self._spinner.delete()

        address_pretty = _short_url(proxy_url)

        mode_label = (
            get_lang_text('Login.proxySignIn')
            if self._mode == "login"
            else get_lang_text('Login.proxyCreate')
        )
        title_widget = bui.textwidget(
            edit=self._state_text,
            text=mode_label,
            color=bui.app.ui_v1.title_color,
            scale=1.0,
            position=(self._width * 0.5, self._height - 95),
            maxwidth=int(self._width * 0.9),
        )
        self._content_widgets.append(title_widget)

        code_widget = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 125),
            size=(0, 0),
            h_align="center",
            v_align="center",
            text=get_lang_text('Login.confirmCode').format(code=code),
            color=(1.0, 0.8, 0.3),
            scale=0.8,
            maxwidth=int(self._width * 0.9),
        )
        self._content_widgets.append(code_widget)

        btn_w = 450
        if bui.is_browser_likely_available():
            self._link_button = bui.buttonwidget(
                parent=self._root_widget,
                position=(
                    (self._width * 0.5 - btn_w * 0.5),
                    self._height - 207,
                ),
                autoselect=True,
                size=(btn_w, 60),
                label=address_pretty,
                color=(0.55, 0.5, 0.6),
                textcolor=(0.75, 0.7, 0.8),
                on_activate_call=bui.CallStrict(
                    self._open_browser, proxy_url
                ),
            )
            self._content_widgets.append(self._link_button)
        else:
            link_text = bui.textwidget(
                parent=self._root_widget,
                position=(self._width * 0.5 - 200, self._height - 202),
                size=(btn_w - 50, 50),
                text=address_pretty,
                flatness=1.0,
                maxwidth=self._width,
                scale=0.75,
                h_align="center",
                v_align="center",
                selectable=True,
                on_activate_call=bui.CallStrict(self._copy_link, proxy_url),
            )
            self._content_widgets.append(link_text)

        qr_size = 180
        try:
            qr_tex = bui.get_qrcode_texture(proxy_url)
            if qr_tex is not None:
                qr_widget = bui.imagewidget(
                    parent=self._root_widget,
                    position=(
                        self._width * 0.5 - qr_size * 0.5,
                        self._height * 0.36 - qr_size * 0.5 + 10,
                    ),
                    size=(qr_size, qr_size),
                    texture=qr_tex,
                )
                self._content_widgets.append(qr_widget)
        except Exception:
            pass

        self._poll()

    def _poll(self) -> None:
        if self._complete or self._token is None:
            return
        threading.Thread(target=self._poll_in_bg, daemon=True).start()

    def _poll_in_bg(self) -> None:
        from ._api import get_device_uuid

        if self._complete or self._token is None:
            return

        time.sleep(2.0)
        if self._complete:
            return

        ws = self._ws
        if ws is None:
            return

        try:
            request = {
                "t": 11,
                "m": {
                    "token": self._token,
                    "device_uuid": get_device_uuid(),
                },
            }
            ws.send_json(request)
            response = ws.recv_json()
        except Exception:
            def _retry() -> None:
                if self._complete:
                    return
                threading.Thread(target=self._poll_in_bg, daemon=True).start()
            babase.pushcall(_retry, from_other_thread=True)
            return

        def _apply() -> None:
            if self._complete or not self._root_widget.exists():
                return

            if response is None:
                threading.Thread(target=self._poll_in_bg, daemon=True).start()
                return

            response_m = response.get("m", {})
            state = response_m.get("state", "error")

            if state == "waiting":
                threading.Thread(
                    target=self._poll_in_bg, daemon=True
                ).start()
                return

            if state == "success":
                secret = response_m.get("session_secret", "")
                access_token = response_m.get("access_token", "")
                session_id = response_m.get("session_id", "")
                if secret:
                    from ._network import (
                        save_session,
                        ensure_online_presence,
                        log_active_accounts,
                    )

                    user = {
                        "id": response_m.get("user_uid"),
                        "uid": response_m.get("user_uid"),
                        "name": response_m.get("user_name") or response_m.get("user_nickname") or "",
                        "nickname": response_m.get("user_nickname") or "",
                        "role": response_m.get("user_role") or "USER",
                    }
                    save_session(
                        {
                            "sessionSecret": secret,
                            "sessionId": session_id,
                            "user": user,
                            "accessToken": access_token,
                        }
                    )
                    self._complete = True
                    threading.Thread(target=ensure_online_presence, daemon=True).start()
                    log_active_accounts()
                    babase.apptimer(0.3, babase.WeakCallStrict(self._done))
                    babase.apptimer(0.35, self._close_other_windows)
                    return

                self._show_error(get_lang_text('Login.sessionExpired'))
                return

            if state == "expired":
                self._show_error(get_lang_text('Login.sessionExpired'))
                return

            if state == "cancelled":
                self._show_error(get_lang_text('Login.sessionCancelled'))
                return

            self._show_error(f"Unexpected state: {state}")

        babase.pushcall(_apply, from_other_thread=True)

    def _open_browser(self, url: str) -> None:
        if bui.overlay_web_browser_is_supported():
            bui.overlay_web_browser_open_url(url)
            self._overlay_open = True
        else:
            bui.open_url(url)

    def _copy_link(self, link: str) -> None:
        if bui.clipboard_is_supported():
            bui.clipboard_set_text(link)
            bui.screenmessage("Copied!", color=(0, 1, 0))

    def _done(self) -> None:
        if not self._root_widget or self._root_widget.transitioning_out:
            return
        if self._timer is not None:
            self._timer = None
        if self._overlay_open:
            bui.overlay_web_browser_close()
            self._overlay_open = False

        token = self._token
        ws = self._ws
        if token and ws is not None and not self._complete and not self._cancelled:
            self._cancelled = True
            try:
                ws.send_json({
                    "t": 12,
                    "m": {"token": token},
                })
            except Exception:
                pass

        self._ws = None
        if ws is not None:
            ws.close()
        bui.containerwidget(edit=self._root_widget, transition="out_scale")

    @staticmethod
    def _close_other_windows() -> None:
        from ._network import get_active_party_window, close_dm_window
        from ._dm import DMWindow

        pw = get_active_party_window()
        if pw is not None:
            try:
                pw.close()
            except Exception:
                pass
        close_dm_window()
        babase.apptimer(1.5, DMWindow)
        close_dm_window()


def _open_sign_in() -> None:
    LoginProxyWindow(mode="login")


def _open_create_account() -> None:
    LoginProxyWindow(mode="register", origin_widget=None)


def _open_terms() -> None:
    bui.open_url(f'{LUX_WEB_URL}/terms-of-use')


def _open_privacy() -> None:
    bui.open_url(f'{LUX_WEB_URL}/privacy-policy')


def _open_status() -> None:
    bui.open_url('https://status.luxkit.net/')


def _build_legal_links(parent: bui.Widget, cx: float, y: float) -> None:
    scale = 0.7
    box_h = 26.0
    gap = 6.0
    pad = 14.0
    terms = get_lang_text('Login.terms')
    privacy = get_lang_text('Login.privacy')
    bullet = '•'
    terms_w = bui.get_string_width(terms, suppress_warning=True) * scale
    privacy_w = bui.get_string_width(privacy, suppress_warning=True) * scale
    bullet_w = bui.get_string_width(bullet, suppress_warning=True) * scale
    terms_box = terms_w + pad * 2
    bullet_box = bullet_w + pad
    privacy_box = privacy_w + pad * 2
    total = terms_box + gap + bullet_box + gap + privacy_box
    start_x = cx - total * 0.5 + 7.0

    def _draw(box_x: float, box_w: float, text: str, on_click=None) -> None:
        color = (
            _theme.get_color('COLOR_SECONDARY')
            if on_click is not None
            else _theme.get_color('COLOR_TERTIARY')
        )
        kwargs: dict[str, Any] = {}
        if on_click is not None:
            kwargs = {
                'selectable': True,
                'click_activate': True,
                'glow_type': 'uniform',
                'on_activate_call': on_click,
            }
        bui.textwidget(
            parent=parent,
            position=(box_x, y),
            size=(box_w, box_h),
            h_align='center',
            v_align='center',
            text=text,
            color=color,
            scale=scale,
            maxwidth=int(box_w),
            **kwargs,
        )

    _draw(start_x, terms_box, terms, _open_terms)
    _draw(
        start_x + terms_box + gap, bullet_box, bullet,
    )
    _draw(
        start_x + terms_box + gap + bullet_box + gap,
        privacy_box,
        privacy,
        _open_privacy,
    )


def _build_status_link(
    parent: bui.Widget, cx: float, y: float
) -> list[bui.Widget]:
    scale = 0.75
    pad = 14.0
    box_h = 20.0
    text = get_lang_text('Login.status')
    text_w = bui.get_string_width(text, suppress_warning=True) * scale
    box_w = text_w + pad * 2
    text_widget = bui.textwidget(
        parent=parent,
        position=(cx - box_w * 0.5, y),
        size=(box_w, box_h),
        h_align='center',
        v_align='center',
        text=text,
        color=_theme.get_color('COLOR_ACCENT'),
        scale=scale,
        maxwidth=int(box_w),
        selectable=True,
        click_activate=True,
        glow_type='uniform',
        on_activate_call=_open_status,
    )
    divider = bui.imagewidget(
        parent=parent,
        position=(cx - text_w * 0.5, y - 6),
        size=(text_w, 1),
        texture=bui.gettexture('white'),
        color=_theme.get_color('COLOR_ACCENT'),
    )
    return [text_widget, divider]


def build_not_signed_in(
    *,
    parent: bui.Widget,
    width: float = 0,
    height: float = 0,
    show_sign_in: bool = True,
    on_sign_in: Callable[[], Any] | None = None,
) -> None:
    cx = width * 0.5
    img_size = 177.0
    is_small = bui.app.ui_v1.uiscale is babase.UIScale.SMALL
    small_offset = 12.0 if is_small else 0.0

    bui.imagewidget(
        parent=parent,
        position=(cx - img_size * 0.5, height - 193),
        size=(img_size, img_size),
        texture=_assets.gtt('lux_logo').get(),
    )

    bui.textwidget(
        parent=parent,
        position=(cx, height - 186),
        size=(0, 0),
        h_align='center',
        v_align='center',
        text=get_lang_text('Login.signInSubtitle'),
        color=_theme.get_color('COLOR_SECONDARY'),
        scale=0.85,
        maxwidth=int(width * 0.7),
    )

    if show_sign_in:
        btn_scale = 0.85 if is_small else 1.0
        sign_w = 350 * btn_scale
        sign_h = 60 * btn_scale
        btn = bui.buttonwidget(
            parent=parent,
            position=(cx - sign_w * 0.5, height - 245 - sign_h * 0.5),
            size=(sign_w, sign_h),
            label='',
            on_activate_call=on_sign_in if on_sign_in is not None else _open_sign_in,
            autoselect=True,
        )
        bui.textwidget(
            parent=parent,
            draw_controller=btn,
            h_align='center',
            v_align='center',
            size=(0, 0),
            position=(cx, height - 245),
            text=get_lang_text('Login.signInWithLux'),
            maxwidth=280,
            scale=1.5 * btn_scale,
            color=(0.75, 1.0, 0.7),
        )

        acc_w = 300 * btn_scale
        acc_h = 60 * btn_scale
        bui.buttonwidget(
            parent=parent,
            position=(cx - acc_w * 0.5, height - 317 - acc_h * 0.5 + small_offset),
            size=(acc_w, acc_h),
            label=get_lang_text('Login.createAccountLabel'),
            color=(0.55, 0.5, 0.6),
            textcolor=(0.75, 0.7, 0.8),
            on_activate_call=_open_create_account,
            autoselect=True,
        )

    _build_legal_links(
        parent=parent, cx=cx, y=height - 387 + small_offset
    )
    status_offset = small_offset + 5.0 if is_small else 0.0
    _build_status_link(
        parent=parent, cx=cx, y=height - 421 + status_offset
    )
