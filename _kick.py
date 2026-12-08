# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from typing import Any

import babase
import bascenev1 as bs
import bauiv1 as bui
from bauiv1 import (
    containerwidget as ocw,
    buttonwidget as obw,
    textwidget as tw,
)

from ._misc import (
    popup_container_widget, wrap_text, apply_player_icon_to_button,
)
from ._storage import get_lang_text
from ._theme import _theme
from ._constants import V2_LOGO, special_char
from . import _stats

try:
    import bacommon.hostui as _hostui
    import bacommon.docui.routes.classichost as _hroutes
except Exception:
    _hostui = None
    _hroutes = None


def _norm(name: str) -> str:
    return ''.join(c for c in name if c.isalnum()).lower()


def normalize_name(name: str) -> str:
    return _norm(name)


def _account_label(name: str) -> str:
    if not name:
        return ''
    return name if V2_LOGO in name else f'{V2_LOGO}{name}'


def _first_number(text: str) -> int | None:
    import re

    match = re.search(r'\d+', text)
    return int(match.group()) if match else None


_REFUSAL_KEYS: dict[str, str] | None = None


def _refusal_keys() -> dict[str, str]:
    global _REFUSAL_KEYS
    if _REFUSAL_KEYS is not None:
        return _REFUSAL_KEYS
    result: dict[str, str] = {}
    try:
        from bascenev1 import _builtinassets, _classicassets

        session = _builtinassets.strings.session
        result = {
            session.kick_voting_disabled.evaluate(): 'Kick.disabled',
            _classicassets.strings.host_ui.player_gone.evaluate():
                'Kick.player_gone',
            session.kick_vote_cant_kick_self.evaluate():
                'Kick.cant_kick_self',
            session.kick_vote_cant_kick_admins.evaluate():
                'Kick.cant_kick_admin',
            session.vote_in_progress.evaluate(): 'Kick.vote_in_progress',
            session.kick_vote_not_enough_players.evaluate():
                'Kick.not_enough',
            _classicassets.strings.host_ui.no_kick_vote.evaluate():
                'Kick.no_vote',
        }
    except Exception:
        pass
    _REFUSAL_KEYS = result
    return result


def _translate_refusal(text: str) -> str | None:
    return get_lang_text(_refusal_keys()[text]) if text in _refusal_keys() else None


def _cooldown_seconds(text: str) -> int | None:
    seconds = _first_number(text)
    if seconds is None:
        return None
    try:
        from bascenev1 import _builtinassets

        template = _builtinassets.strings.session.vote_delay(
            seconds=seconds
        ).evaluate()
    except Exception:
        return None
    return seconds if template == text else None


def _translate_needed(text: str) -> str | None:
    count = _first_number(text)
    if count is None:
        return None
    key = 'Kick.votes_needed_one' if count == 1 else 'Kick.votes_needed'
    return get_lang_text(key).format(count=count)


def _parse_page(
    response: Any,
) -> tuple[str | None, str | None, str | None, str | None, list[Any]] | None:
    page = getattr(response, 'page', None)
    if page is None:
        return None
    packages = getattr(response, 'packages', None)
    literal = _stats._literal
    title = literal(getattr(page, 'title', None), packages)
    question = subtitle = footnote = None
    buttons: list[Any] = []
    for row in getattr(page, 'rows', None) or []:
        if question is None and getattr(row, 'title', None) is not None:
            question = literal(row.title, packages)
        if subtitle is None and getattr(row, 'subtitle', None) is not None:
            subtitle = literal(row.subtitle, packages)
        if footnote is None and getattr(row, 'footnote', None) is not None:
            footnote = literal(row.footnote, packages)
        for button in getattr(row, 'buttons', None) or []:
            label = literal(getattr(button, 'label', None), packages)
            if not label:
                continue
            action = getattr(button, 'action', None)
            buttons.append((
                label,
                getattr(action, 'request', None),
                bool(getattr(action, 'close_window', False)),
                bool(getattr(button, 'disabled', False)),
                bool(getattr(button, 'selected', False)),
            ))
    return title, question, subtitle, footnote, buttons


