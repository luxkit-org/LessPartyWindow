# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import logging
import os
import random
import shutil
from datetime import datetime
from enum import Enum
from typing import Any, cast, override

import _babase
import babase
import bascenev1 as bs
import bauiv1 as bui

from ._constants import (
    special_char,
    AUTO_REPLAYS_DIRECTORY,
    CFG_NAME_AUTO_REPLAY_ENABLED,
    CFG_NAME_MAX_AUTO_REPLAYS,
    sanitize_replay_name,
)
from ._storage import lparty_config, get_lang_text
from ._theme import _global_theme
from ._misc import ThemedOverlayWindow, popup_header, list_row_text_pair, empty_list_message

_LOG = logging.getLogger(__name__)

_auto_replay_monitor_timer: Any = None
_auto_replay_monitor_connected_name: str | None = None
_auto_replay_monitor_was_connected: bool = False


def auto_replays_dir() -> str:
    try:
        os.makedirs(AUTO_REPLAYS_DIRECTORY, exist_ok=True)
    except Exception as exc:
        _LOG.exception('[autoreplays] mkdir failed: %s', exc)
    return AUTO_REPLAYS_DIRECTORY


def _entry_for(path: str) -> dict[str, Any]:
    try:
        stat = os.stat(path)
        size = stat.st_size
        modified = stat.st_mtime
    except Exception:
        size = 0
        modified = 0.0
    return {
        'name': os.path.splitext(os.path.basename(path))[0],
        'filename': os.path.basename(path),
        'path': path,
        'size_bytes': size,
        'modified_at': modified,
    }


def list_auto_replays() -> list[dict[str, Any]]:
    """Return auto-saved replay entries sorted newest first"""
    entries: list[dict[str, Any]] = []
    try:
        d = auto_replays_dir()
        for n in os.listdir(d):
            if n.lower().endswith('.brp'):
                p = os.path.join(d, n)
                if os.path.isfile(p):
                    entries.append(_entry_for(p))
    except Exception as exc:
        _LOG.exception('[autoreplays] list failed: %s', exc)
    entries.sort(key=lambda e: e.get('modified_at', 0), reverse=True)
    return entries


def _unique_dest(base: str, date_suffix: str) -> str:
    candidate = os.path.join(auto_replays_dir(), f'{base}-{date_suffix}.brp')
    if not os.path.exists(candidate):
        return candidate
    counter = 2
    while True:
        candidate = os.path.join(
            auto_replays_dir(), f'{base}-{counter:02d}-{date_suffix}.brp'
        )
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def _prune_auto_replays() -> None:
    try:
        max_count = int(lparty_config.get(CFG_NAME_MAX_AUTO_REPLAYS, 5))
    except Exception:
        max_count = 5
    try:
        d = auto_replays_dir()
        files = [
            os.path.join(d, n)
            for n in os.listdir(d)
            if n.lower().endswith('.brp') and os.path.isfile(os.path.join(d, n))
        ]
        files.sort(key=lambda p: os.path.getmtime(p))
        for old in files[: max(0, len(files) - max_count)]:
            try:
                os.remove(old)
                _LOG.debug('[autoreplays] pruned %s', old)
            except Exception as exc:
                _LOG.exception('[autoreplays] prune failed for %s: %s', old, exc)
    except Exception as exc:
        _LOG.exception('[autoreplays] prune error: %s', exc)


def _maybe_show_auto_replay_reminder() -> None:
    if not lparty_config.get(CFG_NAME_AUTO_REPLAY_ENABLED, False):
        return
    try:
        interval = int(lparty_config.get(CFG_NAME_MAX_AUTO_REPLAYS, 5))
    except Exception:
        interval = 5
    if interval < 2:
        interval = 2
    if random.randint(1, interval) != 1:
        return
    try:
        from ._notifications import _show_auto_replay_reminder
        _show_auto_replay_reminder()
    except Exception:
        pass


def save_auto_replay(server_name: str) -> str | None:
    """Copy the last replay for the given server into auto storage"""
    if not lparty_config.get(CFG_NAME_AUTO_REPLAY_ENABLED, False):
        return None
    try:
        src = os.path.join(_babase.get_replays_dir(), '__lastReplay.brp')
        if not os.path.exists(src):
            _LOG.debug('[autoreplays] no __lastReplay.brp to save')
            return None

        when = datetime.now()
        base = sanitize_replay_name(server_name) or 'Server'
        dest = _unique_dest(base, when.strftime('%d_%m_%y_%H_%M'))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src, dest)
        _prune_auto_replays()
        _maybe_show_auto_replay_reminder()
        return os.path.basename(dest)
    except Exception as exc:
        _LOG.exception('[autoreplays] save failed: %s', exc)
        try:
            babase.screenmessage(
                get_lang_text('AutoReplays.saveFailed'), color=(1.0, 0.3, 0.3)
            )
        except Exception:
            pass
        return None


def download_auto_replay(
    entry_path: str, custom_name: str | None = None
) -> str | None:
    """Copy an auto-saved replay into the game replays"""
    try:
        src = entry_path
        if not os.path.exists(src):
            return None
        if custom_name:
            base = sanitize_replay_name(custom_name) or 'Replay'
        else:
            base = os.path.splitext(os.path.basename(src))[0]
        replay_dir = _babase.get_replays_dir()
        os.makedirs(replay_dir, exist_ok=True)
        dest = os.path.join(replay_dir, f'{base}.brp')
        if os.path.exists(dest):
            counter = 2
            while os.path.exists(dest):
                dest = os.path.join(replay_dir, f'{base}-{counter:02d}.brp')
                counter += 1
        shutil.copy2(src, dest)
        return os.path.basename(dest)
    except Exception as exc:
        _LOG.exception('[autoreplays] download failed: %s', exc)
        return None


