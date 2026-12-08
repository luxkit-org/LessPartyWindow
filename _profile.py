# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

from threading import Thread
from typing import (
    Any, Optional
)

import babase
import bauiv1 as bui
from bauiv1 import (
    containerwidget as ocw,
    buttonwidget as obw,
    scrollwidget as sw,
    imagewidget as iw,
    textwidget as tw,
    gettexture as gt,
    getsound as gs,
    CallStrict,
    app as APP,
    clipboard_set_text as COPY,
)
from bauiv1lib.popup import PopupMenuWindow

from . import _assets
from ._constants import (
    special_char,
    CFG_NAME_FILTER_ACCOUNT, V2_LOGO, resolve_character_key,
    DISCORD_INVITE_URL,
)
from ._storage import (
    get_lang_text, lparty_config, load_lparty_config, update_lparty_config,
    load_friends, add_friend,
)
from ._info import get_all_players, update_player
from ._character import (
    show_character,
    parse_color as _parse_color,
    build_spaz_json,
    set_viewer_depiction,
    clear_viewer_depiction,
)
from ._misc import (
    TIP, spinner, error_display, wrap_text, popup_container_widget,
)
from ._theme import _theme, _language
from ._network import (
    api,
    _report_rate_limit,
)

def _sync_local_pb_id(profile_data: dict) -> None:
    pb_id = profile_data.get('account_pb')
    profile_name = profile_data.get('name', '')
    if not pb_id or not profile_name:
        return
    if not pb_id.startswith('pb-'):
        return

    all_players = get_all_players()
    candidates = [profile_name, V2_LOGO + profile_name, profile_name.replace(V2_LOGO, '')]
    for key in candidates:
        if key in all_players:
            record = all_players[key]
            if not record.get('pb_id') or record.get('pb_id') != pb_id:
                update_player(key, 'pb_id', pb_id)
            return


