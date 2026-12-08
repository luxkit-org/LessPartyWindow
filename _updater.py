# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import importlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

import _babase
import babase
import bauiv1 as bui

from ._constants import CFG_NAME_SHOW_CHANGELOG_ON_UPDATE, special_char
from ._storage import get_lang_text
from ._theme import _global_theme
from . import _assets

VERSION = "1.9.16"
UPDATE_JSON_URL = (
    "https://api.github.com/repos/danigomezdev/bombsquad/"
    "contents/LessPartyWindow2/LessPartyWindow.json"
)
RAW_UPDATE_JSON_URL = (
    "https://raw.githubusercontent.com/danigomezdev/bombsquad/"
    "refs/heads/main/LessPartyWindow2/LessPartyWindow.json"
)
AUTO_UPDATE_KEY = "AutoUpdate_LessPartyWindow"


def _read_auto_update() -> bool:
    try:
        cfg = bui.app.config.get(AUTO_UPDATE_KEY, None)
        if cfg is None:
            return True
        return bool(cfg.get("enabled", True))
    except Exception:
        return True


def _write_auto_update(val: bool) -> None:
    try:
        cfg = bui.app.config
        cfg[AUTO_UPDATE_KEY] = {"enabled": bool(val)}
        cfg.apply_and_commit()
    except Exception:
        pass


def _read_show_changelog() -> bool:
    try:
        return bool(bui.app.config.get(CFG_NAME_SHOW_CHANGELOG_ON_UPDATE, True))
    except Exception:
        return True


def _write_show_changelog(val: bool) -> None:
    try:
        cfg = bui.app.config
        cfg[CFG_NAME_SHOW_CHANGELOG_ON_UPDATE] = bool(val)
        cfg.apply_and_commit()
    except Exception:
        pass


def _reload_party_modules() -> bool:
    try:
        # Reload the LessPartyWindow plugin module so the newly downloaded
        # I could fix the monitor errors to get rid of the "restart the game"
        # message in the future
        less_module = sys.modules.get("LessPartyWindow")
        if less_module is not None:
            try:
                importlib.reload(less_module)
            except Exception:
                pass

        party_dir = os.path.join(
            _env["python_directory_user"], "LessPartyWindow", "party"
        )
        if not os.path.isdir(party_dir):
            return False

        less_party_window_dir = os.path.dirname(party_dir)
        if less_party_window_dir in sys.path:
            sys.path.remove(less_party_window_dir)
        sys.path.insert(0, less_party_window_dir)

        for module_name in list(sys.modules.keys()):
            if module_name == "party" or module_name.startswith("party."):
                try:
                    del sys.modules[module_name]
                except Exception:
                    pass

        __import__("party._updater")
        __import__("party._changelog")
        return True
    except Exception:
        return False


def _get_update_announcement(auto: bool = True) -> str:
    main_key = "Updater.autoUpdated" if auto else "Updater.updated"
    fallback_key = "Updater.autoUpdatedFallback" if auto else "Updater.updatedFallback"
    try:
        _updater_module = sys.modules.get("party._updater")
        version = getattr(_updater_module, "VERSION", VERSION)
        _cl = sys.modules.get("party._changelog")
        if _cl is not None:
            for entry in _cl.CHANGELOG:
                if entry.get("version") == version:
                    title = _cl.get_lang_text(entry["title_key"])
                    date = entry.get("date", "")
                    return get_lang_text(main_key).format(
                        version=version, date=date, title=title
                    )
        return get_lang_text(fallback_key).format(version=version)
    except Exception:
        return get_lang_text(fallback_key).format(version=VERSION)


def _get_fresh_update_announcement(auto: bool = True) -> str:
    try:
        updater_module = sys.modules.get("party._updater")
        if updater_module is not None and hasattr(
            updater_module, "_get_update_announcement"
        ):
            return updater_module._get_update_announcement(auto=auto)
    except Exception:
        pass
    return _get_update_announcement(auto=auto)


