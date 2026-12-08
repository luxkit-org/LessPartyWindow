# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone, timedelta
from typing import (
    Optional
)

import babase
import bauiv1 as bui
from bauiv1 import (
    containerwidget as ocw,
    buttonwidget as obw,
    imagewidget as iw,
    textwidget as tw,
    gettexture as gt,
)
from bauiv1lib.popup import PopupMenuWindow

from ._character import (
    show_character,
    VARIANTS,
    build_spaz_json,
    set_viewer_depiction,
    clear_viewer_depiction,
)
from ._constants import (
    special_char,
    LUX_WEB_URL, resolve_character_key, extract_account_icon_data,
)
from ._storage import get_lang_text, format_ban_remaining
from ._theme import _theme
from ._network import (
    api, get_session, get_accounts_list,
    remove_account_from_list, full_logout,
    switch_to_account,
    get_invite_block, set_invite_block, clear_invite_block,
    _INVITE_BLOCK_MAX_MINUTES,
    get_active_dm_window, cache_friend_icon_data, cache_friend_v2,
    is_global_chat_user_muted, is_global_chat_user_blocked,
    add_global_chat_mute, remove_global_chat_mute,
    add_global_chat_block, remove_global_chat_block,
    show_banned_screenmessage,
)
from ._misc import (
    popup_container_widget, spinner,
    ThemedPopupMenu as _ThemedPopupMenu, _get_popup_window_scale,
)
from . import _assets

def party_parent_widget():
    from ._misc import get_active_party_window

    party_window = get_active_party_window()
    if party_window is None:
        return None
    root = getattr(party_window, 'root_widget', None)
    if root is None or not root.exists():
        return None
    return root


