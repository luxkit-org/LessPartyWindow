# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from typing import List

import babase
import bauiv1 as bui

from ._storage import get_lang_text
from ._theme import _theme
from ._misc import wrap_text, back_button
from ._updater import VERSION, _read_show_changelog, _write_show_changelog

CHANGELOG: List[dict] = [
    {'version': '1.9.16', 'date': '2026-12-08', 'title_key': 'Changelog.v1916Title', 'body_key': 'Changelog.v1916Body'},
    {'version': '1.9.15', 'date': '2026-12-08', 'title_key': 'Changelog.v1915Title', 'body_key': 'Changelog.v1915Body'},
    {'version': '1.9.14', 'date': '2026-10-22', 'title_key': 'Changelog.v1914Title', 'body_key': 'Changelog.v1914Body'},
    {'version': '1.9.13', 'date': '2026-10-21', 'title_key': 'Changelog.v1913Title', 'body_key': 'Changelog.v1913Body'},
    {'version': '1.9.12', 'date': '2026-10-19', 'title_key': 'Changelog.v1912Title', 'body_key': 'Changelog.v1912Body'},
    {'version': '1.9.11', 'date': '2026-10-19', 'title_key': 'Changelog.v1911Title', 'body_key': 'Changelog.v1911Body'},
    {'version': '1.9.10', 'date': '2026-10-18', 'title_key': 'Changelog.v1910Title', 'body_key': 'Changelog.v1910Body'},
    {'version': '1.9.9', 'date': '2026-10-14', 'title_key': 'Changelog.v199Title', 'body_key': 'Changelog.v199Body'},
    {'version': '1.9.8', 'date': '2026-10-13', 'title_key': 'Changelog.v198Title', 'body_key': 'Changelog.v198Body'},
    {'version': '1.9.7', 'date': '2026-10-12', 'title_key': 'Changelog.v197Title', 'body_key': 'Changelog.v197Body'},
    {'version': '1.9.6', 'date': '2026-10-10', 'title_key': 'Changelog.v196Title', 'body_key': 'Changelog.v196Body'},
    {'version': '1.9.5', 'date': '2026-10-09', 'title_key': 'Changelog.v195Title', 'body_key': 'Changelog.v195Body'},
    {'version': '1.9.4', 'date': '2026-10-03', 'title_key': 'Changelog.v194Title', 'body_key': 'Changelog.v194Body'},
    {'version': '1.9.3', 'date': '2026-10-02', 'title_key': 'Changelog.v193Title', 'body_key': 'Changelog.v193Body'},
    {'version': '1.9.2', 'date': '2026-10-02', 'title_key': 'Changelog.v192Title', 'body_key': 'Changelog.v192Body'},
    {'version': '1.9.1', 'date': '2026-10-01', 'title_key': 'Changelog.v191Title', 'body_key': 'Changelog.v191Body'},
    {'version': '1.9.0', 'date': '2026-09-29', 'title_key': 'Changelog.v190Title', 'body_key': 'Changelog.v190Body'},
    {'version': '1.8.21', 'date': '2026-09-13', 'title_key': 'Changelog.v2221Title', 'body_key': 'Changelog.v2221Body'},
    {'version': '1.8.20', 'date': '2026-09-12', 'title_key': 'Changelog.v2220Title', 'body_key': 'Changelog.v2220Body'},
    {'version': '1.8.19', 'date': '2026-09-11', 'title_key': 'Changelog.v2219Title', 'body_key': 'Changelog.v2219Body'},
    {'version': '1.8.18', 'date': '2026-09-11', 'title_key': 'Changelog.v2218Title', 'body_key': 'Changelog.v2218Body'},
    {'version': '1.8.17', 'date': '2026-09-10', 'title_key': 'Changelog.v2217Title', 'body_key': 'Changelog.v2217Body'},
    {'version': '1.8.16', 'date': '2026-09-10', 'title_key': 'Changelog.v2216Title', 'body_key': 'Changelog.v2216Body'},
    {'version': '1.8.15', 'date': '2026-09-10', 'title_key': 'Changelog.v2215Title', 'body_key': 'Changelog.v2215Body'},
    {'version': '1.8.14', 'date': '2026-08-28', 'title_key': 'Changelog.v2211Title', 'body_key': 'Changelog.v2211Body'},
    {'version': '1.8.13', 'date': '2026-08-27', 'title_key': 'Changelog.v2210Title', 'body_key': 'Changelog.v2210Body'},
    {'version': '1.8.12', 'date': '2026-08-27', 'title_key': 'Changelog.v229Title', 'body_key': 'Changelog.v229Body'},
    {'version': '1.8.11', 'date': '2026-08-27', 'title_key': 'Changelog.v228Title', 'body_key': 'Changelog.v228Body'},
    {'version': '1.8.10', 'date': '2026-08-26', 'title_key': 'Changelog.v227Title', 'body_key': 'Changelog.v227Body'},
    {'version': '1.8.9', 'date': '2026-08-25', 'title_key': 'Changelog.v225Title', 'body_key': 'Changelog.v225Body'},
    {'version': '1.8.8', 'date': '2026-08-25', 'title_key': 'Changelog.v224Title', 'body_key': 'Changelog.v224Body'},
    {'version': '1.8.7', 'date': '2026-08-24', 'title_key': 'Changelog.v223Title', 'body_key': 'Changelog.v223Body'},
    {'version': '1.8.6', 'date': '2026-08-24', 'title_key': 'Changelog.v222Title', 'body_key': 'Changelog.v222Body'},
    {'version': '1.8.5', 'date': '2026-08-24', 'title_key': 'Changelog.v220Title', 'body_key': 'Changelog.v220Body'},
    {'version': '1.8.4', 'date': '2026-08-24', 'title_key': 'Changelog.v2128Title', 'body_key': 'Changelog.v2128Body'},
    {'version': '1.8.3', 'date': '2026-08-24', 'title_key': 'Changelog.v2127Title', 'body_key': 'Changelog.v2127Body'},
    {'version': '1.8.2', 'date': '2026-08-23', 'title_key': 'Changelog.v2126Title', 'body_key': 'Changelog.v2126Body'},
    {'version': '1.8.1', 'date': '2026-08-23', 'title_key': 'Changelog.v2125Title', 'body_key': 'Changelog.v2125Body'},
    {'version': '1.8.0', 'date': '2026-08-22', 'title_key': 'Changelog.v2124Title', 'body_key': 'Changelog.v2124Body'},
    {'version': '1.7.27', 'date': '2026-08-22', 'title_key': 'Changelog.v2123Title', 'body_key': 'Changelog.v2123Body'},
    {'version': '1.7.26', 'date': '2026-08-22', 'title_key': 'Changelog.v2122Title', 'body_key': 'Changelog.v2122Body'},
    {'version': '1.7.25', 'date': '2026-08-21', 'title_key': 'Changelog.v2121Title', 'body_key': 'Changelog.v2121Body'},
    {'version': '1.7.24', 'date': '2026-08-21', 'title_key': 'Changelog.v2120Title', 'body_key': 'Changelog.v2120Body'},
    {'version': '1.7.23', 'date': '2026-08-21', 'title_key': 'Changelog.v2119Title', 'body_key': 'Changelog.v2119Body'},
    {'version': '1.7.22', 'date': '2026-08-21', 'title_key': 'Changelog.v2118Title', 'body_key': 'Changelog.v2118Body'},
    {'version': '1.7.21', 'date': '2026-08-21', 'title_key': 'Changelog.v2117Title', 'body_key': 'Changelog.v2117Body'},
    {'version': '1.7.20', 'date': '2026-08-20', 'title_key': 'Changelog.v2116Title', 'body_key': 'Changelog.v2116Body'},
    {'version': '1.7.19', 'date': '2026-08-20', 'title_key': 'Changelog.v2115Title', 'body_key': 'Changelog.v2115Body'},
    {'version': '1.7.18', 'date': '2026-08-19', 'title_key': 'Changelog.v2114Title', 'body_key': 'Changelog.v2114Body'},
    {'version': '1.7.17', 'date': '2026-08-18', 'title_key': 'Changelog.v2113Title', 'body_key': 'Changelog.v2113Body'},
    {'version': '1.7.16', 'date': '2026-08-18', 'title_key': 'Changelog.v2111Title', 'body_key': 'Changelog.v2111Body'},
    {'version': '1.7.15', 'date': '2026-08-17', 'title_key': 'Changelog.v2110Title', 'body_key': 'Changelog.v2110Body'},
    {'version': '1.7.14', 'date': '2026-08-13', 'title_key': 'Changelog.v219Title', 'body_key': 'Changelog.v219Body'},
    {'version': '1.7.13', 'date': '2026-08-13', 'title_key': 'Changelog.v218Title', 'body_key': 'Changelog.v218Body'},
    {'version': '1.7.12', 'date': '2026-08-11', 'title_key': 'Changelog.v217Title', 'body_key': 'Changelog.v217Body'},
    {'version': '1.7.11', 'date': '2026-08-10', 'title_key': 'Changelog.v215Title', 'body_key': 'Changelog.v215Body'},
    {'version': '1.7.10', 'date': '2026-08-08', 'title_key': 'Changelog.v214Title', 'body_key': 'Changelog.v214Body'},
    {'version': '1.7.9', 'date': '2026-08-07', 'title_key': 'Changelog.v213Title', 'body_key': 'Changelog.v213Body'},
    {'version': '1.7.8', 'date': '2026-08-06', 'title_key': 'Changelog.v212Title', 'body_key': 'Changelog.v212Body'},
    {'version': '1.7.7', 'date': '2026-08-04', 'title_key': 'Changelog.v210Title', 'body_key': 'Changelog.v210Body'},
    {'version': '1.7.6', 'date': '2026-06-10', 'title_key': 'Changelog.v2050Title', 'body_key': 'Changelog.v2050Body'},
    {'version': '1.7.5', 'date': '2026-06-06', 'title_key': 'Changelog.v203Title', 'body_key': 'Changelog.v203Body'},
    {'version': '1.7.4', 'date': '2026-06-05', 'title_key': 'Changelog.v202Title', 'body_key': 'Changelog.v202Body'},
    {'version': '1.7.3', 'date': '2026-06-03', 'title_key': 'Changelog.v201Title', 'body_key': 'Changelog.v201Body'},
    {'version': '1.7.2', 'date': '2026-06-01', 'title_key': 'Changelog.v200Title', 'body_key': 'Changelog.v200Body'},
    {'version': '1.7.1', 'date': '2026-05-28', 'title_key': 'Changelog.v180Title', 'body_key': 'Changelog.v180Body'},
    {'version': '1.7.0', 'date': '2026-05-24', 'title_key': 'Changelog.v160Title', 'body_key': 'Changelog.v160Body'},
    {'version': '1.6.6', 'date': '2026-01-20', 'title_key': 'Changelog.v153Title', 'body_key': 'Changelog.v153Body'},
    {'version': '1.6.5', 'date': '2026-01-17', 'title_key': 'Changelog.v152Title', 'body_key': 'Changelog.v152Body'},
    {'version': '1.6.4', 'date': '2026-01-14', 'title_key': 'Changelog.v151Title', 'body_key': 'Changelog.v151Body'},
    {'version': '1.6.3', 'date': '2026-01-10', 'title_key': 'Changelog.v150Title', 'body_key': 'Changelog.v150Body'},
    {'version': '1.6.2', 'date': '2026-01-04', 'title_key': 'Changelog.v101Title', 'body_key': 'Changelog.v101Body'},
    {'version': '1.6.1', 'date': '2026-01-02', 'title_key': 'Changelog.v100Title', 'body_key': 'Changelog.v100Body'},
]

