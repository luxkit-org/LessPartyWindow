# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from threading import Thread

import babase
import bauiv1 as bui
from ._constants import special_char

from ._storage import get_lang_text
from ._theme import _theme
from ._network import api
from ._misc import spinner, error_display, wrap_text, popup_container_widget


class PlayerTracker:

    MODE_PLAYERS = 'players'
    MODE_SERVERS = 'servers'

    def __init__(self, source_widget=None) -> None:
        self._source_widget = source_widget
        self._loading = False
        self._error = None
        self._hits: list[dict] = []
        self._current_page = 1
        self._total_pages = 1
        self._row_widgets: list[bui.Widget] = []
        self._mode = self.MODE_PLAYERS
        self._spinner = None
        self._error_widget = None
        self._search_query = ''
        self._pagination_widgets: list[bui.Widget] = []

        self._create_ui()

    def _create_ui(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._w, self._h = 500, 420
        scale = (
            1.25 if uiscale is babase.UIScale.SMALL else
            1.1 if uiscale is babase.UIScale.MEDIUM else 0.95
        )
        self._root = popup_container_widget(
            width=self._w,
            height=self._h,
            uiscale=uiscale,
            on_outside_click_call=self.close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=scale,
        )

        back_btn = bui.buttonwidget(
            parent=self._root,
            position=(31, self._h - 39),
            size=(28, 28),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self.close,
        )
        bui.containerwidget(edit=self._root, cancel_button=back_btn)

        bui.textwidget(
            parent=self._root,
            position=(self._w * 0.5, self._h - 22),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('PlayerTracker.title'),
            scale=0.9,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._w - 40,
        )

        field_w = 235
        field_x = 27
        field_y = self._h - 89
        self._search_input = bui.textwidget(
            parent=self._root,
            position=(field_x, field_y),
            size=(field_w, 41),
            text='',
            editable=True,
            maxwidth=field_w - 8,
            h_align='left',
            v_align='center',
            padding=4,
            color=_theme.get_color('COLOR_PRIMARY'),
            description=get_lang_text('PlayerTracker.searchPlaceholder'),
            on_submit_call=self._on_search,
        )

        btn_x = field_x + field_w + 8 + 11
        self._search_btn = bui.buttonwidget(
            parent=self._root,
            position=(btn_x, self._h - 82),
            size=(80, 32),
            label=get_lang_text('Global.search'),
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._on_search,
        )

        self._filter_btn = bui.buttonwidget(
            parent=self._root,
            position=(btn_x + 80 + 17, self._h - 82),
            size=(90, 32),
            label=get_lang_text('PlayerTracker.filterPlayers'),
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.65,
            on_activate_call=self._show_filter_popup,
        )

        self._status_widget = bui.textwidget(
            parent=self._root,
            position=(self._w * 0.5, self._h * 0.5),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('PlayerTracker.enterName'),
            scale=0.85,
            color=_theme.get_color('COLOR_TERTIARY'),
            maxwidth=self._w - 50,
        )

        scroll_w = self._w - 50
        self._scroll = bui.scrollwidget(
            parent=self._root,
            position=((self._w - scroll_w) / 2, 40),
            size=(scroll_w, self._h - 130),
            background=False,
            highlight=False,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._container = bui.containerwidget(
            parent=self._scroll,
            size=(self._w - 70, 10),
            background=False,
        )

    def _show_filter_popup(self) -> None:
        from bauiv1lib.popup import PopupMenuWindow
        choices = [self.MODE_PLAYERS, self.MODE_SERVERS]
        labels = [
            get_lang_text('PlayerTracker.filterPlayers'),
            get_lang_text('PlayerTracker.filterServers'),
        ]
        popup = PopupMenuWindow(
            position=self._filter_btn.get_screen_space_center(),
            choices=choices,
            choices_display=[babase.Lstr(value=l) for l in labels],
            current_choice=self._mode,
            width=120,
            delegate=self,
        )
        bui.containerwidget(
            edit=popup.root_widget,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

    def popup_menu_selected_choice(self, popup_window, choice: str) -> None:
        self._mode = choice
        label = (
            get_lang_text('PlayerTracker.filterPlayers')
            if choice == self.MODE_PLAYERS
            else get_lang_text('PlayerTracker.filterServers')
        )
        bui.buttonwidget(edit=self._filter_btn, label=label)
        ph = (
            get_lang_text('PlayerTracker.searchPlaceholder')
            if choice == self.MODE_PLAYERS
            else get_lang_text('PlayerTracker.searchPlaceholderServers')
        )
        bui.textwidget(edit=self._search_input, description=ph)

    def popup_menu_closing(self, popup_window) -> None:
        pass

    def _on_search(self, page: int = 1) -> None:
        if page == 1:
            query = bui.textwidget(query=self._search_input).strip()
            if not query:
                bui.screenmessage(get_lang_text('PlayerTracker.enterName'), color=(1, 0.5, 0))
                bui.getsound('error').play()
                return
            self._search_query = query
        else:
            query = self._search_query

        self._loading = True
        self._error = None
        self._hits = []
        self._clear_rows()
        self._clear_pagination()
        if self._error_widget and self._error_widget.exists():
            self._error_widget.delete()
            self._error_widget = None

        if self._status_widget.exists():
            bui.textwidget(
                edit=self._status_widget,
                text=get_lang_text('ProfileSearch.searching'),
                color=_theme.get_color('COLOR_TERTIARY'),
            )
        self._show_spinner(True)

        mode = self._mode

        def _run() -> None:
            try:
                if mode == PlayerTracker.MODE_SERVERS:
                    body, status = api('ballistica_servers_search', {
                        'name': query,
                        'page': str(page),
                        'per_page': '20',
                    })
                    if status == 200 and isinstance(body, dict):
                        raw_hits = body.get('servers', [])
                        self._hits = [
                            {
                                'player_name': s.get('name', '?'),
                                'address': s.get('address', ''),
                                'port': s.get('port', 0),
                                'server_name': s.get('name', '?'),
                                'player_count': s.get('player_count', 0),
                                'players_max': s.get('players_max', 0),
                            }
                            for s in raw_hits
                        ]
                        self._current_page = body.get('page', page)
                        self._total_pages = body.get('pages', 1)
                    else:
                        self._error = get_lang_text('PlayerTracker.searchError')
                else:
                    body, status = api('ballistica_players_search', {
                        'q': query,
                        'page': str(page),
                        'per_page': '20',
                    })
                    if status == 200 and isinstance(body, dict):
                        self._hits = body.get('hits', [])
                        self._current_page = body.get('page', page)
                        self._total_pages = body.get('pages', 1)
                    else:
                        self._error = get_lang_text('PlayerTracker.searchError')
            except Exception:
                self._error = get_lang_text('PlayerTracker.searchError')

            self._loading = False
            babase.pushcall(self._update_ui, from_other_thread=True)

        Thread(target=_run, daemon=True).start()

    def _update_ui(self) -> None:
        self._show_spinner(False)
        if self._error_widget and self._error_widget.exists():
            self._error_widget.delete()
            self._error_widget = None
        if not self._root.exists():
            return

        if self._error:
            self._error_widget = error_display(
                parent=self._root,
                size=(180, 200),
                position=(self._w * 0.5 - 90, self._h * 0.5 - 100),
                error_text='\n'.join(wrap_text(self._error, 30)),
                text_color=_theme.get_color('COLOR_PRIMARY'),
                text_scale=1.1,
                text_maxwidth=500,
                icon_texture='cuteSpaz',
                fade=True,
                visible=True,
            )
            return

        if not self._hits:
            self._error_widget = error_display(
                parent=self._root,
                size=(180, 200),
                position=(self._w * 0.5 - 90, self._h * 0.5 - 100),
                error_text='\n'.join(wrap_text(get_lang_text('PlayerTracker.noResults'), 30)),
                text_color=_theme.get_color('COLOR_PRIMARY'),
                text_scale=1.1,
                text_maxwidth=500,
                icon_texture='cuteSpaz',
                fade=True,
                visible=True,
            )
            return

        if self._status_widget.exists():
            self._status_widget.delete()

        self._build_rows()
        self._render_pagination()

    def _build_rows(self) -> None:
        self._clear_rows()
        row_h = 72
        gap = 4
        total_h = len(self._hits) * (row_h + gap) + 8
        bui.containerwidget(edit=self._container, size=(self._w - 70, total_h))

        y = total_h - row_h - 4
        primary = _theme.get_color('COLOR_PRIMARY')
        secondary = _theme.get_color('COLOR_SECONDARY')

        for hit in self._hits:
            row = bui.containerwidget(
                parent=self._container,
                position=(0, y),
                size=(self._w - 70, row_h),
                background=False,
            )
            self._row_widgets.append(row)

            icon_size = 40
            bui.imagewidget(
                parent=row,
                position=(8, (row_h - icon_size) / 2),
                size=(icon_size, icon_size),
                texture=bui.gettexture('cuteSpaz'),
            )

            player_name = hit.get('player_name', '?')
            server_name = hit.get('server_name', '?')[:30]
            address = hit.get('address', '')
            port = hit.get('port', '')
            pcount = hit.get('player_count', 0)
            pmax = hit.get('players_max', 0)

            is_servers = self._mode == self.MODE_SERVERS
            name_y = row_h - 24 if is_servers else row_h - 14
            server_y = row_h - 36
            addr_y = row_h - 42 if is_servers else row_h - 54

            bui.textwidget(
                parent=row,
                position=(56, name_y),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=player_name,
                scale=0.8,
                color=(0.4, 1.0, 0.5),
                maxwidth=180,
            )
            if not is_servers:
                bui.textwidget(
                    parent=row,
                    position=(56, server_y),
                    size=(0, 0),
                    h_align='left',
                    v_align='center',
                    text=server_name,
                    scale=0.62,
                    color=primary,
                    maxwidth=180,
                )
            bui.textwidget(
                parent=row,
                position=(56, addr_y),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=f'{address}:{port}  ({pcount}/{pmax})',
                scale=0.55,
                color=secondary,
                maxwidth=180,
            )

            peek_btn = bui.buttonwidget(
                parent=row,
                position=(self._w - 215, (row_h - 38) / 2 + 3),
                size=(38, 38),
                label='',
                texture=bui.gettexture('usersButton'),
                color=(1, 1, 1),
                enable_sound=True,
                on_activate_call=bui.CallStrict(
                    self._peek_server, hit, row
                ),
            )
            self._row_widgets.append(peek_btn)

            join_btn = bui.buttonwidget(
                parent=row,
                position=(self._w - 167, (row_h - 38) / 2 + 3),
                size=(80, 38),
                label=get_lang_text('RecentServers.join'),
                text_scale=0.72,
                autoselect=True,
                color=(0.2, 0.5, 0.2),
                textcolor=(1, 1, 1),
                enable_sound=True,
                on_activate_call=bui.CallStrict(
                    self._join_server, hit
                ),
            )
            self._row_widgets.append(join_btn)

            y -= row_h + gap

    def _peek_server(self, hit: dict, source_row: bui.Widget) -> None:
        from ._filter import ServerViewOverlay
        ServerViewOverlay(
            address=hit.get('address', ''),
            port=hit.get('port', 43210),
            source_widget=source_row,
            name=hit.get('server_name', ''),
        )

    def _join_server(self, hit: dict) -> None:
        from ._friends import _open_invite_queue
        self.close()
        _open_invite_queue(
            hit.get('address', ''),
            int(hit.get('port', 43210)),
        )

    def _show_spinner(self, visible: bool) -> None:
        if self._spinner and self._spinner.exists():
            self._spinner.delete()
        self._spinner = None
        if visible and self._root.exists():
            self._spinner = spinner(
                parent=self._root,
                position=(self._w * 0.5 - 25, self._h * 0.5 - 55),
                size=(50, 50),
                style='simple',
                color=(1, 1, 1),
                visible=True,
            )

    def _clear_rows(self) -> None:
        for w in self._row_widgets:
            if w.exists():
                w.delete()
        self._row_widgets.clear()
        bui.containerwidget(edit=self._container, size=(self._w - 70, 10))

    def _clear_pagination(self) -> None:
        for w in self._pagination_widgets:
            if w.exists():
                w.delete()
        self._pagination_widgets.clear()

    def _render_pagination(self) -> None:
        if self._total_pages <= 1:
            return

        btn_color = _theme.get_color('COLOR_BUTTON')
        primary = _theme.get_color('COLOR_PRIMARY')
        btn_w = 28
        btn_h = 22

        page_text = f'{self._current_page}/{self._total_pages}'

        txt = bui.textwidget(
            parent=self._root,
            position=(self._w * 0.5, 21),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=page_text,
            scale=0.7,
            color=primary,
        )
        self._pagination_widgets.append(txt)

        if self._current_page > 1:
            prev_btn = bui.buttonwidget(
                parent=self._root,
                position=(self._w * 0.5 - 61, 11),
                size=(btn_w, btn_h),
                label='<',
                autoselect=True,
                color=btn_color,
                textcolor=primary,
                on_activate_call=bui.CallStrict(self._on_search, self._current_page - 1),
            )
            self._pagination_widgets.append(prev_btn)

        if self._current_page < self._total_pages:
            next_btn = bui.buttonwidget(
                parent=self._root,
                position=(self._w * 0.5 + 33, 11),
                size=(btn_w, btn_h),
                label='>',
                autoselect=True,
                color=btn_color,
                textcolor=primary,
                on_activate_call=bui.CallStrict(self._on_search, self._current_page + 1),
            )
            self._pagination_widgets.append(next_btn)

    def close(self) -> None:
        if self._root.exists():
            bui.containerwidget(edit=self._root, transition='out_scale')