def is_default_kick_request(request: Any) -> bool:
    if _hroutes is None or request is None:
        return False
    try:
        return request.path == _hroutes.KickVote().request().path
    except Exception:
        return False


def get_active_vote_request() -> Any | None:
    if _hostui is None or _hroutes is None:
        return None
    classic = bui.app.classic
    host_ui = getattr(classic, 'host_ui', None) if classic is not None else None
    if host_ui is None:
        return None
    try:
        path = _hroutes.KickVote().request().path
        for button in host_ui.get_shown_buttons(
            _hostui.ButtonPlacement.PARTY_MENU
        ):
            if getattr(button.request, 'path', None) == path:
                return button.request
    except Exception:
        return None
    return None


def _name_from_text(text: str) -> str:
    text_norm = _norm(text)
    best = ''
    for entry in bs.get_game_roster():
        candidates = [entry.get('display_string') or '']
        for player in entry.get('players') or []:
            candidates.append(player.get('name_full') or '')
            candidates.append(player.get('name') or '')
        for name in candidates:
            norm = _norm(name)
            if (
                len(norm) >= 2
                and norm in text_norm
                and len(norm) > len(best)
            ):
                best = name
    return best


def get_active_vote_target_name() -> str:
    classic = bui.app.classic
    host_ui = getattr(classic, 'host_ui', None) if classic is not None else None
    if host_ui is None:
        return ''
    try:
        vote = getattr(getattr(host_ui, 'kick_votes', None), 'vote', None)
        name = getattr(vote, 'target_name', None)
        if isinstance(name, str) and name:
            return name
    except Exception:
        pass
    text = ''
    try:
        from copy import deepcopy

        from efro.dataclassio import dataclass_to_json

        state = getattr(host_ui, '_shown', None)
        notice = getattr(state, 'notice', None)
        if notice is not None:
            spec = deepcopy(notice)
            _stats._clear_lossy(spec)
            text = babase.LangStr(dataclass_to_json(spec)).evaluate()
    except Exception:
        text = ''
    if not text:
        return ''
    return _name_from_text(text)


_auto_kick: dict[str, str] | None = None
_auto_kick_next_attempt: float = 0.0
_auto_kick_voted_for: str = ''
_auto_kick_fetching: bool = False
_auto_kick_timer: Any = None
_auto_kick_wait_players: int = 0
_auto_kick_lookup_next: float = 0.0
_auto_kick_last_count: int = -1


def _auto_kick_match_keys() -> set[str]:
    if _auto_kick is None:
        return set()
    return {
        value for value in (
            _auto_kick.get('key', ''),
            _auto_kick.get('alt', ''),
            _auto_kick.get('lookup', ''),
        ) if value
    }


def _auto_kick_matches(name: str) -> bool:
    if _auto_kick is None or not name:
        return False
    return _norm(name) in _auto_kick_match_keys()


def _auto_kick_find(roster: list) -> Any | None:
    keys = _auto_kick_match_keys()
    if not keys:
        return None
    for entry in roster:
        names = [entry.get('display_string') or '']
        for player in entry.get('players') or []:
            names.append(player.get('name_full') or '')
            names.append(player.get('name') or '')
        for name in names:
            if name and _norm(name) in keys:
                return entry
    return None


def is_auto_kick_target(name: str) -> bool:
    if _auto_kick is None or not name:
        return False
    return _norm(name) == _auto_kick.get('key')


def set_auto_kick_target(name: str, player_name: str = '') -> None:
    global _auto_kick, _auto_kick_next_attempt, _auto_kick_voted_for
    global _auto_kick_wait_players, _auto_kick_lookup_next
    global _auto_kick_last_count
    if not name:
        return
    _auto_kick = {
        'key': _norm(name),
        'name': name,
        'alt': _norm(player_name) if player_name else '',
        'lookup': '',
    }
    _auto_kick_next_attempt = 0.0
    _auto_kick_voted_for = ''
    _auto_kick_wait_players = 0
    _auto_kick_lookup_next = 0.0
    _auto_kick_last_count = -1
    _ensure_auto_kick_timer()


