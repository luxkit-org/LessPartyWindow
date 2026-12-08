# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from ._constants import (
    CFG_NAME_COLOR_BACKGROUND, CFG_NAME_COLOR_SECONDARY,
    CFG_NAME_COLOR_TERTIARY, CFG_NAME_COLOR_PRIMARY,
    CFG_NAME_COLOR_ACCENT, CFG_NAME_COLOR_BUTTON,
)
from ._translations import Translate_Texts
from ._storage import lparty_config, load_lparty_config, get_app_lang_as_id

class BorderWindow:
    """
        I could delete this; I don't use it anymore...
    """

    class BorderInfo:
        def __init__(self, size: tuple, position: tuple) -> None:
            self.size = size
            self.position = position

    def __init__(self, window_size: tuple,
                 border_thickness: int = 4,
                 top_extra: int = 4) -> None:
        self.window_width, self.window_height = window_size
        self.border_thickness = border_thickness
        self.top_extra = top_extra

        self.border_left = self._make_border(
            size=(border_thickness, self.window_height),
            position=(0, 0)
        )
        self.border_top = self._make_border(
            size=(self.window_width + top_extra, border_thickness),
            position=(0, self.window_height)
        )
        self.border_right = self._make_border(
            size=(border_thickness, self.window_height),
            position=(self.window_width, 0)
        )
        self.border_bottom = self._make_border(
            size=(self.window_width, border_thickness),
            position=(0, 0)
        )

    def _make_border(self, size: tuple, position: tuple) -> BorderInfo:
        return BorderWindow.BorderInfo(size=size, position=position)


class ReactiveTheme:
    """Manages theme colors and notifies subscribers"""

    def __init__(self) -> None:
        self._callbacks: dict = {}
        self._colors: dict = {}
        self._load_initial_colors()

    def _load_initial_colors(self) -> None:
        if not lparty_config:
            load_lparty_config()
        cfg = lparty_config
        self._colors = {
            'COLOR_BACKGROUND': tuple(cfg.get(CFG_NAME_COLOR_BACKGROUND, (0.11203703703703692, 0.0, 0.3055555555555556))),
            'COLOR_SECONDARY': tuple(cfg.get(CFG_NAME_COLOR_SECONDARY, (0.662574074074074, 0.62, 0.7361111111111112))),
            'COLOR_TERTIARY': tuple(cfg.get(CFG_NAME_COLOR_TERTIARY, (0.4849814814814814, 0.42, 0.5972222222222222))),
            'COLOR_PRIMARY': tuple(cfg.get(CFG_NAME_COLOR_PRIMARY, (0.8934444444444445, 0.88, 0.9166666666666666))),
            'COLOR_ACCENT': tuple(cfg.get(CFG_NAME_COLOR_ACCENT, (0.28055555555555517, 0.0, 1.0))),
            'COLOR_BUTTON': tuple(cfg.get(CFG_NAME_COLOR_BUTTON, (0.19203703703703692, 0.08, 0.3855555555555556))),
        }

    def get_color(self, color_name: str) -> tuple:
        return self._colors.get(color_name, (1.0, 1.0, 1.0))

    def get_color_lambda(self, color_name: str):
        return lambda: self._colors.get(color_name)

    def subscribe(self, color_name: str, callback) -> None:
        if color_name not in self._callbacks:
            self._callbacks[color_name] = []
        self._callbacks[color_name].append(callback)

    def unsubscribe(self, color_name: str, callback) -> None:
        if color_name in self._callbacks and callback in self._callbacks[color_name]:
            self._callbacks[color_name].remove(callback)

    def update_colors(self, colors_dict: dict) -> None:
        changed = []
        for color_name, new_color in colors_dict.items():
            if color_name in self._colors and self._colors[color_name] != new_color:
                self._colors[color_name] = new_color
                changed.append(color_name)

        for color_name in changed:
            if color_name in self._callbacks:
                for callback in self._callbacks[color_name][:]:
                    try:
                        callback(self._colors[color_name])
                    except Exception as e:
                        print(f'Error in callback of {color_name}: {e}')

    def refresh_from_config(self) -> None:
        old_colors = self._colors.copy()
        self._load_initial_colors()

        changed = [name for name, color in self._colors.items()
                   if old_colors.get(name) != color]

        for color_name in changed:
            if color_name in self._callbacks:
                for callback in self._callbacks[color_name][:]:
                    try:
                        callback(self._colors[color_name])
                    except Exception as e:
                        print(f'Error in callback of {color_name}: {e}')