def _github_raw_to_api_url(url: str) -> str | None:
    prefix = "https://github.com/"
    if not url.startswith(prefix):
        return None
    parts = url[len(prefix):].split("/")
    if len(parts) < 5 or parts[2] != "raw":
        return None
    user = parts[0]
    repo = parts[1]
    ref = parts[3]
    path = "/".join(parts[4:])
    return f"https://api.github.com/repos/{user}/{repo}/contents/{path}?ref={ref}"


def _fetch_url_no_cache(url: str, timeout: float = 60.0) -> bytes:
    """Fetch a URL busting caches"""
    sep = "&" if "?" in url else "?"
    cache_bust_url = f"{url}{sep}t={int(time.time() * 1000)}"
    req = urllib.request.Request(
        cache_bust_url,
        headers={
            **HEADERS,
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_mod_blocking(info: dict) -> tuple:

    url = info.get("url_raw_mod", "")
    if not url:
        return False, get_lang_text('Updater.noDownloadUrl')
    try:
        api_url = _github_raw_to_api_url(url)
        if api_url is not None:
            sep = "&" if "?" in api_url else "?"
            cache_bust_url = f"{api_url}{sep}t={int(time.time() * 1000)}"
            req = urllib.request.Request(
                cache_bust_url,
                headers={
                    **HEADERS,
                    "Accept": "application/vnd.github.raw+json",
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Pragma": "no-cache",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    content = resp.read()
            except urllib.error.HTTPError as e:
                # Fallback to raw URL on rate limit or any API failure
                if e.code in (403, 429):
                    content = _fetch_url_no_cache(url)
                else:
                    raise
        else:
            content = _fetch_url_no_cache(url)
        mod_path = os.path.join(
            _env["python_directory_user"],
            "LessPartyWindow.py",
        )
        with open(mod_path, "wb") as f:
            f.write(content)
        return True, get_lang_text('Updater.updatedRestart')
    except Exception as e:
        return False, get_lang_text('Updater.downloadError').format(error=e)

_env = _babase.env()
HEADERS = {"User-Agent": _env["legacy_user_agent_string"]}


def _fetch_json() -> dict:
    cache_bust_url = f"{UPDATE_JSON_URL}?ref=main&t={int(time.time() * 1000)}"
    req = urllib.request.Request(
        cache_bust_url,
        headers={
            **HEADERS,
            "Accept": "application/vnd.github.raw+json",
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        fallback_url = f"{RAW_UPDATE_JSON_URL}?t={int(time.time() * 1000)}"
        req2 = urllib.request.Request(fallback_url, headers=HEADERS)
        with urllib.request.urlopen(req2, timeout=15) as resp2:
            return json.loads(resp2.read().decode("utf-8"))


def check_version_blocking() -> dict:
    try:
        data = _fetch_json()
        remote_version = data.get("metadata", {}).get("version", "")
        raw_url = data.get("metadata", {}).get("url_raw_mod", "")
        return {
            "update_available": remote_version != VERSION,
            "current_version": VERSION,
            "remote_version": remote_version,
            "url_raw_mod": raw_url,
        }
    except Exception:
        return {
            "update_available": False,
            "current_version": VERSION,
            "remote_version": None,
            "url_raw_mod": "",
        }


class UpdateWindow(bui.Window):
    def __init__(self, start_check: bool = True) -> None:
        width, height = 495, 180
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.8 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )
        bg = _global_theme.get_color("COLOR_BACKGROUND")
        btn_color = _global_theme.get_color("COLOR_BUTTON")
        text_color = _global_theme.get_color("COLOR_PRIMARY")

        lpm_installed = os.path.exists(os.path.join(_env["python_directory_user"], "LessPluginManager.py"))

        super().__init__(
            root_widget=bui.containerwidget(
                parent=bui.get_special_widget("overlay_stack"),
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
        self._updating = False

        bui.textwidget(
            parent=self._root_widget,
            position=(width / 2, height - 26),
            size=(0, 0),
            text=get_lang_text('Updater.title'),
            scale=0.85,
            color=text_color,
            h_align="center",
            v_align="center",
            maxwidth=width - (130 if not lpm_installed else 40),
        )
        bui.buttonwidget(
            parent=self._root_widget,
            position=(27, height - 42),
            size=(36, 36),
            label=special_char(babase.SpecialChar.BACK),
            button_type="backSmall",
            color=btn_color,
            textcolor=text_color,
            on_activate_call=self.close,
        )

        self._version_text = bui.textwidget(
            parent=self._root_widget,
            position=(width / 2, height - 70),
            size=(0, 0),
            text=get_lang_text('Updater.currentVersion').format(version=VERSION),
            scale=0.72,
            color=text_color,
            h_align="center",
            v_align="center",
            maxwidth=width - 40,
        )
        self._status_text = bui.textwidget(
            parent=self._root_widget,
            position=(width / 2, height - 100),
            size=(0, 0),
text=get_lang_text('Updater.checking'),
            scale=0.65,
            color=(0.5, 0.5, 0.5),
            h_align="center",
            v_align="center",
            maxwidth=width - 40,
        )

        self._action_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(width / 2 - 50, 30),
            size=(100, 34),
            label=get_lang_text('Updater.checkButton'),
            color=btn_color,
            textcolor=text_color,
            on_activate_call=self._start_check,
        )

        self._auto_update = _read_auto_update()
        self._auto_cb = bui.checkboxwidget(
            parent=self._root_widget,
            position=(15, 10),
            size=(200, 30),
            text=get_lang_text('Updater.autoUpdate'),
            value=self._auto_update,
            scale=0.6,
            maxwidth=180,
            color=text_color,
            on_value_change_call=self._set_auto,
        )

        if not lpm_installed:
            bui.buttonwidget(
                parent=self._root_widget,
                position=(width - 161, height - 38),
                size=(140, 30),
                label=get_lang_text('Updater.lessPluginManager'),
                color=(0.55, 0.35, 0.75),
                textcolor=(0.9, 0.85, 1.0),
                on_activate_call=self._show_lpm,
            )

        if start_check:
            self._start_check()

    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def _start_check(self) -> None:
        if self._updating:
            return
        bui.textwidget(edit=self._status_text, text=get_lang_text('Updater.checking'), color=(0.5, 0.5, 0.5))
        bui.buttonwidget(edit=self._action_btn, label="...", color=(0.4, 0.4, 0.4))
        threading.Thread(target=self._run_check, daemon=True).start()

    def _set_auto(self, val: bool) -> None:
        self._auto_update = bool(val)
        _write_auto_update(val)

    def _run_check(self) -> None:
        info = check_version_blocking()
        remote = info.get("remote_version")
        if info.get("update_available") and remote:
            self._set_update_available(info)
        elif remote:
            self._set_up_to_date()
        else:
            self._set_error()

    def _set_update_available(self, info: dict) -> None:
        self._info = info
        babase.pushcall(self._show_update_ui, from_other_thread=True)

    def _show_update_ui(self) -> None:
        rv = self._info.get("remote_version", "?")
        bui.textwidget(edit=self._status_text, text=get_lang_text('Updater.latestVersion').format(version=rv), color=(0.3, 0.9, 0.3))
        bui.buttonwidget(
            edit=self._action_btn,
            label=get_lang_text('Updater.updateButton'),
            color=(0.2, 0.6, 0.2),
            textcolor=(1, 1, 1),
            on_activate_call=self._do_update,
        )

    def _set_up_to_date(self) -> None:
        babase.pushcall(self._show_uptodate_ui, from_other_thread=True)

    def _show_uptodate_ui(self) -> None:
        bui.textwidget(edit=self._status_text, text=get_lang_text('Updater.upToDate'), color=(0.3, 0.9, 0.3))
        bui.buttonwidget(edit=self._action_btn, label=get_lang_text('Updater.okButton'), color=(0.2, 0.6, 0.2), textcolor=(1, 1, 1))

    def _set_error(self) -> None:
        babase.pushcall(self._show_error_ui, from_other_thread=True)

    def _show_error_ui(self) -> None:
        bui.textwidget(edit=self._status_text, text=get_lang_text('Updater.checkError'), color=(1, 0.5, 0.5))
        bui.buttonwidget(edit=self._action_btn, label=get_lang_text('Updater.retryButton'), color=_global_theme.get_color("COLOR_BUTTON"), textcolor=(1, 1, 1))

    def _do_update(self) -> None:
        if self._updating:
            return
        self._updating = True
        bui.textwidget(edit=self._status_text, text=get_lang_text('Updater.downloading'), color=(0.5, 0.5, 1))
        bui.buttonwidget(edit=self._action_btn, label="...", color=(0.4, 0.4, 0.4))
        show_update_dynamic_island(self._info.get('remote_version', '?'))
        threading.Thread(
            target=self._run_download, args=(self._info, False), daemon=True
        ).start()

    def _run_download(self, info: dict, is_auto: bool = True) -> None:
        ok, msg = download_mod_blocking(info)
        babase.pushcall(
            lambda: self._show_auto_update_result(info, ok, msg, is_auto),
            from_other_thread=True,
        )

    def _show_auto_update_result(
        self, info: dict, ok: bool, msg: str, is_auto: bool = True
    ) -> None:
        if not ok:
            _safe_update_text(self._status_text, msg, (1, 0.5, 0.5))
            return
        _safe_update_text(self._status_text, msg, (0, 1, 0))
        try:
            remote_version = info.get('remote_version', '')
            if remote_version:
                cfg = bui.app.config
                au_cfg = cfg.setdefault(AUTO_UPDATE_KEY, {})
                au_cfg['last_downloaded_version'] = remote_version
                cfg.apply_and_commit()
        except Exception:
            pass
        _reload_party_modules()
        babase.screenmessage(
            _get_fresh_update_announcement(auto=is_auto),
            color=(0.3, 0.9, 0.3),
        )
        try:
            from ._bauiv1x import Notification

            virt = bui.get_virtual_screen_size()
            size = (360, 150)
            margin = 40
            sx = (virt[0] - size[0]) / 2 - margin
            sy = -(virt[1] - size[1]) / 2 + margin
            Notification(
                parent=bui.get_special_widget('overlay_stack'),
                title=get_lang_text('Notification.updatedTitle'),
                text=get_lang_text('Updater.restartRequired'),
                duration=5.2,
                action_label=get_lang_text('Notification.dismiss'),
                action_callback=None,
                secondary_label=None,
                secondary_callback=None,
                color=(0.94, 0.94, 0.94),
                stack_offset=(sx, sy),
            )
            import random
            finish_sounds = ['update_1', 'update_2', 'update_3', 'mod_update_success']
            fallback_sounds = [
                'achievement', 'nice', 'ding', 'dingSmall',
                'cashRegister', 'cashRegister2', 'assassinFall',
            ]
            _assets.play(random.choice(finish_sounds), random.choice(fallback_sounds))
        except Exception:
            pass
        if _read_show_changelog():
            try:
                from ._changelog import ChangelogWindow
                ChangelogWindow()
            except Exception:
                pass

    def _show_status(self, text: str, color: tuple) -> None:
        babase.pushcall(
            lambda: _safe_update_text(self._status_text, text, color),
            from_other_thread=True,
        )

    def _show_lpm(self) -> None:
        width, height = 360, 180
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.8 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )
        self._lpm_window = bui.containerwidget(
            parent=bui.get_special_widget("overlay_stack"),
            size=(width, height),
            scale=scale,
            color=(0.25, 0.2, 0.35),
            stack_offset=(0, 0),
            on_outside_click_call=self._close_lpm,
        )
        bui.textwidget(
            parent=self._lpm_window,
            position=(width / 2, height - 35),
            size=(0, 0),
            text=get_lang_text('Updater.lessPluginManager'),
            scale=0.85,
            color=(0.9, 0.85, 1.0),
            h_align="center",
            v_align="center",
            maxwidth=width - 40,
        )
        bui.textwidget(
            parent=self._lpm_window,
            position=(width / 2, height - 85),
            size=(0, 0),
            text=get_lang_text('Updater.lpmDescription'),
            scale=0.65,
            color=(0.8, 0.75, 0.9),
            h_align="center",
            v_align="center",
            maxwidth=width - 40,
        )
        bui.buttonwidget(
            parent=self._lpm_window,
            position=(width / 2 - 60, 30),
            size=(120, 34),
            label=get_lang_text('Updater.lpmDownload'),
            color=(0.55, 0.35, 0.75),
            textcolor=(0.9, 0.85, 1.0),
            on_activate_call=self._download_lpm,
        )
        bui.buttonwidget(
            parent=self._lpm_window,
            position=(27, height - 42),
            size=(36, 36),
            label=special_char(babase.SpecialChar.BACK),
            button_type="backSmall",
            color=(0.45, 0.3, 0.6),
            textcolor=(0.9, 0.85, 1.0),
            on_activate_call=self._close_lpm,
        )

    def _close_lpm(self) -> None:
        if hasattr(self, "_lpm_window") and self._lpm_window and self._lpm_window.exists():
            self._lpm_window.delete()

    def _download_lpm(self) -> None:
        bui.containerwidget(edit=self._lpm_window, color=(0.2, 0.15, 0.3))
        threading.Thread(target=self._dl_lpm_thread, daemon=True).start()

    def _dl_lpm_thread(self) -> None:
        ok = False
        try:
            lpm_url = (
                "https://github.com/danigomezdev/bombsquad/raw/main/"
                "LessPluginManager/LessPluginManager.py"
            )
            api_url = _github_raw_to_api_url(lpm_url)
            if api_url is not None:
                sep = "&" if "?" in api_url else "?"
                cache_bust_url = f"{api_url}{sep}t={int(time.time() * 1000)}"
                req = urllib.request.Request(
                    cache_bust_url,
                    headers={
                        **HEADERS,
                        "Accept": "application/vnd.github.raw+json",
                        "Cache-Control": "no-cache, no-store, must-revalidate",
                        "Pragma": "no-cache",
                    },
                )
                try:
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        content = resp.read()
                except urllib.error.HTTPError as e:
                    if e.code in (403, 429):
                        content = _fetch_url_no_cache(lpm_url)
                    else:
                        raise
            else:
                content = _fetch_url_no_cache(lpm_url)
            mod_path = os.path.join(
                _env["python_directory_user"],
                "LessPluginManager.py",
            )
            with open(mod_path, "wb") as f:
                f.write(content)
            ok = True
        except Exception:
            pass
        babase.pushcall(lambda success=ok: self._lpm_done(success), from_other_thread=True)

    def _lpm_done(self, ok: bool) -> None:
        if hasattr(self, "_lpm_window") and self._lpm_window and self._lpm_window.exists():
            self._lpm_window.delete()
        if ok:
            babase.screenmessage(
                get_lang_text('Updater.lpmInstalled'),
                color=(0.3, 0.9, 0.3),
            )
            try:
                bui.getsound('cashRegister').play()
            except Exception:
                pass
        else:
            babase.screenmessage(
                get_lang_text('Updater.downloadError').format(error='LessPluginManager'),
                color=(1, 0.3, 0.3),
            )
            try:
                bui.getsound('error').play()
            except Exception:
                pass


def _safe_update_text(widget: bui.Widget, text: str, color: tuple) -> None:
    if widget and widget.exists():
        bui.textwidget(edit=widget, text=text, color=color)


def show_update_dynamic_island(version: str) -> None:
    try:
        import random
        from ._bauiv1x import DynamicIsland

        bui.getsound('revUp').play()

        title = get_lang_text('Notification.updatingTitle')
        subtitle = get_lang_text('Notification.updatingSubtitle').format(
            version=version
        )
        virt = bui.get_virtual_screen_size()
        margin = 50
        sy = (virt[1] - 36.0) / 2.0 - margin - 15.0
        # The preview should expand based on the text and characters
        # currently, it works well for Spanish, bauiv1x FIXME...
        DynamicIsland(
            parent=bui.get_special_widget('overlay_stack'),
            title=title,
            subtitle=subtitle,
            action_label=get_lang_text('Notification.dismiss'),
            duration=3.2,
            color=(0.05, 0.05, 0.05),
            accent_color=(0.0, 0.78, 0.35),
            on_action_call=None,
            stack_offset=(0, sy),
        )
    except Exception:
        pass