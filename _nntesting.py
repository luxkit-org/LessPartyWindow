# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import time
import weakref
from threading import Thread
from typing import Any, Callable

import bauiv1 as bui

from . import _api
from ._network import api, is_logged_in
from ._storage import get_lang_text
from ._theme import _theme
from ._misc import back_button

PING_ATTEMPTS = 2
SKIP_COLOR = (1.0, 0.5, 0.0)


class NetTestingWindow(bui.Window):

    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 1200 if uiscale is bui.UIScale.SMALL else 820
        self._height = (
            800
            if uiscale is bui.UIScale.SMALL
            else 550 if uiscale is bui.UIScale.MEDIUM else 650
        )

        self._printed_lines: list[str] = []
        assert bui.app.classic is not None

        # Do some fancy math to fill all available screen area up to the
        # size of our backing container. This lets us fit to the exact
        # screen shape at small ui scale.
        screensize = bui.get_virtual_screen_size()
        scale = (
            1.75
            if uiscale is bui.UIScale.SMALL
            else 1.0 if uiscale is bui.UIScale.MEDIUM else 0.75
        )

        # Calc screen size in our local container space and clamp to a
        # bit smaller than our container size.
        target_width = min(self._width - 90, screensize[0] / scale)
        target_height = min(self._height - 90, screensize[1] / scale)

        # To get top/left coords, go to the center of our window and
        # offset by half the width/height of our target area.
        yoffs = 0.5 * self._height + 0.5 * target_height + 30.0

        scroll_width = target_width
        scroll_height = target_height - 52
        scroll_bottom = yoffs - 82 - scroll_height

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=scale,
            ),
        )

        self._back_btn = back_button(
            parent=self._root_widget,
            position=(46, yoffs - 77),
            size=(50, 50),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=self._back_btn)

        xextra = -80 if uiscale is bui.UIScale.SMALL else 0
        self._copy_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(
                self._width * 0.5 + scroll_width * 0.5 - 110 + 6 + xextra,
                yoffs - 77,
            ),
            size=(100, 60),
            scale=0.8,
            autoselect=True,
            label=bui.Lstr(resource='copyText'),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._copy,
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, yoffs - 55),
            size=(0, 0),
            text=get_lang_text('Settings.networkTest'),
            color=_theme.get_color('COLOR_TERTIARY'),
            h_align='center',
            v_align='center',
            maxwidth=250,
        )

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            size=(scroll_width, scroll_height),
            position=(self._width * 0.5 - scroll_width * 0.5, scroll_bottom),
            capture_arrows=True,
            autoselect=True,
            border_opacity=0.4,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._rows = bui.columnwidget(
            parent=self._scroll,
            selection_loops_to_parent=True,
        )

        # Now kick off the tests.
        # Pass a weak-ref to this window so we don't keep it alive
        # if we back out before it completes. Also set is as daemon
        # so it doesn't keep the app running if the user is trying to quit.
        Thread(
            target=bui.CallStrict(_run_diagnostics, weakref.ref(self)),
            daemon=True,
        ).start()

    def print(self, text: str, color: tuple[float, float, float]) -> None:
        """Print text to our console thingie."""
        for line in text.splitlines():
            txt = bui.textwidget(
                parent=self._rows,
                color=color,
                text=line,
                scale=0.75,
                flatness=1.0,
                shadow=0.0,
                size=(0, 20),
            )
            bui.containerwidget(edit=self._rows, visible_child=txt)
            self._printed_lines.append(line)

    def _copy(self) -> None:
        if not bui.clipboard_is_supported():
            bui.screenmessage(
                'Clipboard not supported on this platform.', color=(1, 0, 0)
            )
            return
        bui.clipboard_set_text('\n'.join(self._printed_lines))
        bui.screenmessage(
            get_lang_text('NetTesting.linesCopied').format(
                n=len(self._printed_lines)
            )
        )

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


