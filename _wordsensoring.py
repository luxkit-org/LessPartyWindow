# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import os
import re
import threading
import urllib.error
import urllib.request
from enum import Enum
from typing import Callable, Optional, Set

import babase
import bauiv1 as bui

from ._constants import (
    WORD_CENSORING_DIRECTORY,
    CFG_NAME_WORD_CENSOR_ENABLED,
    CFG_NAME_WORD_CENSOR_LEVEL,
    CFG_NAME_WORD_CENSOR_STRATEGY,
)
from ._storage import lparty_config, update_lparty_config, get_lang_text
from ._theme import _theme
from ._misc import popup_container_widget, back_button, wrap_text

_BASE_URL = 'https://raw.githubusercontent.com/readme-SVG/Banned-words/refs/heads/main'

_LEVELS = ('normal', 'strict')
_LEVEL_DIRS = {
    'normal': 'Banned-words-list',
    'strict': 'Hard-Banned-words-list',
}

LANGUAGE_NAMES = {
    'ar': 'Arabic', 'bn': 'Bengali', 'cs': 'Czech', 'da': 'Danish', 'de': 'German',
    'el': 'Greek', 'eo': 'Esperanto', 'es': 'Spanish', 'fa': 'Persian', 'fi': 'Finnish',
    'fil': 'Filipino', 'fr': 'French', 'ga': 'Irish', 'gu': 'Gujarati', 'he': 'Hebrew',
    'hi': 'Hindi', 'hu': 'Hungarian', 'id': 'Indonesian', 'it': 'Italian', 'ja': 'Japanese',
    'kab': 'Kabyle', 'kk': 'Kazakh', 'kn': 'Kannada', 'ko': 'Korean', 'ms': 'Malay',
    'nl': 'Dutch', 'no': 'Norwegian', 'pl': 'Polish', 'pt': 'Portuguese', 'ro': 'Romanian',
    'ru': 'Russian', 'sv': 'Swedish', 'ta': 'Tamil', 'th': 'Thai', 'tlh': 'Klingon',
    'tr': 'Turkish', 'uk': 'Ukrainian', 'vi': 'Vietnamese', 'zh': 'Chinese',
}

SPECIAL_IDS = ('emoji', 'flags_all', 'federal_government', 'placeholder')

DEFAULT_LANGUAGES = ('en', 'es')

_mem_lock = threading.Lock()
_regex_cache: dict = {}
_entries_cache: dict = {}
_downloaded_cache: dict = {}


def _level_dir(level: str) -> str:
    return os.path.join(WORD_CENSORING_DIRECTORY, _LEVEL_DIRS.get(level, 'Banned-words-list'))


def _file_path(level: str, language: str) -> str:
    return os.path.join(_level_dir(level), f'{language}.txt')


def is_enabled() -> bool:
    return bool(lparty_config.get(CFG_NAME_WORD_CENSOR_ENABLED, False))


def set_enabled(value: bool) -> None:
    update_lparty_config(CFG_NAME_WORD_CENSOR_ENABLED, bool(value))


def get_level() -> str:
    level = lparty_config.get(CFG_NAME_WORD_CENSOR_LEVEL, 'normal')
    return level if level in _LEVELS else 'normal'


def set_level(value: str) -> None:
    update_lparty_config(CFG_NAME_WORD_CENSOR_LEVEL, value if value in _LEVELS else 'normal')


def get_strategy() -> str:
    strategy = lparty_config.get(CFG_NAME_WORD_CENSOR_STRATEGY, 'full')
    return strategy if strategy in ('full', 'partial') else 'full'


def set_strategy(value: str) -> None:
    update_lparty_config(CFG_NAME_WORD_CENSOR_STRATEGY, value if value in ('full', 'partial') else 'full')


def get_supported_languages() -> dict:
    """All recognized language metadata."""
    return dict(LANGUAGE_NAMES)


def get_available_languages() -> list:
    """Identifiers available for download, languages first then special lists."""
    return list(LANGUAGE_NAMES) + list(SPECIAL_IDS)


