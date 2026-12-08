# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import threading
import traceback

import babase
import bauiv1 as bui

from ._constants import V2_LOGO
from ._roles import is_staff_role
from ._storage import (
    get_lang_text,
)
from ._theme import _theme
from ._misc import popup_container_widget, back_button, build_popup_window
from ._misc import spinner, spinner_set_visible, spinner_set_fade
from ._misc import render_list_empty_state
from . import _assets
from ._network import (
    get_session, api, ensure_friends_session,
    append_invite_message, get_online_friend_ids,
    get_pending_request_count,
    set_pending_request_count,
    set_invite_block, _INVITE_BLOCK_DEFAULT_MINUTES,
    get_active_dm_window, get_active_party_window,
    refresh_online_friends,
    mark_friend_removed,
    _notify_friend_list_change_listeners,
    show_banned_screenmessage,
    fetch_friend_icon_data,
)

class AddFriendPopup:
    """Send a friend request"""

    def __init__(self, on_done=None) -> None:
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 320
        self._height = 185

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 25),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('AddFriend.title'),
            scale=0.9,
            color=(1, 1, 1),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(13, self._height - 39),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        bui.textwidget(
            parent=self._root_widget,
            position=(14, 128),
            size=(0, 0),
            h_align='left',
            v_align='center',
            text=get_lang_text('AddFriend.fieldLabel'),
            scale=0.7,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        self._field = bui.textwidget(
            parent=self._root_widget,
            position=(14, 69),
            size=(self._width - 28, 41),
            text='',
            h_align='left',
            v_align='center',
            editable=True,
            max_chars=50,
            maxwidth=self._width - 38,
            color=(0.9, 0.9, 0.9, 1.0),
            padding=4,
            description="Nickname or 10-digit UID",
            on_submit_call=self._send,
        )

        self._btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(14, 16),
            size=(self._width - 28, 52),
            label=get_lang_text('AddFriend.sendRequest'),
            color=(0.2, 0.5, 0.2),
            textcolor=(1, 1, 1),
            on_activate_call=self._send,
        )

    def _send(self) -> None:
        query = bui.textwidget(query=self._field)
        if not query:
            bui.screenmessage(get_lang_text('AddFriend.enterField'), color=(1, 0.5, 0))
            bui.getsound('error').play()
            return

        bui.buttonwidget(edit=self._btn, label=get_lang_text('AddFriend.sending'), color=(0.3, 0.3, 0.3))

        def _run() -> None:
            if query.isdigit() and len(query) == 10:
                payload = {'uid': query}
            else:
                payload = {'name': query}
            body, status = api('friends_add', {}, payload)

            def _apply() -> None:
                if not self._root_widget.exists():
                    return
                bui.buttonwidget(edit=self._btn, label=get_lang_text('AddFriend.sendRequest'), color=(0.2, 0.5, 0.2))
                if status == 201:
                    nick = isinstance(body, dict) and body.get('friend_nickname') or query
                    bui.screenmessage(get_lang_text('GlobalChat.requestSent').format(nick=nick), color=(0, 1, 0))
                    _assets.play('message_sent', 'cashRegister')
                    self._close()
                elif status == 409:
                    bui.screenmessage(get_lang_text('GlobalChat.alreadyFriends'), color=(1, 0.5, 0))
                    bui.getsound('error').play()
                elif status == 404:
                    bui.screenmessage(get_lang_text('GlobalChat.userNotFound'), color=(1, 0.3, 0.3))
                    bui.getsound('error').play()
                elif status == 400:
                    bui.screenmessage(body.get('error', 'Invalid request.'), color=(1, 0.3, 0.3))
                    bui.getsound('error').play()
                elif status == 403 and isinstance(body, dict) and body.get('error') == 'BANNED':
                    show_banned_screenmessage(body)
                else:
                    bui.screenmessage(f'Error ({status}).', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
        if self._on_done:
            self._on_done()


class PendingRequestsPopup:
    """Received and sent friend requests"""

    LOAD_TIMEOUT = 8.0
    EMPTY_TEXT_DELAY = 0.45

    from enum import Enum

    class _Tab(Enum):
        RECEIVED = 'received'
        SENT = 'sent'

    def __init__(self, on_done=None, initial_tab: str = 'received') -> None:
        from bauiv1lib.tabs import TabRow

        self._on_done = on_done
        self._received: list[dict] = []
        self._sent: list[dict] = []
        self._loaded = False
        self._spinner_shown_id: int | None = None
        self._spinner = None
        self._empty_root: bui.Widget | None = None
        self._scroll_rect: tuple[float, float, float, float] = (20, 30, 315, 248)
        self._current_tab = self._Tab.SENT if initial_tab == 'sent' else self._Tab.RECEIVED
        uiscale = bui.app.ui_v1.uiscale
        self._width = 360 + 15
        _base_h = int(430 * 0.9)
        self._height = int(_base_h * 0.8) if uiscale is babase.UIScale.SMALL else _base_h

        self._root_widget = build_popup_window(
            width=self._width,
            height=self._height,
            title=get_lang_text('DM.requests'),
            close_call=self._close,
            title_y_offset=8,
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(15, self._height - 44),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        tabdefs = [
            (self._Tab.RECEIVED, bui.Lstr(value=get_lang_text('DM.requestsReceived'))),
            (self._Tab.SENT, bui.Lstr(value=get_lang_text('DM.requestsSent'))),
        ]
        self._tab_row = TabRow(
            self._root_widget,
            tabdefs,
            idprefix='pending_requests',
            size=(self._width - 40, 36),
            pos=(20, self._height - 112),
            on_select_call=self._set_tab,
        )
        self._tab_row.update_appearance(self._current_tab)
        self._update_tab_colors()

        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(20, 30),
            size=(self._width - 40, self._height - 139),
            background=False,
            highlight=False,
            color=_theme.get_color('COLOR_ACCENT'),
        )

        self._container = bui.containerwidget(
            parent=self._scroll,
            size=(self._width - 60, 20),
            background=False,
        )

        sx, sy = 20, 30
        sw, sh = self._width - 40, self._height - 139
        self._scroll_rect = (float(sx), float(sy), float(sw), float(sh))
        self._spinner = spinner(
            parent=self._root_widget,
            position=(sx + sw * 0.5 - 25, sy + sh * 0.5 - 25),
            size=(50, 50),
            visible=False,
            fade=False,
        )
        self._show_spinner()
        bui.apptimer(self.LOAD_TIMEOUT, self._on_load_timeout)

        self._load()

    def _show_spinner(self) -> None:
        if self._loaded or not self._root_widget.exists():
            return
        widget = getattr(self, '_spinner', None)
        if widget is None or not widget.exists():
            return
        if self._spinner_shown_id == id(widget):
            return
        self._spinner_shown_id = id(widget)
        spinner_set_fade(widget, False)
        spinner_set_visible(widget, True)

    def _hide_spinner(self) -> bool:
        if self._loaded:
            return False
        self._loaded = True
        self._spinner_shown_id = None
        widget = getattr(self, '_spinner', None)
        if widget is None or not widget.exists():
            return False
        spinner_set_fade(widget, True)
        spinner_set_visible(widget, False)
        return True

    def _on_load_timeout(self) -> None:
        if self._loaded or not self._root_widget.exists():
            return
        self._rebuild(self._hide_spinner())

    def _set_tab(self, tab_id: str) -> None:
        self._current_tab = tab_id
        self._tab_row.update_appearance(tab_id)
        self._update_tab_colors()
        self._rebuild()

    def _update_tab_colors(self) -> None:
        accent = _theme.get_color('COLOR_ACCENT')
        button = _theme.get_color('COLOR_BUTTON')
        primary = _theme.get_color('COLOR_PRIMARY')
        for tab_id, tab in self._tab_row.tabs.items():
            is_selected = tab_id == self._current_tab
            bui.buttonwidget(
                edit=tab.button,
                color=accent if is_selected else button,
                textcolor=primary,
            )

    def _load(self) -> None:
        def _run() -> None:
            recv_body, recv_st = api('friends_pending')
            sent_body, sent_st = api('friends_sent')
            def _apply() -> None:
                if not self._root_widget.exists():
                    return
                self._received = recv_body if recv_st == 200 and isinstance(recv_body, list) else []
                self._sent = sent_body if sent_st == 200 and isinstance(sent_body, list) else []
                self._rebuild(self._hide_spinner())

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _rebuild(self, spinner_was_showing: bool = False) -> None:
        if not self._root_widget.exists():
            return
        if self._current_tab == self._Tab.RECEIVED:
            self._rebuild_list(self._received, sent=False,
                               spinner_was_showing=spinner_was_showing)
        else:
            self._rebuild_list(self._sent, sent=True,
                               spinner_was_showing=spinner_was_showing)

    def _rebuild_list(self, items: list[dict], sent: bool,
                      spinner_was_showing: bool = False) -> None:
        inner_w = self._width - 60
        row_h = 48
        if items or not self._loaded:
            total_h = max(len(items) * row_h + 8, 40)
        else:
            total_h = 20

        self._container.delete()
        self._container = bui.containerwidget(
            parent=self._scroll,
            size=(inner_w, total_h),
            background=False,
        )

        if not items:
            if not self._loaded:
                self._show_spinner()
                return
            self._show_empty_message(sent, spinner_was_showing)
            return

        self._clear_empty()

        y = total_h - row_h
        for req in items:
            nick = req.get('friend_nickname', '?')
            uid = req.get('friend_uid', '')

            bui.textwidget(
                parent=self._container,
                position=(6, y + row_h / 2),
                size=(0, 0),
                h_align='left',
                v_align='center',
                text=nick,
                scale=0.8,
                color=(0.9, 0.9, 0.9),
                maxwidth=inner_w - 150,
            )

            if sent:
                bui.buttonwidget(
                    parent=self._container,
                    position=(inner_w - 80, y + 8),
                    size=(72, 32),
                    label=get_lang_text('FriendRequest.cancel'),
                    color=(0.5, 0.2, 0.1),
                    textcolor=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=lambda u=uid, n=nick: self._cancel(u, n),
                )
            else:
                bui.buttonwidget(
                    parent=self._container,
                    position=(inner_w - 148, y + 8),
                    size=(62, 32),
                    label=get_lang_text('FriendRequest.accept'),
                    color=(0.2, 0.6, 0.2),
                    textcolor=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=lambda u=uid, n=nick: self._accept(u, n),
                )
                bui.buttonwidget(
                    parent=self._container,
                    position=(inner_w - 70, y + 8),
                    size=(62, 32),
                    label=get_lang_text('FriendRequest.reject'),
                    color=(0.6, 0.2, 0.2),
                    textcolor=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=lambda u=uid, n=nick: self._reject(u, n),
                )

            y -= row_h

    def _clear_empty(self) -> None:
        if self._empty_root is not None and self._empty_root.exists():
            self._empty_root.delete()
        self._empty_root = None

    def _show_empty_message(self, sent: bool, delay: bool) -> None:
        sx, sy, _, sh = self._scroll_rect
        inner_w = self._width - 60

        def _render() -> None:
            if not self._root_widget.exists() or not self._loaded:
                return
            self._clear_empty()
            self._empty_root = bui.containerwidget(
                parent=self._root_widget,
                position=(sx, sy),
                size=(inner_w, sh),
                background=False,
                selection_loops_to_parent=True,
            )
            render_list_empty_state(
                self._empty_root,
                inner_w,
                sh,
                text=get_lang_text('DM.noSentRequests' if sent else 'DM.noRequests'),
                button_label=get_lang_text('PartyWindow.addFriend'),
                on_pick=self._open_add_friend,
            )

        if delay:
            bui.apptimer(self.EMPTY_TEXT_DELAY, _render)
        else:
            _render()

    def _open_add_friend(self) -> None:
        AddFriendPopup(on_done=self._load)

    def _accept(self, uid: str, nick: str) -> None:
        def _run() -> None:
            body, status = api('friends_accept', {'uid': str(uid)})

            def _apply() -> None:
                if status == 200:
                    bui.screenmessage(get_lang_text('FriendRequest.accepted').format(nick=nick), color=(0, 1, 0))
                    _assets.play('notification_5', 'cashRegister')
                    set_pending_request_count(max(0, get_pending_request_count() - 1))
                    refresh_online_friends()
                    _notify_friend_list_change_listeners()
                    self._load()
                elif status == 403 and isinstance(body, dict) and body.get('error') == 'BANNED':
                    show_banned_screenmessage(body)
                else:
                    bui.screenmessage(f'Error ({status}).', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _reject(self, uid: str, nick: str) -> None:
        def _run() -> None:
            _, status = api('friends_reject', {'uid': str(uid)})

            def _apply() -> None:
                if status in (200, 204):
                    bui.screenmessage(get_lang_text('FriendRequest.rejected').format(nick=nick), color=(0.7, 0.7, 0.7))
                    bui.getsound('swish').play()
                    set_pending_request_count(max(0, get_pending_request_count() - 1))
                    self._load()
                else:
                    bui.screenmessage(f'Error ({status}).', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _cancel(self, uid: str, nick: str) -> None:
        def _run() -> None:
            _, status = api('friends_remove', {'friendUid': str(uid)})

            def _apply() -> None:
                if status in (200, 204):
                    bui.screenmessage(get_lang_text('FriendRequest.cancelled').format(nick=nick), color=(0.7, 0.7, 0.7))
                    bui.getsound('swish').play()
                    self._load()
                else:
                    bui.screenmessage(f'Error ({status}).', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
        if self._on_done:
            self._on_done()


class FriendMenuPopup:
    """Small popup menu for actions on a friend"""

    def __init__(self, friend: dict, on_done=None) -> None:
        self._friend = friend
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 325

        caller_role = get_session().get('user', {}).get('role', 'USER')
        is_admin_or_manager = is_staff_role(caller_role)
        self._height = 320 if is_admin_or_manager else 220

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

        nick = friend.get('friend_nickname', '?')

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 35),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=nick,
            scale=1.2,
            color=(1, 1, 1),
            maxwidth=self._width - 125,
        )

        fw = self._width - 28 - 15 - 40
        fx = (self._width - fw) / 2
        is_online = friend.get('friend_uid') in get_online_friend_ids()

        if is_admin_or_manager:
            bui.buttonwidget(
                parent=self._root_widget,
                position=(fx, 216),
                size=(fw, 38),
                label=get_lang_text('Admin.banUser'),
                color=(0.55, 0.1, 0.1),
                textcolor=(1, 1, 1),
                enable_sound=True,
                on_activate_call=self._open_ban,
            )
            bui.buttonwidget(
                parent=self._root_widget,
                position=(fx, 166),
                size=(fw, 38),
                label=get_lang_text('Admin.changeRole'),
                color=(0.2, 0.28, 0.45),
                textcolor=(0.6, 0.7, 1.0),
                enable_sound=True,
                on_activate_call=self._open_change_role,
            )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(fx, 116),
            size=(fw, 38),
            label=get_lang_text('FriendMenu.inviteToGame'),
            color=(0.45, 0.3, 0.15) if is_online else (0.28, 0.28, 0.28),
            textcolor=(1.0, 0.85, 0.5) if is_online else (0.45, 0.45, 0.45),
            enable_sound=True,
            on_activate_call=self._invite_to_game if is_online else self._friend_offline,
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(fx, 66),
            size=(fw, 38),
            label=get_lang_text('FriendMenu.viewAccount'),
            color=(0.25, 0.3, 0.45),
            textcolor=(0.6, 0.6, 0.9),
            enable_sound=True,
            on_activate_call=self._view_account,
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(fx, 16),
            size=(fw, 38),
            label=get_lang_text('FriendMenu.removeFriend'),
            color=(0.55, 0.15, 0.15),
            textcolor=(1, 1, 1),
            enable_sound=True,
            on_activate_call=self._remove,
        )

    def _friend_offline(self) -> None:
        bui.screenmessage('Friend is offline.', color=(0.6, 0.6, 0.6))
        bui.getsound('error').play()

    def _remove(self) -> None:
        nick = self._friend.get('friend_nickname', '?')
        from bauiv1lib.confirm import ConfirmWindow
        confirm = ConfirmWindow(
            text=get_lang_text('FriendMenu.removeConfirm').format(nick=nick),
            action=self._do_remove,
            ok_text=get_lang_text('FriendMenu.removeFriend'),
            cancel_text=bui.Lstr(resource='cancelText'),
            color=(1, 0.7, 0.7),
        )
        bui.containerwidget(edit=confirm.root_widget, color=_theme.get_color('COLOR_BACKGROUND'))

    def _do_remove(self) -> None:
        uid = self._friend.get('friend_uid') or ''
        nick = self._friend.get('friend_nickname', '?')

        def _run() -> None:
            _, status = api('friends_remove', {'friendUid': str(uid)})

            def _apply() -> None:
                if status in (200, 204):
                    bui.screenmessage(get_lang_text('FriendMenu.removed').format(nick=nick), color=(0.8, 0.5, 0.5))
                    bui.getsound('shieldDown').play()
                    mark_friend_removed(uid)
                    self._close()
                else:
                    bui.screenmessage(f'Error ({status}).', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _invite_to_game(self) -> None:
        import bascenev1 as bs
        info = bs.get_connection_to_host_info_2()
        if info is None or not info.address:
            bui.screenmessage(get_lang_text('Invite.notConnected'), color=(1, 0.6, 0.2))
            bui.getsound('error').play()
            return

        receiver_uid = self._friend.get('friend_uid', '')
        name = info.name or 'BombSquad Server'
        ip = info.address
        port = str(info.port)

        def _run() -> None:
            ok = ensure_friends_session().send_server_invite(receiver_uid, name, ip, port)

            def _apply() -> None:
                if ok:
                    nick = self._friend.get('friend_nickname', '?')
                    user = get_session().get('user', {})
                    my_uid = user.get('uid', '')
                    my_nick = user.get('nickname') or user.get('name', '?')
                    append_invite_message(
                        receiver_uid, nick, my_uid, my_nick,
                        name, ip, str(port),
                    )
                    dm = get_active_dm_window()
                    if (dm is not None and dm._root_widget.exists() and
                            dm._chat_friend is not None and
                            dm._chat_friend.get('friend_uid') == receiver_uid):
                        dm._add_invite_widget(
                            my_nick, name, ip, str(port), is_mine=True,
                        )
                    bui.screenmessage(
                        get_lang_text('Invite.sentTo').format(nick=nick),
                        color=(0.5, 1.0, 0.5),
                    )
                else:
                    bui.screenmessage('Failed to send invitation.', color=(1, 0.3, 0.3))
                    bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _view_account(self) -> None:
        from ._accounts import AccountWindow
        AccountWindow(
            uid=self._friend.get('friend_uid') or '',
            nickname=self._friend.get('friend_nickname', '?'),
            source_widget=getattr(self, '_root_widget', None),
            is_self=False,
            is_friend=True,
        )

    def _open_ban(self) -> None:
        from ._admin import AdminBanPopup
        AdminBanPopup(user={
            'uid': self._friend.get('friend_uid') or '',
            'nickname': self._friend.get('friend_nickname', '?'),
        })

    def _open_change_role(self) -> None:
        from ._admin import AdminChangeRolePopup
        AdminChangeRolePopup(user={
            'uid': self._friend.get('friend_uid') or '',
            'nickname': self._friend.get('friend_nickname', '?'),
        })

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()
        if self._on_done:
            self._on_done()


_active_invite_queue_window: object = None


def _open_invite_queue(address: str, port: int) -> None:
    """Close active windows then show connecting queue and retry until connected"""
    pw = get_active_party_window()
    if pw is not None and getattr(pw, '_window_open', False):
        try:
            pw.close_with_sound()
        except Exception:
            pass

    dm = get_active_dm_window()
    if dm is not None:
        try:
            dm._close()
        except Exception:
            pass

    def _show_queue() -> None:
        global _active_invite_queue_window
        import bascenev1 as bs
        from bauiv1lib.partyqueue import PartyQueueWindow
        import time as _time

        class InviteQueueWindow(PartyQueueWindow):
            _last_connect_try: float = 0.0
            _inv_address: str = address
            _inv_port: int = port

            def __del__(self) -> None:
                pass  # skip PARTY_QUEUE_REMOVE transaction

            def update(self) -> None:
                if not self._root_widget:
                    return
                for dude in self._dudes:
                    dude.step(self._smoothing)
                now = _time.time()
                if now - self._last_connect_try >= 5.0:
                    self._last_connect_try = now
                    try:
                        bs.connect_to_party(self._inv_address, self._inv_port, False)
                    except Exception:
                        pass

        _active_invite_queue_window = InviteQueueWindow(queue_id='invite', address=address, port=port)

    babase.apptimer(0.3, _show_queue)


class ServerInvitePopup:
    """When a friend sends a game server invitation"""

    def __init__(self, invite: dict) -> None:
        self._invite = invite
        self._block_checked = False
        uiscale = bui.app.ui_v1.uiscale
        self._width = 450
        self._height = 215
        self._icon_widget = None

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        server_name = invite.get('serverName', 'Unknown Server')
        ip = invite.get('serverIp', '')
        port = invite.get('serverPort', '')
        sender = invite.get('senderNickname', '?')
        sender_uid = invite.get('senderUid')
        self._sender_nick = sender

        icon_size = 71
        icon_x = 16
        icon_y = self._height - icon_size - 34
        self._icon_widget = bui.imagewidget(
            parent=self._root_widget,
            position=(icon_x, icon_y),
            size=(icon_size, icon_size),
            texture=bui.gettexture('neoSpazIcon'),
            tint_texture=bui.gettexture('neoSpazIconColorMask'),
            mask_texture=bui.gettexture('characterIconMask'),
            tint_color=(1, 1, 1),
            tint2_color=(1, 1, 1),
            opacity=1,
        )

        if sender_uid is not None:
            try:
                dm = get_active_dm_window()
                friends_list = dm._friends if dm is not None else []
                friend_nick = sender
                for f in friends_list:
                    if f.get('friend_uid') == sender_uid:
                        friend_nick = f.get('friend_nickname', sender)
                        break
                append_invite_message(sender_uid, friend_nick, sender_uid, sender,
                                      server_name, ip, str(port))
                if (dm is not None and dm._root_widget.exists() and
                        dm._chat_friend is not None and
                        dm._chat_friend.get('friend_uid') == sender_uid):
                    dm._add_invite_widget(sender, server_name, ip, str(port))
            except Exception as e:
                print(f'[party] ServerInvitePopup save/show error: {e}')
                traceback.print_exc()

            def _apply_icon(data: dict) -> None:
                if self._icon_widget is None or not self._icon_widget.exists():
                    return
                char_key = data.get('char_key', 'neoSpaz')
                color = data.get('color', (1, 1, 1))
                highlight = data.get('highlight', (1, 1, 1))
                try:
                    bui.imagewidget(
                        edit=self._icon_widget,
                        texture=bui.gettexture(f'{char_key}Icon'),
                        tint_texture=bui.gettexture(f'{char_key}IconColorMask'),
                        mask_texture=bui.gettexture('characterIconMask'),
                        tint_color=color,
                        tint2_color=highlight,
                    )
                except Exception:
                    pass
            fetch_friend_icon_data(str(sender_uid), _apply_icon)

        text_left = icon_x + icon_size + 10
        text_width = self._width - text_left - 14

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 17),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('InviteWindow.invitedBy').format(sender=sender),
            scale=0.62,
            color=(0.6, 0.6, 0.6),
            maxwidth=self._width - 20,
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(text_left, self._height - icon_size - 34 + icon_size * 0.5),
            size=(0, 0),
            h_align='left',
            v_align='center',
            text=server_name,
            scale=1.1,
            color=(1, 1, 1),
            maxwidth=text_width,
        )

        chk = bui.checkboxwidget(
            parent=self._root_widget,
            position=(14, 76),
            size=(self._width - 28, 26),
            text=get_lang_text('InviteWindow.dontShow').format(sender=sender, min=_INVITE_BLOCK_DEFAULT_MINUTES),
            scale=0.65,
            value=False,
            textcolor=(0.75, 0.75, 0.5),
            maxwidth=self._width - 55,
        )
        bui.checkboxwidget(
            edit=chk,
            on_value_change_call=lambda v: setattr(self, '_block_checked', bool(v)),
        )

        half = (self._width - 28) * 0.5 - 4 - 7
        bui.buttonwidget(
            parent=self._root_widget,
            position=(14, 16),
            size=(half, 50),
            label=get_lang_text('FriendRequest.accept'),
            color=(0.2, 0.6, 0.2),
            textcolor=(1, 1, 1),
            enable_sound=True,
            on_activate_call=self._accept,
        )

        bui.buttonwidget(
            parent=self._root_widget,
            position=(14 + half + 8, 16),
            size=(half, 50),
            label=get_lang_text('FriendRequest.reject'),
            color=(0.55, 0.15, 0.15),
            textcolor=(1, 1, 1),
            enable_sound=True,
            on_activate_call=self._close,
        )

    def _apply_block_if_checked(self) -> None:
        if self._block_checked:
            set_invite_block(self._sender_nick, _INVITE_BLOCK_DEFAULT_MINUTES)

    def _accept(self) -> None:
        self._apply_block_if_checked()
        ip = self._invite.get('serverIp', '')
        port = self._invite.get('serverPort', '0')
        _assets.play('game_invite_success', 'cashRegister')
        try:
            _open_invite_queue(ip, int(port))
        except Exception as e:
            bui.screenmessage(f'Could not connect: {e}', color=(1, 0.3, 0.3))
        self._close_widget(sound=False)

    def _close(self) -> None:
        self._apply_block_if_checked()
        self._close_widget()

    def _close_widget(self, sound: bool = True) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        if sound:
            bui.getsound('swish').play()