def _auto_replay_monitor_tick() -> None:
    global _auto_replay_monitor_connected_name, _auto_replay_monitor_was_connected
    try:
        import bascenev1 as bs
        info = bs.get_connection_to_host_info_2()
        connected = info is not None and bool(getattr(info, 'address', None))
        name = getattr(info, 'name', '') if info is not None else ''
        if connected and name:
            _auto_replay_monitor_connected_name = name
        elif not connected and _auto_replay_monitor_was_connected \
                and _auto_replay_monitor_connected_name:
            if lparty_config.get(CFG_NAME_AUTO_REPLAY_ENABLED, False):
                save_auto_replay(_auto_replay_monitor_connected_name)
            _auto_replay_monitor_connected_name = None
        _auto_replay_monitor_was_connected = connected
    except Exception as exc:
        _LOG.exception('[autoreplays] monitor tick failed: %s', exc)


def start_auto_replay_monitor() -> None:
    global _auto_replay_monitor_timer
    if _auto_replay_monitor_timer is not None:
        return
    try:
        _auto_replay_monitor_timer = babase.AppTimer(
            1.0, babase.CallStrict(_auto_replay_monitor_tick), repeat=True
        )
    except Exception as exc:
        _LOG.exception('[autoreplays] monitor start failed: %s', exc)