def _run_diagnostics(weakwin: weakref.ref[NetTestingWindow]) -> None:

    from efro.error import CleanError
    from efro.util import strip_exception_tracebacks, utc_now

    have_error = [False]
    started = time.monotonic()

    # We're running in a background thread but UI stuff needs to run
    # in the logic thread; give ourself a way to pass stuff to it.
    def _print(
        text: str, color: tuple[float, float, float] | None = None
    ) -> None:
        def _print_in_logic_thread() -> None:
            win = weakwin()
            if win is not None:
                win.print(text, (1.0, 1.0, 1.0) if color is None else color)

        bui.pushcall(_print_in_logic_thread, from_other_thread=True)

    def _print_test_results(call: Callable[[], Any]) -> bool:
        starttime = time.monotonic()
        try:
            call()
            duration = time.monotonic() - starttime
            _print(f'Succeeded in {duration:.3f}s.', color=(0, 1, 0))
            return True
        except Exception as exc:
            import traceback

            duration = time.monotonic() - starttime
            msg = (
                str(exc)
                if isinstance(exc, CleanError)
                else traceback.format_exc()
            )
            _print(msg, color=(1.0, 1.0, 0.3))
            _print(f'Failed in {duration:.2f}s.', color=(1, 0, 0))
            have_error[0] = True

            # We're done with the exception, so strip its tracebacks to
            # avoid reference cycles.
            strip_exception_tracebacks(exc)

            return False

    try:
        assert bui.app.classic is not None

        _print(
            get_lang_text('NetTesting.header').format(
                ua=bui.app.classic.legacy_user_agent_string,
                time=utc_now(),
            )
        )

        # Regional ping
        addr = _api._BASE_URL.rstrip('/')
        for i in range(PING_ATTEMPTS):
            _print(
                '\n'
                + get_lang_text('NetTesting.pingContact').format(
                    i=i + 1, n=PING_ATTEMPTS, addr=addr
                )
            )
            _print_test_results(_test_ping)

        logged_in = is_logged_in()

        # Lux account
        if logged_in:
            _print('\n' + get_lang_text('NetTesting.fetchAccount'))
            _print_test_results(_test_auth_me)
        else:
            _print('\n' + get_lang_text('NetTesting.skip'), color=SKIP_COLOR)

        _print('\n' + get_lang_text('NetTesting.checkHealth'))
        _print_test_results(_test_health)

        if logged_in:
            _print('\n' + get_lang_text('NetTesting.checkGlobalChat'))
            _print_test_results(_test_global_chat)
        else:
            _print('\n' + get_lang_text('NetTesting.skip'), color=SKIP_COLOR)

        _print('\n' + get_lang_text('NetTesting.checkRegion'))
        _print_test_results(lambda: _test_region(_print))

        _print('\n' + get_lang_text('NetTesting.checkServices'))
        _print_test_results(lambda: _test_services(_print))

        _print(
            '\n'
            + get_lang_text('NetTesting.totalTime').format(
                time=f'{time.monotonic() - started:.3f}s'
            )
        )

        if have_error[0]:
            _print(
                '\n' + get_lang_text('NetTesting.completeFailed'),
                color=(10, 0, 0),
            )
        else:
            _print(
                '\n' + get_lang_text('NetTesting.completeOk'),
                color=(0, 1, 0),
            )
    except Exception as exc:
        import traceback

        _print(
            f'An unexpected error occurred during testing;'
            f' please report this.\n'
            f'{traceback.format_exc()}',
            color=(1, 0, 0),
        )
        # We're done with the exception, so strip its tracebacks to
        # avoid reference cycles.
        strip_exception_tracebacks(exc)


def _test_ping() -> None:
    body, status = _api._raw_call('GET', '/ping', None, None)
    if status != 200:
        detail = body.get('error') if isinstance(body, dict) else body
        raise RuntimeError(
            f'Got unexpected response code {status} ({detail}).'
        )
    if not isinstance(body, dict) or body.get('ok') is not True:
        raise RuntimeError(f'Got unexpected response data: {body}.')


def _test_auth_me() -> None:
    body, status = api('auth_me')
    if status != 200:
        detail = body.get('error') if isinstance(body, dict) else body
        raise RuntimeError(
            f'Got unexpected response code {status} ({detail}).'
        )


def _test_health() -> None:
    body, status = api('health')
    if status != 200:
        detail = body.get('error') if isinstance(body, dict) else body
        raise RuntimeError(
            f'Got unexpected response code {status} ({detail}).'
        )


def _test_services(print_line: Callable[..., Any]) -> None:
    body, status = _api._raw_call('GET', '/health/services', None, None)
    if status not in (200, 503):
        detail = body.get('error') if isinstance(body, dict) else body
        raise RuntimeError(
            f'Got unexpected response code {status} ({detail}).'
        )
    checks = body.get('checks') if isinstance(body, dict) else None
    if not isinstance(checks, dict):
        raise RuntimeError(f'Got unexpected response data: {body}.')
    failed = False
    for name, check in checks.items():
        ok = isinstance(check, dict) and check.get('ok')
        lat = check.get('latencyMs') if isinstance(check, dict) else None
        latstr = f' ({lat}ms)' if lat is not None else ''
        if ok:
            print_line(f'{name}: OK{latstr}.', (0, 1, 0))
        else:
            detail = (
                check.get('error')
                if isinstance(check, dict)
                else 'no error reported'
            )
            print_line(f'{name}: FAILED ({detail}).', (1, 0, 0))
            failed = True
    if failed:
        raise RuntimeError('One or more Lux services are not healthy.')


def _test_global_chat() -> None:
    _api.refresh_access_token()
    body, status = api('global_chat', {'limit': '50'})
    if status != 200:
        detail = body.get('error') if isinstance(body, dict) else body
        raise RuntimeError(
            f'Got unexpected response code {status} ({detail}).'
        )
    if not isinstance(body, list):
        raise RuntimeError(f'Got unexpected response data: {body}.')


def _test_region(print_line: Callable[[str], Any]) -> None:
    body, status = api('health')
    if status != 200:
        detail = body.get('error') if isinstance(body, dict) else body
        raise RuntimeError(
            f'Got unexpected response code {status} ({detail}).'
        )
    region_id, zone = _parse_region(body)
    print_line(f'{region_id} - {zone}')


def _parse_region(body: Any) -> tuple[str, str]:
    if isinstance(body, dict) and body:
        raw_id, raw_zone = next(iter(body.items()))
    elif isinstance(body, str):
        raw_id, sep, raw_zone = body.strip().strip('{}').partition(':')
        if not sep:
            raise RuntimeError(f'Got unexpected response data: {body}.')
    else:
        raise RuntimeError(f'Got unexpected response data: {body}.')

    zone = str(raw_zone).strip()
    if zone.lower().startswith('zone.'):
        zone = zone[5:]
    zone = zone.replace('_', ' ').lower()
    region_id = str(raw_id).strip()
    if not region_id or not zone:
        raise RuntimeError(f'Got unexpected response data: {body}.')
    return region_id, zone