def is_special_identifier(identifier: str) -> bool:
    return identifier in SPECIAL_IDS


def _parse_entries(raw: str) -> Set[str]:
    out: Set[str] = set()
    for line in raw.splitlines():
        entry = line.strip()
        if entry:
            out.add(entry)
    return out


def _is_valid_file(path: str) -> bool:
    if not os.path.isfile(path):
        return False
    try:
        if os.path.getsize(path) == 0:
            return False
        with open(path, encoding='utf-8') as f:
            raw = f.read()
        return bool(_parse_entries(raw))
    except Exception:
        return False


def is_language_downloaded(language: str, level: str = 'normal') -> bool:
    if level not in _LEVELS:
        level = 'normal'
    key = (level, language)
    with _mem_lock:
        cached = _downloaded_cache.get(key)
    if cached is not None:
        return cached
    valid = _is_valid_file(_file_path(level, language))
    with _mem_lock:
        _downloaded_cache[key] = valid
    return valid


def get_downloaded_languages(level: str = 'normal') -> list:
    if level not in _LEVELS:
        level = 'normal'
    return [
        lang for lang in get_available_languages()
        if is_language_downloaded(lang, level)
    ]


def _invalidate(level: str) -> None:
    with _mem_lock:
        _regex_cache.pop(level, None)
        for key in list(_entries_cache):
            if key[0] == level:
                _entries_cache.pop(key, None)
        for key in list(_downloaded_cache):
            if key[0] == level:
                _downloaded_cache.pop(key, None)


def refresh_caches() -> None:
    """Re-read disk state so manually deleted or invalid files are reflected."""
    with _mem_lock:
        _regex_cache.clear()
        _entries_cache.clear()
        _downloaded_cache.clear()


def _load_entries(level: str, language: str) -> Set[str]:
    key = (level, language)
    with _mem_lock:
        cached = _entries_cache.get(key)
    if cached is not None:
        return cached
    entries: Set[str] = set()
    if is_language_downloaded(language, level):
        try:
            with open(_file_path(level, language), encoding='utf-8') as f:
                entries = _parse_entries(f.read())
        except Exception:
            entries = set()
    with _mem_lock:
        _entries_cache[key] = entries
    return entries


def _get_regex(level: str):
    with _mem_lock:
        cached = _regex_cache.get(level)
    if cached is not None:
        return cached
    entries: Set[str] = set()
    for lang in get_downloaded_languages(level):
        entries |= _load_entries(level, lang)
    if not entries:
        return None
    pattern = r'(?<!\w)(?:' + '|'.join(re.escape(e) for e in sorted(entries)) + r')(?!\w)'
    try:
        compiled = re.compile(pattern, re.IGNORECASE)
    except re.error:
        return None
    with _mem_lock:
        _regex_cache[level] = compiled
    return compiled


def _partial_mask(word: str, replacement: str) -> str:
    n = len(word)
    if n <= 2:
        return replacement * n
    keep_start = 1 if n < 6 else 2
    keep_end = keep_start
    if n - keep_start - keep_end < 1:
        keep_end = max(0, n - keep_start - 1)
    mid_len = n - keep_start - keep_end
    return word[:keep_start] + replacement * mid_len + word[n - keep_end:]


def censor_text(
    text: str,
    level: Optional[str] = None,
    replacement: str = '*',
    languages: Optional[list] = None,
    strategy: Optional[str] = None,
) -> str:
    """Filter offensive words from a string.

    Works offline with previously downloaded dictionaries. Returns the
    original string unchanged when filtering is disabled or no dictionaries
    are available.
    """
    if not text:
        return text
    if not is_enabled():
        return text
    if level is None:
        level = get_level()
    if strategy is None:
        strategy = get_strategy()
    regex = _get_regex(level)
    if regex is None:
        return text

    def _repl(match: re.Match) -> str:
        word = match.group(0)
        if strategy == 'partial':
            return _partial_mask(word, replacement)
        return replacement * len(word)

    return regex.sub(_repl, text)