class ProfileSearchWindow:

    def __init__(self, source_widget, search=None, v2=None,
                 pb=None, id=None, name=None) -> None:
        self.theme = _theme
        self.language = _language

        self.passed_param: Optional[str] = None
        self.passed_value: Optional[str] = None
        self.profile_data = None
        self.loading = True
        self.error = None
        self.account_not_found = False
        self.is_preview = False

        params = []
        if search is not None:
            params.append(('search', search))
        if v2 is not None:
            params.append(('v2', v2))
        if pb is not None:
            params.append(('pb', pb))
        if id is not None:
            params.append(('id', id))
        if name is not None:
            params.append(('name', name))

        if len(params) == 1:
            self.passed_param, self.passed_value = params[0]
        elif not params:
            self.passed_param, self.passed_value = 'v2', 'less'
        else:
            self.passed_param, self.passed_value = params[0]

        self._create_ui(source_widget)
        self._fetch_profile_data()

    def _create_ui(self, source_widget) -> None:
        import babase
        uiscale = bui.app.ui_v1.uiscale
        is_small = uiscale is babase.UIScale.SMALL
        is_medium = uiscale is babase.UIScale.MEDIUM
        base_w = 460 if is_small else 560
        preview_w = 230 if is_small else 340
        gap = 15
        w = base_w + preview_w + gap
        h = 510 if is_small else (600 if is_medium else 650)
        self._w = w
        self._h = h
        self._is_small = is_small
        self._is_medium = is_medium
        self._preview_w = preview_w
        self._gap = gap
        self._info_w = base_w - 50
        self._title_x = w * 0.5
        scale = (
            1.3 if uiscale is babase.UIScale.SMALL else
            1.1 if uiscale is babase.UIScale.MEDIUM else 0.9
        )

        self.root = popup_container_widget(
            width=w,
            height=h,
            uiscale=uiscale,
            on_outside_click_call=self.close,
            color=self.theme.get_color('COLOR_BACKGROUND'),
            scale=scale,
            scale_origin_stack_offset=source_widget.get_screen_space_center(),
        )

        back_btn = bui.buttonwidget(
            parent=self.root,
            position=(46 if is_small else 60, h - 62),
            size=(38, 38),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=self.theme.get_color('COLOR_BUTTON'),
            textcolor=self.theme.get_color('COLOR_PRIMARY'),
            enable_sound=False,
            on_activate_call=self.close,
        )
        bui.containerwidget(edit=self.root, cancel_button=back_btn)

        self.title_widget = tw(
            parent=self.root,
            text=self.language.get_text('ProfileSearchWindow.profileSearch'),
            color=self.theme.get_color('COLOR_PRIMARY'),
            position=(self._title_x, h - (39 if is_small else 37)),
            size=(0, 0),
            h_align='center', v_align='center',
            scale=1.3,
            max_height=40,
        )

        self.status_widget = tw(
            parent=self.root,
            text=self.language.get_text('ProfileSearchWindow.loadingProfileData'),
            color=self.theme.get_color('COLOR_TERTIARY'),
            position=(w * 0.45, h * 0.45),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=w - 50
        )

        self.loading_spinner = None
        try:
            self.loading_spinner = spinner(
                parent=self.root,
                position=(w * 0.45 - 25, h * 0.45 - 75),
                size=(50, 50), color=(1, 1, 1), visible=True
            )
        except Exception as e:
            print(f'Error creating spinner: {e}')

        self.header_container = None
        self.main_scroll = None
        self.basic_info_widgets = []
        self.info_text_widgets = []
        self.error_display_widget = None
        self.add_friend_button = None

    def _create_profile_content(self) -> None:
        import babase
        is_small = bui.app.ui_v1.uiscale is babase.UIScale.SMALL
        h = self._h
        preview_w = self._preview_w
        content_x = 25 + preview_w + self._gap
        info_w = self._info_w
        preview_h = h - 120

        # Left column: live 3D character viewer.
        self.preview_container = ocw(
            parent=self.root, size=(preview_w, preview_h),
            position=(25, 40), background=False
        )

        self._viewer_supported = True
        try:
            from bauiv1 import _classiccatalogassets
            viewer_mask = _classiccatalogassets.textures.viewer_mask.get()
        except Exception:
            viewer_mask = 'viewerMask'
        try:
            self.character_widget = iw(
                parent=self.preview_container,
                size=(preview_w, preview_h), position=(0, 0),
                depiction='',
                depiction_key=f'party-profile-{self.passed_param}-{self.passed_value}',
                depiction_take_input=True,
                mask_texture=viewer_mask,
                depiction_frame_color=self.theme.get_color('COLOR_SECONDARY'),
                depiction_backing_color=self.theme.get_color('COLOR_BACKGROUND'),
            )
        except Exception as e:
            print(f'Error creating character viewer: {e}')
            self._viewer_supported = False
            self.character_widget = iw(
                parent=self.preview_container,
                size=(preview_w, preview_h), position=(0, 0),
                texture=gt('white'), color=(1, 1, 1), opacity=0,
            )

        char_size = (110, 115) if is_small else (150, 155)
        self.icon_widget = iw(
            parent=self.preview_container, size=char_size,
            position=((preview_w - char_size[0]) / 2,
                      (preview_h - char_size[1]) / 2),
            texture=gt('white'), color=(1, 1, 1), opacity=0
        )

        self._create_friend_button()

        # Right column: basic info on top, profile scroll below.
        self.header_container = ocw(
            parent=self.root, size=(info_w, 120),
            position=(content_x, h - 180), background=False
        )

        self.basic_info_container = ocw(
            parent=self.header_container, size=(info_w, 110),
            position=(0, -5), background=False
        )

        scroll_w = info_w
        scroll_h = (int(390 * 0.75) + 5 if is_small else
                    385 if self._is_medium else 431) - 60
        self.main_scroll = sw(
            parent=self.root, size=(scroll_w, scroll_h), position=(content_x, 71 if is_small else 56),
            border_opacity=0.3, color=self.theme.get_color('COLOR_ACCENT'),
        )

        self.scroll_content = ocw(
            parent=self.main_scroll, size=(scroll_w, 585), background=False
        )

        self.scroll_body = ocw(
            parent=self.scroll_content, size=(scroll_w, 600), background=False
        )

    def _create_friend_button(self) -> None:
        if self.add_friend_button and self.add_friend_button.exists():
            self.add_friend_button.delete()

        is_friend = self._check_if_friend()

        if is_friend:
            try:
                texture = gt('cuteSpaz')
            except Exception:
                try:
                    texture = gt('achievementStayinAlive')
                except Exception:
                    texture = gt('star')
            on_activate = lambda: TIP(get_lang_text('Global.alreadyInFriendsList'))
        else:
            try:
                texture = gt('achievementStayinAlive')
            except Exception:
                try:
                    texture = gt('cuteSpaz')
                except Exception:
                    texture = gt('star')
            on_activate = self._add_friend_from_profile

        btn_y = self._h - 58
        self.add_friend_button = obw(
            parent=self.root, label='',
            size=(39, 39), position=(self._w - 44 - 52, btn_y),
            texture=texture, color=(1, 1, 1),
            enable_sound=True, on_activate_call=on_activate
        )

    def _check_if_friend(self) -> bool:
        if not self.profile_data:
            return False
        profile_name = self.profile_data.get('name', 'Unknown')
        if profile_name == 'Unknown':
            return False
        prefixed = (profile_name if profile_name.startswith(V2_LOGO)
                    else f'{V2_LOGO}{profile_name}')
        return any(f['name'] == prefixed for f in load_friends())

    def _add_friend_from_profile(self) -> None:
        if not self.profile_data:
            TIP('No profile data available')
            return
        try:
            profile_name = self.profile_data.get('name', 'Unknown')
            account_id = self.profile_data.get('account_id')
            account_pb = self.profile_data.get('account_pb')
            accounts = self.profile_data.get('accounts', [])

            friends = load_friends()
            for f in friends:
                if f['name'] == profile_name:
                    TIP(f'{profile_name} {get_lang_text("Global.alreadyInFriendsList")}')
                    self._update_friend_button_state()
                    return

            existing_ids = [int(f['id']) for f in friends if f['id'].isdigit()]
            new_id = str(max(existing_ids) + 1 if existing_ids else 0).zfill(2)

            add_friend(name=profile_name, friend_id=new_id,
                       accounts=accounts, account_pb=account_pb,
                       account_id=account_id)

            TIP(f'{profile_name} {get_lang_text("Global.addedToFriendsList")}')
            gs('ding').play()
            self._update_friend_button_state(is_friend=True)
            self._try_refresh_friends_panel()
        except Exception as e:
            print(f'Error adding friend: {e}')
            TIP('Error adding friend')

    def _update_friend_button_state(self, is_friend: bool = False) -> None:
        if not (hasattr(self, 'add_friend_button') and
                self.add_friend_button and
                self.add_friend_button.exists()):
            return
        current_is_friend = is_friend or self._check_if_friend()
        if current_is_friend:
            try:
                obw(edit=self.add_friend_button, texture=gt('cuteSpaz'),
                    on_activate_call=lambda: TIP(get_lang_text('Global.alreadyInFriendsList')))
            except Exception:
                try:
                    obw(edit=self.add_friend_button, texture=gt('achievementStayinAlive'),
                        on_activate_call=lambda: TIP(get_lang_text('Global.alreadyInFriendsList')))
                except Exception:
                    pass
        else:
            try:
                obw(edit=self.add_friend_button, texture=gt('achievementStayinAlive'),
                    on_activate_call=self._add_friend_from_profile)
            except Exception:
                try:
                    obw(edit=self.add_friend_button, texture=gt('cuteSpaz'),
                        on_activate_call=self._add_friend_from_profile)
                except Exception:
                    pass

    def _try_refresh_friends_panel(self) -> None:
        pass

    def _display_error(self, error_message: Optional[str] = None) -> None:
        if not self.root.exists():
            return
        if self.error_display_widget and self.error_display_widget.exists():
            self.error_display_widget.delete()
            self.error_display_widget = None

        error_text = (get_lang_text('ProfileSearchWindow.Error.accountNotFound')
                      if error_message is None
                      else error_message)

        tw(edit=self.status_widget, text='')
        display_text = '\n'.join(wrap_text(error_text, 30))

        cx = self._w // 2 - 90
        cy = self._h // 2 - 100
        try:
            self.error_display_widget = error_display(
                parent=self.root, size=(180, 200), position=(cx, cy),
                error_text=display_text,
                text_color=self.theme.get_color('COLOR_PRIMARY'),
                text_scale=1.2, text_maxwidth=400,
                icon_texture='cuteSpaz', fade=True, visible=True
            )
        except Exception:
            try:
                self.error_display_widget = error_display(
                    parent=self.root, size=(100, 150), position=(cx + 40, cy),
                    error_text=display_text,
                    text_color=self.theme.get_color('COLOR_PRIMARY'),
                    text_scale=1.2, text_maxwidth=400,
                    icon_texture='neoSpazIcon', fade=True, visible=True
                )
            except Exception:
                tw(edit=self.status_widget, text=error_text)

    def _extract_value_from_text(self, text: str) -> str:
        idx = text.find(':')
        return text[idx + 1:].strip() if idx != -1 else text

    def _copy_data_to_clipboard(self, text: str) -> None:
        try:
            COPY(self._extract_value_from_text(text))
            TIP(get_lang_text('Global.copiedToClipboard'))
            gs('dingSmall').play()
        except Exception as e:
            print(f'Error copying to clipboard: {e}')
            TIP('Failed to copy to clipboard')
            gs('error').play()

    def _fetch_profile_data(self) -> None:
        def fetch_thread() -> None:
            try:
                if self.passed_param not in ('v2', 'pb', 'id', 'name'):
                    self.error = get_lang_text('ProfileSearchWindow.Error.noValidParameter')
                    self.loading = False
                    babase.pushcall(self._update_ui, from_other_thread=True)
                    return

                api_param = 'search' if self.passed_param == 'name' else self.passed_param
                parsed_data, status = api('accounts_fetch', {api_param: self.passed_value})

                if status == 404 or status != 200 or not (parsed_data or {}).get('result'):
                    # Fallback: try PB lookup then external preview
                    fallback_data, fallback_status = api('accounts_fetch', {'pb': self.passed_value})
                    if fallback_status == 200 and (fallback_data or {}).get('result'):
                        self.profile_data = fallback_data['result']
                        self.loading = False
                        self.error = None
                        self.account_not_found = False
                        self.is_preview = False
                        _sync_local_pb_id(self.profile_data)
                    else:
                        preview_data, preview_status = api('accounts_preview', {'pb': self.passed_value})
                        if preview_status == 200 and preview_data:
                            self.profile_data = preview_data
                            self.loading = False
                            self.error = None
                            self.account_not_found = False
                            self.is_preview = True
                        else:
                            self.error = get_lang_text('ProfileSearchWindow.Error.accountNotFound')
                            self.loading = False
                            self.account_not_found = True
                else:
                    self.profile_data = parsed_data['result']
                    self.loading = False
                    self.error = None
                    self.account_not_found = False
                    self.is_preview = False
                    _sync_local_pb_id(self.profile_data)
                    ext = (self.profile_data.get('external_info') or {})
                    gp = ext.get('gameProfile') or {}
                    bs = ext.get('bsAccountInfo') or {}

            except Exception as e:
                self.error = get_lang_text('ProfileSearchWindow.Error.searchingAccount')
                self.loading = False
                import traceback
                print(f'[ProfileSearchWindow] {traceback.format_exc()}')

            babase.pushcall(self._update_ui, from_other_thread=True)

        t = Thread(target=fetch_thread, daemon=True)
        t.start()

    def _update_ui(self) -> None:
        if not self.root.exists():
            return

        if self.loading_spinner and self.loading_spinner.exists():
            self.loading_spinner.delete()

        if self.loading:
            tw(edit=self.status_widget,
               text=self.language.get_text('ProfileSearchWindow.loadingProfileData'))
            return

        if self.error:
            error_msg = (get_lang_text('ProfileSearchWindow.Error.accountNotFound')
                         if self.account_not_found
                         else get_lang_text('ProfileSearchWindow.Error.searchingAccount'))
            self._display_error(error_msg)
            return

        if self.error_display_widget and self.error_display_widget.exists():
            self.error_display_widget.delete()
            self.error_display_widget = None

        tw(edit=self.status_widget, text='')

        if self.profile_data and not self.header_container:
            self._create_profile_content()

        self._update_friend_button_state()
        self._display_character()
        self._display_basic_info()
        self._display_profile_info()

    def _build_spaz_json(self, char_name: str, char_key: str,
                         color: tuple, highlight: tuple) -> Optional[str]:
        return build_spaz_json(char_name, char_key, color, highlight)

    def _display_character(self) -> None:
        if not self.profile_data:
            return
        ext = self.profile_data.get('external_info', {}) or {}
        gp = ext.get('gameProfile', {}) or {}
        bs = ext.get('bsAccountInfo', {}) or {}
        prof = bs.get('profile', {}) or {}

        char_name = prof.get('character') or gp.get('active_character') or 'Spaz'
        color = _parse_color(prof.get('color') or gp.get('active_color') or [1, 1, 1])
        highlight = _parse_color(prof.get('highlight') or gp.get('active_highlight') or [1, 1, 1])

        if not gp and not prof:
            try:
                data, status = api('game_account', {})
                if status == 200 and data:
                    acc = (data.get('account') or {})
                    char_name = acc.get('active_character', char_name)
                    color = _parse_color(acc.get('active_color') or [1, 1, 1])
                    highlight = _parse_color(acc.get('active_highlight') or [1, 1, 1])
            except Exception:
                pass

        char_key = resolve_character_key(char_name)
        viewer_key = (
            f'party-profile-{self.passed_param}-{self.passed_value}'
        )
        base = ext.get('baseInfo', {}) or {}

        def _strip_icon(text: str) -> str:
            text = str(text or '')
            while text and not (text[0].isascii() and text[0].isprintable()):
                text = text[1:]
            return text

        raw_v2 = (
            str(self.passed_value or '').replace(V2_LOGO, '').strip().lower()
        )
        account_name = _strip_icon(self.profile_data.get('name'))
        acc_clean = account_name.strip().lower()
        is_less = (
            (self.passed_param == 'v2' and raw_v2 == 'less')
            or acc_clean == 'less'
        )
        style = 'OWNER' if is_less else 'USER'
        name = _strip_icon(
            base.get('name') or self.profile_data.get('name')
        ) or None

        if (getattr(self, '_viewer_supported', False)
                and self.character_widget.exists()):
            if show_character(
                self.character_widget, viewer_key, char_name, color,
                highlight, style=style, name=name,
            ):
                if self.icon_widget.exists():
                    iw(edit=self.icon_widget, opacity=0)
                return

        if self.character_widget.exists():
            clear_viewer_depiction(self.character_widget)

        if not self.icon_widget.exists():
            return

        try:
            iw(edit=self.icon_widget,
               texture=gt(f'{char_key}Icon'),
               tint_texture=gt(f'{char_key}IconColorMask'),
               mask_texture=gt('characterIconMask'),
               tint_color=color, tint2_color=highlight, opacity=1)
        except Exception as e:
            print(f'Error loading character textures: {e}')
            try:
                iw(edit=self.icon_widget,
                   texture=gt('neoSpazIcon'),
                   tint_texture=gt('neoSpazIconColorMask'),
                   mask_texture=gt('characterIconMask'),
                   tint_color=color, tint2_color=highlight, opacity=1)
            except Exception as e2:
                print(f'Fallback also failed: {e2}')

    def _display_basic_info(self) -> None:
        if not self.profile_data or not self.basic_info_container.exists():
            return
        for w in self.basic_info_widgets:
            if w.exists():
                w.delete()
        self.basic_info_widgets = []

        ext = self.profile_data.get('external_info', {})
        bs = ext.get('bsAccountInfo', {})
        base = ext.get('baseInfo', {})
        prof = bs.get('profile', {})

        raw_pb = self.profile_data.get('account_pb', '')
        display_pb = raw_pb if raw_pb.startswith('pb-') else 'Unknown'

        items = [
            (f'{self.language.get_text("ProfileSearchWindow.name")}:',
             base.get('name', self.profile_data.get('name'))),
            ('Account ID:', self.profile_data.get('account_id', 'Unknown')),
            ('Account PB:', display_pb),
            (f'{self.language.get_text("ProfileSearchWindow.character")}:',
             prof.get('character', 'Unknown')),
        ]

        txt_scale = 0.58 if self._is_small else 0.8
        row_gap = 20 if self._is_small else 25
        row_x = -80 if self._is_small else -50
        max_w = self._info_w - 10
        for i, (label, value) in enumerate(items):
            full_text = f'{label} {value}'
            w = tw(
                parent=self.basic_info_container, text=full_text,
                color=self.theme.get_color('COLOR_PRIMARY'),
                size=(max_w, 35), position=(row_x, 46 - (i * row_gap)),
                h_align='left', v_align='top', scale=txt_scale,
                maxwidth=max_w, max_height=25,
                selectable=True, click_activate=True, glow_type='uniform',
                on_activate_call=lambda t=full_text: self._copy_data_to_clipboard(t)
            )
            self.basic_info_widgets.append(w)

    def _display_profile_info(self) -> None:
        if not self.profile_data or not self.scroll_body.exists():
            return
        for w in self.info_text_widgets:
            if w.exists():
                w.delete()
        self.info_text_widgets = []

        ext = self.profile_data.get('external_info', {})
        bs = ext.get('bsAccountInfo', {})
        base = ext.get('baseInfo', {})
        ba = ext.get('ballisticaAccountInfo') or {}
        prof = bs.get('profile', {})

        current_y = 495
        line_h = 25
        sec_sp = 15

        def add_info(text: str, color_key: str, scale: float = 0.8,
                     pos_x: int = 10, **kwargs):
            nonlocal current_y
            w = tw(
                parent=self.scroll_body, text=text,
                color=self.theme.get_color(color_key),
                position=(pos_x, current_y),
                h_align='left', v_align='top',
                scale=scale, maxwidth=480, glow_type='uniform',
                **kwargs
            )
            self.info_text_widgets.append(w)

        # Accounts
        accounts = self.profile_data.get('accounts', [])
        if accounts:
            add_info(f'{self.language.get_text("ProfileSearchWindow.accounts")}:',
                     'COLOR_PRIMARY')
            current_y -= line_h
            for acc in accounts:
                w = tw(
                    parent=self.scroll_body, text=f'• {acc}',
                    color=self.theme.get_color('COLOR_TERTIARY'),
                    size=(600, 30), position=(-50, current_y),
                    h_align='left', v_align='top', scale=0.7, maxwidth=460,
                    selectable=True, click_activate=True, glow_type='uniform',
                    on_activate_call=lambda t=f'• {acc}': self._copy_data_to_clipboard(t)
                )
                self.info_text_widgets.append(w)
                current_y -= line_h
            current_y -= sec_sp

        # Rank
        rank = bs.get('rank', [])
        prev_ranks = bs.get('prevRanks', [])
        if rank or prev_ranks:
            add_info(f'{self.language.get_text("ProfileSearchWindow.rankInfo")}:',
                     'COLOR_PRIMARY')
            current_y -= line_h
            if rank and len(rank) >= 3:
                rank_label = f'  {self.language.get_text("ProfileSearchWindow.current")}:'
                rank_value = f' {rank[0]} {rank[1]} #{rank[2]}'
                rank_text = rank_label + rank_value
                label_w = tw(
                    parent=self.scroll_body, text=rank_label,
                    color=self.theme.get_color('COLOR_PRIMARY'),
                    size=(600, 30), position=(-50, current_y),
                    h_align='left', v_align='top', scale=0.7, maxwidth=120,
                )
                self.info_text_widgets.append(label_w)
                value_w = tw(
                    parent=self.scroll_body, text=rank_value,
                    color=self.theme.get_color('COLOR_SECONDARY'),
                    size=(600, 30), position=(20, current_y),
                    h_align='left', v_align='top', scale=0.7, maxwidth=340,
                    selectable=True, click_activate=True, glow_type='uniform',
                    on_activate_call=lambda t=rank_text: self._copy_data_to_clipboard(t)
                )
                self.info_text_widgets.append(value_w)
                current_y -= line_h
            if prev_ranks:
                add_info(f'  {self.language.get_text("ProfileSearchWindow.previousRanks")}:',
                         'COLOR_PRIMARY', pos_x=34)
                current_y -= line_h
                for pr in prev_ranks:
                    if len(pr) >= 4:
                        season, rank_name, points, position = pr
                        pr_label = f'• {self.language.get_text("ProfileSearchWindow.season")} {season}:'
                        pr_value = f' #{position} {rank_name} {points}'
                        pr_full = pr_label + pr_value
                        lw = tw(
                            parent=self.scroll_body, text=pr_label,
                            color=self.theme.get_color('COLOR_PRIMARY'),
                            size=(600, 30), position=(-30, current_y),
                            h_align='left', v_align='top', scale=0.65, maxwidth=130,
                        )
                        self.info_text_widgets.append(lw)
                        vw = tw(
                            parent=self.scroll_body, text=pr_value,
                            color=self.theme.get_color('COLOR_SECONDARY'),
                            size=(600, 30), position=(100, current_y),
                            h_align='left', v_align='top', scale=0.65, maxwidth=310,
                            selectable=True, click_activate=True, glow_type='uniform',
                            on_activate_call=lambda t=pr_full: self._copy_data_to_clipboard(t)
                        )
                        self.info_text_widgets.append(vw)
                        current_y -= line_h
                current_y -= sec_sp

        # Achievements
        ach_done = bs.get('achievementsCompleted')
        if ach_done is not None:
            ach_count = len(APP.classic.ach.achievements)
            ach_text = f'{self.language.get_text("ProfileSearchWindow.achievements")}: {ach_done}/{ach_count}'
            add_info(ach_text, 'COLOR_PRIMARY')
            current_y -= line_h + sec_sp

        # Trophies
        trophies_text = bs.get('trophies', '')
        if trophies_text:
            final_str = ''
            cur_char = None
            cur_count = 0
            for ch in trophies_text:
                if ch == cur_char:
                    cur_count += 1
                else:
                    if cur_char is not None:
                        final_str += (f'{cur_char}×{cur_count} ' if cur_count > 1
                                      else f'{cur_char} ')
                    cur_char = ch
                    cur_count = 1
            if cur_char:
                final_str += (f'{cur_char}×{cur_count}' if cur_count > 1 else cur_char)

            add_info(f'{self.language.get_text("ProfileSearchWindow.trophies")}:',
                     'COLOR_PRIMARY')
            current_y -= line_h
            w = tw(
                parent=self.scroll_body, text=final_str,
                color=self.theme.get_color('COLOR_ACCENT'),
                size=(570, 30), position=(-50, current_y - 5),
                h_align='left', v_align='top', scale=0.8, maxwidth=460,
                selectable=True, click_activate=True, glow_type='uniform',
                on_activate_call=lambda t=final_str: self._copy_data_to_clipboard(t)
            )
            self.info_text_widgets.append(w)
            current_y -= line_h + sec_sp

        # More Info
        add_info(f'{self.language.get_text("ProfileSearchWindow.moreInfo")}:',
                 'COLOR_PRIMARY')
        current_y -= line_h

        from datetime import datetime, timezone
        raw_date = base.get('created', 'Unknown')
        formatted = 'Unknown'
        age_str = ''
        if raw_date != 'Unknown':
            try:
                dt = datetime.fromisoformat(raw_date.replace('Z', '+00:00'))
                formatted = dt.strftime('%d/%m/%Y %H:%M')
                total_days = (datetime.now(timezone.utc) - dt).days
                y = total_days // 365
                m = (total_days % 365) // 30
                d = (total_days % 365) % 30
                lbl_y = self.language.get_text('ProfileSearchWindow.years')
                lbl_m = self.language.get_text('ProfileSearchWindow.months')
                lbl_d = self.language.get_text('ProfileSearchWindow.days')
                lbl_ago = self.language.get_text('ProfileSearchWindow.ago')
                age_str = f'({lbl_ago}: {y} {lbl_y}, {m} {lbl_m}, {d} {lbl_d})'
            except Exception:
                formatted = raw_date

        more_data = [
            (f'{self.language.get_text("ProfileSearchWindow.accountType")}:',
             ba.get('accountType', 'Unknown')),
            (f'{self.language.get_text("ProfileSearchWindow.activeDays")}:',
             ba.get('totalActiveDays', 'Unknown')),
            (f'{self.language.get_text("ProfileSearchWindow.created")}:',
             ba.get('created', 'Unknown')),
            (f'{self.language.get_text("ProfileSearchWindow.lastActive")}:',
             ba.get('lastActive', 'Unknown')),
            (f'{self.language.get_text("ProfileSearchWindow.accountExistence")}:',
             formatted),
        ]
        for label, value in more_data:
            ft = f'{label} {value}'
            lw = tw(
                parent=self.scroll_body, text=label,
                color=self.theme.get_color('COLOR_PRIMARY'),
                size=(600, 30), position=(-50, current_y),
                h_align='left', v_align='top', scale=0.7, maxwidth=200,
            )
            self.info_text_widgets.append(lw)
            vw = tw(
                parent=self.scroll_body, text=str(value),
                color=self.theme.get_color('COLOR_SECONDARY'),
                size=(600, 30), position=(155, current_y),
                h_align='left', v_align='top', scale=0.7, maxwidth=280,
                selectable=True, click_activate=True, glow_type='uniform',
                on_activate_call=lambda t=ft: self._copy_data_to_clipboard(t)
            )
            self.info_text_widgets.append(vw)
            current_y -= line_h

        if age_str:
            w = tw(
                parent=self.scroll_body, text=age_str,
                color=self.theme.get_color('COLOR_SECONDARY'),
                size=(600, 30), position=(-50, current_y),
                h_align='left', v_align='top', scale=0.7, maxwidth=480,
                selectable=True, click_activate=True, glow_type='uniform',
                on_activate_call=lambda t=age_str: self._copy_data_to_clipboard(t)
            )
            self.info_text_widgets.append(w)
            current_y -= line_h

        content_h = 495 - current_y + 20
        ocw(edit=self.scroll_body, position=(0, -current_y - 5))
        ocw(edit=self.scroll_content, size=(500, content_h))

    def close(self) -> None:
        if self.root.exists():
            ocw(edit=self.root, transition='out_scale')