class ReactiveLanguage:

    def __init__(self) -> None:
        self._callbacks: dict = {}
        self._texts: dict = {}
        self._current_lang = 'en'
        self._load_initial_texts()

    def _load_initial_texts(self) -> None:
        if not lparty_config:
            load_lparty_config()
        self._current_lang = get_app_lang_as_id()
        self._load_language_texts(self._current_lang)

    def _load_language_texts(self, lang_id: str) -> None:
        self._texts = {}
        for text_key, translations in Translate_Texts.items():
            text = translations.get(lang_id, translations.get('en', f'[{text_key}]'))
            self._texts[text_key] = text

    def get_text(self, text_key: str, default: str | None = None) -> str:
        """Return current text for key"""
        return self._texts.get(text_key, default or f'[{text_key}]')

    def get_text_lambda(self, text_key: str, default: str | None = None):
        """Return a lambda that always returns the current text"""
        return lambda: self._texts.get(text_key, default or f'[{text_key}]')

    def subscribe(self, text_key: str, callback) -> None:
        """Register callback to fire when the text for text_key changes"""
        if text_key not in self._callbacks:
            self._callbacks[text_key] = []
        self._callbacks[text_key].append(callback)

    def unsubscribe(self, text_key: str, callback) -> None:
        """Remove a previously registered callback"""
        if text_key in self._callbacks and callback in self._callbacks[text_key]:
            self._callbacks[text_key].remove(callback)

    def update_language(self, lang_id: str) -> None:
        """Switch language and notify subscribers of changed texts"""
        if lang_id == self._current_lang:
            return
        old_texts = self._texts.copy()
        self._current_lang = lang_id
        self._load_language_texts(lang_id)

        for text_key, callback_list in self._callbacks.items():
            old_text = old_texts.get(text_key)
            new_text = self._texts.get(text_key)
            if old_text != new_text:
                for callback in callback_list[:]:
                    try:
                        callback(new_text)
                    except Exception as e:
                        print(f'Error in callback of {text_key}: {e}')

    def refresh_from_config(self) -> None:
        old_lang = self._current_lang
        self._load_initial_texts()
        if old_lang != self._current_lang:
            for text_key, callback_list in self._callbacks.items():
                for callback in callback_list[:]:
                    try:
                        callback(self._texts.get(text_key, text_key))
                    except Exception as e:
                        print(f'Error in callback of {text_key}: {e}')

language: ReactiveLanguage = ReactiveLanguage()
theme: ReactiveTheme = ReactiveTheme()
_global_language = language
_global_theme = theme
_language = language
_theme = theme


class ReactiveVisibility:
    """
        This is similar to ReactiveTheme but for UI element visibility
        Keys are string identifiers like 'chat_view_button', 'server_manager'
        Values are booleans
    """

    def __init__(self) -> None:
        self._callbacks: dict[str, list] = {}
        self._states: dict[str, bool] = {}

    def get(self, key: str, default: bool = False) -> bool:
        return self._states.get(key, default)

    def subscribe(self, key: str, callback) -> None:
        if key not in self._callbacks:
            self._callbacks[key] = []
        self._callbacks[key].append(callback)

    def unsubscribe(self, key: str, callback) -> None:
        if key in self._callbacks and callback in self._callbacks[key]:
            self._callbacks[key].remove(callback)

    def update(self, key: str, value: bool) -> None:
        if self._states.get(key) == value:
            return
        self._states[key] = value
        for callback in self._callbacks.get(key, [])[:]:
            try:
                callback(value)
            except Exception as e:
                print(f'[visibility] error in callback for {key}: {e}')

    def update_many(self, states: dict[str, bool]) -> None:
        for key, value in states.items():
            self.update(key, value)


visibility = ReactiveVisibility()
_global_visibility = visibility