# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import os
import weakref

import babase
import bauiv1 as bui
from bauiv1lib import colorpicker
from bauiv1lib.popup import PopupMenu, PopupMenuWindow

from ._constants import (
    special_char,
    CFG_NAME_PREFFERED_LANG, CFG_NAME_UI_SCALE,
    CFG_NAME_COLOR_BACKGROUND, CFG_NAME_COLOR_SECONDARY,
    CFG_NAME_COLOR_TERTIARY, CFG_NAME_COLOR_PRIMARY,
    CFG_NAME_COLOR_ACCENT, CFG_NAME_COLOR_BUTTON,
    CFG_NAME_USE_THEME,     CFG_NAME_MAX_RECENT_SERVERS,
    CFG_NAME_THEME_MODE,
    CFG_NAME_AUTO_REPLAY_ENABLED,
    CFG_NAME_MAX_AUTO_REPLAYS,
    CFG_NAME_CAMERA_AUTO_RESTORE, CFG_NAME_GLOBAL_GATHER,
    CFG_NAME_MAX_CHAT_LOGS, CFG_NAME_MAX_VISIBLE_CHAT_MESSAGES,
    CFG_NAME_MAX_PLAYERINFO,
    CFG_NAME_CHAT_COLOR_INTENSITY, CFG_NAME_IMAGE_RESOLUTION,
     CFG_NAME_DM_NOTIFICATION_TYPE, CFG_NAME_GLOBAL_CHAT_NOTIFY,
    CFG_NAME_DM_NOTIFICATION_POSITION, CFG_NAME_PARTY_NOTIFICATION_TYPE,
    CFG_NAME_PARTY_NOTIFICATION_POSITION,
    CFG_NAME_DM_NOTIFICATION_SOUND, CFG_NAME_PARTY_NOTIFICATION_SOUND,
    NOTIFICATION_SOUND_ORDER, NOTIFICATION_SOUND_NAMES,
    CFG_NAME_PING_MSG_FORMAT, CFG_NAME_PING_ALL_COMMAND, PING_ALL_COMMAND_DEFAULT,
    CFG_NAME_TRANSLATE_SOURCE_TEXT_FIELD, CFG_NAME_TRANSLATE_DESTINATION_TEXT_FIELD,
    CFG_NAME_TRANSLATE_SOURCE_OTHER, CFG_NAME_TRANSLATE_DESTINATION_OTHER,
    CFG_NAME_DM_MSG_FORMAT, DM_MSG_FORMAT_DEFAULT,
    CFG_NAME_JOIN_NOTIFICATIONS,
    CFG_NAME_ROSTER_ACCOUNT_BUTTON,
    CFG_NAME_SERVER_MANAGER_ENABLED, CFG_NAME_SERVER_MANAGER_SEND_DIRECTLY,
    CFG_NAME_USE_AUTORESPONDER,
    CFG_NAME_SHOW_PING_BUTTON, CFG_NAME_SHOW_IP_BUTTON,
    CFG_NAME_SHOW_CHAT_VIEW_BUTTON, CFG_NAME_SHOW_PROFILE_BUTTON,
    CFG_NAME_SHOW_GATHER_BUTTON,
    CFG_NAME_SHOW_SEARCH_BUTTON, CFG_NAME_SHOW_CHATS_BUTTON,
    CFG_NAME_SHOW_FRIENDS_BUTTON, CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON,
    CFG_NAME_SHOW_CAMERA_BUTTON,
    CFG_NAME_SHOW_TRANSLATE_BUTTON, CFG_NAME_SHOW_NAV_MESSAGES,
    CFG_NAME_BUTTON_DEFAULT,
    CFG_NAME_CHAT_VIEWER_TYPE, CHAT_VIEW_TYPE_MULTI,
    CHATS_DIRECTORY,
    LAST_SERVERS_FILE, PLAYERINFO_FILE,
    default_lparty_config,
)
from ._storage import (
    get_lang_text, lparty_config, save_lparty_config, update_lparty_config,
    get_app_lang_as_id, get_languages_for_current_platform, get_save_chat_text,
    set_save_chat_text,
)
from ._info import playerinfo
from ._theme import _theme, _language, _global_visibility
from ._bauiv1x import Switch, SegmentedControl, ColorSlider, ColorPicker, Stepper
from ._gather import set_global_gather_modified
from ._misc import ThemedPopupMenu as _ThemedPopupMenu, back_button
from ._notifications import play_notification_sound
from ._network import (
    get_active_party_window,
    get_active_dm_window,
)


def _widget_ref(widget):
    try:
        return weakref.ref(widget)
    except TypeError:
        return widget


def _resolve_widget(value):
    return value() if isinstance(value, weakref.ref) else value


class _WeakPickerDelegate:
    def __init__(self, window) -> None:
        self._ref = weakref.ref(window)

    def color_picker_selected_color(self, picker, color) -> None:
        window = self._ref()
        if window is not None:
            window.color_picker_selected_color(picker, color)

    def color_picker_closing(self, picker) -> None:
        window = self._ref()
        if window is not None:
            window.color_picker_closing(picker)


def _apply_button_visibility_defaults() -> None:
    """Update global visibility to match default button values"""
    _global_visibility.update('ping_button', True)
    _global_visibility.update('ip_button', True)
    _global_visibility.update('profile_button', True)
    _global_visibility.update('gather_button', True)
    _global_visibility.update('chat_view_button', True)
    _global_visibility.update('search_button', True)
    _global_visibility.update('chats_button', True)
    _global_visibility.update('friends_button', True)
    _global_visibility.update('achievements_button', False)
    _global_visibility.update('camera_button', True)
    _global_visibility.update('translate_button', False)
    _global_visibility.update('nav_messages', True)


class _SettingsPopupMenuWindow(_ThemedPopupMenu):
    """PopupMenuWindow with theme bg and text colors"""


class _SettingsPopupMenu(PopupMenu):

    def _make_popup(self) -> None:
        if not self._button:
            return
        if self._opening_call:
            self._opening_call()
        self._window_widget = _SettingsPopupMenuWindow(
            position=self._button.get_screen_space_center(),
            delegate=self,
            width=self._width,
            maxwidth=self._maxwidth,
            scale=self._scale,
            choices=self._choices,
            current_choice=self._current_choice,
            choices_disabled=self._choices_disabled,
            choices_display=self._choices_display,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
        ).root_widget