class AccountCard:

    def __init__(self, name: str, accounts: list, call=None,
                 parent=None, position: tuple = (0.0, 0.0)) -> None:
        self._name = name
        self._accounts = accounts
        self._call = call

        card_width = 650 - 3
        card_height = 112
        x, y = position

        self._container = obw(
            parent=parent, label='', size=(card_width, card_height),
            position=(x, y),
            color=_theme.get_color('COLOR_BACKGROUND'),
            on_activate_call=lambda: call() if call else None,
            enable_sound=False,
        )

        char_size = (70, 70)
        char_x = x + 10
        char_y = y + (card_height - char_size[1]) / 2

        self.character_widget = iw(
            parent=parent, draw_controller=self._container,
            size=char_size, position=(char_x, char_y),
            texture=gt('cuteSpaz'),
        )

        content_x = char_x + char_size[0] + 15
        content_width = card_width - content_x - 10
        centered = self._should_center_title(name, accounts)

        if centered:
            self.title_widget = tw(
                parent=parent, draw_controller=self._container,
                position=(content_x, y + card_height / 2 - 15),
                text=name, color=(0.95, 0.95, 0.95),
                scale=1.1, h_align='left', v_align='center',
                maxwidth=content_width
            )
            self.accounts_widget = None
        else:
            self.title_widget = tw(
                parent=parent, draw_controller=self._container,
                position=(content_x, y + card_height - 43),
                text=name, color=(0.95, 0.95, 0.95),
                scale=1.1, h_align='left', v_align='center',
                maxwidth=content_width
            )
            self.accounts_widget = tw(
                parent=parent, draw_controller=self._container,
                position=(content_x - 14, y + 22),
                text=self._format_accounts(accounts),
                color=(0.7, 0.7, 0.7),
                scale=0.8, h_align='left', v_align='center',
                maxwidth=content_width
            )

    def _should_center_title(self, name: str, accounts: list) -> bool:
        if not accounts:
            return True
        return len(accounts) == 1 and accounts[0] == name

    def _format_accounts(self, accounts: list) -> str:
        if not accounts:
            return 'No accounts'
        display = accounts[:5]
        has_more = len(accounts) > 5
        parts = []
        for i, acc in enumerate(display, 1):
            parts.append(acc)
            if i % 3 == 0 and i < len(display):
                parts.append('\n')
            elif i < len(display):
                parts.append(', ')
        if has_more:
            parts.append('\n...' if len(display) % 3 == 0 else ', ...')
        return ''.join(parts)

    def get_button(self):
        return self._container