def download_language(language: str, level: str = 'normal', force: bool = False) -> bool:
    if level not in _LEVELS:
        level = 'normal'
    path = _file_path(level, language)
    if not force and is_language_downloaded(language, level):
        return True
    url = f'{_BASE_URL}/{_LEVEL_DIRS[level]}/{language}.txt'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'LuxWordCensor/1.0'})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
        text = raw.decode('utf-8')
    except Exception:
        return False
    if not text.strip() or not _parse_entries(text):
        return False
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = path + '.tmp'
        with open(tmp_path, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp_path, path)
    except Exception:
        return False
    _invalidate(level)
    return True


def download_all_languages(level: str = 'normal', force: bool = False) -> dict:
    if level not in _LEVELS:
        level = 'normal'
    results = {}
    for lang in get_available_languages():
        results[lang] = download_language(lang, level, force)
    return results


def ensure_default_dictionaries(callback: Optional[Callable[[bool], None]] = None) -> None:
    """Download English and Spanish for both levels if missing, then notify."""
    results = []
    for level in _LEVELS:
        for lang in DEFAULT_LANGUAGES:
            results.append(download_language(lang, level))
    ok = all(results)
    if callback is not None:
        callback(ok)


class _WordCensorTab(Enum):
    NORMAL = 'normal'
    STRICT = 'strict'