def clear_auto_kick_target(name: str = '') -> None:
    global _auto_kick, _auto_kick_next_attempt, _auto_kick_voted_for
    global _auto_kick_wait_players, _auto_kick_lookup_next
    global _auto_kick_last_count
    if _auto_kick is None:
        return
    if name and not _auto_kick_matches(name):
        return
    _auto_kick = None
    _auto_kick_next_attempt = 0.0
    _auto_kick_voted_for = ''
    _auto_kick_wait_players = 0
    _auto_kick_lookup_next = 0.0
    _auto_kick_last_count = -1


def _ensure_auto_kick_timer() -> None:
    global _auto_kick_timer
    if _auto_kick_timer is not None:
        return
    _auto_kick_timer = babase.AppTimer(
        1.0, babase.CallStrict(_auto_kick_tick), repeat=True
    )


def _noop(_response: Any) -> None:
    return


def _auto_kick_lookup(roster: list) -> None:
    """Resolve the account name to a player name via the stats page"""
    global _auto_kick_lookup_next, _auto_kick_last_count
    if _auto_kick is None:
        return
    now = babase.apptime()
    if len(roster) != _auto_kick_last_count:
        _auto_kick_last_count = len(roster)
        _auto_kick_lookup_next = 0.0
    if now < _auto_kick_lookup_next:
        return
    _auto_kick_lookup_next = now + 6.0
    _stats.fetch_stats_page(_on_auto_kick_lookup)


def _on_auto_kick_lookup(response: Any) -> None:
    if _auto_kick is None or response is None:
        return
    try:
        columns, players = _stats.parse_stats_table(response)
    except Exception:
        return
    if not columns or len(columns) < 2:
        return
    key = _auto_kick.get('key', '')
    for player in players:
        account = player.get(columns[-1])
        if not isinstance(account, str) or not account:
            continue
        if _norm(account) != key:
            continue
        name = player.get(columns[0])
        if isinstance(name, str) and name:
            _auto_kick['lookup'] = _norm(name)
        return


def _auto_kick_tick() -> None:
    global _auto_kick_timer, _auto_kick_next_attempt
    global _auto_kick_voted_for, _auto_kick_fetching
    global _auto_kick_wait_players
    if _auto_kick is None:
        _auto_kick_timer = None
        return
    try:
        roster = list(bs.get_game_roster() or [])
    except Exception:
        return
    entry = _auto_kick_find(roster)
    if entry is None:
        _auto_kick_next_attempt = 0.0
        _auto_kick_voted_for = ''
        _auto_kick_lookup(roster)
        return
    active_name = get_active_vote_target_name()
    if active_name:
        _auto_kick_wait_players = 0
        if _auto_kick_matches(active_name):
            if (
                _auto_kick_voted_for != _norm(active_name)
                and _hroutes is not None
            ):
                _auto_kick_voted_for = _norm(active_name)
                _stats.fetch_page(
                    _hroutes.KickVoteCast(yes=True).request(), _noop
                )
        return
    _auto_kick_voted_for = ''
    if _auto_kick_wait_players:
        if len(roster) <= _auto_kick_wait_players:
            return
        _auto_kick_wait_players = 0
        _auto_kick_next_attempt = 0.0
    if _auto_kick_fetching or babase.apptime() < _auto_kick_next_attempt:
        return
    client_id = entry.get('client_id')
    if client_id is None or client_id == -1 or _hroutes is None:
        return
    _auto_kick_fetching = True
    _stats.fetch_page(
        _hroutes.KickVoteStart(client_id=client_id).request(),
        _on_auto_kick_start,
    )