class GlobalSenderPopup:
    """Shows the profile of a global chat sender"""

    def __init__(
        self,
        uid: str,
        display_name: str,
        is_friend: bool = False,
        pending_status: str = 'none',
        on_pending_click=None,
    ) -> None:
        self._uid = uid
        self._is_friend = is_friend
        self._nickname: str | None = None
        self._on_pending_click = on_pending_click
        self._pending_status = pending_status
        uiscale = bui.app.ui_v1.uiscale
        self._width = 280
        is_pending = pending_status in ('pending_sent', 'pending_received')
        self._height = 220 if is_friend else 240

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 25),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=display_name,
            scale=0.95,
            color=(0.6, 0.95, 0.6),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(8, self._height - 39),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        bui.imagewidget(
            parent=self._root_widget,
            position=(self._width * 0.5 - 28, self._height - 115),
            size=(56, 56),
            texture=bui.gettexture('cuteSpaz'),
        )

        info_y = 80 if not is_friend else 90
        self._info_text = bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, info_y),
            size=(0, 0),
            h_align='center',
            v_align='center',
            text=get_lang_text('GlobalChat.loading'),
            scale=0.7,
            color=(0.7, 0.7, 0.7),
        )

        if not is_friend:
            if is_pending:
                self._add_btn = bui.buttonwidget(
                    parent=self._root_widget,
                    position=(14, 16),
                    size=(self._width - 28, 42),
                    label=get_lang_text('GlobalChat.requestPending'),
                    color=(0.6, 0.35, 0.0),
                    textcolor=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=self._open_pending,
                )
            else:
                self._add_btn = bui.buttonwidget(
                    parent=self._root_widget,
                    position=(14, 16),
                    size=(self._width - 28, 42),
                    label=get_lang_text('GlobalChat.sendFriendRequest'),
                    color=(0.2, 0.5, 0.2),
                    textcolor=(1, 1, 1),
                    enable_sound=True,
                    on_activate_call=self._add_friend,
                )

        self._load()

    def _load(self) -> None:
        def _run() -> None:
            body, status = api('user_by_uid', {'uid': str(self._uid)})

            def _apply() -> None:
                if not self._root_widget.exists():
                    return
                if status == 200 and isinstance(body, dict):
                    self._nickname = body.get('nickname', '')
                    uid = body.get('uid', self._uid)
                    lines = []
                    nick = body.get('nickname', '').strip()
                    if nick:
                        lines.append(f'@{nick}')
                    if uid:
                        lines.append(f'#{uid}')
                    v2 = body.get('v2') or ''
                    if v2:
                        lines.append(f'{V2_LOGO} {v2}')
                    info = '\n'.join(lines) if lines else ''
                else:
                    info = get_lang_text('GlobalChat.loadError')
                bui.textwidget(edit=self._info_text, text=info)

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _open_pending(self) -> None:
        self._close()
        if self._on_pending_click:
            tab = 'sent' if self._pending_status == 'pending_sent' else 'received'
            self._on_pending_click(tab)

    def _add_friend(self) -> None:
        uid = self._uid
        if not uid:
            bui.screenmessage(get_lang_text('GlobalChat.loadError'), color=(1, 0.5, 0))
            bui.getsound('error').play()
            return

        nick = self._nickname or uid
        bui.buttonwidget(edit=self._add_btn, label=get_lang_text('GlobalChat.sending'), color=(0.3, 0.3, 0.3))

        payload = {'uid': uid}

        def _run() -> None:
            body, status = api('friends_add', {}, payload)

            def _apply() -> None:
                if not self._root_widget.exists():
                    return
                if status == 201:
                    bui.screenmessage(
                        get_lang_text('GlobalChat.requestSent').format(nick=nick),
                        color=(0, 1, 0),
                    )
                    _assets.play('message_sent', 'cashRegister')
                    bui.buttonwidget(
                        edit=self._add_btn,
                        label=get_lang_text('GlobalChat.requestPending'),
                        color=(0.6, 0.35, 0.0),
                        on_activate_call=self._open_pending,
                    )
                else:
                    bui.buttonwidget(
                        edit=self._add_btn,
                        label=get_lang_text('GlobalChat.sendFriendRequest'),
                        color=(0.2, 0.5, 0.2),
                    )
                    if status == 409:
                        bui.screenmessage(get_lang_text('GlobalChat.alreadyFriends'), color=(1, 0.5, 0))
                        bui.getsound('error').play()
                    elif status == 404:
                        bui.screenmessage(get_lang_text('GlobalChat.userNotFound'), color=(1, 0.3, 0.3))
                        bui.getsound('error').play()
                    elif status == 403 and isinstance(body, dict) and body.get('error') == 'BANNED':
                        show_banned_screenmessage(body)
                    else:
                        bui.screenmessage(f'Error ({status}).', color=(1, 0.3, 0.3))
                        bui.getsound('error').play()

            babase.pushcall(_apply, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _close(self) -> None:
        bui.containerwidget(edit=self._root_widget, transition='out_scale')
        bui.getsound('swish').play()