CURRENT_VERSION_COLOR = (1.0, 0.8, 0.2)


class ChangelogWindow(bui.Window):
    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 520
        self._height = 440
        self._content_w = self._width - 60

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=(
                    1.19 if uiscale is babase.UIScale.SMALL else
                    1.3 if uiscale is babase.UIScale.MEDIUM else 0.95
                ),
            )
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 22),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('Changelog.title'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width - 210,
        )

        self._show_changelog_on_update = _read_show_changelog()
        bui.checkboxwidget(
            parent=self._root_widget,
            position=(self._width - 141, self._height - 14),
            size=(160, 30),
            text=get_lang_text('Updater.keepMeUpdated'),
            value=self._show_changelog_on_update,
            scale=0.55,
            maxwidth=160,
            color=_theme.get_color('COLOR_PRIMARY'),
            on_value_change_call=self._set_show_changelog_on_update,
        )

        self._back_btn = back_button(
            parent=self._root_widget,
            position=(30, self._height - 38),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=self._back_btn)

        total_h = self._calc_total_height()
        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(25, 30),
            size=(self._width - 50, self._height - 80),
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._inner = bui.containerwidget(
            parent=self._scroll,
            size=(self._content_w, total_h),
            background=False,
        )

        self._build_entries()

        bui.getsound('swish').play()

    def _entry_title_text(self, entry: dict) -> str:
        title_text = get_lang_text(entry['title_key'])
        if entry['version'] == VERSION:
            title_text = f"{title_text}  ({get_lang_text('Changelog.currentVersion')})"
        return title_text

    def _calc_total_height(self) -> float:
        h = 8.0
        for i, entry in enumerate(CHANGELOG):
            if i > 0:
                h += 18
            full_title = f"{entry['version']} — {entry['date']} — {self._entry_title_text(entry)}"
            h += len(wrap_text(full_title, 60)) * 16 + 8
            body_text = get_lang_text(entry['body_key'])
            h += len(wrap_text(body_text, 72)) * 14 + 26
            if entry['version'] == VERSION:
                h += 30
        return max(h, 100.0)

    def _build_entries(self) -> None:
        y = self._calc_total_height() - 8

        for i, entry in enumerate(CHANGELOG):
            is_current = entry['version'] == VERSION

            if is_current:
                y -= 15

            if i > 0:
                y -= 18
                bui.imagewidget(
                    parent=self._inner,
                    size=(self._content_w - 20, 1),
                    position=(10, y + 20),
                    texture=bui.gettexture('white'),
                    color=_theme.get_color('COLOR_ACCENT'),
                )

            title_text = self._entry_title_text(entry)
            full_title = f"{entry['version']} — {entry['date']} — {title_text}"
            title_lines = wrap_text(full_title, 60)
            title_h = len(title_lines) * 16

            body_text = get_lang_text(entry['body_key'])
            body_lines = wrap_text(body_text, 72)
            body_h = len(body_lines) * 14

            if is_current:
                box_top = y + 14
                box_bottom = y - title_h - 8 - body_h - 14
                bui.imagewidget(
                    parent=self._inner,
                    size=(self._content_w - 10, box_top - box_bottom),
                    position=(0, box_bottom),
                    texture=bui.gettexture('white'),
                    color=CURRENT_VERSION_COLOR,
                    opacity=0.12,
                )

            y -= title_h
            bui.textwidget(
                parent=self._inner,
                position=(0, y),
                size=(0, 0),
                text='\n'.join(title_lines),
                scale=0.6,
                color=CURRENT_VERSION_COLOR if is_current else _theme.get_color('COLOR_PRIMARY'),
                flatness=1.0,
                h_align='left',
                v_align='bottom',
            )
            y -= 8

            y -= body_h
            bui.textwidget(
                parent=self._inner,
                position=(15, y - 10),
                size=(0, 0),
                text='\n'.join(body_lines),
                scale=0.5,
                color=_theme.get_color('COLOR_TERTIARY'),
                flatness=1.0,
                h_align='left',
                v_align='bottom',
            )
            y -= 26

            if is_current:
                y -= 15

    def _set_show_changelog_on_update(self, val: bool) -> None:
        self._show_changelog_on_update = bool(val)
        _write_show_changelog(val)

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