class AccountsActionSheet:
    _active: Optional['AccountsActionSheet'] = None

    def __init__(self, popup_widget=None, on_logout=None, on_switch=None, on_close=None) -> None:
        from ._bauiv1x import ActionSheet

        active = AccountsActionSheet._active
        if active is not None:
            if active._menu_open:
                print('[party/accounts] sheet toggle=ignore menu open')
                return
            if active._is_alive():
                active._dismiss_sheet()
                AccountsActionSheet._active = None
                print('[party/accounts] sheet toggle=close')
                return

        AccountsActionSheet._active = self
        self._popup_widget = popup_widget
        self._on_logout = on_logout
        self._on_switch = on_switch
        self._on_close = on_close
        self._pending_account: Optional[dict] = None
        self._menu_open = False
        self._owns_parent = False
        self._parent_widget = self._resolve_parent()

        accounts = get_accounts_list()
        active_uid = str(get_session().get('user', {}).get('uid') or '')
        others = []
        active = None
        for acc in accounts:
            if active_uid and str(acc.get('user', {}).get('uid', '')) == active_uid:
                active = acc
            else:
                others.append(acc)
        ordered = others + ([active] if active else [])

        items = [
            (self._nick_of(acc), bui.CallPartial(self._pick_account, acc), False)
            for acc in ordered
        ]
        items.append(
            (get_lang_text('AccountsPopup.addAccount').lstrip('+ '), self._add_account, True)
        )

        self._sheet = ActionSheet(
            parent=self._parent_widget,
            title=get_lang_text('AccountsPopup.sheetTitle'),
            text=get_lang_text('AccountsPopup.sheetText'),
            items=items,
            cancel_label=get_lang_text('AccountsPopup.cancel'),
            current_option=self._nick_of(active) if active is not None else None,
        )
        if self._owns_parent:
            self._cleanup_parent_on_delete()

    def _is_alive(self) -> bool:
        sheet = getattr(self, '_sheet', None)
        root = getattr(sheet, 'root', None)
        if root is None or not root.exists():
            return False
        return not getattr(sheet, 'transitioning_out', False)

    def _cleanup_parent_on_delete(self) -> None:
        sheet = self._sheet
        original_delete = sheet.delete

        def _delete() -> None:
            original_delete()
            parent = self._parent_widget
            if parent is not None and parent.exists():
                parent.delete()

        sheet.delete = _delete

    def _resolve_parent(self):
        from ._bauiv1x import overlay_parent_widget
        self._owns_parent = True
        return overlay_parent_widget()

    @staticmethod
    def _nick_of(account: dict) -> str:
        user = account.get('user', {})
        nick = user.get('nickname', '') or user.get('name', '?')
        return nick[:24] + '...' if len(nick) > 24 else nick

    @staticmethod
    def _is_active(account: dict) -> bool:
        active_uid = str(get_session().get('user', {}).get('uid') or '')
        return bool(active_uid) and str(account.get('user', {}).get('uid', '')) == active_uid

    def _anchor_widget(self):
        if self._parent_widget is not None and self._parent_widget.exists():
            return self._parent_widget
        return bui.get_special_widget('overlay_stack')

    def _close_popup(self) -> None:
        if self._on_close and self._popup_widget is not None and self._popup_widget.exists():
            self._on_close()

    def _reopen(self) -> None:
        AccountsActionSheet(
            popup_widget=self._popup_widget,
            on_logout=self._on_logout,
            on_switch=self._on_switch,
            on_close=self._on_close,
        )

    def _pick_account(self, account: dict) -> None:
        from ._misc import (
            ThemedPopupMenu as _ThemedPopupMenu,
            _get_popup_window_scale,
            _creat_Lstr_list,
        )

        bui.getsound('spazJump01').play()
        is_active = self._is_active(account)
        self._pending_account = account
        self._menu_open = True
        if self._sheet is not None:
            self._sheet.keep_open = True
        sheet = getattr(self, '_sheet', None)
        row = getattr(sheet, 'pressed_widget', None)
        if row is not None and row.exists():
            position = row.get_screen_space_center()
        else:
            position = self._anchor_widget().get_screen_space_center()
        _ThemedPopupMenu(
            position=position,
            scale=_get_popup_window_scale(),
            width=200.0,
            maxwidth=200.0,
            choices=['logout' if is_active else 'switch', 'delete'],
            choices_display=_creat_Lstr_list([
                (
                    get_lang_text('AccountsPopup.logout')
                    if is_active
                    else get_lang_text('AccountsPopup.signIn')
                ),
                get_lang_text('AccountsPopup.deleteAccount'),
            ]),
            current_choice='',
            delegate=self,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
            scroll_color=_theme.get_color('COLOR_ACCENT'),
        )

    def _dismiss_sheet(self) -> None:
        sheet = getattr(self, '_sheet', None)
        if sheet is None:
            return
        try:
            sheet.keep_open = False
            sheet.dismiss()
        except Exception:
            pass

    @classmethod
    def is_open(cls) -> bool:
        active = cls._active
        return active is not None and active._is_alive()

    @classmethod
    def is_menu_open(cls) -> bool:
        active = cls._active
        return active is not None and active._menu_open

    def popup_menu_closing(self, popup_window: PopupMenuWindow) -> None:
        self._menu_open = False
        sheet = getattr(self, '_sheet', None)
        if sheet is not None:
            sheet.keep_open = False

    def popup_menu_selected_choice(self, popup_window: PopupMenuWindow, choice: str) -> None:
        account = self._pending_account
        self._pending_account = None
        if account is None:
            return
        if choice == 'switch':
            self._switch(account)
        elif choice == 'logout':
            self._logout()
        elif choice == 'delete':
            self._remove(account)

    def _switch(self, account: dict) -> None:
        self._dismiss_sheet()
        user = account.get('user', {})
        nick = user.get('nickname', '') or user.get('name', '?')
        on_switch = self._on_switch
        bui.screenmessage(
            get_lang_text('AccountsPopup.signingInAs').replace('{name}', nick),
            color=(0.5, 0.8, 1.0),
        )

        def _ok() -> None:
            bui.screenmessage(
                get_lang_text('AccountsPopup.signedInAs').replace('{name}', nick),
                color=(0.0, 1.0, 0.5),
            )
            bui.getsound('cashRegister').play()
            self._close_popup()
            if on_switch:
                on_switch()
            from ._dm import DMWindow
            DMWindow()

        def _fail(reason: str) -> None:
            if reason == 'expired':
                bui.screenmessage(
                    get_lang_text('AccountsPopup.sessionExpired').replace('{name}', nick),
                    color=(1.0, 0.4, 0.2),
                )
            else:
                bui.screenmessage(
                    get_lang_text('AccountsPopup.couldNotConnect'), color=(1.0, 0.5, 0.0)
                )

        switch_to_account(account, on_success=_ok, on_failure=_fail)

    def _logout(self) -> None:
        self._dismiss_sheet()
        full_logout()
        self._close_popup()
        if self._on_switch:
            self._on_switch()
        bui.screenmessage('Logged out.', color=(0.8, 0.8, 0.8))
        bui.getsound('swish').play()
        if get_accounts_list():
            babase.apptimer(0.3, self._reopen)

    def _remove(self, account: dict) -> None:
        self._dismiss_sheet()
        user = account.get('user', {})
        key = str(user.get('uid') or user.get('id') or '')
        if key:
            remove_account_from_list(key)
            print('[party/accounts] remove key=' + key
                  + ' remaining=' + str(len(get_accounts_list())))
        else:
            print('[party/accounts] remove skipped: no uid or id on account')
        bui.getsound('hiss').play()
        if get_accounts_list():
            babase.apptimer(0.3, self._reopen)
        else:
            self._close_popup()
            if self._on_logout:
                self._on_logout()

    def _add_account(self) -> None:
        import party._dm as _dm
        from ._network import close_dm_window

        bui.getsound('powerup01').play()
        _dm._g_skip_accounts_popup = True
        full_logout()
        close_dm_window()
        self._close_popup()
        if self._on_switch:
            self._on_switch()
        babase.apptimer(0.3, _dm.DMWindow)