class SettingsWindow(bui.Window):

    _open_windows: list = []

    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 420
        self._height = 400
        scroll_w = self._width - 60
        self._col_w = scroll_w - 20

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=bui.WeakCallStrict(self._close),
                scale=(
                    1.35 if uiscale is babase.UIScale.SMALL else
                    1.5 if uiscale is babase.UIScale.MEDIUM else 1.0
                ),
            )
        )

        self._title_widget = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 22),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('Settings.title'),
            scale=0.95,
            color=_theme.get_color('COLOR_TERTIARY'),
        )

        subs = [
            ('COLOR_BACKGROUND', bui.WeakCallPartial(self._on_bg_color_change)),
            ('COLOR_SECONDARY', bui.WeakCallPartial(self._on_secondary_color_change)),
            ('COLOR_ACCENT', bui.WeakCallPartial(self._on_accent_color_change)),
            ('COLOR_ACCENT', bui.WeakCallPartial(self._on_secondary_color_change)),
            ('COLOR_BUTTON', bui.WeakCallPartial(self._on_secondary_color_change)),
            ('COLOR_BUTTON', bui.WeakCallPartial(self._on_back_btn_color_change)),
            ('COLOR_PRIMARY', bui.WeakCallPartial(self._on_back_btn_color_change)),
        ]
        for color_name, callback in subs:
            _theme.subscribe(color_name, callback)
        self._theme_subscriptions = subs

        self._back_btn = back_button(
            parent=self._root_widget,
            position=(30, self._height - 38),
            on_activate_call=bui.WeakCallStrict(self._close),
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=self._back_btn)

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 24),
            size=(scroll_w, self._height - 80),
            selection_loops_to_parent=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._col = bui.columnwidget(
            parent=self._scroll,
            selection_loops_to_parent=True,
        )

        self._build_content()
        SettingsWindow._open_windows.append(self)
        babase.apptimer(1.0, bui.WeakCallStrict(self._keepalive_tick))

    def _keepalive_tick(self) -> None:
        root = self._root_widget
        if root is not None and root.exists():
            babase.apptimer(1.0, bui.WeakCallStrict(self._keepalive_tick))
            return
        try:
            SettingsWindow._open_windows.remove(self)
        except ValueError:
            pass

    def _build_content(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        popup_scale = (
            2.8 if uiscale is babase.UIScale.SMALL else
            1.8 if uiscale is babase.UIScale.MEDIUM else 1.2
        )

        self._add_section(get_lang_text('Settings.sectionInterface'), divider=False)

        self._add_label(get_lang_text('Settings.language'))
        langs = get_languages_for_current_platform()
        ids = list(langs.keys())
        names = list(langs.values())
        current_lang = get_app_lang_as_id()
        if current_lang not in ids:
            current_lang = ids[0]
        self._add_popup(
            width=200,
            scale=popup_scale,
            current_choice=current_lang,
            choices=ids,
            choices_display=[babase.Lstr(value=n) for n in names],
            on_value_change_call=bui.WeakCallPartial(self._on_lang_change),
        )
        self._add_spacer()

        self._add_label(get_lang_text('Settings.uiScale'))
        uiscale_choices = ['2', '1', '0']
        uiscale_labels = [
            get_lang_text('Settings.uiScaleSmall'),
            get_lang_text('Settings.uiScaleMedium'),
            get_lang_text('Settings.uiScaleLarge'),
        ]
        saved_scale = str(lparty_config.get(CFG_NAME_UI_SCALE) or '')
        if saved_scale in uiscale_choices:
            current_uiscale = saved_scale
        else:
            live = bui.app.ui_v1.uiscale
            current_uiscale = (
                '2' if live is babase.UIScale.SMALL else
                '1' if live is babase.UIScale.MEDIUM else '0'
            )
        self._add_popup(
            width=200,
            scale=popup_scale,
            current_choice=current_uiscale,
            choices=uiscale_choices,
            choices_display=[babase.Lstr(value=l) for l in uiscale_labels],
            on_value_change_call=bui.WeakCallPartial(self._on_uiscale_change),
        )
        self._add_spacer()

        self._add_label(get_lang_text('Settings.chatColorIntensity'))
        intensity_choices = ['off', 'soft', 'strong']
        intensity_labels = [
            get_lang_text('Settings.chatColorOff'),
            get_lang_text('Settings.chatColorSoft'),
            get_lang_text('Settings.chatColorStrong'),
        ]
        current_intensity = str(lparty_config.get(CFG_NAME_CHAT_COLOR_INTENSITY, 'strong'))
        if current_intensity not in intensity_choices:
            current_intensity = 'strong'
        self._add_popup(
            width=150,
            scale=popup_scale,
            current_choice=current_intensity,
            choices=intensity_choices,
            choices_display=[babase.Lstr(value=l) for l in intensity_labels],
            on_value_change_call=bui.WeakCallPartial(self._on_chat_color_intensity_change),
        )
        self._add_spacer()

        self._add_label(get_lang_text('Settings.maxVisibleChatMessages'))
        visible_msg_choices = ['20', '25', '30', '40', '50', '75']
        current_visible_msgs = str(lparty_config.get(CFG_NAME_MAX_VISIBLE_CHAT_MESSAGES, 25))
        if current_visible_msgs not in visible_msg_choices:
            current_visible_msgs = '25'
        self._add_popup(
            width=120,
            scale=popup_scale,
            current_choice=current_visible_msgs,
            choices=visible_msg_choices,
            choices_display=[babase.Lstr(value=c) for c in visible_msg_choices],
            on_value_change_call=bui.WeakCallPartial(self._on_max_visible_chat_messages_change),
        )

        self._add_spacer()
        self._add_label(get_lang_text('Settings.preferences'))
        self._add_spacer()

        button_default = bool(lparty_config.get(CFG_NAME_BUTTON_DEFAULT, True))
        self._add_checkbox(
            get_lang_text('Settings.buttonDefault'),
            button_default,
            self._on_button_default_change,
        )

        if not button_default:
            self._add_switch(
                get_lang_text('Settings.showPingButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_PING_BUTTON, True)),
                self._on_show_ping_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showProfileButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_PROFILE_BUTTON, True)),
                self._on_show_profile_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showIPButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_IP_BUTTON, True)),
                self._on_show_ip_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showGatherButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_GATHER_BUTTON, True)),
                self._on_show_gather_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showChatViewButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_CHAT_VIEW_BUTTON, True)),
                self._on_show_chat_view_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showSearchButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_SEARCH_BUTTON, True)),
                self._on_show_search_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showChatsButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_CHATS_BUTTON, True)),
                self._on_show_chats_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showFriendsButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_FRIENDS_BUTTON, True)),
                self._on_show_friends_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showCameraButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_CAMERA_BUTTON, True)),
                self._on_show_camera_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showIconsButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON, True)),
                self._on_show_achievements_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showTranslateButton'),
                bool(lparty_config.get(CFG_NAME_SHOW_TRANSLATE_BUTTON, True)),
                self._on_show_translate_button_change,
            )
            self._add_switch(
                get_lang_text('Settings.showNavMessages'),
                bool(lparty_config.get(CFG_NAME_SHOW_NAV_MESSAGES, True)),
                self._on_show_nav_messages_change,
            )

        use_theme = bool(lparty_config.get(CFG_NAME_USE_THEME, True))
        self._add_checkbox(
            get_lang_text('Settings.useTheme'),
            use_theme,
            self._on_use_theme_change,
        )
        self._add_spacer()

        if use_theme:
            current_mode = int(lparty_config.get(CFG_NAME_THEME_MODE, 0))
            segment_labels = [
                get_lang_text('Settings.themeModeSlider'),
                get_lang_text('Settings.themeModePicker'),
                get_lang_text('Settings.themeModeDefault'),
            ]
            accent = _theme.get_color('COLOR_ACCENT')
            btn_col = _theme.get_color('COLOR_BUTTON')
            track_col = tuple(max(0.0, c - 0.05) for c in btn_col)
            self._theme_segment = SegmentedControl(
                parent=self._col,
                segments=segment_labels,
                selected_index=current_mode,
                position=(0, 0),
                size=(self._col_w - 20, 36),
                color=track_col,
                thumb_color=accent,
                on_value_change=bui.WeakCallPartial(self._on_theme_mode_change),
            )
            self._add_spacer()
            self._build_theme_mode_content(current_mode)
        else:
            color_slots = [
                (CFG_NAME_COLOR_BACKGROUND, 'Settings.colorBackground'),
                (CFG_NAME_COLOR_BUTTON, 'Settings.colorButton'),
                (CFG_NAME_COLOR_PRIMARY, 'Settings.colorPrimary'),
                (CFG_NAME_COLOR_SECONDARY, 'Settings.colorSecondary'),
                (CFG_NAME_COLOR_TERTIARY, 'Settings.colorTertiary'),
                (CFG_NAME_COLOR_ACCENT, 'Settings.colorAccent'),
            ]
            for cfg_key, lang_key in color_slots:
                label = get_lang_text(lang_key)
                slot_btn = bui.buttonwidget(
                    parent=self._col,
                    position=(0, 0),
                    size=(min(self._col_w, max(140, len(label) * 10)), 36),
                    label=label,
                    autoselect=True,
                    color=_theme.get_color('COLOR_BUTTON'),
                    textcolor=_theme.get_color('COLOR_TERTIARY'),
                )
                bui.buttonwidget(
                    edit=slot_btn,
                    on_activate_call=lambda _k=cfg_key, _b=slot_btn: self._open_manual_picker(_k, _b),
                )
                self._add_spacer()

        self._add_section(get_lang_text('Settings.sectionOptions'))

        self._add_checkbox(
            get_lang_text('Settings.globalGather'),
            bool(lparty_config.get(CFG_NAME_GLOBAL_GATHER, True)),
            self._on_global_gather_change,
        )
        self._add_spacer()

        self._add_checkbox(
            get_lang_text('Settings.cameraAutoRestore'),
            bool(lparty_config.get(CFG_NAME_CAMERA_AUTO_RESTORE, True)),
            self._on_camera_auto_restore_change,
        )
        self._add_spacer()

        self._add_checkbox(
            get_lang_text('Settings.saveChatText'),
            bool(get_save_chat_text()),
            self._on_save_chat_text_change,
        )
        self._add_spacer()

        self._add_checkbox(
            get_lang_text('Settings.rosterAccountButton'),
            bool(lparty_config.get(CFG_NAME_ROSTER_ACCOUNT_BUTTON, False)),
            self._on_roster_account_button_change,
        )
        self._add_spacer()

        self._add_checkbox(
            get_lang_text('Settings.joinNotifications'),
            bool(lparty_config.get(CFG_NAME_JOIN_NOTIFICATIONS, True)),
            self._on_join_notifications_change,
        )
        self._add_spacer()

        self._add_checkbox(
            get_lang_text('Settings.useAutoresponder'),
            bool(lparty_config.get(CFG_NAME_USE_AUTORESPONDER, False)),
            self._on_use_autoresponder_change,
        )
        self._add_spacer()

        bui.textwidget(
            parent=self._col,
            size=(self._col_w, 30),
            maxwidth=self._col_w - 10,
            text=get_lang_text('Settings.pingMsgFormat'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='left',
            v_align='center',
        )
        self._add_label(get_lang_text('Settings.pingMsgFormatHint'))
        current_fmt = str(
            lparty_config.get(
                CFG_NAME_PING_MSG_FORMAT, get_lang_text('Settings.pingMsgFormatDefault')
            )
        )
        bui.textwidget(parent=self._col, text='', size=(self._col_w, 3))
        self._ping_fmt_field = bui.textwidget(
            parent=self._col,
            size=(self._col_w * 0.7 + 20, 40),
            text=current_fmt,
            editable=True,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=int(self._col_w * 0.7) + 10,
            max_chars=20,
            padding=4,
        )
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(80, 36),
            label='OK',
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=bui.WeakCallStrict(self._on_ping_fmt_save),
        )
        self._add_spacer()

        self._add_divider()

        bui.textwidget(
            parent=self._col,
            size=(self._col_w, 30),
            maxwidth=self._col_w - 10,
            text=get_lang_text('Settings.pingAllCommand'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='left',
            v_align='center',
        )
        self._add_label(get_lang_text('Settings.pingAllCommandHint'))
        current_ping_all = str(
            lparty_config.get(
                CFG_NAME_PING_ALL_COMMAND, PING_ALL_COMMAND_DEFAULT
            )
        )
        bui.textwidget(parent=self._col, text='', size=(self._col_w, 3))
        self._ping_all_cmd_field = bui.textwidget(
            parent=self._col,
            size=(self._col_w * 0.7 + 20, 40),
            text=current_ping_all,
            editable=True,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=int(self._col_w * 0.7) + 10,
            max_chars=40,
            padding=4,
        )
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(80, 36),
            label='OK',
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=bui.WeakCallStrict(self._on_ping_all_cmd_save),
        )
        self._add_spacer()

        btn_label = get_lang_text('Settings.translationSettings')
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(self._col_w, max(180, len(btn_label) * 10)), 40),
            label=btn_label,
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=TranslationSettings,
        )
        self._add_spacer()

        self._add_section(get_lang_text('Settings.sectionDM'))

        bui.textwidget(
            parent=self._col,
            size=(self._col_w, 30),
            maxwidth=self._col_w - 10,
            text=get_lang_text('Settings.dmMsgFormat'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='left',
            v_align='center',
        )
        self._add_label(get_lang_text('Settings.dmMsgFormatHint'))
        current_dm_fmt = str(
            lparty_config.get(CFG_NAME_DM_MSG_FORMAT, DM_MSG_FORMAT_DEFAULT)
        )
        bui.textwidget(parent=self._col, text='', size=(self._col_w, 3))
        self._dm_fmt_field = bui.textwidget(
            parent=self._col,
            size=(self._col_w * 0.7 + 20, 40),
            text=current_dm_fmt,
            editable=True,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=int(self._col_w * 0.7) + 10,
            max_chars=40,
            padding=4,
        )
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(80, 36),
            label='OK',
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=bui.WeakCallStrict(self._on_dm_fmt_save),
        )
        self._add_spacer()

        self._add_label(get_lang_text('Image.resolution'))
        res_choices = ['10', '35', '50', '80', '120', '200']
        res_labels = [
            get_lang_text('Image.resolution10'),
            get_lang_text('Image.resolution35'),
            get_lang_text('Image.resolution50'),
            get_lang_text('Image.resolution80'),
            get_lang_text('Image.resolution120'),
            get_lang_text('Image.resolution200'),
        ]
        current_res = str(lparty_config.get(CFG_NAME_IMAGE_RESOLUTION, '35'))
        if current_res not in res_choices:
            current_res = '35'
        self._add_popup(
            width=200,
            scale=popup_scale,
            current_choice=current_res,
            choices=res_choices,
            choices_display=[babase.Lstr(value=l) for l in res_labels],
            on_value_change_call=bui.WeakCallPartial(self._on_image_resolution_change),
        )
        self._add_spacer()

        self._add_checkbox(
            get_lang_text('Settings.globalChatNotify'),
            bool(lparty_config.get(CFG_NAME_GLOBAL_CHAT_NOTIFY, False)),
            self._on_global_chat_notify_change,
        )
        self._add_spacer()

        self._add_section(get_lang_text('Settings.sectionNotifications'))

        sound_choices = [''] + list(NOTIFICATION_SOUND_ORDER)
        sound_labels = [get_lang_text('Settings.notificationSoundDefault')] + [
            NOTIFICATION_SOUND_NAMES[key] for key in NOTIFICATION_SOUND_ORDER
        ]

        self._add_label(get_lang_text('Settings.partyNotificationType'))
        party_notif_choices = ['default', 'transparent', 'outlined', 'toast']
        party_notif_labels = [
            get_lang_text('Settings.dmNotificationDefault'),
            get_lang_text('Settings.dmNotificationTransparent'),
            get_lang_text('Settings.dmNotificationOutlined'),
            get_lang_text('Settings.notificationToast'),
        ]
        current_party_notif = str(lparty_config.get(CFG_NAME_PARTY_NOTIFICATION_TYPE, 'default'))
        if current_party_notif not in party_notif_choices:
            current_party_notif = 'default'
        self._add_popup(
            width=200,
            scale=popup_scale,
            current_choice=current_party_notif,
            choices=party_notif_choices,
            choices_display=[babase.Lstr(value=l) for l in party_notif_labels],
            on_value_change_call=bui.WeakCallPartial(self._on_party_notification_type_change),
        )
        if current_party_notif not in ('default', 'toast'):
            self._add_label(get_lang_text('Settings.partyNotificationPosition'))
            party_pos_choices = ['top-left', 'top-center', 'top-right', 'bottom-left', 'bottom-center', 'bottom-right']
            party_pos_labels = [
                get_lang_text('Settings.dmPosTopLeft'),
                get_lang_text('Settings.dmPosTopCenter'),
                get_lang_text('Settings.dmPosTopRight'),
                get_lang_text('Settings.dmPosBottomLeft'),
                get_lang_text('Settings.dmPosBottomCenter'),
                get_lang_text('Settings.dmPosBottomRight'),
            ]
            current_party_pos = str(lparty_config.get(CFG_NAME_PARTY_NOTIFICATION_POSITION, 'top-right'))
            if current_party_pos not in party_pos_choices:
                current_party_pos = 'top-right'
            self._add_popup(
                width=200,
                scale=popup_scale,
                current_choice=current_party_pos,
                choices=party_pos_choices,
                choices_display=[babase.Lstr(value=l) for l in party_pos_labels],
                on_value_change_call=bui.WeakCallPartial(self._on_party_notification_position_change),
            )
        self._add_label(get_lang_text('Settings.partyNotificationSound'))
        current_party_sound = str(lparty_config.get(CFG_NAME_PARTY_NOTIFICATION_SOUND, ''))
        if current_party_sound not in sound_choices:
            current_party_sound = ''
        self._add_popup(
            width=200,
            scale=popup_scale,
            current_choice=current_party_sound,
            choices=sound_choices,
            choices_display=[babase.Lstr(value=l) for l in sound_labels],
            on_value_change_call=bui.WeakCallPartial(self._on_party_notification_sound_change),
        )
        self._add_spacer()
        self._add_divider()
        self._add_spacer()

        self._add_label(get_lang_text('Settings.dmNotificationType'))
        notif_choices = ['transparent', 'outlined', 'toast', 'default']
        notif_labels = [
            get_lang_text('Settings.dmNotificationTransparent'),
            get_lang_text('Settings.dmNotificationOutlined'),
            get_lang_text('Settings.notificationToast'),
            get_lang_text('Settings.dmNotificationDefault'),
        ]
        current_notif = str(lparty_config.get(CFG_NAME_DM_NOTIFICATION_TYPE, 'transparent'))
        if current_notif == 'window':
            current_notif = 'solid'
        elif current_notif == 'achievement':
            current_notif = 'transparent'
        if current_notif not in notif_choices:
            current_notif = 'transparent'
        self._add_popup(
            width=200,
            scale=popup_scale,
            current_choice=current_notif,
            choices=notif_choices,
            choices_display=[babase.Lstr(value=l) for l in notif_labels],
            on_value_change_call=bui.WeakCallPartial(self._on_dm_notification_type_change),
        )
        if current_notif not in ('default', 'toast'):
            self._add_label(get_lang_text('Settings.dmNotificationPosition'))
            pos_choices = ['top-left', 'top-center', 'top-right', 'bottom-left', 'bottom-center', 'bottom-right']
            pos_labels = [
                get_lang_text('Settings.dmPosTopLeft'),
                get_lang_text('Settings.dmPosTopCenter'),
                get_lang_text('Settings.dmPosTopRight'),
                get_lang_text('Settings.dmPosBottomLeft'),
                get_lang_text('Settings.dmPosBottomCenter'),
                get_lang_text('Settings.dmPosBottomRight'),
            ]
            current_pos = str(lparty_config.get(CFG_NAME_DM_NOTIFICATION_POSITION, 'top-left'))
            if current_pos not in pos_choices:
                current_pos = 'top-left'
            self._add_popup(
                width=200,
                scale=popup_scale,
                current_choice=current_pos,
                choices=pos_choices,
                choices_display=[babase.Lstr(value=l) for l in pos_labels],
                on_value_change_call=bui.WeakCallPartial(self._on_dm_notification_position_change),
            )
        self._add_label(get_lang_text('Settings.dmNotificationSound'))
        current_dm_sound = str(lparty_config.get(CFG_NAME_DM_NOTIFICATION_SOUND, ''))
        if current_dm_sound not in sound_choices:
            current_dm_sound = ''
        self._add_popup(
            width=200,
            scale=popup_scale,
            current_choice=current_dm_sound,
            choices=sound_choices,
            choices_display=[babase.Lstr(value=l) for l in sound_labels],
            on_value_change_call=bui.WeakCallPartial(self._on_dm_notification_sound_change),
        )
        self._add_spacer()

        self._add_section(get_lang_text('Settings.sectionServerManager'))

        self._add_switch(
            get_lang_text('Settings.serverManagerEnabled'),
            bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_ENABLED, False)),
            self._on_server_manager_enabled_change,
            style=Switch.Style.ICON,
        )
        self._add_switch(
            get_lang_text('Settings.serverManagerSendDirectly'),
            bool(lparty_config.get(CFG_NAME_SERVER_MANAGER_SEND_DIRECTLY, False)),
            self._on_server_manager_send_directly_change,
            style=Switch.Style.ICON,
        )
        self._add_spacer()

        self._add_section(get_lang_text('Settings.sectionStorage'))

        self._add_label(get_lang_text('Settings.maxRecentServers'))
        max_choices = ['3', '5', '10', '20']
        current_max = str(lparty_config.get(CFG_NAME_MAX_RECENT_SERVERS, 5))
        if current_max not in max_choices:
            current_max = '5'
        self._add_popup(
            width=100,
            scale=popup_scale,
            current_choice=current_max,
            choices=max_choices,
            choices_display=[babase.Lstr(value=c) for c in max_choices],
            on_value_change_call=bui.WeakCallPartial(self._on_max_recent_servers_change),
        )
        rs_used = self._count_recent_servers()
        self._rs_counter_widget, _ = self._add_counter_row(
            used=rs_used,
            limit=int(current_max),
            on_path_press=self._on_recent_servers_path_press,
        )
        self._add_spacer()

        self._add_label(get_lang_text('Settings.maxChatLogs'))
        max_chat_choices = ['50', '100', '200', '500', '1000']
        current_max_chat = str(lparty_config.get(CFG_NAME_MAX_CHAT_LOGS, 100))
        if current_max_chat not in max_chat_choices:
            current_max_chat = '100'
        self._add_popup(
            width=120,
            scale=popup_scale,
            current_choice=current_max_chat,
            choices=max_chat_choices,
            choices_display=[babase.Lstr(value=c) for c in max_chat_choices],
            on_value_change_call=bui.WeakCallPartial(self._on_max_chat_logs_change),
        )
        chat_used = self._count_chat_logs()
        self._chat_counter_widget, _ = self._add_counter_row(
            used=chat_used,
            limit=int(current_max_chat),
            on_path_press=self._on_chat_logs_path_press,
        )
        self._add_spacer()

        self._add_label(get_lang_text('Settings.maxPlayerInfo'))
        max_pi_choices = ['100', '500', '1000', '2000', '5000']
        current_max_pi = str(lparty_config.get(CFG_NAME_MAX_PLAYERINFO, 1000))
        if current_max_pi not in max_pi_choices:
            current_max_pi = '1000'
        self._add_popup(
            width=120,
            scale=popup_scale,
            current_choice=current_max_pi,
            choices=max_pi_choices,
            choices_display=[babase.Lstr(value=c) for c in max_pi_choices],
            on_value_change_call=bui.WeakCallPartial(self._on_max_playerinfo_change),
        )
        pi_used = self._count_playerinfo()
        self._pi_counter_widget, _ = self._add_counter_row(
            used=pi_used,
            limit=int(current_max_pi),
            on_path_press=self._on_playerinfo_path_press,
        )
        self._add_spacer()

        self._add_checkbox(
            get_lang_text('Settings.autoReplayEnabled'),
            bool(lparty_config.get(CFG_NAME_AUTO_REPLAY_ENABLED, False)),
            self._on_auto_replay_enabled_change,
        )
        if lparty_config.get(CFG_NAME_AUTO_REPLAY_ENABLED, False):
            self._add_label(get_lang_text('Settings.maxAutoReplays'))
            ar_choices = ['3', '5', '10', '20']
            current_ar = str(lparty_config.get(CFG_NAME_MAX_AUTO_REPLAYS, 5))
            if current_ar not in ar_choices:
                current_ar = '5'
            self._add_popup(
                width=100,
                scale=popup_scale,
                current_choice=current_ar,
                choices=ar_choices,
                choices_display=[babase.Lstr(value=c) for c in ar_choices],
                on_value_change_call=bui.WeakCallPartial(self._on_max_auto_replays_change),
            )
            ar_used = self._count_auto_replays()
            self._ar_counter_widget, _ = self._add_counter_row(
                used=ar_used,
                limit=int(current_ar),
                on_path_press=self._on_auto_replays_path_press,
            )
        self._add_spacer()

        self._add_section(get_lang_text('Settings.sectionDevelopers'))

        self._add_label(get_lang_text('Settings.networkLabel'))
        network_label = get_lang_text('Settings.networkTest')
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(self._col_w, max(180, len(network_label) * 10)), 40),
            label=network_label,
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=bui.WeakCallStrict(self._on_network_test_press),
        )
        self._add_spacer()

        self._add_label(get_lang_text('Settings.viewerLabel'))
        viewer_label = get_lang_text('Settings.viewerTest')
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(self._col_w, max(180, len(viewer_label) * 10)), 40),
            label=viewer_label,
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=bui.WeakCallStrict(self._on_viewer_test_press),
        )
        self._add_spacer()

        self._add_label(get_lang_text('Settings.bsRemoteLabel'))
        bsremote_label = get_lang_text('Settings.bsRemoteOpen')
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(self._col_w, max(180, len(bsremote_label) * 10)), 40),
            label=bsremote_label,
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            on_activate_call=bui.WeakCallStrict(self._on_bsremote_press),
        )
        self._add_spacer()

        self._add_section(get_lang_text('Settings.sectionReset'))

        reset_label = get_lang_text('Settings.resetConfig')
        bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(self._col_w, max(180, len(reset_label) * 10)), 40),
            label=reset_label,
            autoselect=True,
            color=(0.6, 0.1, 0.1),
            textcolor=(1.0, 1.0, 1.0),
            on_activate_call=bui.WeakCallStrict(self._on_reset_config_press),
        )

    def _rebuild_content(self) -> None:
        if self._col and self._col.exists():
            self._col.delete()
        self._col = bui.columnwidget(
            parent=self._scroll,
            selection_loops_to_parent=True,
        )
        bui.textwidget(
            edit=self._title_widget,
            text=get_lang_text('Settings.title'),
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        self._build_content()

    def _on_bg_color_change(self, new_color: tuple) -> None:
        if self._root_widget and self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, color=new_color)

    def _on_secondary_color_change(self, _: tuple) -> None:
        if self._root_widget and self._root_widget.exists():
            self._rebuild_content()

    def _on_accent_color_change(self, new_color: tuple) -> None:
        if self._scroll and self._scroll.exists():
            bui.scrollwidget(edit=self._scroll, color=new_color)

    def _on_back_btn_color_change(self, _: tuple) -> None:
        if self._back_btn and self._back_btn.exists():
            bui.buttonwidget(
                edit=self._back_btn,
                color=_theme.get_color('COLOR_BUTTON'),
                textcolor=_theme.get_color('COLOR_PRIMARY'),
            )

    def _add_popup(self, parent: bui.Widget | None = None, **kwargs) -> _SettingsPopupMenu:
        pm = _SettingsPopupMenu(parent=parent or self._col, position=(0, 0), **kwargs)
        btn = pm.get_button()
        if btn and btn.exists():
            bui.buttonwidget(
                edit=btn,
                color=_theme.get_color('COLOR_BUTTON'),
                textcolor=_theme.get_color('COLOR_TERTIARY'),
            )
        return pm

    def _add_label(self, text: str, parent: bui.Widget | None = None) -> None:
        bui.textwidget(
            parent=parent or self._col,
            size=(self._col_w, 30),
            maxwidth=self._col_w - 20,
            text=text,
            editable=False,
            color=_theme.get_color('COLOR_TERTIARY'),
        )

    def _add_checkbox(self, text: str, value: bool, callback) -> None:
        w = bui.checkboxwidget(
            parent=self._col,
            size=(self._col_w, 32),
            maxwidth=self._col_w * 0.9 - 10,
            text=text,
            scale=0.85,
            value=value,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
        )
        bui.checkboxwidget(
            edit=w,
            on_value_change_call=lambda v, _cb=bui.WeakCallPartial(callback), _wr=_widget_ref(w): _cb(v, _resolve_widget(_wr)),
        )

    def _add_switch(self, text: str, value: bool, callback, style: int = Switch.Style.MATERIAL) -> None:
        row_h = 34
        row = bui.containerwidget(
            parent=self._col,
            size=(self._col_w, row_h),
            background=False,
        )
        bui.textwidget(
            parent=row,
            size=(self._col_w - 90, row_h),
            position=(0, 0),
            text=text,
            maxwidth=self._col_w - 90,
            color=_theme.get_color('COLOR_TERTIARY'),
            v_align='center',
        )
        accent = _theme.get_color('COLOR_ACCENT')
        btn_col = _theme.get_color('COLOR_BUTTON')
        on_col = tuple(min(1.0, c + 0.15) for c in btn_col)
        sw = Switch(
            parent=row,
            position=(self._col_w - 70, (row_h - 30) / 2),
            size=(60, 30),
            value=value,
            style=style,
            color=accent,
            on_value_change=bui.WeakCallPartial(callback),
        )
        sw.track_off_col = btn_col
        sw.track_on_col = on_col
        if style == Switch.Style.OUTLINE:
            sw.thumb_on_col = accent
            init_thumb = accent if value else (1, 1, 1)
            bui.imagewidget(sw.thumb, color=init_thumb)
            init_track = on_col if value else btn_col
            bui.imagewidget(sw.capsule_l, color=init_track)
            bui.imagewidget(sw.capsule_r, color=init_track)
            bui.imagewidget(sw.capsule_bar, color=init_track)
        if style == Switch.Style.ICON:
            sw.thumb_on_col = accent
            init_thumb = accent if value else (1, 1, 1)
            bui.imagewidget(sw.thumb, color=init_thumb)
            init_track = on_col if value else btn_col
            bui.imagewidget(sw.capsule_l, color=init_track)
            bui.imagewidget(sw.capsule_r, color=init_track)
            bui.imagewidget(sw.capsule_bar, color=init_track)
            bui.imagewidget(sw.icon_dot, color=init_track)
        if style == Switch.Style.MATERIAL:
            sw.check_color = accent
            init_col = on_col if value else btn_col
            bui.imagewidget(sw.capsule_l, color=init_col)
            bui.imagewidget(sw.capsule_r, color=init_col)
            bui.imagewidget(sw.capsule_bar, color=init_col)
            if hasattr(sw, 'dots'):
                for d in sw.dots:
                    bui.imagewidget(d, color=accent)

    def _add_spacer(self, parent: bui.Widget | None = None) -> None:
        bui.textwidget(parent=parent or self._col, text='', size=(self._col_w, 12))

    def _add_divider(self) -> None:
        bui.textwidget(parent=self._col, text='', size=(self._col_w, 10))
        bui.imagewidget(
            parent=self._col,
            size=(self._col_w - 20, 1),
            texture=bui.gettexture('white'),
            color=_theme.get_color('COLOR_ACCENT'),
            opacity=0.18,
        )
        bui.textwidget(parent=self._col, text='', size=(self._col_w, 10))

    def _add_section(self, label: str, divider: bool = True) -> None:
        if divider:
            bui.textwidget(parent=self._col, text='', size=(self._col_w, 11))
            bui.imagewidget(
                parent=self._col,
                size=(self._col_w - 20, 1),
                texture=bui.gettexture('white'),
                color=_theme.get_color('COLOR_ACCENT'),
            )
            bui.textwidget(parent=self._col, text='', size=(self._col_w, 6))
        else:
            bui.textwidget(parent=self._col, text='', size=(self._col_w, 6))
        bui.textwidget(
            parent=self._col,
            size=(self._col_w, 28),
            maxwidth=self._col_w,
            text=label,
            color=_theme.get_color('COLOR_PRIMARY'),
            h_align='center',
            v_align='center',
        )

    def _on_uiscale_change(self, val: str) -> None:
        import babase
        uiscale_map = {
            '0': babase.UIScale.LARGE,
            '1': babase.UIScale.MEDIUM,
            '2': babase.UIScale.SMALL,
        }
        scale = uiscale_map.get(val)
        if scale is None:
            return
        lparty_config[CFG_NAME_UI_SCALE] = val
        save_lparty_config(lparty_config)
        self._unsubscribe()
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        babase.app.set_ui_scale(scale)

    def _on_lang_change(self, lang_id: str) -> None:
        update_lparty_config(CFG_NAME_PREFFERED_LANG, lang_id)
        _language.update_language(lang_id)
        self._rebuild_content()

    def _on_max_recent_servers_change(self, val: str) -> None:
        lparty_config[CFG_NAME_MAX_RECENT_SERVERS] = int(val)
        save_lparty_config(lparty_config)
        if hasattr(self, '_rs_counter_widget') and self._rs_counter_widget.exists():
            used = self._count_recent_servers()
            limit = int(val)
            bui.textwidget(
                edit=self._rs_counter_widget,
                text=get_lang_text('Settings.storageCounter').format(
                    used=used, limit=limit
                ),
                color=self._usage_color(used, limit),
            )

    def _on_max_auto_replays_change(self, val: str) -> None:
        lparty_config[CFG_NAME_MAX_AUTO_REPLAYS] = int(val)
        save_lparty_config(lparty_config)
        if hasattr(self, '_ar_counter_widget') and self._ar_counter_widget.exists():
            used = self._count_auto_replays()
            limit = int(val)
            bui.textwidget(
                edit=self._ar_counter_widget,
                text=get_lang_text('Settings.storageCounter').format(
                    used=used, limit=limit
                ),
                color=self._usage_color(used, limit),
            )

    def _on_auto_replay_enabled_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_AUTO_REPLAY_ENABLED] = bool(val)
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))
        self._rebuild_content()

    def _on_camera_auto_restore_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_CAMERA_AUTO_RESTORE] = val
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))

    def _on_save_chat_text_change(self, val: bool, widget: bui.Widget) -> None:
        set_save_chat_text(val)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))

    def _on_roster_account_button_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_ROSTER_ACCOUNT_BUTTON] = bool(val)
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))

    def _on_join_notifications_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_JOIN_NOTIFICATIONS] = val
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))

    def _on_use_autoresponder_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_USE_AUTORESPONDER] = val
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))

    def _on_network_test_press(self) -> None:
        from ._nntesting import NetTestingWindow

        NetTestingWindow()

    def _on_viewer_test_press(self) -> None:
        from ._character import CharacterViewerWindow

        CharacterViewerWindow()

    def _on_bsremote_press(self) -> None:
        from ._bsremote import BSRemoteWindow

        BSRemoteWindow()

    def _on_reset_config_press(self) -> None:
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('Settings.resetConfigConfirm'),
            action=bui.WeakCallStrict(self._do_reset_config),
            ok_text=get_lang_text('Settings.resetConfigConfirmOk'),
            cancel_text=get_lang_text('Settings.resetConfigConfirmCancel'),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_reset_config(self) -> None:
        import copy
        lparty_config.clear()
        lparty_config.update(copy.deepcopy(default_lparty_config))
        save_lparty_config(lparty_config)
        _language.refresh_from_config()
        _theme.update_colors({
            'COLOR_BACKGROUND': tuple(lparty_config[CFG_NAME_COLOR_BACKGROUND]),
            'COLOR_BUTTON': tuple(lparty_config[CFG_NAME_COLOR_BUTTON]),
            'COLOR_PRIMARY': tuple(lparty_config[CFG_NAME_COLOR_PRIMARY]),
            'COLOR_SECONDARY': tuple(lparty_config[CFG_NAME_COLOR_SECONDARY]),
            'COLOR_TERTIARY': tuple(lparty_config[CFG_NAME_COLOR_TERTIARY]),
            'COLOR_ACCENT': tuple(lparty_config[CFG_NAME_COLOR_ACCENT]),
        })
        _apply_button_visibility_defaults()
        self._rebuild_content()

    def _on_dm_notification_type_change(self, val: str) -> None:
        lparty_config[CFG_NAME_DM_NOTIFICATION_TYPE] = val
        save_lparty_config(lparty_config)
        label_key = {
            'toast': 'Settings.notificationToast',
            'default': 'Settings.dmNotificationDefault',
            'transparent': 'Settings.dmNotificationTransparent',
            'outlined': 'Settings.dmNotificationOutlined',
        }.get(val, val)
        babase.screenmessage(
            f"{get_lang_text('Settings.dmNotificationType')}: {get_lang_text(label_key)}",
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._rebuild_content()

    def _on_party_notification_type_change(self, val: str) -> None:
        lparty_config[CFG_NAME_PARTY_NOTIFICATION_TYPE] = val
        save_lparty_config(lparty_config)
        label_key = {
            'toast': 'Settings.notificationToast',
            'default': 'Settings.dmNotificationDefault',
            'transparent': 'Settings.dmNotificationTransparent',
            'outlined': 'Settings.dmNotificationOutlined',
        }.get(val, val)
        babase.screenmessage(
            f"{get_lang_text('Settings.partyNotificationType')}: {get_lang_text(label_key)}",
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._rebuild_content()

    def _on_party_notification_position_change(self, val: str) -> None:
        lparty_config[CFG_NAME_PARTY_NOTIFICATION_POSITION] = val
        save_lparty_config(lparty_config)
        label_key = {
            'top-left': 'Settings.dmPosTopLeft',
            'top-center': 'Settings.dmPosTopCenter',
            'top-right': 'Settings.dmPosTopRight',
            'bottom-left': 'Settings.dmPosBottomLeft',
            'bottom-center': 'Settings.dmPosBottomCenter',
            'bottom-right': 'Settings.dmPosBottomRight',
        }.get(val, val)
        babase.screenmessage(
            f"{get_lang_text('Settings.partyNotificationPosition')}: {get_lang_text(label_key)}",
            color=_theme.get_color('COLOR_ACCENT'),
        )

    def _on_dm_notification_position_change(self, val: str) -> None:
        lparty_config[CFG_NAME_DM_NOTIFICATION_POSITION] = val
        save_lparty_config(lparty_config)
        label_key = {
            'top-left': 'Settings.dmPosTopLeft',
            'top-center': 'Settings.dmPosTopCenter',
            'top-right': 'Settings.dmPosTopRight',
            'bottom-left': 'Settings.dmPosBottomLeft',
            'bottom-center': 'Settings.dmPosBottomCenter',
            'bottom-right': 'Settings.dmPosBottomRight',
        }.get(val, val)
        babase.screenmessage(
            f"{get_lang_text('Settings.dmNotificationPosition')}: {get_lang_text(label_key)}",
            color=_theme.get_color('COLOR_ACCENT'),
        )

    def _on_party_notification_sound_change(self, val: str) -> None:
        lparty_config[CFG_NAME_PARTY_NOTIFICATION_SOUND] = val
        save_lparty_config(lparty_config)
        play_notification_sound('party', val)
        self._announce_notification_sound(val)

    def _on_dm_notification_sound_change(self, val: str) -> None:
        lparty_config[CFG_NAME_DM_NOTIFICATION_SOUND] = val
        save_lparty_config(lparty_config)
        play_notification_sound('dm', val)
        self._announce_notification_sound(val)

    def _announce_notification_sound(self, val: str) -> None:
        label = NOTIFICATION_SOUND_NAMES.get(
            val, get_lang_text('Settings.notificationSoundDefault')
        )
        babase.screenmessage(
            get_lang_text('Settings.notificationSoundChanged').replace('{name}', label),
            color=_theme.get_color('COLOR_ACCENT'),
        )

    def _on_global_chat_notify_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_GLOBAL_CHAT_NOTIFY] = val
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))

    def _on_server_manager_enabled_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SERVER_MANAGER_ENABLED] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('server_manager', val)

    def _on_server_manager_send_directly_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SERVER_MANAGER_SEND_DIRECTLY] = val
        save_lparty_config(lparty_config)

    def _on_button_default_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_BUTTON_DEFAULT] = val
        if val:
            lparty_config[CFG_NAME_SHOW_PING_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_IP_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_PROFILE_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_GATHER_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_CHAT_VIEW_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_SEARCH_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_CHATS_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_FRIENDS_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON] = False
            lparty_config[CFG_NAME_SHOW_CAMERA_BUTTON] = True
            lparty_config[CFG_NAME_SHOW_TRANSLATE_BUTTON] = False
            lparty_config[CFG_NAME_SHOW_NAV_MESSAGES] = True
            _apply_button_visibility_defaults()
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))
        self._rebuild_content()

    def _on_show_ping_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_PING_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('ping_button', val)

    def _on_show_ip_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_IP_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('ip_button', val)

    def _on_show_chat_view_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_CHAT_VIEW_BUTTON] = val
        lparty_config[CFG_NAME_CHAT_VIEWER_TYPE] = CHAT_VIEW_TYPE_MULTI if val else False
        save_lparty_config(lparty_config)
        _global_visibility.update('chat_view_button', val)

    def _on_show_profile_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_PROFILE_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('profile_button', val)

    def _on_show_gather_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_GATHER_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('gather_button', val)

    def _on_show_search_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_SEARCH_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('search_button', val)

    def _on_show_chats_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_CHATS_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('chats_button', val)

    def _on_show_friends_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_FRIENDS_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('friends_button', val)

    def _on_show_achievements_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_ACHIEVEMENTS_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('achievements_button', val)

    def _on_show_camera_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_CAMERA_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('camera_button', val)

    def _on_show_translate_button_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_TRANSLATE_BUTTON] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('translate_button', val)

    def _on_show_nav_messages_change(self, val: bool) -> None:
        lparty_config[CFG_NAME_SHOW_NAV_MESSAGES] = val
        save_lparty_config(lparty_config)
        _global_visibility.update('nav_messages', val)

    def _on_image_resolution_change(self, val: str) -> None:
        lparty_config[CFG_NAME_IMAGE_RESOLUTION] = val
        save_lparty_config(lparty_config)
        label_key = {
            '10': 'Image.resolution10',
            '35': 'Image.resolution35',
            '50': 'Image.resolution50',
            '80': 'Image.resolution80',
            '120': 'Image.resolution120',
            '200': 'Image.resolution200',
        }.get(val, val)
        babase.screenmessage(
            f"{get_lang_text('Image.resolution')}: {get_lang_text(label_key)}",
            color=_theme.get_color('COLOR_ACCENT'),
        )

    def _on_chat_color_intensity_change(self, val: str) -> None:
        lparty_config[CFG_NAME_CHAT_COLOR_INTENSITY] = val
        save_lparty_config(lparty_config)
        label_key = {
            'off': 'Settings.chatColorOff',
            'soft': 'Settings.chatColorSoft',
            'strong': 'Settings.chatColorStrong',
        }.get(val, val)
        babase.screenmessage(
            f"{get_lang_text('Settings.chatColorIntensity')}: {get_lang_text(label_key)}",
            color=_theme.get_color('COLOR_ACCENT'),
        )
        w = get_active_party_window()
        if w is not None:
            w.refresh_chat_colors()
        dm = get_active_dm_window()
        if dm is not None:
            dm.refresh_chat_colors()

    def _on_max_visible_chat_messages_change(self, val: str) -> None:
        lparty_config[CFG_NAME_MAX_VISIBLE_CHAT_MESSAGES] = int(val)
        save_lparty_config(lparty_config)
        babase.screenmessage(
            f"{get_lang_text('Settings.maxVisibleChatMessages')}: {val}",
            color=_theme.get_color('COLOR_ACCENT'),
        )
        w = get_active_party_window()
        if w is not None:
            w.refresh_chat()

    @staticmethod
    def _count_recent_servers() -> int:
        import json
        try:
            if os.path.exists(LAST_SERVERS_FILE):
                with open(LAST_SERVERS_FILE, 'r', encoding='utf-8') as f:
                    return len(json.load(f))
        except Exception:
            pass
        return 0

    @staticmethod
    def _on_recent_servers_path_press() -> None:
        babase.screenmessage(
            get_lang_text('Settings.storagePathMsg').format(path=LAST_SERVERS_FILE),
            color=(0.6, 0.9, 1.0),
        )

    @staticmethod
    def _count_auto_replays() -> int:
        try:
            from ._replays import auto_replays_dir
            return sum(
                1
                for e in os.scandir(auto_replays_dir())
                if e.is_file() and e.name.lower().endswith('.brp')
            )
        except Exception:
            return 0

    @staticmethod
    def _on_auto_replays_path_press() -> None:
        try:
            from ._replays import auto_replays_dir
            path = auto_replays_dir()
        except Exception:
            path = '.../LessPartyWindow/replays/auto'
        babase.screenmessage(
            get_lang_text('Settings.storagePathMsg').format(path=path),
            color=(0.6, 0.9, 1.0),
        )

    @staticmethod
    def _count_chat_logs() -> int:
        try:
            return sum(1 for e in os.scandir(CHATS_DIRECTORY) if e.is_dir())
        except Exception:
            return 0

    @staticmethod
    def _count_playerinfo() -> int:
        return len(playerinfo)

    @staticmethod
    def _usage_color(used: int, limit: int) -> tuple:
        if limit <= 0:
            return (1.0, 1.0, 1.0)
        ratio = used / limit
        if ratio < 0.5:
            return (0.3, 1.0, 0.3)
        if ratio < 0.75:
            return (1.0, 1.0, 0.0)
        if ratio < 0.9:
            return (1.0, 0.6, 0.0)
        return (1.0, 0.2, 0.2)

    def _add_counter_row(
        self, used: int, limit: int, on_path_press,
        parent: bui.Widget | None = None,
    ) -> tuple[bui.Widget, bui.Widget]:
        """Row with a left-aligned usage counter and a path button 5px to its right."""
        row_h = 28
        txt_scale = 0.75
        label = get_lang_text('Settings.storageCounter').format(
            used=used, limit=limit
        )
        btn_x = int(bui.get_string_width(label, suppress_warning=True) * txt_scale) + 9
        row = bui.containerwidget(
            parent=parent or self._col,
            size=(self._col_w, row_h),
            background=False,
        )
        txt = bui.textwidget(
            parent=row,
            position=(0, 0),
            size=(0, row_h),
            text=label,
            scale=txt_scale,
            color=self._usage_color(used, limit),
            h_align='left',
            v_align='center',
        )
        btn = bui.buttonwidget(
            parent=row,
            position=(btn_x, (row_h - 22) // 2),
            size=(22, 22),
            label=special_char(babase.SpecialChar.RIGHT_ARROW),
            button_type='square',
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
            enable_sound=True,
            on_activate_call=on_path_press,
        )
        return txt, btn

    @staticmethod
    def _on_chat_logs_path_press() -> None:
        babase.screenmessage(
            get_lang_text('Settings.storagePathMsg').format(path=CHATS_DIRECTORY),
            color=(0.6, 0.9, 1.0),
        )

    @staticmethod
    def _on_playerinfo_path_press() -> None:
        babase.screenmessage(
            get_lang_text('Settings.storagePathMsg').format(path=PLAYERINFO_FILE),
            color=(0.6, 0.9, 1.0),
        )

    def _on_max_chat_logs_change(self, val: str) -> None:
        lparty_config[CFG_NAME_MAX_CHAT_LOGS] = int(val)
        save_lparty_config(lparty_config)
        if hasattr(self, '_chat_counter_widget') and self._chat_counter_widget.exists():
            used = self._count_chat_logs()
            limit = int(val)
            bui.textwidget(
                edit=self._chat_counter_widget,
                text=get_lang_text('Settings.storageCounter').format(
                    used=used, limit=limit
                ),
                color=self._usage_color(used, limit),
            )

    def _on_max_playerinfo_change(self, val: str) -> None:
        lparty_config[CFG_NAME_MAX_PLAYERINFO] = int(val)
        save_lparty_config(lparty_config)
        if hasattr(self, '_pi_counter_widget') and self._pi_counter_widget.exists():
            used = self._count_playerinfo()
            limit = int(val)
            bui.textwidget(
                edit=self._pi_counter_widget,
                text=get_lang_text('Settings.storageCounter').format(
                    used=used, limit=limit
                ),
                color=self._usage_color(used, limit),
            )

    def _on_ping_fmt_save(self) -> None:
        if not hasattr(self, '_ping_fmt_field') or not self._ping_fmt_field.exists():
            return
        val = str(bui.textwidget(query=self._ping_fmt_field)).strip()
        if len(val) > 20:
            bui.screenmessage(
                get_lang_text('Settings.pingMsgFormatErrorLength'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        if '{}' not in val:
            bui.screenmessage(
                get_lang_text('Settings.pingMsgFormatError'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        if val.count('{}') > 1:
            bui.screenmessage(
                get_lang_text('Settings.pingMsgFormatErrorMultiple'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        lparty_config[CFG_NAME_PING_MSG_FORMAT] = val
        save_lparty_config(lparty_config)
        bui.getsound('gunCocking').play()

    def _on_ping_all_cmd_save(self) -> None:
        field = getattr(self, '_ping_all_cmd_field', None)
        if field is None or not field.exists():
            return
        val = str(bui.textwidget(query=field)).strip()
        if len(val) > 40:
            bui.screenmessage(
                get_lang_text('Settings.pingAllCommandErrorLength'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        if not val.startswith('/'):
            bui.screenmessage(
                get_lang_text('Settings.pingAllCommandError'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        lparty_config[CFG_NAME_PING_ALL_COMMAND] = val
        save_lparty_config(lparty_config)
        bui.getsound('gunCocking').play()

    def _on_dm_fmt_save(self) -> None:
        if not hasattr(self, '_dm_fmt_field') or not self._dm_fmt_field.exists():
            return
        val = str(bui.textwidget(query=self._dm_fmt_field)).strip()
        if len(val) > 40:
            bui.screenmessage(
                get_lang_text('Settings.dmMsgFormatErrorLength'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        if not val.startswith('/'):
            bui.screenmessage(
                get_lang_text('Settings.dmMsgFormatErrorSlash'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        if '{}' not in val:
            bui.screenmessage(
                get_lang_text('Settings.dmMsgFormatError'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        if val.count('{}') > 1:
            bui.screenmessage(
                get_lang_text('Settings.dmMsgFormatErrorMultiple'),
                color=(1.0, 0.3, 0.3),
            )
            bui.getsound('error').play()
            return
        lparty_config[CFG_NAME_DM_MSG_FORMAT] = val
        save_lparty_config(lparty_config)
        bui.getsound('gunCocking').play()

    def _on_global_gather_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_GLOBAL_GATHER] = val
        save_lparty_config(lparty_config)
        set_global_gather_modified(val)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))

    def _on_use_theme_change(self, val: bool, widget: bui.Widget) -> None:
        lparty_config[CFG_NAME_USE_THEME] = val
        save_lparty_config(lparty_config)
        bui.checkboxwidget(edit=widget, textcolor=(0, 1, 0) if val else (0.95, 0.65, 0))
        self._rebuild_content()

    def _on_theme_mode_change(self, index: int, label: str) -> None:
        lparty_config[CFG_NAME_THEME_MODE] = index
        save_lparty_config(lparty_config)
        self._rebuild_content()

    def _build_theme_mode_content(self, mode: int) -> None:
        if mode == 0:
            self._build_slider_theme()
        elif mode == 1:
            self._build_picker_theme()
        else:
            self._build_default_theme()

    def _build_slider_theme(self) -> None:
        bg = tuple(lparty_config.get(CFG_NAME_COLOR_BACKGROUND, (1.0, 1.0, 1.0)))
        h, s, v = self._rgb_to_hsv(*bg)
        btn_col = _theme.get_color('COLOR_BUTTON')
        self._slider_color = ColorSlider(
            parent=self._col,
            position=(-10, 0),
            size=(self._col_w - 20, 110),
            hue=h,
            val=v,
            segments=90,
            on_color_change=bui.WeakCallPartial(self._on_slider_color_change),
            bg_color=btn_col,
        )
        self._add_spacer()

    def _on_slider_color_change(self, color: tuple) -> None:
        self._save_colors_to_config(self._generate_theme_from_color(color))

    def _build_picker_theme(self) -> None:
        btn_col = _theme.get_color('COLOR_BUTTON')
        bg = tuple(lparty_config.get(CFG_NAME_COLOR_BACKGROUND, (1.0, 1.0, 1.0)))
        self._color_picker = ColorPicker(
            parent=self._col,
            position=(-10, 0),
            size=(self._col_w - 20, 84),
            columns=10,
            colors=20,
            selected_index=self._find_closest_palette_index(bg, 20),
            frame_color=(0.0, 0.0, 0.0),
            bg_color=btn_col,
            on_color_pick=bui.WeakCallPartial(self._on_color_picker_pick),
        )
        self._add_spacer()

    @staticmethod
    def _find_closest_palette_index(target: tuple, count: int) -> int:
        best_idx = 0
        best_dist = float('inf')
        for i in range(count):
            h = i / count
            sector = int(h * 6)
            frac = h * 6 - sector
            p = 0.95 * (1 - 0.85)
            q = 0.95 * (1 - frac * 0.85)
            t = 0.95 * (1 - (1 - frac) * 0.85)
            rgb_options = [
                (0.95, t, p), (q, 0.95, p), (p, 0.95, t),
                (p, q, 0.95), (t, p, 0.95), (0.95, q, t),
            ]
            c = rgb_options[sector % 6]
            dist = sum((target[j] - c[j]) ** 2 for j in range(3))
            if dist < best_dist:
                best_dist = dist
                best_idx = i
        return best_idx

    def _on_color_picker_pick(self, index: int, color: tuple) -> None:
        self._save_colors_to_config(self._generate_theme_from_color(color))

    def _build_default_theme(self) -> None:
        color_label = get_lang_text('Settings.changeThemeColor')
        theme_btn = bui.buttonwidget(
            parent=self._col,
            position=(0, 0),
            size=(min(self._col_w, max(180, len(color_label) * 10)), 40),
            label=color_label,
            autoselect=True,
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_TERTIARY'),
        )
        bui.buttonwidget(
            edit=theme_btn,
            on_activate_call=lambda _b=theme_btn: self._open_color_picker(_b),
        )

    @staticmethod
    def _rgb_to_hsv(r: float, g: float, b: float) -> tuple:
        mx = max(r, g, b)
        mn = min(r, g, b)
        df = mx - mn
        if mx == mn:
            h = 0.0
        elif mx == r:
            h = (g - b) / df
        elif mx == g:
            h = 2.0 + (b - r) / df
        else:
            h = 4.0 + (r - g) / df
        h = (h / 6.0) % 1.0
        s = 0.0 if mx == 0 else df / mx
        v = mx
        return (h, s, v)

    def _open_manual_picker(self, cfg_key: str, source_widget=None) -> None:
        self._color_changed = False
        self._is_manual_picker = True
        self._picker_cfg_key = cfg_key
        defaults = {
            CFG_NAME_COLOR_BACKGROUND: (0.9, 1.0, 1.0),
            CFG_NAME_COLOR_BUTTON: (0.98, 1.0, 1.0),
            CFG_NAME_COLOR_SECONDARY: (0.962, 1.0, 1.0),
            CFG_NAME_COLOR_TERTIARY: (0.942, 1.0, 1.0),
            CFG_NAME_COLOR_PRIMARY: (0.988, 1.0, 1.0),
            CFG_NAME_COLOR_ACCENT: (0.95, 1.0, 1.0),
        }
        self._initial_picker_color = tuple(
            lparty_config.get(cfg_key, defaults.get(cfg_key, (1.0, 1.0, 1.0)))
        )
        picker_pos = (
            source_widget.get_screen_space_center()
            if source_widget is not None and source_widget.exists()
            else (self._width * 0.5, self._height * 0.5)
        )
        colorpicker.ColorPicker(
            parent=self._root_widget,
            position=picker_pos,
            initial_color=self._initial_picker_color,
            delegate=_WeakPickerDelegate(self),
            tag='manual',
        )

    def _open_color_picker(self, source_widget=None) -> None:
        self._color_changed = False
        self._is_manual_picker = False
        self._picker_cfg_key = None
        self._initial_picker_color = _theme.get_color('COLOR_BACKGROUND')
        picker_pos = (
            source_widget.get_screen_space_center()
            if source_widget is not None and source_widget.exists()
            else (self._width * 0.5, self._height * 0.5)
        )
        colorpicker.ColorPicker(
            parent=self._root_widget,
            position=picker_pos,
            initial_color=self._initial_picker_color,
            delegate=_WeakPickerDelegate(self),
            tag='accent',
        )

    def _generate_theme_from_color(self, base_color: tuple) -> dict:
        """Derive all theme colors from a base background color."""
        def clamp(v): return max(0.0, min(1.0, v))
        def to_white(c, t): return tuple(clamp(c[i] + (1.0 - c[i]) * t) for i in range(3))
        def shift(c, d): return tuple(clamp(x + d) for x in c)

        b = tuple(base_color)
        avg = sum(b) / 3
        # Amplify color deviation from grey to create a vivid accent
        accent = tuple(clamp(avg + (x - avg) * 4.0 + 0.25) for x in b)

        return {
            CFG_NAME_COLOR_BACKGROUND: b,
            CFG_NAME_COLOR_BUTTON: shift(b, 0.08),
            CFG_NAME_COLOR_PRIMARY: to_white(b, 0.88),
            CFG_NAME_COLOR_SECONDARY: to_white(b, 0.62),
            CFG_NAME_COLOR_TERTIARY: to_white(b, 0.42),
            CFG_NAME_COLOR_ACCENT: accent,
        }

    def _save_colors_to_config(self, colors: dict) -> None:
        for k, v in colors.items():
            lparty_config[k] = tuple(v)
        save_lparty_config(lparty_config)
        _theme.update_colors({
            'COLOR_BACKGROUND': tuple(lparty_config[CFG_NAME_COLOR_BACKGROUND]),
            'COLOR_BUTTON': tuple(lparty_config[CFG_NAME_COLOR_BUTTON]),
            'COLOR_PRIMARY': tuple(lparty_config[CFG_NAME_COLOR_PRIMARY]),
            'COLOR_SECONDARY': tuple(lparty_config[CFG_NAME_COLOR_SECONDARY]),
            'COLOR_TERTIARY': tuple(lparty_config[CFG_NAME_COLOR_TERTIARY]),
            'COLOR_ACCENT': tuple(lparty_config[CFG_NAME_COLOR_ACCENT]),
        })

    def color_picker_selected_color(self, picker, color) -> None:
        if color == self._initial_picker_color:
            return
        self._color_changed = True
        if getattr(self, '_is_manual_picker', False):
            new_color = tuple(color)
            lparty_config[self._picker_cfg_key] = new_color
            save_lparty_config(lparty_config)
            cfg_to_theme = {
                CFG_NAME_COLOR_BACKGROUND: 'COLOR_BACKGROUND',
                CFG_NAME_COLOR_BUTTON: 'COLOR_BUTTON',
                CFG_NAME_COLOR_SECONDARY: 'COLOR_SECONDARY',
                CFG_NAME_COLOR_TERTIARY: 'COLOR_TERTIARY',
                CFG_NAME_COLOR_PRIMARY: 'COLOR_PRIMARY',
                CFG_NAME_COLOR_ACCENT: 'COLOR_ACCENT',
            }
            theme_key = cfg_to_theme.get(self._picker_cfg_key)
            if theme_key:
                _theme.update_colors({theme_key: new_color})
        else:
            self._save_colors_to_config(self._generate_theme_from_color(color))

    def color_picker_closing(self, picker) -> None:
        if self._color_changed:
            bui.screenmessage(
                get_lang_text('Settings.colorsUpdated'),
                color=_theme.get_color('COLOR_TERTIARY'),
            )

    def _unsubscribe(self) -> None:
        for color_name, callback in getattr(self, '_theme_subscriptions', []):
            _theme.unsubscribe(color_name, callback)
        self._theme_subscriptions = []

    def _close(self) -> None:
        self._unsubscribe()
        try:
            SettingsWindow._open_windows.remove(self)
        except ValueError:
            pass
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()


class _TranslationPopupMenuWindow(_ThemedPopupMenu):
    """PopupMenuWindow with theme bg, text"""

    def __init__(self, *args, bg_color: tuple, text_color: tuple, **kwargs):
        super().__init__(
            *args,
            bg_color=bg_color,
            text_color=text_color,
            intercept_scrollwidget=True,
            scroll_color=_theme.get_color('COLOR_ACCENT'),
            **kwargs,
        )


class _TranslationPopupMenu(PopupMenu):

    def _make_popup(self) -> None:
        if not self._button:
            return
        if self._opening_call:
            self._opening_call()
        self._window_widget = _TranslationPopupMenuWindow(
            position=self._button.get_screen_space_center(),
            delegate=self,
            width=self._width,
            maxwidth=self._maxwidth,
            scale=self._scale,
            choices=self._choices,
            current_choice=self._current_choice,
            choices_disabled=self._choices_disabled,
            choices_display=self._choices_display,
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            text_color=_theme.get_color('COLOR_PRIMARY'),
        ).root_widget


# All languages supported for Translate
# I need to move this to constants later heheh
LANGUAGES: dict[str, str] = {'auto': 'Auto-detect', **dict(sorted({
    'af': 'Afrikaans', 'sq': 'Albanian', 'am': 'Amharic', 'ar': 'Arabic',
    'hy': 'Armenian', 'az': 'Azerbaijani', 'eu': 'Basque', 'be': 'Belarusian',
    'bn': 'Bengali', 'bs': 'Bosnian', 'bg': 'Bulgarian', 'ca': 'Catalan',
    'ceb': 'Cebuano', 'ny': 'Chichewa', 'zh-cn': 'Chinese (Simplified)',
    'zh-tw': 'Chinese (Traditional)', 'co': 'Corsican', 'hr': 'Croatian',
    'cs': 'Czech', 'da': 'Danish', 'nl': 'Dutch', 'en': 'English',
    'eo': 'Esperanto', 'et': 'Estonian', 'tl': 'Filipino', 'fi': 'Finnish',
    'fr': 'French', 'fy': 'Frisian', 'gl': 'Galician', 'ka': 'Georgian',
    'de': 'German', 'el': 'Greek', 'gu': 'Gujarati', 'ht': 'Haitian Creole',
    'ha': 'Hausa', 'haw': 'Hawaiian', 'iw': 'Hebrew', 'hi': 'Hindi',
    'hmn': 'Hmong', 'hu': 'Hungarian', 'is': 'Icelandic', 'ig': 'Igbo',
    'id': 'Indonesian', 'ga': 'Irish', 'it': 'Italian', 'ja': 'Japanese',
    'jw': 'Javanese', 'kn': 'Kannada', 'kk': 'Kazakh', 'km': 'Khmer',
    'ko': 'Korean', 'ku': 'Kurdish (Kurmanji)', 'ky': 'Kyrgyz', 'lo': 'Lao',
    'la': 'Latin', 'lv': 'Latvian', 'lt': 'Lithuanian', 'lb': 'Luxembourgish',
    'mk': 'Macedonian', 'mg': 'Malagasy', 'ms': 'Malay', 'ml': 'Malayalam',
    'mt': 'Maltese', 'mi': 'Maori', 'mr': 'Marathi', 'mn': 'Mongolian',
    'my': 'Myanmar (Burmese)', 'ne': 'Nepali', 'no': 'Norwegian', 'or': 'Odia',
    'ps': 'Pashto', 'fa': 'Persian', 'pl': 'Polish', 'pt': 'Portuguese',
    'pa': 'Punjabi', 'ro': 'Romanian', 'ru': 'Russian', 'sm': 'Samoan',
    'gd': 'Scots Gaelic', 'sr': 'Serbian', 'st': 'Sesotho', 'sn': 'Shona',
    'sd': 'Sindhi', 'si': 'Sinhala', 'sk': 'Slovak', 'sl': 'Slovenian',
    'so': 'Somali', 'es': 'Spanish', 'su': 'Sundanese', 'sw': 'Swahili',
    'sv': 'Swedish', 'tg': 'Tajik', 'ta': 'Tamil', 'te': 'Telugu',
    'th': 'Thai', 'tr': 'Turkish', 'uk': 'Ukrainian', 'ur': 'Urdu',
    'ug': 'Uyghur', 'uz': 'Uzbek', 'vi': 'Vietnamese', 'cy': 'Welsh',
    'xh': 'Xhosa', 'yi': 'Yiddish', 'yo': 'Yoruba', 'zu': 'Zulu',
}.items(), key=lambda item: item[1]))}


class TranslationSettings:
    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._cfg = lparty_config

        settings = self._get_settings()
        base_height = 135
        self._height = base_height + 40 * len(settings)
        self._width = 500

        self._root_widget = bui.containerwidget(
            size=(self._width, self._height),
            color=_theme.get_color('COLOR_BACKGROUND'),
            transition='in_scale',
            toolbar_visibility='menu_minimal_no_back',
            parent=bui.get_special_widget('overlay_stack'),
            on_outside_click_call=bui.WeakCallStrict(self._cancel),
            scale=(
                1.68 if uiscale is babase.UIScale.SMALL else
                1.5 if uiscale is babase.UIScale.MEDIUM else 1.0
            ),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 45),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('translateSettingsTitle'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        btn = bui.buttonwidget(
            parent=self._root_widget,
            autoselect=True,
            position=(30, self._height - 60),
            size=(30, 30),
            label=special_char(babase.SpecialChar.BACK),
            button_type='backSmall',
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            on_activate_call=bui.WeakCallStrict(self._cancel),
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=btn)

        x_offset = self._width * 0.45
        y_pos = self._height - 131

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, y_pos + 32),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('translateSettingsTextfield'),
            scale=1.0,
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        self._create_lang_menu(settings['tf_src'], y_pos - 30, 0)
        self._create_lang_menu(settings['tf_dst'], y_pos - 30, x_offset)
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, y_pos - 12),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=special_char(babase.SpecialChar.RIGHT_ARROW),
            scale=1.2,
            color=_theme.get_color('COLOR_TERTIARY'),
        )

        y_pos -= 80

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, y_pos + 12),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('translateSettingsOther'),
            scale=1.0,
            color=_theme.get_color('COLOR_TERTIARY'),
        )
        self._create_lang_menu(settings['other_src'], y_pos - 50, 0)
        self._create_lang_menu(settings['other_dst'], y_pos - 50, x_offset)
        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, y_pos - 32),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=special_char(babase.SpecialChar.RIGHT_ARROW),
            scale=1.2,
            color=_theme.get_color('COLOR_TERTIARY'),
        )

    def _get_settings(self) -> dict:
        lang_keys = list(LANGUAGES.keys())
        dst_keys = lang_keys[1:]
        return {
            'tf_src':    {'config': CFG_NAME_TRANSLATE_SOURCE_TEXT_FIELD,      'choices': lang_keys},
            'tf_dst':    {'config': CFG_NAME_TRANSLATE_DESTINATION_TEXT_FIELD,  'choices': dst_keys},
            'other_src': {'config': CFG_NAME_TRANSLATE_SOURCE_OTHER,            'choices': lang_keys},
            'other_dst': {'config': CFG_NAME_TRANSLATE_DESTINATION_OTHER,       'choices': dst_keys},
        }

    def _styled_popup(self, pm: PopupMenu) -> None:
        btn = pm.get_button()
        if btn and btn.exists():
            bui.buttonwidget(
                edit=btn,
                color=_theme.get_color('COLOR_BUTTON'),
                textcolor=_theme.get_color('COLOR_TERTIARY'),
            )

    def _create_lang_menu(self, setting: dict, y_pos: float, x_offset: float) -> None:
        uiscale = bui.app.ui_v1.uiscale
        choices = setting['choices']
        cfg_key = setting['config']
        current = self._cfg.get(cfg_key, choices[0])
        if current not in choices:
            current = choices[0]
        pm = _TranslationPopupMenu(
            parent=self._root_widget,
            position=(self._width * 0.0875 + x_offset + x_offset * 0.25, y_pos),
            width=200,
            scale=(
                2.24 if uiscale is babase.UIScale.SMALL else
                1.8 if uiscale is babase.UIScale.MEDIUM else 1.2
            ),
            current_choice=current,
            choices=choices,
            choices_display=[babase.Lstr(value=LANGUAGES[l]) for l in choices],
            button_size=(130, 35),
            on_value_change_call=lambda v: self._save(cfg_key, v),
        )
        self._styled_popup(pm)

    def _save(self, key: str, value: str) -> None:
        lparty_config[key] = value

    def _cancel(self) -> None:
        save_lparty_config(lparty_config)
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()