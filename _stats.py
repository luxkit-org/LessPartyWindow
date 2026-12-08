# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import concurrent.futures
from typing import Any, Callable

import babase
import bascenev1 as bs
import bauiv1 as bui
from ._constants import special_char
from bauiv1 import (
    containerwidget as ocw,
    buttonwidget as obw,
    textwidget as tw,
)

try:
    import bacommon.docui.routes.classichost as _hroutes
    import bacommon.hostui as _hostui
    from bacommon.langstr import LangStrSpecValue
except Exception:
    _hroutes = None
    _hostui = None
    LangStrSpecValue = None

from ._misc import popup_container_widget, create_player_icon
from ._storage import get_lang_text
from ._theme import _theme

PRINT_ON_OPEN = True


def _literal(spec: Any, packages: Any = None) -> str | None:
    """A page text value as plain text, folded index or not"""
    if isinstance(spec, str):
        return spec
    if LangStrSpecValue is not None and isinstance(spec, LangStrSpecValue):
        return spec.value
    value = getattr(spec, 'value', None)
    if isinstance(value, str):
        return value
    try:
        import bacommon.langstr as langstr
        from efro.dataclassio import dataclass_to_json

        package_list = list(packages or [])
        if isinstance(spec, int):
            if not package_list:
                return None
            context = langstr.LangStrFlatIndexContext(
                package_list, babase.asset_package_string_count
            )
            pkg, index = context.from_flat(spec)
            spec = langstr.LangStrSpecResourceIndexed(pkg=pkg, index=index)
        return babase.LangStr(
            dataclass_to_json(spec), packages=package_list
        ).evaluate()
    except Exception:
        return None


def _unwrap(response: Any) -> Any:
    if getattr(response, 'page', None) is not None:
        return response
    inner = getattr(response, 'response', None)
    if getattr(inner, 'page', None) is not None:
        return inner
    return response


def _rows(response: Any) -> list[Any]:
    page = getattr(response, 'page', None)
    rows = getattr(page, 'rows', None)
    return list(rows) if rows else []


def _buttons(row: Any) -> list[Any]:
    buttons = getattr(row, 'buttons', None)
    return list(buttons) if buttons else []


def _header_titles(row: Any, packages: Any = None) -> list[str]:
    titles: list[str] = []
    for decoration in getattr(row, 'header_decorations_center', None) or []:
        if getattr(decoration, 'text', None) is None:
            continue
        position = getattr(decoration, 'position', (0.0, 0.0))
        try:
            if float(position[1]) >= 0.0:
                continue
        except Exception:
            pass
        text = _literal(decoration.text, packages)
        if text is not None:
            titles.append(text)
    return titles


def _row_cells(row: Any, packages: Any = None) -> list[str | None]:
    buttons = _buttons(row)
    if not buttons:
        return []
    cells: list[str | None] = []
    for decoration in getattr(buttons[0], 'decorations', None) or []:
        text = getattr(decoration, 'text', None)
        if text is not None:
            cells.append(_literal(text, packages))
            continue
        depiction = getattr(decoration, 'depiction', None)
        if depiction is None:
            continue
        name_json = getattr(depiction, 'name', None)
        name_text = getattr(bs, 'name_text', None)
        cells.append(
            name_text(name_json)
            if callable(name_text) and isinstance(name_json, str)
            else None
        )
    return cells


def _clear_lossy(value: Any, depth: int = 0) -> None:
    if depth > 12 or isinstance(
        value, (str, bytes, int, float, bool, type(None))
    ):
        return
    try:
        from efro.dataclassio import io_clear_lossy

        io_clear_lossy(value)
    except Exception:
        pass
    if isinstance(value, dict):
        children = list(value.values())
    elif isinstance(value, (list, tuple, set, frozenset)):
        children = list(value)
    else:
        children = list(getattr(value, '__dict__', {}).values())
    for child in children:
        _clear_lossy(child, depth + 1)