def _on_auto_kick_start(response: Any) -> None:
    global _auto_kick_fetching, _auto_kick_next_attempt
    global _auto_kick_wait_players
    _auto_kick_fetching = False
    if _auto_kick is None:
        return
    delay = 20.0
    try:
        page = getattr(response, 'page', None)
        packages = getattr(response, 'packages', None)
        texts: list[str] = []
        if page is not None:
            texts.append(
                _stats._literal(getattr(page, 'title', None), packages)
            )
            for row in getattr(page, 'rows', None) or []:
                texts.append(
                    _stats._literal(getattr(row, 'subtitle', None), packages)
                )
                texts.append(
                    _stats._literal(getattr(row, 'title', None), packages)
                )
        for text in texts:
            if not text:
                continue
            seconds = _cooldown_seconds(text)
            if seconds is not None:
                delay = seconds + 2.0
                break
            key = _refusal_keys().get(text)
            if key == 'Kick.not_enough':
                try:
                    _auto_kick_wait_players = len(
                        bs.get_game_roster() or []
                    )
                except Exception:
                    _auto_kick_wait_players = 0
                delay = 30.0
                break
            if key in (
                'Kick.disabled', 'Kick.cant_kick_self', 'Kick.cant_kick_admin'
            ):
                clear_auto_kick_target()
                return
    except Exception:
        pass
    _auto_kick_next_attempt = babase.apptime() + delay