class ProfileSearch:

    def __init__(self, source_widget, search_term: str = '') -> None:
        self.source_widget = source_widget
        self.search_term = search_term
        self.loading = bool(search_term)
        self.error = None
        self.results = []
        self.current_page = 0
        self.total_pages = 0
        self.total_results = 0
        self.page_size = 0

        self.theme = _theme
        self.language = _language

        if not lparty_config:
            load_lparty_config()
        self.current_filter = lparty_config.get(CFG_NAME_FILTER_ACCOUNT, 'all')
        self._popup_target: str | None = None

        self._create_ui()
        if self.search_term:
            self._fetch_search_results()
        else:
            self._check_api_status()

    def _create_ui(self) -> None:
        import babase
        from bauiv1 import AppTimer as tuck

        w, h = 700, 550
        self._w, self._h = w, h
        self._title_x = w * 0.45
        uiscale = bui.app.ui_v1.uiscale
        is_small = uiscale is babase.UIScale.SMALL
        scale = (
            1.1 if uiscale is babase.UIScale.SMALL else
            1.0 if uiscale is babase.UIScale.MEDIUM else 0.85
        )
        self.root = bui.containerwidget(
            size=(w, h),
            color=self.theme.get_color('COLOR_BACKGROUND'),
            transition='in_scale',
            toolbar_visibility='menu_minimal_no_back',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=self.close,
            scale=scale,
            scale_origin_stack_offset=self.source_widget.get_screen_space_center(),
        )

        back_btn = obw(
            parent=self.root, position=(16 if is_small else 35, h - 73),
            size=(38, 38),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=self.theme.get_color('COLOR_BUTTON'),
            textcolor=self.theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self.close,
        )
        bui.containerwidget(edit=self.root, cancel_button=back_btn)

        self.title_widget = tw(
            parent=self.root,
            text=self.language.get_text('ProfileSearch.profileSearch'),
            color=self.theme.get_color('COLOR_PRIMARY'),
            position=(self._title_x, h - (38 if uiscale is babase.UIScale.SMALL else 26)),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=400, max_height=32,
        )

        self.search_input = tw(
            parent=self.root, position=(81, h - 75),
            size=(290, 40), text=self.search_term, editable=True,
            description='Enter player name to search',
            maxwidth=285, h_align='left', v_align='center',
            color=self.theme.get_color('COLOR_PRIMARY')
        )

        self.search_placeholder = tw(
            parent=self.root, position=(119, h - 78),
            text='', color=self.theme.get_color('COLOR_TERTIARY')
        )

        self.search_button = obw(
            parent=self.root, position=(390, h - 73), size=(120, 40),
            label=self.language.get_text('Global.search'),
            color=self.theme.get_color('COLOR_BUTTON'),
            textcolor=self.theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._on_search_pressed
        )

        self.filter_button = obw(
            parent=self.root, position=(520, h - 73), size=(140, 40),
            label=f'{self.language.get_text("Global.filter")}: {self.current_filter.upper()}',
            color=self.theme.get_color('COLOR_BUTTON'),
            textcolor=self.theme.get_color('COLOR_PRIMARY'),
            on_activate_call=self._show_filter_popup
        )

        status_text = (self.language.get_text('ProfileSearch.enterNameAndPressSearch')
                       if not self.search_term
                       else self.language.get_text('ProfileSearch.searching'))
        self.status_widget = tw(
            parent=self.root, text=status_text,
            color=self.theme.get_color('COLOR_TERTIARY'),
            position=(w * 0.47, h * 0.5),
            h_align='center', v_align='center',
            scale=1.3, maxwidth=w - 50
        )

        self.loading_spinner = None
        if self.search_term:
            try:
                self.loading_spinner = spinner(
                    parent=self.root,
                    position=(w * 0.45 - 25, h * 0.45 - 75),
                    size=(50, 50), style='simple', color=(1, 1, 1), visible=True
                )
            except Exception as e:
                print(f'Error creating spinner: {e}')

        self.scroll_widget = sw(
            parent=self.root, size=(650, 379), position=(25, 91),
            color=self.theme.get_color('COLOR_ACCENT')
        )

        self.container_widget = ocw(
            parent=self.scroll_widget, size=(650, 0), background=False
        )

        self.pagination_widget = ocw(
            parent=self.root, size=(650, 28), position=(25, 44),
            background=False,
        )
        self._page_indicator = None

        self.error_display_widget = None
        self.block_status: int | None = None
        self.block_minutes = 1
        self._notice_widgets: list = []
        self._notice_kind: str | None = None
        self._update_search_placeholder()
        self.filter_updater = tuck(0.1, self._update_search_placeholder, repeat=True)

    def _update_search_placeholder(self) -> None:
        if not self.search_placeholder.exists():
            self.filter_updater = None
            return
        current_text = tw(query=self.search_input)
        tw(edit=self.search_placeholder, text='' if current_text else '')

    def _show_filter_popup(self) -> None:
        import babase
        filters = ['all', 'v2', 'id', 'pb']
        self._popup_target = 'filter_accounts'
        popup = PopupMenuWindow(
            position=self.filter_button.get_screen_space_center(),
            choices=filters,
            choices_display=[babase.Lstr(value=f.upper()) for f in filters],
            current_choice=self.current_filter,
            width=92,
            delegate=self,
        )
        bui.containerwidget(
            edit=popup.root_widget,
            color=self.theme.get_color('COLOR_BUTTON'),
        )

    def popup_menu_closing(self, popup_window) -> None:
        self._popup_target = None

    def _on_filter_selected(self, filter_type: str, popup) -> None:
        self.current_filter = filter_type
        popup.root_widget.delete()
        update_lparty_config(CFG_NAME_FILTER_ACCOUNT, filter_type)
        obw(edit=self.filter_button,
            label=f'{self.language.get_text("Global.filter")}: {filter_type.upper()}')
        placeholders = {
            'all': 'Enter player name (shows all matches)',
            'v2': 'Enter exact player name (finds specific account)',
            'id': 'Enter account ID (e.g., a-g45489)',
            'pb': 'Enter public ID (e.g., pb-IF4JU08_Jg==)',
        }
        tw(edit=self.search_input, description=placeholders.get(filter_type, 'Enter search term'))

    def _clear_error_display(self) -> None:
        if self.error_display_widget and self.error_display_widget.exists():
            self.error_display_widget.delete()
            self.error_display_widget = None
        tw(edit=self.status_widget, text='')

    def popup_menu_selected_choice(self, popup_window: PopupMenuWindow,
                                   choice: str) -> None:
        if self._popup_target != 'filter_accounts':
            return
        self.current_filter = choice
        update_lparty_config(CFG_NAME_FILTER_ACCOUNT, choice)
        if self.filter_button.exists():
            obw(edit=self.filter_button,
                label=f'{self.language.get_text("Global.filter")}: {choice.upper()}')

    def popup_menu_closing(self, popup_window: PopupMenuWindow) -> None:
        self._popup_target = None

    def _on_search_pressed(self) -> None:
        search_term = tw(query=self.search_input)
        if not search_term:
            return
        self._clear_error_display()
        self.search_term = search_term
        self.loading = True
        self.error = None
        self.results = []
        self.current_page = 1
        self.total_pages = 0

        tw(edit=self.status_widget, text=self.language.get_text('ProfileSearch.searching'))
        if self.loading_spinner and self.loading_spinner.exists():
            self.loading_spinner.delete()
        try:
            self.loading_spinner = spinner(
                parent=self.root,
                position=(350 - 25, 250 - 50),
                size=(50, 50), style='simple', color=(1, 1, 1), visible=True
            )
        except Exception as e:
            print(f'Error creating spinner: {e}')

        if self.container_widget.exists():
            self.container_widget.delete()
        self.container_widget = ocw(
            parent=self.scroll_widget, size=(650, 0), background=False
        )
        self._fetch_search_results()

    def _open_discord_support(self) -> None:
        bui.open_url(DISCORD_INVITE_URL)

    def _guarded_api(self, key, params):
        """api() wrapper that records rate-limit (429) / block (403) signals."""
        from ._network import _rate_limit_minutes
        data, status = api(key, params)
        if status in (429, 403):
            self.block_status = status
            self.block_minutes = _rate_limit_minutes()
            _report_rate_limit(status, data, announce=False)
        return data, status

    def _hide_search_chrome(self) -> None:
        if self.loading_spinner and self.loading_spinner.exists():
            self.loading_spinner.delete()
            self.loading_spinner = None
        for widget in (self.scroll_widget, self.search_input,
                       self.search_placeholder, self.search_button,
                       self.filter_button, self.status_widget,
                       self.pagination_widget):
            try:
                if widget.exists():
                    widget.delete()
            except Exception:
                pass

    def _shift_title_down(self) -> None:
        try:
            tw(edit=self.title_widget,
               position=(self._title_x, self._h - 26 - 40))
        except Exception:
            pass

    def _clear_notice(self) -> None:
        for w in self._notice_widgets:
            try:
                if w.exists():
                    w.delete()
            except Exception:
                pass
        self._notice_widgets = []
        self._notice_kind = None

    def _show_search_blocked(self) -> None:
        if not self.root.exists():
            return
        self._notice_widgets = [w for w in self._notice_widgets if w.exists()]
        if self._notice_kind == "blocked" and self._notice_widgets:
            return
        self._clear_notice()
        self._notice_kind = "blocked"
        self._shift_title_down()
        self._clear_error_display()
        self._hide_search_chrome()
        panel = error_display(
            parent=self.root, size=(180, 200), position=(260, 200),
            error_text=get_lang_text('DMWindow.ipBlocked'),
            text_color=(1.0, 0.4, 0.4),
            text_scale=1.5, text_maxwidth=400,
            icon_texture='cuteSpaz', fade=True, visible=True
        )
        self._notice_widgets.append(panel)
        link = tw(
            parent=self.root,
            position=(150, 155), size=(400, 30),
            text=get_lang_text('DMWindow.contactSupport'),
            color=(1.0, 0.85, 0.2),
            scale=1.0, h_align='center', v_align='center',
            maxwidth=400,
            selectable=True, click_activate=True, glow_type='uniform',
            on_activate_call=self._open_discord_support,
        )
        self._notice_widgets.append(link)

    def _show_search_rate_limited(self, minutes: int) -> None:
        if not self.root.exists():
            return
        self._notice_widgets = [w for w in self._notice_widgets if w.exists()]
        if self._notice_widgets:
            return
        self._notice_kind = "rate"
        self._shift_title_down()
        self._clear_error_display()
        self._hide_search_chrome()
        panel = error_display(
            parent=self.root, size=(180, 200), position=(260, 200),
            error_text=get_lang_text('DMWindow.rateLimited').format(minutes=minutes),
            text_color=(1.0, 0.4, 0.4),
            text_scale=1.5, text_maxwidth=400,
            icon_texture='cuteSpaz', fade=True, visible=True
        )
        self._notice_widgets.append(panel)

    def _show_search_offline(self) -> None:
        from ._login import _build_status_link

        if not self.root.exists():
            return
        self._notice_widgets = [w for w in self._notice_widgets if w.exists()]
        if self._notice_widgets:
            return
        self._shift_title_down()
        self._clear_error_display()
        self._hide_search_chrome()
        panel = error_display(
            parent=self.root, size=(180, 200), position=(260, 200),
            error_text=get_lang_text('DMWindow.connectionError'),
            text_color=(1.0, 0.4, 0.4),
            text_scale=1.5, text_maxwidth=400,
            icon_texture=_assets.gtt('error_404_ic').get(),
            icon_size=(255, 215), fade=True, visible=True
        )
        self._notice_widgets.append(panel)
        self._notice_widgets.extend(_build_status_link(
            parent=self.root, cx=350, y=155,
        ))

    def _check_api_status(self) -> None:
        def _run() -> None:
            try:
                body, status = api('health')
            except Exception:
                body, status = {}, 0
            if status == 200:
                return
            minutes = 1
            if status in (429, 403):
                from ._network import _rate_limit_minutes
                minutes = _rate_limit_minutes()
                _report_rate_limit(status, body if isinstance(body, dict) else {},
                                   announce=False)
            babase.pushcall(lambda: self._on_status_result(status, minutes), from_other_thread=True)
        Thread(target=_run, daemon=True).start()

    def _on_status_result(self, status: int, minutes: int = 1) -> None:
        if not self.root.exists():
            return
        if status == 403:
            self.block_status = 403
            self._show_search_blocked()
        elif status == 429:
            self.block_status = 429
            self.block_minutes = minutes
            self._show_search_rate_limited(minutes)
        else:
            self._show_search_offline()

    def _try_search_fallback(self) -> bool:
        """Try PB lookup/preview as fallback when filter search finds nothing."""
        try:
            fallback_data, fallback_status = self._guarded_api('accounts_fetch', {'pb': self.search_term})
            if fallback_status == 200 and (fallback_data or {}).get('result'):
                self.results = [fallback_data['result']]
                self.total_results = self.page_size = self.total_pages = 1
                self.loading = False
                self.error = None
                return True

            preview_data, preview_status = self._guarded_api('accounts_preview', {'pb': self.search_term})
            if preview_status == 200 and preview_data:
                self.results = [preview_data]
                self.total_results = self.page_size = self.total_pages = 1
                self.loading = False
                self.error = None
                return True
        except Exception:
            pass
        return False

    def _fetch_search_results(self, page: int = 1) -> None:
        import math
        self.current_page = page

        def fetch_thread() -> None:
            try:
                if self.current_filter == 'all':
                    parsed_data, status = self._guarded_api('accounts_search', {
                        'search': self.search_term,
                        'page': str(page),
                        'pageSize': '10',
                    })
                    if status != 200:
                        self.error = get_lang_text('ProfileSearch.Error.searchFailed')
                        self.loading = False
                        babase.pushcall(self._update_ui, from_other_thread=True)
                        return

                    results = parsed_data.get('results', [])
                    if not results:
                        if self._try_search_fallback():
                            babase.pushcall(self._update_ui, from_other_thread=True)
                            return
                        self.error = 'No results found'
                        self.loading = False
                        babase.pushcall(self._update_ui, from_other_thread=True)
                        return

                    self.results = results
                    self.total_results = parsed_data.get('totalResults', len(results))
                    self.page_size = parsed_data.get('pageSize', 10)
                    self.total_pages = min(20, math.ceil(self.total_results / self.page_size)) if self.page_size else 1
                    self.loading = False
                    self.error = None

                else:
                    parsed_data, status = self._guarded_api('accounts_search', {
                        'search': self.search_term,
                        'max': 'all',
                    })
                    if status != 200 or 'results' not in parsed_data or not parsed_data['results']:
                        if self._try_search_fallback():
                            babase.pushcall(self._update_ui, from_other_thread=True)
                            return
                        self.error = 'No results found'
                        self.loading = False
                        babase.pushcall(self._update_ui, from_other_thread=True)
                        return

                    results = parsed_data['results']

                if self.current_filter == 'v2':
                    exact = next(
                        (r for r in results
                         if r.get('name', '').replace(V2_LOGO, '').lower() == self.search_term.lower()),
                        None
                    )
                    if not exact:
                        all_data, _ = self._guarded_api('accounts_search', {
                            'search': self.search_term, 'max': 'all',
                        })
                        exact = next(
                            (r for r in all_data.get('results', [])
                             if r.get('name', '').replace(V2_LOGO, '').lower() == self.search_term.lower()),
                            None
                        )
                    if exact:
                        self.results = [exact]
                        self.total_results = self.page_size = self.total_pages = 1
                        self.loading = False
                        self.error = None
                    elif self._try_search_fallback():
                        pass
                    else:
                        self.error = f'{get_lang_text("ProfileSearch.Error.noExactMatch")} \'{self.search_term}\''
                        self.loading = False

                elif self.current_filter == 'id':
                    exact = next(
                        (r for r in results
                         if str(r.get('account_id', '')).lower() == self.search_term.lower()),
                        None
                    )
                    if exact:
                        self.results = [exact]
                        self.total_results = self.page_size = self.total_pages = 1
                        self.loading = False
                        self.error = None
                    elif self._try_search_fallback():
                        pass
                    else:
                        self.error = f'{get_lang_text("ProfileSearch.Error.noAccountFoundWithId")} {self.search_term}'
                        self.loading = False

                elif self.current_filter == 'pb':
                    exact = next(
                        (r for r in results
                         if str(r.get('account_pb', '')).lower() == self.search_term.lower()),
                        None
                    )
                    if exact:
                        self.results = [exact]
                        self.total_results = self.page_size = self.total_pages = 1
                        self.loading = False
                        self.error = None
                    elif self._try_search_fallback():
                        pass
                    else:
                        self.error = f'{get_lang_text("ProfileSearch.Error.noAccountFound")} {self.search_term}'
                        self.loading = False

            except Exception:
                import traceback
                print(f'[ProfileSearch] fetch error: {traceback.format_exc()}')
                self.error = get_lang_text('ProfileSearch.Error.unexpected')

            babase.pushcall(self._update_ui, from_other_thread=True)

        Thread(target=fetch_thread, daemon=True).start()


    def _update_ui(self) -> None:
        if not self.root.exists():
            return
        if self.loading_spinner and self.loading_spinner.exists():
            self.loading_spinner.delete()
        if self.block_status == 403:
            self._show_search_blocked()
            return
        if self.block_status == 429:
            self._show_search_rate_limited(self.block_minutes)
            return
        if self.loading:
            tw(edit=self.status_widget, text=self.language.get_text('ProfileSearch.searching'))
            return
        if self.error:
            self._display_error(self.error)
            return

        self._clear_error_display()
        title = f'{self.language.get_text("Global.search")}: {self.search_term} ({self.page_size} {self.language.get_text("Global.results")})'
        tw(edit=self.title_widget, text=title)

        if not self.results:
            self._display_error('No results found')
            return

        card_h = 100
        spacing = 2
        total_h = len(self.results) * (card_h + spacing)
        ocw(edit=self.container_widget, size=(650, total_h))

        current_y = total_h - card_h - 5
        for result in self.results:
            AccountCard(
                name=result.get('name', 'Unknown'),
                accounts=result.get('accounts', []),
                call=lambda r=result: self._on_result_pressed(r),
                parent=self.container_widget,
                position=(-13, current_y)
            )
            current_y -= card_h + spacing

        self._render_pagination()

    def _render_pagination(self) -> None:
        if not self.pagination_widget.exists():
            return
        self.pagination_widget.delete()
        if self._page_indicator and self._page_indicator.exists():
            self._page_indicator.delete()
        self._page_indicator = None

        MAX_VISIBLE = 10
        btn_w = 24
        btn_h = 22
        gap = 9
        nav_w = 28
        container_w = 650
        pages = min(self.total_pages, 20)

        self.pagination_widget = ocw(
            parent=self.root, size=(container_w, 34), position=(25, 49),
            background=False,
        )
        if pages <= 1:
            return

        if pages <= MAX_VISIBLE:
            total_btn_w = pages * (btn_w + gap)
            start_x = max(0, (container_w - total_btn_w) / 2)
            for p in range(1, pages + 1):
                x = start_x + (p - 1) * (btn_w + gap)
                obw(
                    parent=self.pagination_widget,
                    position=(x, 6), size=(btn_w, btn_h),
                    label=str(p),
                    color=(self.theme.get_color('COLOR_ACCENT') if p == self.current_page
                           else self.theme.get_color('COLOR_BUTTON')),
                    textcolor=self.theme.get_color('COLOR_PRIMARY'),
                    autoselect=True,
                    scale=0.81,
                    on_activate_call=CallStrict(self._go_to_page, p),
                )
        else:
            group = (self.current_page - 1) // MAX_VISIBLE
            group_start = group * MAX_VISIBLE + 1
            group_end = min(pages, group_start + MAX_VISIBLE - 1)
            visible = group_end - group_start + 1
            show_back = group > 0
            show_next = group_end < pages
            total_btn_w = visible * (btn_w + gap)
            if show_back:
                total_btn_w += nav_w + gap
            if show_next:
                total_btn_w += nav_w + gap
            start_x = max(0, (container_w - total_btn_w) / 2)
            x = start_x

            # back button
            if show_back:
                obw(
                    parent=self.pagination_widget,
                    position=(x, 6), size=(nav_w, btn_h),
                    label='<', color=self.theme.get_color('COLOR_BUTTON'),
                    textcolor=self.theme.get_color('COLOR_PRIMARY'),
                    autoselect=True, scale=0.85,
                    on_activate_call=CallStrict(
                        self._go_to_page, max(1, group_start - 1)),
                )
                x += nav_w + gap

            for p in range(group_start, group_end + 1):
                obw(
                    parent=self.pagination_widget,
                    position=(x, 6), size=(btn_w, btn_h),
                    label=str(p),
                    color=(self.theme.get_color('COLOR_ACCENT') if p == self.current_page
                           else self.theme.get_color('COLOR_BUTTON')),
                    textcolor=self.theme.get_color('COLOR_PRIMARY'),
                    autoselect=True, scale=0.81,
                    on_activate_call=CallStrict(self._go_to_page, p),
                )
                x += btn_w + gap

            # next button
            if show_next:
                obw(
                    parent=self.pagination_widget,
                    position=(x, 6), size=(nav_w, btn_h),
                    label='>', color=self.theme.get_color('COLOR_BUTTON'),
                    textcolor=self.theme.get_color('COLOR_PRIMARY'),
                    autoselect=True, scale=0.85,
                    on_activate_call=CallStrict(
                        self._go_to_page, min(pages, group_end + 1)),
                )

            self._page_indicator = tw(
                parent=self.root,
                position=(700 / 2, 32),
                size=(0, 0),
                text=f'({self.current_page}/{pages})',
                scale=0.7,
                h_align='center',
                v_align='center',
                color=self.theme.get_color('COLOR_SECONDARY'),
            )

    def _go_to_page(self, page: int) -> None:
        if not self.root.exists():
            return
        page = max(1, min(page, 20))
        self.loading = True
        self.error = None
        self.results = []
        tw(edit=self.status_widget, text=self.language.get_text('ProfileSearch.searching'))
        if self.container_widget.exists():
            self.container_widget.delete()
        self.container_widget = ocw(
            parent=self.scroll_widget, size=(650, 0), background=False
        )
        self._fetch_search_results(page=page)

    def _display_error(self, error_message: str) -> None:
        if not self.root.exists():
            return
        self._clear_error_display()
        display_text = '\n'.join(wrap_text(error_message, 30))
        try:
            self.error_display_widget = error_display(
                parent=self.root, size=(180, 200), position=(260, 200),
                error_text=display_text,
                text_color=self.theme.get_color('COLOR_PRIMARY'),
                text_scale=1.4, text_maxwidth=600,
                icon_texture='cuteSpaz', fade=True, visible=True
            )
        except Exception:
            tw(edit=self.status_widget, text=error_message)

    def _on_result_pressed(self, result: dict) -> None:
        account_pb = result.get('account_pb')
        if account_pb:
            ProfileSearchWindow(self.source_widget, pb=account_pb)
        else:
            self._display_error('Error: No account PB found in the selected profile')

    def close(self) -> None:
        if self.root.exists():
            ocw(edit=self.root, transition='out_scale')