def _row_icon_json(row: Any) -> str | None:
    """The row's player icon, as engine depiction json, if it has one"""
    buttons = _buttons(row)
    if not buttons:
        return None
    for decoration in getattr(buttons[0], 'decorations', None) or []:
        depiction = getattr(decoration, 'depiction', None)
        if depiction is None:
            continue
        if isinstance(getattr(depiction, 'name', None), str):
            continue
        try:
            from copy import deepcopy

            from efro.dataclassio import dataclass_to_json

            icon = deepcopy(depiction)
            _clear_lossy(icon)
            return dataclass_to_json(icon)
        except Exception:
            return None
    return None


def _texture_ref(spec: Any, packages: Any) -> str | None:
    """Turn a page texture spec (or flat index) into a bui ref string"""
    if spec is None:
        return None
    if isinstance(spec, int):
        try:
            from bacommon.assetspec import AssetBucketKind, AssetIndexContext
            from bauiv1lib.docui._resolve import package_asset_listing

            package_list = list(packages or [])
            if not package_list:
                return None
            context = AssetIndexContext(package_list, package_asset_listing)
            spec = context.from_index(spec, AssetBucketKind.TEXTURES)
        except Exception:
            return None
    apvernum = getattr(spec, '_apvernum', None)
    name = getattr(spec, '_name', None)
    if apvernum is None or not isinstance(name, str):
        return None
    return f'{apvernum}:{name}'


def _row_icon_image(row: Any, packages: Any) -> dict[str, Any] | None:
    buttons = _buttons(row)
    if not buttons:
        return None
    for decoration in getattr(buttons[0], 'decorations', None) or []:
        if type(decoration).__name__ != 'Image':
            continue
        texture = _texture_ref(getattr(decoration, 'texture', None), packages)
        if texture is None:
            continue
        return {
            'texture': texture,
            'tint_texture': _texture_ref(
                getattr(decoration, 'tint_texture', None), packages
            ),
            'mask_texture': _texture_ref(
                getattr(decoration, 'mask_texture', None), packages
            ),
            'tint_color': getattr(decoration, 'tint_color', None),
            'tint2_color': getattr(decoration, 'tint2_color', None),
            'tint3_color': getattr(decoration, 'tint3_color', None),
            'color': getattr(decoration, 'color', None),
        }
    return None


def parse_stats_page(response: Any) -> tuple[list[str], list[dict[str, Any]]]:
    return _parse_stats(response, with_icons=False)


def parse_stats_rows(response: Any) -> list[dict[str, Any]]:
    _, players = _parse_stats(response, with_icons=True)
    return players


def parse_stats_table(response: Any) -> tuple[list[str], list[dict[str, Any]]]:
    """Column titles plus player rows including '_icon'"""
    return _parse_stats(response, with_icons=True)


def _parse_stats(
    response: Any, *, with_icons: bool
) -> tuple[list[str], list[dict[str, Any]]]:
    response = _unwrap(response)
    packages = getattr(response, 'packages', None)
    rows = _rows(response)
    columns: list[str] = []
    players: list[dict[str, Any]] = []
    for row in rows:
        if not columns:
            columns = _header_titles(row, packages)
        if not columns:
            continue
        cells = _row_cells(row, packages)
        if len(cells) > len(columns):
            cells = cells[-len(columns):]
        if len(cells) != len(columns):
            continue
        entry = dict(zip(columns, cells))
        if with_icons:
            entry['_icon'] = _row_icon_json(row)
            if entry['_icon'] is None:
                entry['_icon_image'] = _row_icon_image(row, packages)
        players.append(entry)
    return columns, players