class KickWindow:
    """The kick vote page, drawn with the mod's own theme"""

    _active: KickWindow | None = None

    def __init__(
        self,
        client_id: int,
        target_name: str = '',
        source_widget: Any = None,
        request: Any = None,
    ) -> None:
        if KickWindow._active is not None:
            KickWindow._active.close()
        KickWindow._active = self

        self.theme = _theme
        self.root: Any = None
        self._closed = False
        self._client_id = client_id
        self._target_name = target_name
        self._account_name = target_name
        self._player: dict[str, Any] = {}
        self._name_widget: Any = None
        self._account_widget: Any = None
        self._auto_check: Any = None
        self._question = ''
        self._subtitle = ''
        self._footnote = ''
        self._buttons: list[Any] = []
        self._show_own_question = False
        self._subtitle_countdown: tuple[float, int] | None = None
        self._footnote_countdown: tuple[float, int] | None = None
        self._subtitle_widget: Any = None
        self._footnote_widget: Any = None
        self._countdown_timer: Any = None
        self._text_width = 0.0
        self._dynamic: list[Any] = []
        self._icon_button: Any = None
        self._request = request
        if self._request is None and _hroutes is not None:
            self._request = _hroutes.KickVote(client_id=client_id).request()
        self._refresh_request = self._request
        self._generation = 0
        self._create_ui(source_widget)
        if self._request is None:
            self._question = get_lang_text('Kick.unavailable')
            self._render()
            return
        if self._target_name:
            self._load_icon()
        self._load_page(self._request)
        self._countdown_timer = babase.AppTimer(
            1.0, babase.CallStrict(self._update_countdown), repeat=True
        )

    def _create_ui(self, source_widget: Any) -> None:
        uiscale = bui.app.ui_v1.uiscale
        is_small = uiscale is babase.UIScale.SMALL
        is_medium = uiscale is babase.UIScale.MEDIUM
        width = 480.0 if is_small else 560.0
        height = 300.0 if is_small else (330.0 if is_medium else 360.0)
        scale = 1.05 if is_small else 0.9 if is_medium else 0.75
        icon_size = 87.0 if is_small else 111.0
        icon_y = height - (197.0 if is_small else 237.0)
        icon_x = 30.0

        self._width = width
        self._height = height
        self._is_small = is_small
        self._is_medium = is_medium
        self._icon_size = icon_size
        self._icon_y = icon_y
        self._icon_x = icon_x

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
            position=(30 if is_small else 40, height - 58),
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
            text=get_lang_text('Kick.title_target'),
            color=self.theme.get_color('COLOR_PRIMARY'),
            position=(width * 0.5, height - (34 if is_small else 32)),
            size=(0, 0),
            h_align='center',
            v_align='center',
            scale=1.15,
            max_height=40,
        )

        if self._target_name:
            self._name_widget = tw(
                parent=self.root,
                text=self._target_name,
                color=self.theme.get_color('COLOR_SECONDARY'),
                position=(width * 0.5, height - (62 if is_small else 60)),
                size=(0, 0),
                h_align='center',
                v_align='center',
                maxwidth=width - 80,
                max_height=22,
                scale=0.8,
            )
        else:
            self._name_widget = tw(
                parent=self.root,
                text='',
                color=self.theme.get_color('COLOR_SECONDARY'),
                position=(width * 0.5, height - (62 if is_small else 60)),
                size=(0, 0),
                h_align='center',
                v_align='center',
                maxwidth=width - 80,
                max_height=22,
                scale=0.8,
            )

        self._icon_button = obw(
            parent=self.root,
            position=(icon_x, icon_y),
            size=(icon_size, icon_size),
            label='',
            texture=bui.gettexture('empty'),
            color=(1, 1, 1),
            enable_sound=True,
            on_activate_call=self._open_profile,
        )

        self._account_widget = tw(
            parent=self.root,
            text=_account_label(self._target_name),
            color=self.theme.get_color('COLOR_TERTIARY'),
            position=(
                icon_x + icon_size * 0.5,
                icon_y - (20.0 if is_small else 16.0),
            ),
            size=(0, 0),
            h_align='center',
            v_align='center',
            maxwidth=icon_size + 60,
            scale=0.55,
        )

        compact_check = self._height <= 330.5
        if compact_check:
            auto_y = 17.0 if self._height <= 300.5 else 27.0
            auto_size = (150, 24)
            auto_scale = 0.7
        else:
            auto_y = 45.0
            auto_size = (190, 30)
            auto_scale = 1.0
        self._auto_check = bui.checkboxwidget(
            parent=self.root,
            position=(30, auto_y),
            size=auto_size,
            scale=auto_scale,
            text=get_lang_text('Kick.auto'),
            value=is_auto_kick_target(self._account_name or self._target_name),
            color=self.theme.get_color('COLOR_BUTTON'),
            textcolor=self.theme.get_color('COLOR_PRIMARY'),
            on_value_change_call=self._on_auto_toggle,
        )

    def _detect_target_name(self) -> None:
        if self._target_name or not self._question:
            return
        question_norm = _norm(self._question)
        best = ''
        for entry in bs.get_game_roster():
            candidates = [entry.get('display_string') or '']
            for player in entry.get('players') or []:
                candidates.append(player.get('name_full') or '')
                candidates.append(player.get('name') or '')
            for name in candidates:
                norm = _norm(name)
                if (
                    len(norm) >= 2
                    and norm in question_norm
                    and len(norm) > len(best)
                ):
                    best = name
        if not best:
            return
        self._target_name = best
        self._account_name = best
        if self._auto_check is not None and self._auto_check.exists():
            bui.checkboxwidget(
                edit=self._auto_check, value=is_auto_kick_target(best)
            )
        if self._name_widget is not None and self._name_widget.exists():
            tw(edit=self._name_widget, text=best)
        if (
            self._account_widget is not None
            and self._account_widget.exists()
        ):
            tw(edit=self._account_widget, text=_account_label(best))
        self._load_icon()

    def _on_auto_toggle(self, value: bool) -> None:
        name = self._account_name or self._target_name
        if not name:
            try:
                if self._auto_check is not None and self._auto_check.exists():
                    bui.checkboxwidget(edit=self._auto_check, value=False)
            except Exception:
                pass
            return
        if value:
            set_auto_kick_target(name, self._target_name)
            clean = name.replace(V2_LOGO, '').strip()
            bui.screenmessage(
                get_lang_text('Kick.auto_on').format(name=clean),
                color=(1.0, 1.0, 1.0),
            )
        else:
            clear_auto_kick_target(name)

    def _open_profile(self) -> None:
        name = (self._account_name or self._target_name).replace(
            V2_LOGO, ''
        ).strip()
        if not name:
            bui.getsound('error').play()
            return
        try:
            from ._profile import ProfileSearchWindow

            ProfileSearchWindow(self.root, v2=name)
        except Exception as exc:
            print(f'[lparty stats] profile window failed: '
                  f'{type(exc).__name__}: {exc}')

    def _load_icon(self) -> None:
        def _on_stats(response: Any) -> None:
            if self._closed:
                return
            if response is None:
                self._draw_icon()
                return
            try:
                columns, players = _stats.parse_stats_table(response)
            except Exception:
                self._draw_icon()
                return
            if not columns:
                self._draw_icon()
                return
            names = {_norm(self._target_name)}
            for entry in bs.get_game_roster():
                if entry.get('client_id') != self._client_id:
                    continue
                names.add(_norm(entry.get('display_string') or ''))
                for player in entry.get('players') or []:
                    names.add(_norm(player.get('name_full') or ''))
                    names.add(_norm(player.get('name') or ''))
            names.discard('')
            for player in players:
                if _norm(player.get(columns[0]) or '') in names:
                    self._player = player
                    self._apply_player_names(player, columns)
                    break
            self._draw_icon()

        _stats.fetch_stats_page(_on_stats)

    def _apply_player_names(
        self, player: dict[str, Any], columns: list[str]
    ) -> None:
        player_name = player.get(columns[0])
        if isinstance(player_name, str) and player_name:
            if self._name_widget is not None and self._name_widget.exists():
                tw(edit=self._name_widget, text=player_name)
        account = player.get(columns[-1]) if len(columns) > 1 else None
        if (
            isinstance(account, str)
            and account
            and not account.replace(' ', '').isdigit()
            and self._account_widget is not None
            and self._account_widget.exists()
        ):
            old_name = self._account_name
            self._account_name = account
            tw(edit=self._account_widget, text=_account_label(account))
            if is_auto_kick_target(old_name):
                set_auto_kick_target(account, self._target_name)
            if self._auto_check is not None and self._auto_check.exists():
                bui.checkboxwidget(
                    edit=self._auto_check,
                    value=is_auto_kick_target(
                        self._account_name or self._target_name
                    ),
                )

    def _draw_icon(self) -> None:
        icon = self._player.get('_icon')
        if icon:
            self._create_icon_button(icon)
            return
        apply_player_icon_to_button(self._icon_button, self._player)

    def _create_icon_button(self, depiction: Any) -> None:
        try:
            if self._icon_button is not None and self._icon_button.exists():
                self._icon_button.delete()
        except Exception:
            pass
        try:
            self._icon_button = obw(
                parent=self.root,
                position=(self._icon_x, self._icon_y),
                size=(self._icon_size, self._icon_size),
                label='',
                texture=bui.gettexture('empty'),
                color=(1, 1, 1),
                depiction=depiction,
                enable_sound=True,
                on_activate_call=self._open_profile,
            )
        except Exception as exc:
            print(f'[lparty stats] icon button failed: '
                  f'{type(exc).__name__}: {exc}')

    def _load_page(self, request: Any) -> None:
        self._generation += 1
        generation = self._generation
        _stats.fetch_page(
            request, lambda response: self._on_page(response, generation)
        )

    def _on_page(self, response: Any, generation: int = 0) -> None:
        if self._closed or generation != self._generation:
            return
        parsed = _parse_page(response) if response is not None else None
        if parsed is None:
            self._question = get_lang_text('Kick.unavailable')
            self._subtitle = ''
            self._footnote = ''
            self._buttons = []
            self._show_own_question = False
            self._render()
            return
        _, question, subtitle, footnote, buttons = parsed
        self._question = question or ''
        self._detect_target_name()
        self._subtitle = subtitle or ''
        self._footnote = footnote or ''
        self._buttons = buttons
        self._subtitle_countdown = None
        self._footnote_countdown = None
        self._show_own_question = any(
            (getattr(request, 'path', '') or '').endswith('/kickvote')
            and getattr(getattr(request, 'method', None), 'value', None) == 'p'
            for _label, request, _close, _disabled, _selected in buttons
        )
        is_vote_page = (
            any(
                (getattr(request, 'path', '') or '').endswith(
                    '/kickvote/vote'
                )
                for _label, request, _close, _disabled, _selected in buttons
            )
            or (not self._show_own_question and bool(self._footnote))
        )
        if self._show_own_question:
            translated = _translate_refusal(self._subtitle)
            if translated is not None:
                self._subtitle = translated
            else:
                seconds = _cooldown_seconds(self._subtitle)
                if seconds is not None:
                    self._subtitle = ''
                    self._subtitle_countdown = (babase.apptime(), seconds)
        elif is_vote_page:
            self._subtitle = (
                _translate_needed(self._subtitle) or self._subtitle
            )
            seconds = _first_number(self._footnote)
            if seconds is not None:
                self._footnote = ''
                self._footnote_countdown = (babase.apptime(), seconds)
        else:
            translated = _translate_refusal(self._question)
            if translated is not None:
                self._subtitle = translated
            elif self._question:
                self._subtitle = self._question
            self._footnote = ''
        self._render()

        timed = getattr(response, 'timed_action', None)
        if timed is not None:
            self._refresh_request = (
                getattr(timed, 'request', None) or self._refresh_request
            )
            delay = getattr(response, 'timed_action_delay', None) or 1.0
            if self._show_own_question and (
                self._subtitle or self._subtitle_countdown is not None
            ):
                delay = float(delay) + 5.0
            babase.apptimer(
                max(0.5, float(delay)),
                lambda g=generation: self._refresh(g),
            )

    @staticmethod
    def _countdown_remaining(countdown: tuple[float, int]) -> int:
        start, seconds = countdown
        return max(0, int(seconds - (babase.apptime() - start)))

    def _update_countdown(self) -> None:
        try:
            if self._closed or self.root is None or not self.root.exists():
                self._countdown_timer = None
                return
        except Exception:
            return
        if self._subtitle_countdown is not None and self._subtitle_widget:
            try:
                if self._subtitle_widget.exists():
                    text = get_lang_text('Kick.cooldown').format(
                        seconds=self._countdown_remaining(
                            self._subtitle_countdown
                        )
                    )
                    text = '\n'.join(wrap_text(text, 30))
                    lines = text.count('\n') + 1
                    tw(
                        edit=self._subtitle_widget,
                        text=text,
                        size=(self._text_width, 22.0 * lines),
                    )
            except Exception:
                pass
        if self._footnote_countdown is not None and self._footnote_widget:
            try:
                if self._footnote_widget.exists():
                    tw(
                        edit=self._footnote_widget,
                        text=get_lang_text('Kick.time_left').format(
                            seconds=self._countdown_remaining(
                                self._footnote_countdown
                            )
                        ),
                    )
            except Exception:
                pass

    def _refresh(self, generation: int) -> None:
        if (
            self._closed
            or generation != self._generation
            or self.root is None
            or not self.root.exists()
        ):
            return
        if self._refresh_request is not None:
            self._load_page(self._refresh_request)

    def _render(self) -> None:
        for widget in self._dynamic:
            try:
                if widget.exists():
                    widget.delete()
            except Exception:
                pass
        self._dynamic = []

        is_small = self._is_small
        is_medium_layout = self._is_medium or abs(self._height - 330.0) < 1.0
        text_x = 95.0
        if is_small:
            subtitle_y = self._height - 154
            button_y = 69.0
            footnote_y = 24.0
            subtitle_x = text_x + 8.0
        else:
            subtitle_y = self._height - 179
            button_y = 94.0
            footnote_y = 65.0 if is_medium_layout else 28.0
            subtitle_x = text_x + 10.0
        text_width = self._width - text_x - 30.0
        self._text_width = text_width
        if self._subtitle:
            subtitle_text = self._subtitle
        else:
            subtitle_text = ''
        if self._subtitle_countdown is not None:
            subtitle_text = get_lang_text('Kick.cooldown').format(
                seconds=self._countdown_remaining(self._subtitle_countdown)
            )
        if not subtitle_text and self._show_own_question:
            subtitle_text = get_lang_text('Kick.hint')
        self._subtitle_widget = None
        if subtitle_text:
            subtitle_text = '\n'.join(wrap_text(subtitle_text, 30))
            subtitle_lines = subtitle_text.count('\n') + 1
            self._subtitle_widget = tw(
                parent=self.root,
                text=subtitle_text,
                color=self.theme.get_color('COLOR_SECONDARY'),
                position=(subtitle_x, subtitle_y),
                size=(text_width, 22.0 * subtitle_lines),
                h_align='center',
                v_align='center',
                maxwidth=text_width,
                scale=0.7,
            )
            self._dynamic.append(self._subtitle_widget)

        footnote_text = self._footnote
        if self._footnote_countdown is not None:
            footnote_text = get_lang_text('Kick.time_left').format(
                seconds=self._countdown_remaining(self._footnote_countdown)
            )
        self._footnote_widget = None
        if footnote_text:
            self._footnote_widget = tw(
                parent=self.root,
                text=footnote_text,
                color=self.theme.get_color('COLOR_TERTIARY'),
                position=(self._width * 0.5, footnote_y),
                size=(0, 0),
                h_align='center',
                v_align='center',
                maxwidth=self._width - 80,
                scale=0.65,
            )
            self._dynamic.append(self._footnote_widget)

        buttons = self._buttons or [
            ('', None, True, False, False)
        ]
        count = len(buttons)
        is_vote_row = count == 2 and not any(
            close for _label, _request, close, _disabled, _selected in buttons
        )
        button_height = 52.0
        if is_vote_row:
            if is_small:
                button_width = 130.0
                button_height = 44.0
                x = text_x + 65.0
            else:
                button_width = 150.0
                x = text_x + 75.0
            total = count * button_width + (count - 1) * 12.0
        else:
            button_width = min(200.0, (self._width - 90.0) / count - 12.0)
            total = count * button_width + (count - 1) * 12.0
            x = (self._width - total) * 0.5
            if count == 1:
                x += 40.0
        for index, (label, request, close, disabled, selected) in enumerate(
            buttons
        ):
            if is_vote_row:
                color = (0.2, 0.65, 0.3) if index == 0 else (0.7, 0.2, 0.2)
            else:
                color = self.theme.get_color('COLOR_BUTTON')
            if is_vote_row:
                position_y = button_y + (5.0 if is_small else 0.0)
            else:
                position_y = (
                    button_y - 12.0 if is_medium_layout else button_y
                )
            button = obw(
                parent=self.root,
                position=(x, position_y),
                size=(button_width, button_height),
                label=self._button_label(
                    label, request, close, selected, index, count
                ),
                color=color,
                textcolor=self.theme.get_color('COLOR_PRIMARY'),
                enabled=not disabled,
                enable_sound=not disabled,
                on_activate_call=bui.CallStrict(self._press, request, close),
            )
            self._dynamic.append(button)
            x += button_width + 12.0

    @staticmethod
    def _button_label(
        fallback: str,
        request: Any,
        close: bool,
        selected: bool,
        index: int = 0,
        count: int = 1,
    ) -> str:
        text = None
        if count == 2 and not close:
            text = get_lang_text('Kick.yes' if index == 0 else 'Kick.no')
        elif close:
            text = get_lang_text('Kick.close')
        elif request is not None:
            path = getattr(request, 'path', '') or ''
            method = getattr(getattr(request, 'method', None), 'value', None)
            args = getattr(request, 'args', None) or {}
            if path.endswith('/kickvote/vote'):
                text = get_lang_text(
                    'Kick.yes' if args.get('y') else 'Kick.no'
                )
            elif path.endswith('/kickvote') and method == 'p':
                text = get_lang_text('Kick.start')
        if text is None:
            text = fallback
        return ('\u2713 ' + text) if selected else text

    def _press(self, request: Any, close: bool) -> None:
        if close or request is None:
            self.close()
            return
        self._refresh_request = request
        self._load_page(request)

    def close(self) -> None:
        if KickWindow._active is self:
            KickWindow._active = None
        self._closed = True
        try:
            if self.root is not None and self.root.exists():
                ocw(edit=self.root, transition='out_scale')
        except Exception:
            pass