class AccountWindow:
    def __init__(
        self,
        source_widget=None,
        uid: str = '',
        nickname: str = '?',
        *,
        is_self: bool = False,
        is_friend: bool = True,
        pending_status: str = 'none',
        on_pending_click=None,
        global_chat: bool = False,
        on_logout=None,
        on_switch=None,
        on_profile_updated=None,
    ) -> None:
        self.theme = _theme
        self.source_widget = source_widget

        self._is_self = is_self
        self._is_friend = bool(is_friend) or is_self
        self._uid_str = str(uid or '')
        self._nick = nickname or '?'
        self._self_name = ''
        self._self_desc = ''
        self._pending_status = pending_status
        self._on_pending_click = on_pending_click
        self._global_chat = bool(global_chat) and not is_self
        self._on_logout = on_logout
        self._on_switch = on_switch
        self._on_profile_updated_cb = on_profile_updated

        self.loading = True
        self.error = None
        self.account_data: Optional[dict] = None
        self._nickname_loaded: Optional[str] = None
        self._v2_account: Optional[str] = None
        self._v2_icon_btn: Optional[bui.Widget] = None
        self._block = None
        self._block_until = None
        self._block_timer: Optional[babase.AppTimer] = None
        self._block_choice_minutes: dict = {}
        self._popup_type = 'block'
        self._ban_timer = None
        self._ban_widget: Optional[bui.Widget] = None
        self._ban_data: Optional[dict] = None
        self._ban_reason = ''
        self._name_value_widget: Optional[bui.Widget] = None
        self._footer_widgets: list = []
        self._basic_info_widgets: list = []
        self.header_container = None
        self.error_display_widget = None

        if is_self:
            user = get_session().get('user', {})
            self._self_name = user.get('name', '')
            self._self_desc = user.get('description', '')
            self._uid_str = str(user.get('uid') or '')
            self._nick = user.get('nickname') or '?'
        else:
            self._block = (
                get_invite_block(self._nick) if self._is_friend else None
            )

        self._show_block_btn = False
        self._update_block_button_state()

        self._create_ui(source_widget)
        self._load_initial()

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
            1.1 if uiscale is babase.UIScale.SMALL else
            0.9 if uiscale is babase.UIScale.MEDIUM else 0.72
        )

        self.root = popup_container_widget(
            width=w,
            height=h,
            uiscale=uiscale,
            on_outside_click_call=self._on_outside_click,
            color=self.theme.get_color('COLOR_BACKGROUND'),
            scale=scale,
            scale_origin_stack_offset=(
                source_widget.get_screen_space_center()
                if source_widget is not None and source_widget.exists()
                else None
            ),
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
            text=get_lang_text('DMWindow.accountTitle'),
            color=self.theme.get_color('COLOR_PRIMARY'),
            position=(self._title_x, h - (41 if is_small else 37)),
            size=(0, 0),
            h_align='center', v_align='center',
            scale=1.3,
            max_height=40,
        )

        self.status_widget = tw(
            parent=self.root,
            text=get_lang_text('GlobalChat.loading'),
            color=self.theme.get_color('COLOR_TERTIARY'),
            position=(w * 0.45, h * 0.45),
            h_align='center', v_align='center',
            scale=1.0, maxwidth=w - 50,
        )

        self.loading_spinner = None
        try:
            self.loading_spinner = spinner(
                parent=self.root,
                position=(w * 0.45 - 25, h * 0.45 - 75),
                size=(50, 50), color=(1, 1, 1), visible=True,
            )
        except Exception as e:
            print(f'Error creating spinner: {e}')

    def _depiction_key(self) -> str:
        who = self._uid_str or self._nick or 'anon'
        return f'party-account-{who}' if self._is_self else f'party-friend-{who}'

    def _create_account_content(self) -> None:
        is_small = self._is_small
        h = self._h
        preview_w = self._preview_w
        content_x = 25 + preview_w + self._gap
        self._content_x = content_x
        info_w = self._info_w
        preview_h = h - 120

        self.preview_container = ocw(
            parent=self.root, size=(preview_w, preview_h),
            position=(25, 40), background=False,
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
                depiction_key=self._depiction_key(),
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
            texture=gt('white'), color=(1, 1, 1), opacity=0,
        )

        self._create_top_buttons()

        self.header_container = ocw(
            parent=self.root, size=(info_w, 120),
            position=(content_x, h - 180), background=False,
        )
        self.basic_info_container = ocw(
            parent=self.header_container, size=(info_w, 110),
            position=(0, -20), background=False,
        )

        self.divider_widget = iw(
            parent=self.root,
            position=(content_x + 24, h - (201 if self._is_small else 215)),
            size=(info_w - 58, 1),
            texture=gt('white'),
            color=self.theme.get_color('COLOR_ACCENT'),
        )

        self.desc_widget = tw(
            parent=self.root,
            position=(content_x, h - 415),
            size=(info_w, 180),
            h_align='center', v_align='top',
            text='',
            scale=0.7,
            color=(self.theme.get_color('COLOR_PRIMARY') if self._is_self
                   else self.theme.get_color('COLOR_SECONDARY')),
            maxwidth=info_w,
        )

    def _update_block_button_state(self) -> None:
        self._show_block_btn = (not self._is_self) and (
            bool(self._is_friend and self._block is None) or self._global_chat
        )

    def _create_top_buttons(self) -> None:
        if self._is_self:
            if len(get_accounts_list()) > 1:
                self._accounts_btn = obw(
                    parent=self.root, label='',
                    size=(34, 34),
                    position=(self._w - 44 - 52, self._h - 58),
                    texture=gt('controllerIcon'),
                    color=(1, 1, 1), enable_sound=True,
                    on_activate_call=self._open_accounts,
                )
        elif self._show_block_btn:
            self._block_invite_btn = obw(
                parent=self.root, label='',
                size=(34, 34),
                position=(self._w - 44 - 52, self._h - 58),
                texture=gt('ouyaAButton'),
                color=(1, 1, 1), enable_sound=True,
                on_activate_call=(
                    self._show_global_chat_actions_popup
                    if self._global_chat else self._show_block_new_popup
                ),
            )

    def _display_character(self) -> None:
        data = self.account_data or {}
        char_name = data.get('character') or 'spaz'
        color = tuple(data.get('color') or (1, 1, 1))[:3]
        highlight = tuple(data.get('highlight') or (1, 1, 1))[:3]
        char_key = resolve_character_key(char_name)

        if self._is_self:
            role = str(
                get_session().get('user', {}).get('role', 'USER')
            ).upper()
        else:
            role = str(data.get('role') or 'USER').upper()
        style = role if role in VARIANTS else 'USER'
        name = (
            self._nickname_loaded or data.get('nickname') or self._nick
            or None
        )

        viewer_key = self._depiction_key()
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

    def _display_basic_info(self) -> None:
        if not self.basic_info_container.exists():
            return
        for w in self._basic_info_widgets:
            if w.exists():
                w.delete()
        self._basic_info_widgets = []

        data = self.account_data or {}
        if self._is_self:
            name = self._self_name
            uid = self._uid_str
        else:
            name = data.get('name', '')
            uid = data.get('uid', self._uid_str)
        self._name_value_widget = None

        items = [
            (f'{get_lang_text("ManageAccount.nickname")}:', self._nick or 'Unknown'),
            (f'{get_lang_text("ProfileSearchWindow.name")}:', f'@{name}' if name else 'Unknown'),
            (f'{get_lang_text("Global.uid")}:', f'#{uid}' if uid else 'Unknown'),
        ]

        txt_scale = 0.95
        row_gap = 22 if self._is_small else 25
        row_x = 11
        row_y = 60 if self._is_small else 46
        max_w = self._info_w - 10
        for i, (label, value) in enumerate(items):
            full_text = f'{label} {value}'
            w = tw(
                parent=self.basic_info_container, text=full_text,
                color=self.theme.get_color('COLOR_PRIMARY'),
                size=(max_w, 35), position=(row_x, row_y - (i * row_gap)),
                h_align='left', v_align='top', scale=txt_scale,
                maxwidth=max_w, max_height=25,
                selectable=True, click_activate=True, glow_type='uniform',
                on_activate_call=lambda t=full_text: self._copy_to_clipboard(t),
            )
            self._basic_info_widgets.append(w)
            if i == 1:
                self._name_value_widget = w

    def _display_description(self) -> None:
        if not self.desc_widget.exists():
            return
        if self._is_self:
            raw_desc = self._self_desc
        else:
            raw_desc = (self.account_data or {}).get('description', '')
        has_desc = bool((raw_desc or '').strip())
        desc = (raw_desc or '').strip() or get_lang_text('DM.noDescription')
        desc_y = self._h - (379 if has_desc else 400)
        tw(
            edit=self.desc_widget,
            position=(self._content_x, desc_y),
            text='\n'.join(self._wrap_text(desc, 50)),
        )

    def _wrap_text(self, text: str, width: int) -> list:
        import textwrap
        return textwrap.wrap(text, width=width) or ['']

    def _copy_to_clipboard(self, text: str) -> None:
        idx = text.find(':')
        value = text[idx + 1:].strip() if idx != -1 else text
        try:
            bui.clipboard_set_text(value.lstrip('@#'))
            bui.screenmessage(
                get_lang_text('Global.copiedToClipboard'), color=(0.6, 1.0, 0.6))
            bui.getsound('dingSmall').play()
        except Exception as e:
            print(f'Error copying to clipboard: {e}')

    def _refresh_footer(self) -> None:
        for w in self._footer_widgets:
            if w.exists():
                w.delete()
        self._footer_widgets = []
        content_x = 25 + self._preview_w + self._gap
        info_w = self._info_w

        if self._is_self:
            btn_w = info_w - 48
            self._manage_btn = obw(
                parent=self.root, position=(content_x + 24, 141),
                size=(btn_w, 58),
                label=get_lang_text('DM.manageAccount'),
                color=(0.25, 0.3, 0.45), textcolor=(0.6, 0.6, 0.8),
                icon=gt('chestIcon'), iconscale=0.9, enable_sound=True,
                on_activate_call=self._on_manage_account_press,
            )
            self._footer_widgets.append(self._manage_btn)
            self._footer_widgets.append(obw(
                parent=self.root, position=(content_x + 24, 74),
                size=(btn_w, 58),
                label=get_lang_text('DM.logOut'),
                color=(0.55, 0.15, 0.15), textcolor=(1, 1, 1),
                enable_sound=True, on_activate_call=self._logout,
            ))
        elif self._block:
            self._build_block_footer(content_x, info_w)
        elif not self._is_friend:
            is_pending = self._pending_status in ('pending_sent', 'pending_received')
            back_x = 46 if self._is_small else 60
            self._add_btn = obw(
                parent=self.root,
                position=(back_x + 46, self._h - 62),
                size=(150, 38),
                label=(get_lang_text('GlobalChat.requestPending') if is_pending
                       else get_lang_text('GlobalChat.sendFriendRequest')),
                color=((0.6, 0.35, 0.0) if is_pending else (0.2, 0.5, 0.2)),
                textcolor=(1, 1, 1), enable_sound=True,
                on_activate_call=(self._open_pending if is_pending else self._add_friend),
            )
            self._footer_widgets.append(self._add_btn)

    def _build_block_footer(self, content_x: float, info_w: float) -> None:
        try:
            until = datetime.fromisoformat(self._block['until'])
            self._block_until = until
            remaining_s = max(0, int((until - datetime.now(timezone.utc)).total_seconds()))
        except Exception:
            self._block_until = datetime.now(timezone.utc)
            remaining_s = 0
        mins, secs = divmod(remaining_s, 60)
        timer_text = (
            get_lang_text('InviteBlock.statusMins').format(mins=mins, secs=secs)
            if mins > 0
            else get_lang_text('InviteBlock.statusSecs').format(secs=secs)
        )
        self._block_label = tw(
            parent=self.root,
            position=(content_x + info_w * 0.5, 126),
            size=(0, 0), h_align='center', v_align='center',
            text=timer_text, scale=0.62, color=(1.0, 0.7, 0.3),
            maxwidth=info_w,
        )
        self._footer_widgets.append(self._block_label)
        half = (info_w - 10) / 2
        self._block_btn = obw(
            parent=self.root, position=(content_x, 73), size=(half, 32),
            label=f'{max(1, (remaining_s + 59) // 60)} min',
            color=self.theme.get_color('COLOR_BUTTON'),
            textcolor=self.theme.get_color('COLOR_PRIMARY'),
            enable_sound=True, on_activate_call=self._show_block_minutes_popup,
        )
        self._remove_block_btn = obw(
            parent=self.root, position=(content_x + half + 10, 73), size=(half, 32),
            label=get_lang_text('InviteBlock.removeBlock'),
            color=(0.5, 0.15, 0.15), textcolor=(1, 1, 1),
            enable_sound=True, on_activate_call=self._remove_block,
        )
        self._footer_widgets.append(self._block_btn)
        self._footer_widgets.append(self._remove_block_btn)
        if remaining_s > 0:
            self._block_timer = bui.AppTimer(
                1.0, self._update_block_timer, repeat=True)

    def _load_initial(self) -> None:
        if self._is_self:
            self.loading = False
            self._update_ui()
            threading.Thread(target=self._fetch_self_character, daemon=True).start()
            if self._uid_str:
                threading.Thread(target=self._load_ban, daemon=True).start()
        else:
            threading.Thread(target=self._fetch_other, daemon=True).start()

    def _fetch_self_character(self) -> None:
        try:
            body, status = api('game_account', {})
            if status == 200 and isinstance(body, dict):
                acc = body.get('account') or {}
                self.account_data = {
                    'character': acc.get('active_character') or 'spaz',
                    'color': tuple((acc.get('active_color') or [1, 1, 1])[:3]),
                    'highlight': tuple((acc.get('active_highlight') or [1, 1, 1])[:3]),
                }
                babase.pushcall(self._display_character, from_other_thread=True)
        except Exception:
            pass

    def _fetch_other(self) -> None:
        uid = self._uid_str

        def fetch_thread() -> None:
            try:
                body, status = api('user_by_uid', {'uid': str(uid)})
                if status == 200 and isinstance(body, dict):
                    cache_friend_icon_data(uid, extract_account_icon_data(body))
                    data = {
                        'name': (body.get('name') or '').strip(),
                        'uid': body.get('uid', self._uid_str),
                        'description': (body.get('description') or '').strip(),
                        'v2': body.get('v2') or '',
                        'character': body.get('active_character') or 'spaz',
                        'role': (body.get('role') or 'USER'),
                        'nickname': body.get('nickname') or '',
                    }
                    raw_color = body.get('active_color')
                    raw_highlight = body.get('active_highlight')
                    if isinstance(raw_color, str):
                        try:
                            raw_color = json.loads(raw_color)
                        except Exception:
                            raw_color = None
                    if isinstance(raw_highlight, str):
                        try:
                            raw_highlight = json.loads(raw_highlight)
                        except Exception:
                            raw_highlight = None
                    data['color'] = tuple((raw_color or [1, 1, 1])[:3])
                    data['highlight'] = tuple((raw_highlight or [1, 1, 1])[:3])
                    self.account_data = data
                    self._nickname_loaded = body.get('nickname', '') or None
                    if data['v2']:
                        self._v2_account = data['v2']
                        cache_friend_v2(data['uid'], data['v2'])
                    if not self._is_friend and self._uid_str:
                        try:
                            cb, ch = api(
                                'friends_check', {'friendUid': str(self._uid_str)}
                            )
                            if ch == 200 and isinstance(cb, dict):
                                st = cb.get('status', 'none')
                                if st in ('pending_sent', 'pending_received'):
                                    self._pending_status = st
                        except Exception:
                            pass
                    self.loading = False
                    self.error = None
                else:
                    self.loading = False
                    self.error = get_lang_text('GlobalChat.loadError')
            except Exception:
                self.loading = False
                self.error = get_lang_text('GlobalChat.loadError')
            babase.pushcall(self._update_ui, from_other_thread=True)

        threading.Thread(target=fetch_thread, daemon=True).start()

    def _update_ui(self) -> None:
        if not self.root.exists():
            return
        if self.loading_spinner and self.loading_spinner.exists():
            self.loading_spinner.delete()
            self.loading_spinner = None

        if self.error:
            tw(edit=self.status_widget, text=self.error)
            return

        tw(edit=self.status_widget, text='')

        if self.header_container is None:
            self._create_account_content()
        if self.account_data:
            self._display_character()
        self._display_basic_info()
        self._display_description()
        self._refresh_footer()

        if self._is_self:
            if len(get_accounts_list()) > 1:
                if self._accounts_btn is None or not self._accounts_btn.exists():
                    self._create_top_buttons()
            else:
                btn = getattr(self, '_accounts_btn', None)
                if btn is not None and btn.exists():
                    btn.delete()
                self._accounts_btn = None
            if self._v2_icon_btn is not None and self._v2_icon_btn.exists():
                obw(
                    edit=self._v2_icon_btn,
                    position=(self._v2_button_x(), self._h - 58),
                )

        v2_val = self.account_data.get('v2') if self.account_data else ''
        if self._is_self and not v2_val:
            v2_val = (get_session().get('user', {}) or {}).get('v2') or ''
        if v2_val:
            if self._is_self and not self._v2_account:
                self._v2_account = v2_val
            self._ensure_v2_button()

    def _ensure_v2_button(self) -> None:
        if self._v2_icon_btn is not None and self._v2_icon_btn.exists():
            return
        try:
            self._v2_icon_btn = obw(
                parent=self.root, label='',
                size=(34, 34),
                position=(self._v2_button_x(), self._h - 58),
                texture=gt('levelIcon'), color=(1, 1, 1),
                enable_sound=True, on_activate_call=self._open_v2_profile,
            )
        except Exception as e:
            print(f'AccountWindow level icon failed: {e}')

    def _v2_button_x(self) -> float:
        if self._is_self:
            if len(get_accounts_list()) > 1:
                return self._w - 44 - 96
            return self._w - 44 - 52
        if self._show_block_btn and self._block is None:
            return self._w - 44 - 96
        return self._w - 44 - 52

    def _open_accounts(self) -> None:
        AccountsActionSheet(
            popup_widget=self.root,
            on_logout=self._on_logout,
            on_switch=self._on_switch,
            on_close=self.close,
        )

    def _on_manage_account_press(self) -> None:
        self._set_manage_icon(open_=True)
        self._open_manage_account()

    def _set_manage_icon(self, open_: bool) -> None:
        btn = getattr(self, '_manage_btn', None)
        if btn is not None and btn.exists():
            obw(edit=btn, icon=gt('chestOpenIcon' if open_ else 'chestIcon'))

    def _reset_manage_icon(self) -> None:
        self._set_manage_icon(open_=False)

    def _open_manage_account(self) -> None:
        def _run() -> None:
            body, status = api('manage_account_proxy', {}, None)
            token = (body.get('token')
                     if status in (200, 201) and isinstance(body, dict) else None)

            def _apply() -> None:
                if token:
                    bui.open_url(
                        f'{LUX_WEB_URL}/?proxy={token}&device=Web%20(Account%20Manager)')
                else:
                    err = (body.get('error', 'unknown')
                           if isinstance(body, dict) else f'HTTP {status}')
                    bui.screenmessage(
                        f'Failed to open account management: {err}', color=(1, 0.3, 0.3))
                babase.apptimer(1.5, self._reset_manage_icon)

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _logout(self) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('DM.logoutConfirm'),
            action=self._do_logout,
            ok_text=get_lang_text('DM.logOut'),
            cancel_text=bui.Lstr(resource='cancelText'),
        )
        bui.containerwidget(
            edit=confirm.root_widget, color=self.theme.get_color('COLOR_BACKGROUND'))

    def _do_logout(self) -> None:
        full_logout()
        bui.screenmessage('Logged out.', color=(0.8, 0.8, 0.8))
        bui.getsound('swish').play()
        self.close()
        if self._on_logout:
            self._on_logout()

    def _on_updated(self, fields: dict) -> None:
        if self.root.exists() and 'description' in fields:
            if self._is_self:
                self._self_desc = fields['description']
            elif self.account_data is not None:
                self.account_data['description'] = fields['description']
            self._display_description()
        if self._on_profile_updated_cb:
            self._on_profile_updated_cb(fields)

    def _load_ban(self) -> None:
        body, status = api('auth_me_ban')

        def _apply() -> None:
            if not self.root.exists():
                return
            if status != 200 or not isinstance(body, dict) or not body.get('banned'):
                return
            ban = body.get('ban') or {}
            self._ban_data = ban
            self._ban_reason = (ban.get('reason') or '').strip()
            ban_type = ban.get('ban_type', '')

            def _on_ban_click() -> None:
                if self._ban_reason:
                    bui.screenmessage(
                        get_lang_text('Chat.banReason').format(reason=self._ban_reason),
                        color=(1, 0.15, 0.15))
                    bui.getsound('error').play()

            self._ban_widget = tw(
                parent=self.root,
                text=f'Ban: {format_ban_remaining(self._ban_data)}',
                color=(1.0, 0.2, 0.2),
                position=(25 + self._preview_w + self._gap + 24, 210),
                size=(self._info_w - 48, 20),
                h_align='left', v_align='top', scale=0.7,
                maxwidth=self._info_w - 48, max_height=18,
                selectable=bool(self._ban_reason),
                click_activate=bool(self._ban_reason),
                glow_type='uniform', on_activate_call=_on_ban_click,
            )
            if ban_type != 'permanent':
                self._ban_timer = babase.AppTimer(
                    1.0, babase.CallStrict(self._update_ban_countdown), repeat=True)

        babase.pushcall(_apply, from_other_thread=True)

    def _update_ban_countdown(self) -> None:
        if not (self.root.exists() and self._ban_widget and self._ban_widget.exists()):
            self._ban_timer = None
            return
        text = f'Ban: {format_ban_remaining(self._ban_data or {})}'
        tw(edit=self._ban_widget, text=text)

    def _open_pending(self) -> None:
        tab = 'sent' if self._pending_status == 'pending_sent' else 'received'
        if self._on_pending_click:
            self._on_pending_click(tab)
        else:
            try:
                from ._friends import PendingRequestsPopup
                PendingRequestsPopup(initial_tab=tab)
            except Exception as e:
                print(f'Error opening pending requests: {e}')

    def _add_friend(self) -> None:
        uid = self._uid_str or (self._nickname_loaded or '')
        if not uid:
            bui.screenmessage(get_lang_text('GlobalChat.loadError'), color=(1, 0.5, 0))
            bui.getsound('error').play()
            return
        nick = self._nickname_loaded or uid
        obw(edit=self._add_btn, label=get_lang_text('GlobalChat.sending'),
            color=(0.3, 0.3, 0.3))
        payload = {'uid': self._uid_str} if self._uid_str else {'nickname': nick}

        def _run() -> None:
            body, status = api('friends_add', {}, payload)

            def _apply() -> None:
                if not self.root.exists():
                    return
                if status == 201:
                    bui.screenmessage(
                        get_lang_text('GlobalChat.requestSent').format(nick=nick),
                        color=(0, 1, 0))
                    _assets.play('message_sent', 'cashRegister')
                    self._pending_status = 'pending_sent'
                    obw(edit=self._add_btn,
                        label=get_lang_text('GlobalChat.requestPending'),
                        color=(0.6, 0.35, 0.0), on_activate_call=self._open_pending)
                else:
                    obw(edit=self._add_btn,
                        label=get_lang_text('GlobalChat.sendFriendRequest'),
                        color=(0.2, 0.5, 0.2))
                    if status == 409:
                        bui.screenmessage(
                            get_lang_text('GlobalChat.alreadyFriends'), color=(1, 0.5, 0))
                        bui.getsound('error').play()
                    elif status == 404:
                        bui.screenmessage(
                            get_lang_text('GlobalChat.userNotFound'), color=(1, 0.3, 0.3))
                        bui.getsound('error').play()
                    elif status == 403 and isinstance(body, dict) and body.get('error') == 'BANNED':
                        show_banned_screenmessage(body)
                    else:
                        bui.screenmessage(f'Error ({status}).', color=(1, 0.3, 0.3))
                        bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _open_v2_profile(self) -> None:
        from ._profile import ProfileSearchWindow
        if self._v2_account:
            ProfileSearchWindow(source_widget=self.root, v2=self._v2_account)
        else:
            ProfileSearchWindow(source_widget=self.root, name=self._nick)

    def _show_block_minutes_popup(self) -> None:
        minutes_options = [5, 10, 20, 30, 45, 60, 120, 300]
        choices = [get_lang_text('InviteBlock.blockMinutes').format(min=m)
                   for m in minutes_options]
        self._block_choice_minutes = dict(zip(choices, minutes_options))
        _ThemedPopupMenu(
            position=self._block_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=choices, current_choice=choices[0], delegate=self,
            width=230.0,
            bg_color=self.theme.get_color('COLOR_BACKGROUND'),
            text_color=self.theme.get_color('COLOR_PRIMARY'),
        )

    def _show_block_new_popup(self) -> None:
        minutes_options = [5, 10, 20, 30, 45, 60, 120, 300]
        choices = [get_lang_text('InviteBlock.blockMinutes').format(min=m)
                   for m in minutes_options]
        self._block_choice_minutes = dict(zip(choices, minutes_options))
        self._popup_type = 'blockNew'
        _ThemedPopupMenu(
            position=self._block_invite_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=choices, current_choice=choices[0], delegate=self,
            width=230.0,
            bg_color=self.theme.get_color('COLOR_BACKGROUND'),
            text_color=self.theme.get_color('COLOR_PRIMARY'),
        )

    def _show_global_chat_actions_popup(self) -> None:
        choices = []
        uid = self._uid_str or ''
        choices.append(('unmute', 'GlobalChat.unmute')
                       if is_global_chat_user_muted(uid)
                       else ('mute', 'GlobalChat.mute'))
        choices.append(('unblock', 'GlobalChat.unblock')
                       if is_global_chat_user_blocked(uid)
                       else ('block', 'GlobalChat.block'))
        self._popup_type = 'globalchat'
        _ThemedPopupMenu(
            position=self._block_invite_btn.get_screen_space_center(),
            scale=_get_popup_window_scale(),
            choices=[c for c, _k in choices],
            choices_display=[bui.Lstr(value=get_lang_text(k)) for _c, k in choices],
            current_choice=choices[0][0], delegate=self, width=230.0,
            bg_color=self.theme.get_color('COLOR_BACKGROUND'),
            text_color=self.theme.get_color('COLOR_PRIMARY'),
        )

    def _apply_global_chat_action(self, choice: str) -> None:
        uid = self._uid_str or ''
        nick = self._nickname_loaded or self._nick
        if choice == 'mute':
            add_global_chat_mute(uid, nick)
            bui.screenmessage(
                get_lang_text('GlobalChat.userMuted').format(nick=nick),
                color=(1.0, 0.7, 0.3))
            bui.getsound('ding').play()
        elif choice == 'unmute':
            remove_global_chat_mute(uid)
            bui.screenmessage(
                get_lang_text('GlobalChat.userUnmuted').format(nick=nick),
                color=(0.5, 1.0, 0.5))
            bui.getsound('shieldDown').play()
        elif choice == 'block':
            add_global_chat_block(uid, nick)
            bui.screenmessage(
                get_lang_text('GlobalChat.userBlocked').format(nick=nick),
                color=(1.0, 0.6, 0.3))
            bui.getsound('ding').play()
        elif choice == 'unblock':
            remove_global_chat_block(uid)
            bui.screenmessage(
                get_lang_text('GlobalChat.userUnblocked').format(nick=nick),
                color=(0.5, 1.0, 0.5))
            bui.getsound('shieldDown').play()
        dm = get_active_dm_window()
        if (dm is not None and getattr(dm, '_root_widget', None) is not None
                and dm._root_widget.exists()):
            dm._refresh_global_chat_after_filter()

    def popup_menu_selected_choice(
        self, popup_window: PopupMenuWindow, choice: str
    ) -> None:
        if self._popup_type == 'globalchat':
            self._apply_global_chat_action(choice)
            return
        raw_minutes = self._block_choice_minutes.get(choice)
        if raw_minutes is None:
            try:
                raw_minutes = int(choice)
            except (TypeError, ValueError):
                return
        minutes = max(1, min(raw_minutes, _INVITE_BLOCK_MAX_MINUTES))
        if self._popup_type == 'blockNew':
            from bauiv1lib.confirm import ConfirmWindow
            confirm = ConfirmWindow(
                text=get_lang_text('InviteBlock.confirmBlock').format(
                    nick=self._nick, min=minutes),
                action=babase.CallPartial(self._apply_new_block, minutes),
                ok_text=get_lang_text('InviteBlock.blockBtn'),
                cancel_text=bui.Lstr(resource='cancelText'),
            )
            bui.containerwidget(
                edit=confirm.root_widget,
                color=self.theme.get_color('COLOR_BACKGROUND'))
            return
        set_invite_block(self._nick, minutes)
        self._apply_new_block(minutes)
        dm = get_active_dm_window()
        if dm is not None and dm._root_widget.exists():
            dm._rebuild_friends()

    def popup_menu_closing(self, popup_window: PopupMenuWindow) -> None:
        pass

    def _apply_new_block(self, minutes: int) -> None:
        if not self.root.exists():
            return
        set_invite_block(self._nick, minutes)
        self._popup_type = 'block'
        self._block = {'until': (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()}
        self._update_block_button_state()
        invite = getattr(self, '_block_invite_btn', None)
        if invite is not None and invite.exists():
            invite.delete()
        if self._v2_icon_btn is not None and self._v2_icon_btn.exists():
            obw(edit=self._v2_icon_btn,
                position=(self._v2_button_x(), self._h - 58))
        self._block_timer = None
        self._refresh_footer()
        bui.screenmessage(
            get_lang_text('InviteBlock.blockedFor').format(min=minutes),
            color=(1.0, 0.7, 0.3))
        bui.getsound('ding').play()

    def _remove_block(self) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('InviteBlock.confirmRemove').format(nick=self._nick),
            action=self._do_remove_block,
            ok_text=get_lang_text('InviteBlock.removeBlock'),
            cancel_text=bui.Lstr(resource='cancelText'),
        )
        bui.containerwidget(
            edit=confirm.root_widget, color=self.theme.get_color('COLOR_BACKGROUND'))

    def _do_remove_block(self) -> None:
        clear_invite_block(self._nick)
        self._block_timer = None
        self._block = None
        self._popup_type = 'block'
        self._update_block_button_state()
        self._refresh_footer()
        invite = getattr(self, '_block_invite_btn', None)
        if self._show_block_btn and (invite is None or not invite.exists()):
            self._block_invite_btn = obw(
                parent=self.root, label='', size=(34, 34),
                position=(self._w - 44 - 52, self._h - 58),
                texture=gt('ouyaAButton'), color=(1, 1, 1),
                enable_sound=True, on_activate_call=self._show_block_new_popup,
            )
        if self._v2_icon_btn is not None and self._v2_icon_btn.exists():
            obw(edit=self._v2_icon_btn,
                position=(self._v2_button_x(), self._h - 58))
        bui.screenmessage(
            get_lang_text('InviteBlock.blockRemoved'), color=(0.5, 1.0, 0.5))
        bui.getsound('shieldDown').play()

    def _update_block_timer(self) -> None:
        if not self.root.exists():
            self._block_timer = None
            return
        remaining_s = max(
            0, int((self._block_until - datetime.now(timezone.utc)).total_seconds()))
        if remaining_s <= 0:
            tw(edit=self._block_label,
               text=get_lang_text('InviteBlock.blockRemoved'))
            self._block_timer = None
            return
        mins, secs = divmod(remaining_s, 60)
        text = (
            get_lang_text('InviteBlock.statusMins').format(mins=mins, secs=secs)
            if mins > 0
            else get_lang_text('InviteBlock.statusSecs').format(secs=secs)
        )
        tw(edit=self._block_label, text=text)
        if self._block_btn.exists():
            obw(edit=self._block_btn, label=f'{mins}m' if mins > 0 else f'{secs}s')

    def _on_outside_click(self) -> None:
        if self._is_self and (
            AccountsActionSheet.is_open() or AccountsActionSheet.is_menu_open()
        ):
            return
        self.close()

    def close(self) -> None:
        if not self.root.exists():
            return
        if self._is_self:
            active = AccountsActionSheet._active
            if active is not None and active._popup_widget is self.root:
                active._dismiss_sheet()
            self._ban_timer = None
        self._block_timer = None
        ocw(edit=self.root, transition='out_scale')
        bui.getsound('swish').play()