def _debug_dump(response: Any) -> None:
    response = _unwrap(response)
    rows = _rows(response)
    print(f'[lparty stats] debug response={type(response).__name__} '
          f'rows={len(rows)} packages={getattr(response, "packages", None)}')
    if not rows:
        return
    row = rows[0]
    buttons = _buttons(row)
    decorations = (
        list(getattr(buttons[0], 'decorations', None) or []) if buttons else []
    )
    header = list(getattr(row, 'header_decorations_center', None) or [])
    print(f'[lparty stats] debug row={type(row).__name__} '
          f'buttons={len(buttons)} cells={len(decorations)} '
          f'header={len(header)}')
    for decoration in header[:4]:
        text = getattr(decoration, 'text', None)
        print(f'[lparty stats] debug header_decoration='
              f'{type(decoration).__name__} text={type(text).__name__} '
              f'position={getattr(decoration, "position", None)}')


def _decode(result: Any) -> Any:
    if isinstance(result, bytes) and _hostui is not None:
        try:
            return _hostui.decode_response(result)
        except Exception:
            return None
    return result


def fetch_page(request: Any, callback: Callable[[Any], None]) -> None:
    """Fetch a host-ui page and pass the response back.

        Works whether we are the host (served locally) or a client (asked
        over the game connection and decoded when it arrives)
    """
    classic = bui.app.classic
    host_ui = getattr(classic, 'host_ui', None) if classic is not None else None
    if host_ui is None:
        callback(None)
        return
    future: concurrent.futures.Future[Any] = concurrent.futures.Future()
    try:
        host_ui.submit_request(request, future)
    except Exception:
        callback(None)
        return
    _poll_future(future, callback)


def _poll_future(
    future: concurrent.futures.Future[Any], callback: Callable[[Any], None]
) -> None:
    attempts = [0]

    def _poll() -> None:
        if not future.done():
            attempts[0] += 1
            if attempts[0] > 100:
                callback(None)
            else:
                babase.apptimer(0.1, _poll)
            return
        try:
            result = future.result()
        except Exception:
            result = None
        callback(_decode(result))

    babase.apptimer(0.1, _poll)


def fetch_stats_page(callback: Callable[[Any], None]) -> None:
    """Get the host's stats page, as a doc-ui response, and pass it back.

    Synchronous when we are the host; otherwise it asks our host and
    polls the reply, giving callback(None) if there is no host-ui or
    the host does not answer in time
    """
    classic = bui.app.classic
    host_ui = getattr(classic, 'host_ui', None) if classic is not None else None
    if host_ui is None or _hroutes is None:
        callback(None)
        return
    if bs.get_foreground_host_session() is not None:
        try:
            callback(host_ui.stats_page.build(_hroutes.Stats()))
        except Exception:
            callback(None)
        return

    future: concurrent.futures.Future[Any] = concurrent.futures.Future()
    try:
        host_ui.submit_request(_hroutes.Stats().request(), future)
    except Exception:
        callback(None)
        return

    _poll_future(future, callback)


# REMOVE THIS..
def print_stats_page() -> None:
    """Print the stats table to the console"""

    def _print(response: Any) -> None:
        if response is None:
            print('[lparty stats] no page available')
            return
        columns, players = parse_stats_page(response)
        print(f'[lparty stats] columns={columns}')
        if not columns:
            _debug_dump(response)
            return
        for player in players:
            print(f'[lparty stats] {player}')

    fetch_stats_page(_print)


def maybe_print_stats() -> None:
    if PRINT_ON_OPEN:
        print_stats_page()


_ROW_HEIGHT = 34.0
_ICON_WIDTH = 34.0
_ICON_SIZE = 28.0
_NAME_WIDTH = 150.0

# Column labels by how many columns the host's page shows
_COLUMN_KEYS = {
    1: ('Stats.player',),
    2: ('Stats.player', 'Stats.ping'),
    3: ('Stats.player', 'Stats.ping', 'Stats.account'),
    5: (
        'Stats.player',
        'Stats.score',
        'Stats.kills',
        'Stats.deaths',
        'Stats.ping',
    ),
    6: (
        'Stats.player',
        'Stats.account',
        'Stats.score',
        'Stats.kills',
        'Stats.deaths',
        'Stats.ping',
    ),
}