class AutoReplaysWindow(ThemedOverlayWindow):

    def close(self) -> None:
        if self._root_widget.exists():
            self._root_widget.delete()

    def __init__(self, party_window: bui.Window | None = None) -> None:
        self._party_window = party_window
        width, height = 480, 380
        uiscale = bui.app.ui_v1.uiscale
        scale = (
            1.8 if uiscale is babase.UIScale.SMALL else
            1.3 if uiscale is babase.UIScale.MEDIUM else 0.9
        )

        super().__init__(width=width, height=height, scale=scale, close_call=self.close)
        accent_color = _global_theme.get_color('COLOR_ACCENT')

        popup_header(
            root_widget=self._root_widget,
            width=width,
            height=height,
            title=get_lang_text('AutoReplays.title'),
            text_color=self._text_color,
            btn_color=self._btn_color,
            close_call=self.close,
        )

        scroll_width = width - 65
        scroll_height = height - 103
        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=((width - scroll_width) / 2, 45),
            size=(scroll_width, scroll_height),
            color=accent_color,
            capture_arrows=True,
        )
        entries = list_auto_replays()
        content_h = max(60, len(entries) * 56 + 10)
        self._container = bui.containerwidget(
            parent=scroll,
            size=(width - 71, content_h),
            background=False,
        )
        self._build_list(entries)

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        if size_bytes < 1024:
            return f'{size_bytes} B'
        if size_bytes < 1024 * 1024:
            return f'{size_bytes / 1024:.1f} KB'
        return f'{size_bytes / (1024 * 1024):.1f} MB'

    def _build_list(self, entries: list[dict[str, Any]]) -> None:
        if not entries:
            empty_list_message(
                parent=self._container,
                width=self._width,
                text=get_lang_text('AutoReplays.noReplays'),
            )
            return

        row_h = 50
        gap = 6
        total = len(entries)
        for i, entry in enumerate(entries):
            y = (total - 1 - i) * (row_h + gap) + 6
            filename = entry.get('filename', 'replay.brp')
            name = entry.get('name', filename)
            size_str = self._format_size(int(entry.get('size_bytes', 0) or 0))

            list_row_text_pair(
                parent=self._container,
                y=y,
                row_h=row_h,
                primary_text=name,
                secondary_text=size_str,
                text_color=self._text_color,
                width=self._width,
            )

            bui.buttonwidget(
                parent=self._container,
                size=(38, 38),
                position=(self._width - 228, y + 13),
                label='',
                texture=bui.gettexture('startButton'),
                color=(1, 1, 1),
                button_type='square',
                autoselect=True,
                scale=0.85,
                on_activate_call=lambda p=entry.get('path', ''): self._play(p),
            )

            bui.buttonwidget(
                parent=self._container,
                size=(110, row_h - 8),
                position=(self._width - 190, y + 12),
                label=get_lang_text('AutoReplays.download'),
                color=(0.2, 0.5, 0.2),
                textcolor=(1.0, 1.0, 1.0),
                icon=bui.gettexture('downButton'),
                iconscale=0.9,
                autoselect=True,
                scale=0.85,
                on_activate_call=lambda p=entry.get('path', ''): self._confirm_download(p),
            )

    def _confirm_download(self, entry_path: str) -> None:
        cw, ch = 300, 130
        cnt = bui.containerwidget(
            size=(cw, ch),
            color=_global_theme.get_color('COLOR_BACKGROUND'),
            transition='in_scale',
            toolbar_visibility='menu_minimal_no_back',
            parent=bui.get_special_widget('overlay_stack'),
            scale=(
                2.1 if bui.app.ui_v1.uiscale is babase.UIScale.SMALL else
                1.5 if bui.app.ui_v1.uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 35),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('AutoReplays.confirmDownload'),
            scale=0.75,
            color=self._text_color,
            maxwidth=cw - 20,
        )

        def _yes() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            self._download(entry_path)

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(16, 16), size=(120, 42),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_no,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 136, 16), size=(120, 42),
            label=get_lang_text('AutoReplays.download'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            on_activate_call=_yes,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _download(self, entry_path: str) -> None:
        result = download_auto_replay(entry_path)
        if result:
            bui.screenmessage(
                get_lang_text('AutoReplays.downloaded').format(name=result),
                color=(0.0, 1.0, 0.5),
            )
            bui.getsound('gunCocking').play()
        else:
            bui.screenmessage(
                get_lang_text('AutoReplays.downloadFailed'), color=(1.0, 0.3, 0.3)
            )
            bui.getsound('error').play()

    def _play(self, entry_path: str) -> None:
        if bui.app.classic is not None:
            bui.app.classic.save_ui_state()

        def do_it() -> None:
            try:
                bs.set_replay_speed_exponent(0)
                bui.fade_screen(True)
                bs.new_replay_session(entry_path)
            except Exception:
                _LOG.exception('[autoreplays] play failed: %s', entry_path)
                from bascenev1lib import mainmenu
                bs.new_host_session(mainmenu.MainMenuSession)

        self.close()
        if self._party_window is not None:
            self._party_window.close()
        bui.fade_screen(False, endcall=bui.CallStrict(bui.pushcall, do_it))


class WatchModified(bui.MainWindow):
    """Window for watching replays"""

    class TabID(Enum):
        """Our available tab types"""

        MY_REPLAYS = 'my_replays'
        LATEST_REPLAYS = 'latest_replays'

    def __init__(
        self,
        transition: str | None = 'in_right',
        origin_widget: bui.Widget | None = None,
    ):
        from bauiv1lib.tabs import TabRow

        bui.set_analytics_screen('Watch Window')
        self._tab_data: dict[str, Any] = {}
        self._my_replays_scroll_width: float | None = None
        self._my_replays_watch_replay_button: bui.Widget | None = None
        self._scrollwidget: bui.Widget | None = None
        self._columnwidget: bui.Widget | None = None
        self._my_replay_selected: str | None = None
        self._my_replays_rename_window: bui.Widget | None = None
        self._my_replay_rename_text: bui.Widget | None = None
        self._latest_replays_scrollwidget: bui.Widget | None = None
        self._latest_replays_container: bui.Widget | None = None
        self._latest_replays_watch_button: bui.Widget | None = None
        self._latest_replays_rename_button: bui.Widget | None = None
        self._latest_replays_download_button: bui.Widget | None = None
        self._latest_replay_selected: str | None = None
        self._r = 'watchWindow'
        uiscale = bui.app.ui_v1.uiscale
        self._width = 1440 if uiscale is bui.UIScale.SMALL else 1040
        self._height = (
            900
            if uiscale is bui.UIScale.SMALL
            else 670 if uiscale is bui.UIScale.MEDIUM else 800
        )
        self._current_tab: WatchModified.TabID | None = None
        self._auto_replays_enabled = lparty_config.get(
            CFG_NAME_AUTO_REPLAY_ENABLED, False
        )

        screensize = bui.get_virtual_screen_size()
        scale = (
            1.5
            if uiscale is bui.UIScale.SMALL
            else 0.85 if uiscale is bui.UIScale.MEDIUM else 0.65
        )
        target_width = min(self._width - 120, screensize[0] / scale)
        target_height = min(self._height - 120, screensize[1] / scale)

        self.yoffs = 0.5 * self._height + 0.5 * target_height + 30.0

        self._scroll_width = target_width
        self._scroll_height = target_height - 55
        self._scroll_y = self.yoffs - 85 - self._scroll_height

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                toolbar_visibility=(
                    'menu_minimal'
                    if uiscale is bui.UIScale.SMALL
                    else 'menu_full'
                ),
                scale=scale,
            ),
            transition=transition,
            origin_widget=origin_widget,
            refresh_on_screen_size_changes=uiscale is bui.UIScale.SMALL,
        )

        if uiscale is bui.UIScale.SMALL:
            bui.containerwidget(
                edit=self._root_widget, on_cancel_call=self.main_window_back
            )
            self._back_button = None
        else:
            self._back_button = btn = bui.buttonwidget(
                parent=self._root_widget,
                id=f'{self.main_window_id_prefix}|back',
                autoselect=True,
                position=(70, self.yoffs - 50),
                size=(60, 60),
                scale=1.1,
                label=special_char(bui.SpecialChar.BACK),
                button_type='backSmall',
                on_activate_call=self.main_window_back,
            )
            bui.containerwidget(edit=self._root_widget, cancel_button=btn)

        bui.textwidget(
            parent=self._root_widget,
            position=(
                (
                    self._width * 0.5
                    + (
                        (self._scroll_width * -0.5 + 93)
                        if uiscale is bui.UIScale.SMALL
                        else 0
                    )
                ),
                self.yoffs - (63 if uiscale is bui.UIScale.SMALL else 10),
            ),
            size=(0, 0),
            color=bui.app.ui_v1.title_color,
            scale=1.3 if uiscale is bui.UIScale.SMALL else 1.5,
            h_align='left' if uiscale is bui.UIScale.SMALL else 'center',
            v_align='center',
            text=bui.Lstr(value=get_lang_text(f'{self._r}.titleText')),
            maxwidth=200,
        )

        tabdefs = [
            (
                self.TabID.MY_REPLAYS,
                bui.Lstr(value=get_lang_text(f'{self._r}.myReplaysText')),
            ),
            (
                self.TabID.LATEST_REPLAYS,
                bui.Lstr(value=get_lang_text(f'{self._r}.latestReplaysText')),
            ),
        ]

        tab_bar_width = 200.0 * len(tabdefs)
        tab_bar_inset = (self._scroll_width - tab_bar_width) * 0.5

        self._tab_row = TabRow(
            self._root_widget,
            tabdefs,
            pos=(
                self._width * 0.5 - self._scroll_width * 0.5 + tab_bar_inset,
                self._scroll_y + self._scroll_height - 4.0,
            ),
            size=(self._scroll_width - 2.0 * tab_bar_inset, 50),
            on_select_call=self._set_tab,
            idprefix=self.main_window_id_prefix,
        )

        first_tab = self._tab_row.tabs[tabdefs[0][0]]
        last_tab = self._tab_row.tabs[tabdefs[-1][0]]
        bui.widget(
            edit=last_tab.button,
            right_widget=bui.get_special_widget('squad_button'),
        )
        if uiscale is bui.UIScale.SMALL:
            bbtn = bui.get_special_widget('back_button')
            bui.widget(edit=first_tab.button, up_widget=bbtn, left_widget=bbtn)

        bui.imagewidget(
            parent=self._root_widget,
            size=(self._scroll_width, self._scroll_height),
            position=(
                self._width * 0.5 - self._scroll_width * 0.5,
                self._scroll_y,
            ),
            texture=bui.gettexture('scrollWidget'),
            mesh_transparent=bui.getmesh('softEdgeOutside'),
            opacity=0.4,
        )
        self._tab_container: bui.Widget | None = None

        try:
            current_tab = self.TabID(bui.app.config.get('Watch Tab'))
        except ValueError:
            current_tab = self.TabID.MY_REPLAYS
        self._set_tab(current_tab)

    @override
    def get_main_window_state(self) -> bui.MainWindowState:
        cls = type(self)
        return bui.BasicMainWindowState(
            create_call=lambda transition, origin_widget: cls(
                transition=transition, origin_widget=origin_widget
            )
        )

    @override
    def main_window_should_preserve_selection(self) -> bool:
        return True

    def _set_tab(self, tab_id: TabID) -> None:
        if self._current_tab == tab_id:
            return

        if (
            tab_id is self.TabID.LATEST_REPLAYS
            and not self._auto_replays_enabled
        ):
            bui.screenmessage(
                bui.Lstr(value=get_lang_text('AutoReplays.enableHint')),
                color=(1.0, 0.65, 0.0),
            )
            if self._current_tab is not None:
                self._tab_row.update_appearance(self._current_tab)
            return

        self._current_tab = tab_id

        cfg = bui.app.config
        cfg['Watch Tab'] = tab_id.value
        cfg.commit()

        self._tab_row.update_appearance(tab_id)

        if self._tab_container:
            self._tab_container.delete()
        scroll_left = (self._width - self._scroll_width) * 0.5
        scroll_bottom = self._scroll_y

        self._tab_data = {}

        assert bui.app.classic is not None
        uiscale = bui.app.ui_v1.uiscale
        if tab_id is self.TabID.MY_REPLAYS:
            self._build_my_replays_tab(scroll_left, scroll_bottom, uiscale)
        elif tab_id is self.TabID.LATEST_REPLAYS:
            self._build_latest_replays_tab(scroll_left, scroll_bottom, uiscale)

    def _build_my_replays_tab(
        self, scroll_left: float, scroll_bottom: float, uiscale: bui.UIScale
    ) -> None:
        c_width = self._scroll_width
        c_height = self._scroll_height - 20
        sub_scroll_height = c_height - 63
        self._my_replays_scroll_width = sub_scroll_width = (
            680 if uiscale is bui.UIScale.SMALL else 640
        )

        self._tab_container = cnt = bui.containerwidget(
            parent=self._root_widget,
            position=(
                scroll_left,
                scroll_bottom + (self._scroll_height - c_height) * 0.5,
            ),
            size=(c_width, c_height),
            background=False,
            selection_loops_to_parent=True,
        )

        v = c_height - 30
        bui.textwidget(
            parent=cnt,
            position=(c_width * 0.5, v + 6.0),
            color=(0.6, 1.0, 0.6),
            scale=0.7,
            size=(0, 0),
            maxwidth=c_width * 0.9,
            h_align='center',
            v_align='center',
            text=bui.Lstr(
                value=get_lang_text('replayRenameWarningText').replace(
                    '${REPLAY}',
                    get_lang_text('replayNameDefaultText'),
                )
            ),
        )

        b_width = 140 if uiscale is bui.UIScale.SMALL else 178
        b_height = (
            110
            if uiscale is bui.UIScale.SMALL
            else 142 if uiscale is bui.UIScale.MEDIUM else 180
        )
        b_space_extra = (
            0
            if uiscale is bui.UIScale.SMALL
            else -2 if uiscale is bui.UIScale.MEDIUM else -5
        )

        b_color = (0.6, 0.53, 0.63)
        b_textcolor = (0.75, 0.7, 0.8)
        btnv = (
            c_height
            - (
                40
                if uiscale is bui.UIScale.SMALL
                else 40 if uiscale is bui.UIScale.MEDIUM else 40
            )
            - b_height
        )
        xextra = (
            self._scroll_width - (sub_scroll_width + b_width)
        ) * 0.5 - 50.0
        btnh = (40 if uiscale is bui.UIScale.SMALL else 40) + xextra
        smlh = (190 if uiscale is bui.UIScale.SMALL else 225) + xextra
        tscl = 1.0 if uiscale is bui.UIScale.SMALL else 1.2

        self._my_replays_watch_replay_button = btn1 = bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|watch',
            size=(b_width, b_height),
            position=(btnh, btnv),
            button_type='square',
            color=b_color,
            textcolor=b_textcolor,
            on_activate_call=self._on_my_replay_play_press,
            text_scale=tscl,
            label=bui.Lstr(
                value=get_lang_text(f'{self._r}.watchReplayButtonText')
            ),
            autoselect=True,
        )
        bui.widget(edit=btn1, up_widget=self._tab_row.tabs[self._current_tab].button)
        if uiscale is bui.UIScale.SMALL:
            bui.widget(
                edit=btn1,
                left_widget=bui.get_special_widget('back_button'),
            )
        btnv -= b_height + b_space_extra
        bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|rename',
            size=(b_width, b_height),
            position=(btnh, btnv),
            button_type='square',
            color=b_color,
            textcolor=b_textcolor,
            on_activate_call=self._on_my_replay_rename_press,
            text_scale=tscl,
            label=bui.Lstr(
                value=get_lang_text(f'{self._r}.renameReplayButtonText')
            ),
            autoselect=True,
        )
        btnv -= b_height + b_space_extra
        bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|delete',
            size=(b_width, b_height),
            position=(btnh, btnv),
            button_type='square',
            color=b_color,
            textcolor=b_textcolor,
            on_activate_call=self._on_my_replay_delete_press,
            text_scale=tscl,
            label=bui.Lstr(
                value=get_lang_text(f'{self._r}.deleteReplayButtonText')
            ),
            autoselect=True,
        )

        v -= sub_scroll_height + 23
        self._scrollwidget = scrlw = bui.scrollwidget(
            parent=cnt,
            position=(smlh, v),
            size=(sub_scroll_width, sub_scroll_height),
        )
        bui.containerwidget(edit=cnt, selected_child=scrlw)
        self._columnwidget = bui.columnwidget(
            parent=scrlw,
            id=f'{self.main_window_id_prefix}|column',
            left_border=10,
            border=2,
            margin=0,
        )

        bui.widget(
            edit=scrlw,
            autoselect=True,
            left_widget=btn1,
            up_widget=self._tab_row.tabs[self._current_tab].button,
        )
        bui.widget(
            edit=self._tab_row.tabs[self._current_tab].button, down_widget=scrlw
        )

        self._my_replay_selected = None
        self._refresh_my_replays()

    def _build_latest_replays_tab(
        self, scroll_left: float, scroll_bottom: float, uiscale: bui.UIScale
    ) -> None:
        c_width = self._scroll_width
        c_height = self._scroll_height - 20
        sub_scroll_height = c_height - 63
        self._latest_replays_sub_scroll_height = sub_scroll_height
        self._latest_replays_column_width = sub_scroll_width = (
            680 if uiscale is bui.UIScale.SMALL else 640
        )

        self._tab_container = cnt = bui.containerwidget(
            parent=self._root_widget,
            position=(
                scroll_left,
                scroll_bottom + (self._scroll_height - c_height) * 0.5,
            ),
            size=(c_width, c_height),
            background=False,
            selection_loops_to_parent=True,
        )

        v = c_height - 30
        bui.textwidget(
            parent=cnt,
            position=(c_width * 0.5, v + 6.0),
            color=(0.6, 1.0, 0.6),
            scale=0.7,
            size=(0, 0),
            maxwidth=c_width * 0.9,
            h_align='center',
            v_align='center',
            text=bui.Lstr(
                value=get_lang_text(
                    f'{self._r}.latestReplaysWarningText'
                )
            ),
        )

        b_width = 140 if uiscale is bui.UIScale.SMALL else 178
        b_height = (
            110
            if uiscale is bui.UIScale.SMALL
            else 142 if uiscale is bui.UIScale.MEDIUM else 180
        )
        b_space_extra = (
            0
            if uiscale is bui.UIScale.SMALL
            else -2 if uiscale is bui.UIScale.MEDIUM else -5
        )

        b_color = (0.6, 0.53, 0.63)
        b_textcolor = (0.75, 0.7, 0.8)
        btnv = (
            c_height
            - (
                40
                if uiscale is bui.UIScale.SMALL
                else 40 if uiscale is bui.UIScale.MEDIUM else 40
            )
            - b_height
        )
        xextra = (
            self._scroll_width - (sub_scroll_width + b_width)
        ) * 0.5 - 50.0
        btnh = (40 if uiscale is bui.UIScale.SMALL else 40) + xextra
        smlh = (190 if uiscale is bui.UIScale.SMALL else 225) + xextra
        tscl = 1.0 if uiscale is bui.UIScale.SMALL else 1.2

        self._latest_replays_watch_button = btn1 = bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|latest_watch',
            size=(b_width, b_height),
            position=(btnh, btnv),
            button_type='square',
            color=b_color,
            textcolor=b_textcolor,
            on_activate_call=self._on_latest_replay_play_press,
            text_scale=tscl,
            label=bui.Lstr(
                value=get_lang_text(f'{self._r}.watchReplayButtonText')
            ),
            autoselect=True,
        )
        bui.widget(edit=btn1, up_widget=self._tab_row.tabs[self._current_tab].button)
        if uiscale is bui.UIScale.SMALL:
            bui.widget(
                edit=btn1,
                left_widget=bui.get_special_widget('back_button'),
            )
        btnv -= b_height + b_space_extra
        self._latest_replays_rename_button = bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|latest_rename',
            size=(b_width, b_height),
            position=(btnh, btnv),
            button_type='square',
            color=b_color,
            textcolor=b_textcolor,
            on_activate_call=self._on_latest_replay_rename_press,
            text_scale=tscl,
            label=bui.Lstr(
                value=get_lang_text(f'{self._r}.renameReplayButtonText')
            ),
            autoselect=True,
        )
        btnv -= b_height + b_space_extra
        self._latest_replays_download_button = bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|latest_download',
            size=(b_width, b_height),
            position=(btnh, btnv),
            button_type='square',
            color=b_color,
            textcolor=b_textcolor,
            on_activate_call=self._on_latest_replay_download_press,
            text_scale=tscl,
            label=bui.Lstr(
                value=get_lang_text(f'{self._r}.downloadReplayButtonText')
            ),
            autoselect=True,
        )

        v = c_height - 30 - sub_scroll_height - 23
        self._latest_replays_scrollwidget = scrlw = bui.scrollwidget(
            parent=cnt,
            position=(smlh, v),
            size=(sub_scroll_width, sub_scroll_height),
        )
        bui.containerwidget(edit=cnt, selected_child=scrlw)
        self._latest_replays_container = bui.columnwidget(
            parent=scrlw,
            id=f'{self.main_window_id_prefix}|latest_column',
            left_border=10,
            border=2,
            margin=0,
        )

        bui.widget(
            edit=scrlw,
            autoselect=True,
            left_widget=btn1,
            up_widget=self._tab_row.tabs[self._current_tab].button,
        )
        bui.widget(
            edit=self._tab_row.tabs[self._current_tab].button, down_widget=scrlw
        )

        self._latest_replay_selected = None
        self._refresh_latest_replays()

    def _refresh_latest_replays(self) -> None:
        column = self._latest_replays_container
        if column is None or not column.exists():
            return
        for child in column.get_children():
            child.delete()

        entries = list_auto_replays()
        if not entries:
            sub_h = getattr(self, '_latest_replays_sub_scroll_height', 200)
            print(
                f'[party latest replays] no entries - '
                f'column_width={self._latest_replays_column_width} sub_h={sub_h}'
            )
            bui.containerwidget(
                edit=column,
                size=(self._latest_replays_column_width, sub_h),
            )
            def _wrap_text(src: str, width: int = 24) -> str:
                words = src.split(' ')
                lines: list[str] = []
                current = ''
                for word in words:
                    separator = ' ' if current else ''
                    if len(current) + len(separator) + len(word) <= width:
                        current += separator + word
                        continue
                    if current:
                        lines.append(current)
                        current = ''
                    while len(word) > width:
                        lines.append(word[:width - 1] + '-')
                        word = word[width - 1:]
                    current = word
                if current:
                    lines.append(current)
                return '\n'.join(lines)

            scrlw = self._latest_replays_scrollwidget
            text = _wrap_text(get_lang_text('AutoReplays.noReplays'))
            bui.textwidget(
                parent=scrlw,
                position=(
                    self._latest_replays_column_width * 0.5,
                    sub_h * 0.5,
                ),
                size=(0, 0),
                h_align='center',
                v_align='center',
                text=text,
                scale=1.3,
                color=(0.5, 0.5, 0.5),
                maxwidth=self._latest_replays_column_width - 40,
            )
            return

        t_scale = 1.6
        total_h = len(entries) * 52 + 10
        bui.containerwidget(
            edit=column,
            size=(self._latest_replays_column_width, total_h),
        )

        for i, entry in enumerate(entries):
            total_h - 10 - (i + 1) * 52 + 22
            path = entry.get('path', '')
            name = entry.get('name', entry.get('filename', 'replay'))
            txt = bui.textwidget(
                parent=column,
                id=f'{self.main_window_id_prefix}|latest_replay{i}',
                size=(self._latest_replays_column_width / t_scale, 30),
                selectable=True,
                color=(1, 1, 1),
                always_highlight=True,
                on_select_call=bui.CallStrict(self._on_latest_replay_select, path),
                on_activate_call=self._latest_replays_watch_button.activate,
                text=name,
                h_align='left',
                v_align='center',
                corner_scale=t_scale,
                maxwidth=(self._latest_replays_column_width / t_scale) * 0.93,
            )
            if i == 0:
                bui.widget(
                    edit=txt,
                    up_widget=self._tab_row.tabs[self._current_tab].button,
                )
                self._latest_replay_selected = path

    def _on_latest_replay_select(self, replay: str) -> None:
        self._latest_replay_selected = replay

    def _no_latest_replay_selected_error(self) -> None:
        bui.screenmessage(
            bui.Lstr(
                value=get_lang_text(f'{self._r}.noReplaySelectedErrorText')
            ),
            color=(1, 0, 0),
        )
        bui.getsound('error').play()

    def _on_latest_replay_play_press(self) -> None:
        if self._latest_replay_selected is None:
            self._no_latest_replay_selected_error()
            return
        if bui.app.classic is not None:
            bui.app.classic.save_ui_state()

        def do_it() -> None:
            try:
                bs.set_replay_speed_exponent(0)
                bui.fade_screen(True)
                bs.new_replay_session(self._latest_replay_selected)
            except Exception:
                logging.exception(
                    '[watch] play latest replay failed: %s',
                    self._latest_replay_selected,
                )
                from bascenev1lib import mainmenu

                bs.new_host_session(mainmenu.MainMenuSession)

        bui.fade_screen(False, endcall=bui.CallStrict(bui.pushcall, do_it))
        bui.containerwidget(edit=self._root_widget, transition='out_left')

    def _on_latest_replay_rename_press(self) -> None:
        if self._latest_replay_selected is None:
            self._no_latest_replay_selected_error()
            return
        c_width = 600
        c_height = 250
        assert bui.app.classic is not None
        uiscale = bui.app.ui_v1.uiscale
        rename_window = bui.containerwidget(
            scale=(
                1.8
                if uiscale is bui.UIScale.SMALL
                else 1.55 if uiscale is bui.UIScale.MEDIUM else 1.0
            ),
            size=(c_width, c_height),
            transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            darken_behind=True,
        )
        old_path = self._latest_replay_selected
        old_name = os.path.basename(old_path)
        if old_name.endswith('.brp'):
            old_name = old_name[:-4]
        bui.textwidget(
            parent=rename_window,
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=bui.Lstr(
                value=get_lang_text(
                    f'{self._r}.renameReplayText'
                ).replace('${REPLAY}', old_name)
            ),
            maxwidth=c_width * 0.8,
            position=(c_width * 0.5, c_height - 60),
        )
        rename_text = bui.textwidget(
            parent=rename_window,
            size=(c_width * 0.8, 40),
            h_align='left',
            v_align='center',
            text=old_name,
            editable=True,
            description=bui.Lstr(
                value=get_lang_text(f'{self._r}.replayNameText')
            ),
            position=(c_width * 0.1, c_height - 140),
            autoselect=True,
            maxwidth=c_width * 0.7,
            max_chars=200,
        )
        cbtn = bui.buttonwidget(
            parent=rename_window,
            label=bui.Lstr(resource='cancelText'),
            on_activate_call=bui.CallStrict(
                lambda c: bui.containerwidget(edit=c, transition='out_scale'),
                rename_window,
            ),
            size=(180, 60),
            position=(30, 30),
            autoselect=True,
        )

        def _do_rename() -> None:
            new_name_raw = cast(str, bui.textwidget(query=rename_text))
            new_path = os.path.join(
                os.path.dirname(old_path), new_name_raw + '.brp'
            )
            if new_name_raw != old_name and not os.path.exists(new_path):
                try:
                    os.rename(old_path, new_path)
                    bui.getsound('gunCocking').play()
                    self._refresh_latest_replays()
                except Exception:
                    logging.exception('Error renaming latest replay.')
                    bui.getsound('error').play()
                    bui.screenmessage(
                        bui.Lstr(
                            value=get_lang_text(
                                f'{self._r}.replayRenameErrorText'
                            )
                        ),
                        color=(1, 0, 0),
                    )
            bui.containerwidget(
                edit=rename_window, transition='out_scale'
            )

        okb = bui.buttonwidget(
            parent=rename_window,
            label=bui.Lstr(value=get_lang_text(f'{self._r}.renameText')),
            size=(180, 60),
            position=(c_width - 230, 30),
            on_activate_call=_do_rename,
            autoselect=True,
        )
        bui.widget(edit=cbtn, right_widget=okb)
        bui.widget(edit=okb, left_widget=cbtn)
        bui.textwidget(edit=rename_text, on_submit_call=okb.activate)
        bui.containerwidget(
            edit=rename_window, cancel_button=cbtn, start_button=okb
        )

    def _on_latest_replay_download_press(self) -> None:
        from bauiv1lib import confirm

        if self._latest_replay_selected is None:
            self._no_latest_replay_selected_error()
            return

        def _do_download() -> None:
            result = download_auto_replay(self._latest_replay_selected)
            if result:
                bui.screenmessage(
                    get_lang_text('AutoReplays.downloaded').format(name=result),
                    color=(0.0, 1.0, 0.5),
                )
                bui.getsound('gunCocking').play()
            else:
                bui.screenmessage(
                    get_lang_text('AutoReplays.downloadFailed'),
                    color=(1.0, 0.3, 0.3),
                )
                bui.getsound('error').play()

        confirm.ConfirmWindow(
            bui.Lstr(value=get_lang_text('AutoReplays.confirmDownload')),
            bui.CallStrict(_do_download),
            width=450,
            height=150,
        )

    def _no_replay_selected_error(self) -> None:
        bui.screenmessage(
            bui.Lstr(
                value=get_lang_text(f'{self._r}.noReplaySelectedErrorText')
            ),
            color=(1, 0, 0),
        )
        bui.getsound('error').play()

    def _on_my_replay_play_press(self) -> None:
        if self._my_replay_selected is None:
            self._no_replay_selected_error()
            return
        bui.increment_analytics_count('Replay watch')

        if bui.app.classic is not None:
            bui.app.classic.save_ui_state()

        def do_it() -> None:
            try:
                bs.set_replay_speed_exponent(0)
                bui.fade_screen(True)
                assert self._my_replay_selected is not None
                bs.new_replay_session(
                    f'{bui.get_replays_dir()}/{self._my_replay_selected}'
                )
            except Exception:
                logging.exception('Error running replay session.')
                from bascenev1lib import mainmenu

                bs.new_host_session(mainmenu.MainMenuSession)

        bui.fade_screen(False, endcall=bui.CallStrict(bui.pushcall, do_it))
        bui.containerwidget(edit=self._root_widget, transition='out_left')

    def _on_my_replay_rename_press(self) -> None:
        pass

        if self._my_replay_selected is None:
            self._no_replay_selected_error()
            return
        c_width = 600
        c_height = 250
        assert bui.app.classic is not None
        uiscale = bui.app.ui_v1.uiscale
        self._my_replays_rename_window = cnt = bui.containerwidget(
            scale=(
                1.8
                if uiscale is bui.UIScale.SMALL
                else 1.55 if uiscale is bui.UIScale.MEDIUM else 1.0
            ),
            size=(c_width, c_height),
            transition='in_scale',
            parent=bui.get_special_widget('overlay_stack'),
            darken_behind=True,
        )
        dname = self._get_replay_display_name(self._my_replay_selected)
        bui.textwidget(
            parent=cnt,
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=bui.Lstr(
                value=get_lang_text(
                    f'{self._r}.renameReplayText'
                ).replace('${REPLAY}', dname)
            ),
            maxwidth=c_width * 0.8,
            position=(c_width * 0.5, c_height - 60),
        )
        self._my_replay_rename_text = txt = bui.textwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|replayrenametext',
            size=(c_width * 0.8, 40),
            h_align='left',
            v_align='center',
            text=dname,
            editable=True,
            description=bui.Lstr(
                value=get_lang_text(f'{self._r}.replayNameText')
            ),
            position=(c_width * 0.1, c_height - 140),
            autoselect=True,
            maxwidth=c_width * 0.7,
            max_chars=200,
        )
        cbtn = bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|replayrenamecancel',
            label=bui.Lstr(resource='cancelText'),
            on_activate_call=bui.CallStrict(
                lambda c: bui.containerwidget(edit=c, transition='out_scale'),
                cnt,
            ),
            size=(180, 60),
            position=(30, 30),
            autoselect=True,
        )
        okb = bui.buttonwidget(
            parent=cnt,
            id=f'{self.main_window_id_prefix}|replayrename',
            label=bui.Lstr(value=get_lang_text(f'{self._r}.renameText')),
            size=(180, 60),
            position=(c_width - 230, 30),
            on_activate_call=bui.CallStrict(
                self._rename_my_replay, self._my_replay_selected
            ),
            autoselect=True,
        )
        bui.widget(edit=cbtn, right_widget=okb)
        bui.widget(edit=okb, left_widget=cbtn)
        bui.textwidget(edit=txt, on_submit_call=okb.activate)
        bui.containerwidget(edit=cnt, cancel_button=cbtn, start_button=okb)

    def _rename_my_replay(self, replay: str) -> None:
        new_name = None
        try:
            if not self._my_replay_rename_text:
                return
            new_name_raw = cast(
                str, bui.textwidget(query=self._my_replay_rename_text)
            )
            new_name = new_name_raw + '.brp'

            if (
                replay != new_name
                and self._get_replay_display_name(replay) != new_name_raw
            ):
                old_name_full = (bui.get_replays_dir() + '/' + replay).encode(
                    'utf-8'
                )
                new_name_full = (bui.get_replays_dir() + '/' + new_name).encode(
                    'utf-8'
                )
                if os.path.exists(new_name_full):
                    bui.getsound('error').play()
                    bui.screenmessage(
                        bui.Lstr(
                            value=get_lang_text(
                                f'{self._r}.replayRenameErrorAlreadyExistsText'
                            )
                        ),
                        color=(1, 0, 0),
                    )
                elif any(char in new_name_raw for char in ['/', '\\', ':']):
                    bui.getsound('error').play()
                    bui.screenmessage(
                        bui.Lstr(
                            value=get_lang_text(
                                f'{self._r}.replayRenameErrorInvalidName'
                            )
                        ),
                        color=(1, 0, 0),
                    )
                else:
                    bui.increment_analytics_count('Replay rename')
                    os.rename(old_name_full, new_name_full)
                    self._refresh_my_replays()
                    bui.getsound('gunCocking').play()
        except Exception:
            logging.exception(
                "Error renaming replay '%s' to '%s'.", replay, new_name
            )
            bui.getsound('error').play()
            bui.screenmessage(
                bui.Lstr(
                    value=get_lang_text(f'{self._r}.replayRenameErrorText')
                ),
                color=(1, 0, 0),
            )

        bui.containerwidget(
            edit=self._my_replays_rename_window, transition='out_scale'
        )

    def _on_my_replay_delete_press(self) -> None:
        from bauiv1lib import confirm

        if self._my_replay_selected is None:
            self._no_replay_selected_error()
            return
        confirm.ConfirmWindow(
            bui.Lstr(
                value=get_lang_text(
                    f'{self._r}.deleteConfirmText'
                ).replace('${REPLAY}', self._get_replay_display_name(self._my_replay_selected))
            ),
            bui.CallStrict(self._delete_replay, self._my_replay_selected),
            width=450,
            height=150,
        )

    def _delete_replay(self, replay: str) -> None:
        try:
            bui.increment_analytics_count('Replay delete')
            os.remove((bui.get_replays_dir() + '/' + replay).encode('utf-8'))
            self._refresh_my_replays()
            bui.getsound('shieldDown').play()
            if replay == self._my_replay_selected:
                self._my_replay_selected = None
        except Exception:
            logging.exception("Error deleting replay '%s'.", replay)
            bui.getsound('error').play()
            bui.screenmessage(
                bui.Lstr(
                    value=get_lang_text(f'{self._r}.replayDeleteErrorText')
                ),
                color=(1, 0, 0),
            )

    def _get_replay_display_name(self, replay: str) -> str:
        if replay.endswith('.brp'):
            replay = replay[:-4]
        if replay == '__lastReplay':
            return bui.Lstr(
                value=get_lang_text('replayNameDefaultText')
            ).evaluate()
        return replay

    def _on_my_replay_select(self, replay: str) -> None:
        self._my_replay_selected = replay

    def _refresh_my_replays(self) -> None:
        assert self._columnwidget is not None
        for child in self._columnwidget.get_children():
            child.delete()
        t_scale = 1.6
        try:
            names = os.listdir(bui.get_replays_dir())
            names = [n for n in names if n.endswith('.brp')]
            names.sort(key=lambda x: x.lower())
        except Exception:
            logging.exception('Error listing replays dir.')
            names = []

        assert self._my_replays_scroll_width is not None
        assert self._my_replays_watch_replay_button is not None
        for i, name in enumerate(names):
            txt = bui.textwidget(
                parent=self._columnwidget,
                id=f'{self.main_window_id_prefix}|replay{i}',
                size=(self._my_replays_scroll_width / t_scale, 30),
                selectable=True,
                color=(
                    (1.0, 1, 0.4) if name == '__lastReplay.brp' else (1, 1, 1)
                ),
                always_highlight=True,
                on_select_call=bui.CallStrict(self._on_my_replay_select, name),
                on_activate_call=self._my_replays_watch_replay_button.activate,
                text=self._get_replay_display_name(name),
                h_align='left',
                v_align='center',
                corner_scale=t_scale,
                maxwidth=(self._my_replays_scroll_width / t_scale) * 0.93,
            )
            if i == 0:
                bui.widget(
                    edit=txt,
                    up_widget=self._tab_row.tabs[self._current_tab].button,
                )
                self._my_replay_selected = name


import bauiv1lib.watch as _original_watch

_ORIGINAL_WATCH_WINDOW = _original_watch.WatchWindow
_original_watch.WatchWindow = WatchModified