class WordCensorManagerPopup:
    """Manage downloaded word dictionaries and the active filtering level"""

    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 440
        self._height = 380
        self._column: Optional[bui.Widget] = None
        self._level = get_level()

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
            scale=(
                1.0 if uiscale is babase.UIScale.SMALL else
                1.15 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(28, self._height - 59),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 46),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('WordCensor.title'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width - 200,
        )

        from bauiv1lib.tabs import TabRow
        _current_tab = _WordCensorTab(self._level)
        self._level_tab = TabRow(
            self._root_widget,
            [
                (_WordCensorTab.NORMAL, bui.Lstr(value=get_lang_text('WordCensor.normalLevel'))),
                (_WordCensorTab.STRICT, bui.Lstr(value=get_lang_text('WordCensor.strictLevel'))),
            ],
            idprefix='word_censor_level',
            size=(self._width - 56, 33),
            pos=(27, self._height - 123),
            on_select_call=self._set_tab,
        )
        self._level_tab.update_appearance(_current_tab)
        self._update_tab_colors()

        self._download_all_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(self._width - 150, self._height - 29),
            size=(120, 26),
            label=get_lang_text('WordCensor.downloadAll'),
            color=(0.2, 0.4, 0.2),
            textcolor=(0.8, 1.0, 0.8),
            text_scale=0.7,
            enable_sound=True,
            on_activate_call=self._confirm_download_all,
        )

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 40),
            size=(self._width - 60, self._height - 160),
            highlight=False,
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        refresh_caches()
        self._rebuild()
        self._update_download_all_btn()

        def _ensure_defaults() -> None:
            ensure_default_dictionaries()

            def _apply() -> None:
                if self._root_widget.exists():
                    self._rebuild()
                    self._update_download_all_btn()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_ensure_defaults, daemon=True).start()

    def _update_download_all_btn(self) -> None:
        all_done = all(
            is_language_downloaded(code, self._level)
            for code in get_supported_languages()
        )
        if all_done:
            if self._download_all_btn is not None and self._download_all_btn.exists():
                self._download_all_btn.delete()
                self._download_all_btn = None
        elif self._download_all_btn is None or not self._download_all_btn.exists():
            self._download_all_btn = bui.buttonwidget(
                parent=self._root_widget,
                position=(self._width - 150, self._height - 29),
                size=(120, 26),
                label=get_lang_text('WordCensor.downloadAll'),
                color=(0.2, 0.4, 0.2),
                textcolor=(0.8, 1.0, 0.8),
                text_scale=0.7,
                enable_sound=True,
                on_activate_call=self._confirm_download_all,
            )

    def _update_tab_colors(self) -> None:
        accent = _theme.get_color('COLOR_ACCENT')
        button = _theme.get_color('COLOR_BUTTON')
        primary = _theme.get_color('COLOR_PRIMARY')
        for tab_id, tab in self._level_tab.tabs.items():
            is_selected = tab_id.value == self._level
            bui.buttonwidget(
                edit=tab.button,
                color=accent if is_selected else button,
                textcolor=primary,
            )

    def _set_tab(self, tab_id: _WordCensorTab) -> None:
        set_level(tab_id.value)
        self._level = tab_id.value
        self._level_tab.update_appearance(tab_id)
        self._update_tab_colors()
        self._rebuild()
        self._update_download_all_btn()

    def _rebuild(self) -> None:
        if self._column is not None and self._column.exists():
            self._column.delete()
        self._column = bui.columnwidget(
            parent=self._scroll,
            border=2,
            left_border=-25,
            margin=4,
        )
        row_w = self._width - 60 - 8
        for code, name in get_supported_languages().items():
            downloaded = is_language_downloaded(code, self._level)
            row = bui.containerwidget(
                parent=self._column,
                size=(row_w, 28),
                background=False,
            )
            bui.textwidget(
                parent=row,
                position=(0, 0),
                size=(row_w - 200, 28),
                text=f'{name} ({code})',
                h_align='left',
                v_align='center',
                scale=0.65,
                color=_theme.get_color('COLOR_PRIMARY'),
                maxwidth=row_w - 205,
            )
            if downloaded:
                bui.textwidget(
                    parent=row,
                    position=(row_w - 105, 0),
                    size=(110, 28),
                    text=get_lang_text('WordCensor.downloaded'),
                    h_align='center',
                    v_align='center',
                    scale=0.6,
                    color=(0.5, 1.0, 0.5),
                )
            else:
                bui.buttonwidget(
                    parent=row,
                    size=(104, 24),
                    position=(row_w - 105, 2),
                    label=get_lang_text('WordCensor.download'),
                    color=(0.2, 0.5, 0.2),
                    textcolor=(1.0, 1.0, 1.0),
                    icon=bui.gettexture('downButton'),
                    iconscale=0.8,
                    autoselect=True,
                    scale=0.85,
                    enable_sound=True,
                    on_activate_call=bui.CallPartial(self._download_lang, code),
                )

    def _download_lang(self, code: str) -> None:
        def _run() -> None:
            ok = download_language(code, self._level)

            def _apply() -> None:
                if ok:
                    bui.getsound('bellHigh').play()
                    name = get_supported_languages().get(code, code)
                    bui.screenmessage(
                        get_lang_text('WordCensor.downloadedMsg').format(lang=name),
                        color=(0.5, 1.0, 0.5),
                    )
                if self._root_widget.exists():
                    self._rebuild()
                    self._update_download_all_btn()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _confirm_download_all(self) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text='\n'.join(wrap_text(get_lang_text('WordCensor.confirmDownloadAll'), 55)),
            action=self._download_all,
            ok_text=get_lang_text('WordCensor.downloadAll'),
            cancel_text=bui.Lstr(resource='cancelText'),
            color=(1, 0.7, 0.5),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _download_all(self) -> None:
        from ._network import get_active_dm_window
        dm = get_active_dm_window()
        if dm is not None and getattr(dm, '_root_widget', None) is not None and dm._root_widget.exists():
            dm._show_censor_island(
                get_lang_text('WordCensor.downloadingTitle'),
                get_lang_text('WordCensor.downloadingAll'),
            )

        def _run() -> None:
            download_all_languages(self._level)

            def _apply() -> None:
                if dm is not None and getattr(dm, '_root_widget', None) is not None and dm._root_widget.exists():
                    dm._dismiss_censor_island()
                if self._root_widget.exists():
                    self._rebuild()
                    self._update_download_all_btn()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()