class StatsWindow:
    """The party's stats table, drawn with the mod's own theme"""

    _active: StatsWindow | None = None

    def __init__(self, source_widget: Any = None) -> None:
        if StatsWindow._active is not None:
            StatsWindow._active.close()
        StatsWindow._active = self

        self.theme = _theme
        self.root: Any = None
        self._columns: list[str] = []
        self._players: list[dict[str, Any]] = []
        self._labels: list[str] = []
        self._status: Any = None
        self._scroll: Any = None
        self._content: Any = None
        self._header_widgets: list[Any] = []
        self._body_height = 0.0
        self._content_width = 0.0
        self._create_ui(source_widget)
        self._load()

    def _create_ui(self, source_widget: Any) -> None:
        uiscale = bui.app.ui_v1.uiscale
        is_small = uiscale is babase.UIScale.SMALL
        is_medium = uiscale is babase.UIScale.MEDIUM
        width = 560.0 if is_small else 720.0
        height = 400.0 if is_small else (500.0 if is_medium else 540.0)
        scale = 1.1 if is_small else 0.9 if is_medium else 0.75

        self._width = width
        self._height = height
        self._content_width = width - (85.0 if is_small else 100.0)
        self._body_height = height - 150.0

        origin = None
        if source_widget is not None:
            try:
                if source_widget.exists():
                    origin = source_widget.get_screen_space_center()
            except Exception:
                origin = None

        self.root = popup_container_widget(
            width=width,
            height=height,
            uiscale=uiscale,
            on_outside_click_call=self.close,
            color=self.theme.get_color('COLOR_BACKGROUND'),
            scale=scale,
            scale_origin_stack_offset=origin,
        )

        back_button = obw(
            parent=self.root,
            position=(30 if is_small else 46, height - 62),
            size=(38, 38),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=self.theme.get_color('COLOR_BUTTON'),
            textcolor=self.theme.get_color('COLOR_PRIMARY'),
            enable_sound=False,
            on_activate_call=self.close,
        )
        ocw(edit=self.root, cancel_button=back_button)

        tw(
            parent=self.root,
            text=get_lang_text('Menu.stats'),
            color=self.theme.get_color('COLOR_PRIMARY'),
            position=(width * 0.5, height - (38 if is_small else 34)),
            size=(0, 0),
            h_align='center',
            v_align='center',
            scale=1.2,
            max_height=40,
        )

        self._status = tw(
            parent=self.root,
            text=get_lang_text('Stats.loading'),
            color=self.theme.get_color('COLOR_TERTIARY'),
            position=(width * 0.5, height * 0.45),
            size=(0, 0),
            h_align='center',
            v_align='center',
            scale=1.0,
            maxwidth=width - 80,
            max_height=30,
        )

        self._scroll = bui.scrollwidget(
            parent=self.root,
            size=(self._content_width + 30, self._body_height),
            position=(30, 45),
            border_opacity=0.3,
            color=self.theme.get_color('COLOR_ACCENT'),
        )
        self._content = ocw(
            parent=self._scroll,
            size=(self._content_width, self._body_height),
            background=False,
        )

    def _load(self) -> None:
        fetch_stats_page(self._on_page)

    def _on_page(self, response: Any) -> None:
        if self.root is None or not self.root.exists():
            return
        if response is None:
            self._set_status(get_lang_text('Stats.unavailable'))
            return
        try:
            columns, players = parse_stats_table(response)
        except Exception:
            columns, players = [], []
        if not columns:
            self._set_status(get_lang_text('Stats.unavailable'))
            return
        if not players:
            self._set_status(get_lang_text('Stats.empty'))
            return
        self._columns = columns
        self._players = players
        self._labels = self._labels_for(columns)
        self._status = self._delete_widget(self._status)
        self._populate()

    def _labels_for(self, columns: list[str]) -> list[str]:
        keys = _COLUMN_KEYS.get(len(columns))
        if keys is None:
            return list(columns)
        return [get_lang_text(key) for key in keys]

    def _set_status(self, text: str) -> None:
        try:
            bui.scrollwidget(edit=self._scroll, scrollbar_visible=False)
        except Exception:
            pass
        self._status = self._delete_widget(self._status)
        self._status = tw(
            parent=self.root,
            text=text,
            color=self.theme.get_color('COLOR_TERTIARY'),
            position=(self._width * 0.5, self._height * 0.45),
            size=(0, 0),
            h_align='center',
            v_align='center',
            scale=1.0,
            maxwidth=self._width - 80,
            max_height=30,
        )

    def _populate(self) -> None:
        for widget in self._header_widgets:
            self._delete_widget(widget)
        self._header_widgets = []

        count = len(self._columns)
        values = max(1, count - 1)
        column_gap = 5.0
        value_width = max(
            60.0,
            (
                self._content_width
                - _ICON_WIDTH
                - _NAME_WIDTH
                - 10.0
                - (values - 1) * column_gap
            ) / values,
        )
        header_y = self._height - (92 if self._width < 600 else 96)
        left = 30.0

        self._header_widgets.append(
            tw(
                parent=self.root,
                text=self._labels[0],
                color=self.theme.get_color('COLOR_TERTIARY'),
                position=(left + _ICON_WIDTH, header_y),
                size=(_NAME_WIDTH, 18),
                h_align='left',
                v_align='center',
                maxwidth=_NAME_WIDTH - 6,
                scale=0.72,
            )
        )
        for index, label in enumerate(self._labels[1:]):
            self._header_widgets.append(
                tw(
                    parent=self.root,
                    text=label,
                    color=self.theme.get_color('COLOR_TERTIARY'),
                    position=(
                        left
                        + _ICON_WIDTH
                        + _NAME_WIDTH
                        + index * (value_width + column_gap),
                        header_y,
                    ),
                    size=(value_width, 18),
                    h_align='center',
                    v_align='center',
                    maxwidth=value_width - 4,
                    scale=0.72,
                )
            )

        content_height = max(
            self._body_height, _ROW_HEIGHT * len(self._players) + 10.0
        )
        try:
            bui.scrollwidget(
                edit=self._scroll,
                scrollbar_visible=content_height > self._body_height + 1.0,
            )
        except Exception:
            pass
        ocw(edit=self._content, size=(self._content_width, content_height))

        for index, player in enumerate(self._players):
            row = ocw(
                parent=self._content,
                size=(self._content_width, _ROW_HEIGHT),
                position=(0, content_height - (index + 1) * _ROW_HEIGHT),
                background=False,
            )
            create_player_icon(
                row,
                player,
                (2, (_ROW_HEIGHT - _ICON_SIZE) * 0.5),
                (_ICON_SIZE, _ICON_SIZE),
            )
            tw(
                parent=row,
                text=player.get(self._columns[0]) or '-',
                color=self.theme.get_color('COLOR_PRIMARY'),
                position=(_ICON_WIDTH - 7.0, 0),
                size=(_NAME_WIDTH, _ROW_HEIGHT),
                h_align='left',
                v_align='center',
                maxwidth=_NAME_WIDTH - 6,
                scale=0.75,
            )
            for value_index, column in enumerate(self._columns[1:]):
                value = player.get(column)
                tw(
                    parent=row,
                    text='-' if value is None else str(value),
                    color=self.theme.get_color('COLOR_SECONDARY'),
                    position=(
                        _ICON_WIDTH
                        - 7.0
                        + _NAME_WIDTH
                        + value_index * (value_width + column_gap),
                        0,
                    ),
                    size=(value_width, _ROW_HEIGHT),
                    h_align='center',
                    v_align='center',
                    maxwidth=value_width - 4,
                    scale=0.75,
                )

    @staticmethod
    def _delete_widget(widget: Any) -> None:
        try:
            if widget is not None and widget.exists():
                widget.delete()
        except Exception:
            pass
        return None

    def close(self) -> None:
        if StatsWindow._active is self:
            StatsWindow._active = None
        try:
            if self.root is not None and self.root.exists():
                ocw(edit=self.root, transition='out_scale')
        except Exception:
            pass
