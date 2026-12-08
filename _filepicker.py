# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import os

import _babase
import babase
import bauiv1 as bui
from bauiv1 import (
    screenmessage,
)
from bauiv1lib.popup import PopupWindow

from ._constants import (
    MEDIA_DIRECTORY, MAX_REPLAY_SIZE_MB,
    REMOTE_REPLAYS_DIRECTORY, AUTO_REPLAYS_DIRECTORY,
    LUX_WEB_URL,
)
from ._storage import get_lang_text
from ._misc import _get_popup_window_scale, wrap_text, popup_container_widget, simple_popup_container, back_button
from ._theme import _theme

class FileSendSelectorPopup(PopupWindow):

    def __init__(self, position: tuple, on_replay, on_mod, on_image) -> None:
        row_h = 28
        width = 140

        items = [
            (f'▶  {get_lang_text("Send.replay")}', (0.5, 0.8, 1.0), on_replay),
            (f'⬡  {get_lang_text("Send.mod")}', (0.85, 0.55, 1.0), on_mod),
            (f'■  {get_lang_text("Send.image")}', (0.4, 1.0, 0.6), on_image),
        ]
        height = len(items) * row_h + 8

        super().__init__(
            position=position,
            size=(width, height),
            bg_color=_theme.get_color('COLOR_BACKGROUND'),
            scale=_get_popup_window_scale(),
        )
        bui.containerwidget(
            edit=self.root_widget, color=_theme.get_color('COLOR_BACKGROUND'),
        )

        y = height - row_h - 8
        for label, color, cb in items:
            bui.textwidget(
                parent=self.root_widget,
                position=(-4, y + row_h / 2 - 4),
                size=(width - 8, row_h),
                text=label,
                scale=0.8,
                maxwidth=width - 16,
                color=color,
                h_align='left',
                v_align='center',
                selectable=True,
                click_activate=True,
                autoselect=True,
                on_activate_call=lambda c=cb: self._act(c),
            )
            y -= row_h

    def _act(self, callback) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')
        callback()

    def on_popup_cancel(self) -> None:
        bui.containerwidget(edit=self.root_widget, transition='out_scale')


class ModPickerPopup:
    """Popup to pick a local .py mod file and send it to a friend"""

    def __init__(self, on_done) -> None:
        import os
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 300
        self._height = 240

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 30),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Mod.sendTitle'),
            scale=0.9,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(30, self._height - 40),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        scroll_w = self._width - 60
        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 20),
            size=(scroll_w, self._height - 70),
            background=False,
            highlight=False,
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )

        col = bui.columnwidget(parent=scroll, border=2, margin=0, left_border=-25)

        mods_dir = _babase.env().get('python_directory_user', '')
        os.makedirs(mods_dir, exist_ok=True)
        try:
            names = [n for n in os.listdir(mods_dir) if n.endswith('.py')] if mods_dir else []
            names.sort(key=lambda x: x.lower())
        except Exception:
            names = []

        if not names:
            bui.textwidget(
                parent=col,
                size=(scroll_w - 20, 30),
                position=(40, 0),
                h_align='left', v_align='center',
                text=get_lang_text('Mod.noMods'),
                scale=0.7,
                color=(0.5, 0.5, 0.5),
            )
        else:
            t_scale = 1.3
            row_w = (scroll_w - 60) / t_scale
            for name in names:
                display = name[:-3] if name.endswith('.py') else name
                display = display[:20] + '...' if len(display) > 20 else display
                bui.textwidget(
                    parent=col,
                    size=(row_w, 30),
                    selectable=True,
                    always_highlight=True,
                    text=display,
                    h_align='left', v_align='center',
                    corner_scale=t_scale,
                    maxwidth=row_w * 0.93,
                    on_activate_call=bui.CallPartial(self._confirm_send, name),
                    color=(0.9, 0.7, 1.0),
                    scale=0.72,
                )

    def _confirm_send(self, name: str) -> None:
        display = name[:-3] if name.endswith('.py') else name
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 300, 150
        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 42),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Replay.confirmSend').format(name=f'{display}.py'),
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )

        def _yes() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            self._pick_and_close(name)

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(16, 16), size=(120, 42),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_no,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 136, 16), size=(120, 42),
            label=get_lang_text('Replay.send'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            on_activate_call=_yes,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _pick_and_close(self, name: str) -> None:
        self._close()
        if self._on_done:
            self._on_done(name)

    def _close(self) -> None:
        if self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_scale')


class ImagePickerPopup:
    """Popup to pick a local .ppm image file or paste a URL link"""

    def __init__(self, on_done) -> None:
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 405
        self._height = 240

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 30),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Image.sendTitle'),
            scale=0.9,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=self._width - 90,
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(30, self._height - 40),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        self._link_btn = bui.buttonwidget(
            parent=self._root_widget,
            position=(self._width - 68, self._height - 42),
            size=(38, 30),
            label=get_lang_text('Image.linkButton'),
            button_type='square',
            color=(0.15, 0.3, 0.45),
            textcolor=(0.5, 0.8, 1.0),
            text_scale=0.65,
            enable_sound=True,
            on_activate_call=self._prompt_link_popup,
        )
        bui.buttonwidget(
            parent=self._root_widget,
            position=(self._width - 110, self._height - 42),
            size=(30, 30),
            label='',
            texture=bui.gettexture('achievementEmpty'),
            color=(1, 1, 1),
            autoselect=True,
            on_activate_call=self._show_image_help,
        )

        scroll_w = self._width - 60
        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 20),
            size=(scroll_w, self._height - 70),
            background=False,
            highlight=False,
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )
        self._scroll_w = scroll_w

        self._col = bui.columnwidget(parent=self._scroll, border=2, margin=0, left_border=-25)

        self._build_file_list()

    def _build_file_list(self) -> None:
        import os
        self._col.delete()
        self._col = bui.columnwidget(
            parent=self._scroll, border=2, margin=0, left_border=-25,
        )

        os.makedirs(MEDIA_DIRECTORY, exist_ok=True)
        try:
            names = [n for n in os.listdir(MEDIA_DIRECTORY) if n.lower().endswith('.ppm')]
            names.sort(key=lambda x: x.lower())
        except Exception:
            names = []

        if not names:
            bui.textwidget(
                parent=self._col,
                size=(self._scroll_w - 20, 30),
                h_align='center', v_align='center',
                text=get_lang_text('Image.noImages'),
                scale=0.7,
                color=(0.5, 0.5, 0.5),
            )
        else:
            t_scale = 1.3
            row_w = (self._scroll_w - 60) / t_scale
            for name in names:
                display = name[:-4] if name.lower().endswith('.ppm') else name
                display = display[:20] + '...' if len(display) > 20 else display
                bui.textwidget(
                    parent=self._col,
                    size=(row_w, 30),
                    selectable=True,
                    always_highlight=True,
                    text=display,
                    h_align='left', v_align='center',
                    corner_scale=t_scale,
                    maxwidth=row_w * 0.93,
                    on_activate_call=bui.CallPartial(self._confirm_send, name),
                    color=(0.4, 1.0, 0.6),
                    scale=0.72,
                )

    def _confirm_delete_image(self, path: str, parent_cnt=None) -> None:
        import os
        name = os.path.basename(path)
        display = name[:-4] if name.lower().endswith('.ppm') else name
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 270, 130
        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)
        bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 40),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Image.deleteConfirm').format(name=f'{display}.ppm'),
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )

        def _yes() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            self._delete_image(path, parent_cnt)

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(12, 12), size=(110, 42),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_no,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 127, 12), size=(110, 42),
            label=get_lang_text('Global.delete'),
            color=(0.7, 0.15, 0.15), textcolor=(1.0, 1.0, 1.0),
            on_activate_call=_yes,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _delete_image(self, path: str, parent_cnt=None) -> None:
        import os
        name = os.path.basename(path)
        display = name[:-4] if name.lower().endswith('.ppm') else name
        try:
            os.remove(path)
            bui.screenmessage(
                f'{get_lang_text("Global.deletedSuccessfully")} "{display}"',
                color=(0.0, 1.0, 0.5),
            )
            bui.getsound('gunCocking').play()
        except Exception as exc:
            screenmessage(f'Could not delete image: {exc}', color=(1, 0.3, 0.3))
            bui.getsound('error').play()
        if parent_cnt is not None and parent_cnt.exists():
            bui.containerwidget(edit=parent_cnt, transition='out_scale')
        self._build_file_list()

    def _show_image_help(self) -> None:
        ImageHelpPopup()

    def _prompt_link_popup(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 280, 100
        self._link_input_root = bui.containerwidget(
            parent=bui.get_special_widget('overlay_stack'),
            size=(cw, ch),
            scale=(
                2.0 if uiscale is babase.UIScale.SMALL else
                1.5 if uiscale is babase.UIScale.MEDIUM else 1.1
            ),
            color=_theme.get_color('COLOR_BACKGROUND'),
            on_outside_click_call=self._cancel_link_popup,
        )
        self._link_input = bui.textwidget(
            parent=self._link_input_root,
            position=(20, 50),
            size=(240, 30),
            text='',
            editable=True,
            maxwidth=220,
            h_align='left',
            v_align='center',
            color=_theme.get_color('COLOR_PRIMARY'),
            description=get_lang_text('Image.linkPlaceholder'),
            on_submit_call=self._do_link_popup,
        )
        bui.buttonwidget(
            parent=self._link_input_root,
            position=(30, 10),
            size=(100, 30),
            label=get_lang_text('Global.search'),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.65,
            on_activate_call=self._do_link_popup,
        )
        bui.buttonwidget(
            parent=self._link_input_root,
            position=(150, 10),
            size=(100, 30),
            label=get_lang_text('Replay.cancel'),
            color=_theme.get_color('COLOR_BUTTON'),
            textcolor=_theme.get_color('COLOR_PRIMARY'),
            text_scale=0.65,
            on_activate_call=self._cancel_link_popup,
        )

    def _do_link_popup(self) -> None:
        if not hasattr(self, '_link_input') or not self._link_input.exists():
            return
        url = (bui.textwidget(query=self._link_input) or '').strip()
        self._cancel_link_popup()
        self._convert_from_url(url)

    def _cancel_link_popup(self) -> None:
        if hasattr(self, '_link_input_root') and self._link_input_root.exists():
            self._link_input_root.delete()

    def _convert_from_url(self, url: str) -> None:
        if not url:
            screenmessage(get_lang_text('Global.fieldEmpty'), color=(1, 0.5, 0))
            return

        valid = url.lower().startswith('http://') or url.lower().startswith('https://')
        if not valid:
            screenmessage('Invalid URL.', color=(1, 0.5, 0))
            return

        import threading
        screenmessage(get_lang_text('Image.linkFetching'), color=(0.5, 0.8, 1.0))

        def _run() -> None:
            from ._converter import (
                convert_to_ppm, ImageConversionError, get_converter_error_message,
            )
            try:
                ppm_name = convert_to_ppm(url, MEDIA_DIRECTORY)
            except ImageConversionError as e:
                msg = get_converter_error_message(e.code)
                babase.pushcall(
                    lambda m=msg: screenmessage(m, color=(1, 0.3, 0.3)),
                    from_other_thread=True,
                )
                return
            except Exception:
                babase.pushcall(
                    lambda: screenmessage(
                        get_lang_text('Image.linkFailed'), color=(1, 0.3, 0.3),
                    ),
                    from_other_thread=True,
                )
                return

            def _done() -> None:
                if not self._root_widget.exists():
                    return
                self._close()
                if self._on_done:
                    self._on_done(ppm_name)

            babase.pushcall(_done, from_other_thread=True)

        threading.Thread(target=_run, daemon=True).start()

    def _confirm_send(self, name: str) -> None:
        import os
        self._pending_name = name
        display = name[:-4] if name.lower().endswith('.ppm') else name
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 270, 155
        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)
        self._confirm_title = bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 72),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Replay.confirmSend').format(name=f'{display}.ppm'),
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )

        bui.buttonwidget(
            parent=cnt,
            position=(27, ch - 38),
            size=(88, 26),
            label=get_lang_text('Global.delete'),
            color=(0.7, 0.15, 0.15),
            textcolor=(1.0, 1.0, 1.0),
            text_scale=0.6,
            autoselect=True,
            on_activate_call=bui.CallStrict(
                self._confirm_delete_image, os.path.join(MEDIA_DIRECTORY, name), cnt
            ),
        )
        rename_btn = bui.buttonwidget(
            parent=cnt,
            position=(155, ch - 38),
            size=(88, 26),
            label=get_lang_text('Image.renameButton'),
            color=(0.55, 0.4, 0.2), textcolor=(1, 0.85, 0.5),
            text_scale=0.6,
            on_activate_call=bui.CallStrict(self._prompt_rename, name, cnt),
        )

        def _yes() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            self._pick_and_close(self._pending_name)

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(12, 20), size=(110, 42),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_no,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 127, 20), size=(110, 42),
            label=get_lang_text('Replay.send'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            on_activate_call=_yes,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _prompt_rename(self, name: str, parent_cnt) -> None:
        import os
        uiscale = bui.app.ui_v1.uiscale
        rw, rh = 300, 140
        rcnt = bui.containerwidget(
            size=(rw, rh),
            color=_theme.get_color('COLOR_BACKGROUND'),
            transition='in_scale',
            toolbar_visibility='menu_minimal_no_back',
            parent=bui.get_special_widget('overlay_stack'),
            scale=(2.1 if uiscale is babase.UIScale.SMALL else
                   1.5 if uiscale is babase.UIScale.MEDIUM else 1.0),
        )

        bui.textwidget(
            parent=rcnt,
            position=(rw * 0.5, rh - 25),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Image.renameTitle'),
            scale=0.8,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=rw - 20,
        )

        display = name[:-4] if name.lower().endswith('.ppm') else name
        input_field = bui.textwidget(
            parent=rcnt,
            position=(15, rh - 76),
            size=(rw - 30, 36),
            editable=True,
            text=display,
            v_align='center',
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=rw - 40,
        )

        def _cancel_rename() -> None:
            bui.containerwidget(edit=rcnt, transition='out_scale')

        def _confirm_rename() -> None:
            new_display = (bui.textwidget(query=input_field) or '').strip()
            if not new_display:
                screenmessage(get_lang_text('Image.renameEmpty'), color=(1, 0.5, 0.5))
                return
            new_name = new_display if new_display.lower().endswith('.ppm') else new_display + '.ppm'
            new_path = os.path.join(MEDIA_DIRECTORY, new_name)
            old_path = os.path.join(MEDIA_DIRECTORY, name)
            if os.path.abspath(new_path) != os.path.abspath(old_path) and os.path.exists(new_path):
                screenmessage(get_lang_text('Image.renameExists'), color=(1, 0.5, 0.5))
                return
            try:
                if os.path.abspath(new_path) != os.path.abspath(old_path):
                    os.rename(old_path, new_path)
            except Exception:
                screenmessage('Rename failed.', color=(1, 0.5, 0.5))
                return
            self._build_file_list()
            self._pending_name = new_name
            new_display = new_name[:-4] if new_name.lower().endswith('.ppm') else new_name
            if self._confirm_title.exists():
                bui.textwidget(
                    edit=self._confirm_title,
                    text=get_lang_text('Replay.confirmSend').format(name=f'{new_display}.ppm'),
                )
            bui.containerwidget(edit=rcnt, transition='out_scale')
            screenmessage(get_lang_text('Image.renameDone'), color=(0, 1, 0))

        ok_btn = bui.buttonwidget(
            parent=rcnt, position=(rw - 136, 16), size=(120, 38),
            label=get_lang_text('Replay.save'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            on_activate_call=_confirm_rename,
        )
        cancel_btn = bui.buttonwidget(
            parent=rcnt, position=(16, 16), size=(120, 38),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_cancel_rename,
        )
        bui.containerwidget(edit=rcnt, cancel_button=cancel_btn, start_button=ok_btn)

    def _pick_and_close(self, name: str) -> None:
        self._close()
        if self._on_done:
            self._on_done(name)

    def _close(self) -> None:
        if self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_scale')


class ReplayPickerPopup:
    """Popup to pick a local .brp replay file and send it to a friend"""

    def __init__(self, on_done) -> None:
        import os
        self._on_done = on_done
        uiscale = bui.app.ui_v1.uiscale
        self._width = 355
        self._height = 240

        self._root_widget = popup_container_widget(
            width=self._width,
            height=self._height,
            uiscale=uiscale,
            on_outside_click_call=self._close,
            color=_theme.get_color('COLOR_BACKGROUND'),
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 30),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Replay.sendTitle'),
            scale=0.9,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(30, self._height - 40),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        scroll_w = self._width - 60
        scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(30, 20),
            size=(scroll_w, self._height - 70),
            background=False,
            highlight=False,
            capture_arrows=True,
            color=_theme.get_color('COLOR_ACCENT'),
        )

        col = bui.columnwidget(parent=scroll, border=2, margin=0, left_border=-50)

        max_bytes = MAX_REPLAY_SIZE_MB * 1024 * 1024

        bui.textwidget(
            parent=col,
            size=(scroll_w - 20, 26),
            h_align='left', v_align='center',
            text=get_lang_text('Replay.maxSizeHint').format(size=MAX_REPLAY_SIZE_MB),
            scale=0.6,
            color=(0.7, 0.7, 0.5),
        )

        mod_replays_dirs = [REMOTE_REPLAYS_DIRECTORY, AUTO_REPLAYS_DIRECTORY]
        dirs = [bui.get_replays_dir()] + mod_replays_dirs
        paths = []
        for d in dirs:
            try:
                for n in os.listdir(d):
                    if n.endswith('.brp'):
                        p = os.path.join(d, n)
                        if p not in paths:
                            paths.append(p)
            except Exception:
                pass
        paths.sort(key=lambda p: os.path.basename(p).lower())

        valid_names = []
        for p in paths:
            try:
                size = os.path.getsize(p)
            except Exception:
                size = 0
            if size <= max_bytes:
                valid_names.append(p)

        if not paths:
            bui.textwidget(
                parent=col,
                size=(scroll_w - 20, 30),
                h_align='center',
                v_align='center',
                text=get_lang_text('Replay.noReplays'),
                scale=0.7,
                color=(0.5, 0.5, 0.5),
            )
        elif not valid_names:
            bui.textwidget(
                parent=col,
                size=(scroll_w - 20, 30),
                h_align='center',
                v_align='center',
                text=get_lang_text('Replay.validHint').format(size=MAX_REPLAY_SIZE_MB),
                scale=0.65,
                color=(0.65, 0.65, 0.65),
            )

        t_scale = 1.3
        row_w = (scroll_w - 60) / t_scale
        for rp in paths:
            name = os.path.basename(rp)
            display = name[:-4] if name.endswith('.brp') else name
            display = display[:24] + '...' if len(display) > 24 else display
            try:
                size = os.path.getsize(rp)
            except Exception:
                size = 0
            size_mb = round(size / (1024 * 1024), 1)
            valid = size <= max_bytes
            label = display
            if not valid:
                label = f'{display}  ({get_lang_text("Replay.tooLarge").format(size=size_mb)})'
            bui.textwidget(
                parent=col,
                size=(row_w * 1.6, 30),
                selectable=valid,
                always_highlight=valid,
                text=label,
                h_align='left',
                v_align='center',
                corner_scale=t_scale,
                maxwidth=row_w * 1.12,
                on_activate_call=(
                    bui.CallPartial(self._confirm_send, rp) if valid else None
                ),
                color=(1, 1, 1) if valid else (0.45, 0.45, 0.45),
                scale=0.72,
            )

    def _confirm_send(self, path: str) -> None:
        import os
        self._pending_path = path
        name = os.path.basename(path)
        display = name[:-4] if name.endswith('.brp') else name
        uiscale = bui.app.ui_v1.uiscale
        cw, ch = 270, 155
        cnt = simple_popup_container(width=cw, height=ch, uiscale=uiscale)
        self._confirm_title = bui.textwidget(
            parent=cnt,
            position=(cw * 0.5, ch - 72),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Replay.confirmSend').format(name=f'{display}.brp'),
            scale=0.75,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=cw - 20,
        )

        self._delete_btn = bui.buttonwidget(
            parent=cnt,
            position=(27, ch - 38),
            size=(88, 26),
            label=get_lang_text('Global.delete'),
            color=(0.7, 0.15, 0.15),
            textcolor=(1.0, 1.0, 1.0),
            text_scale=0.6,
            autoselect=True,
            on_activate_call=bui.CallStrict(self._delete_replay, path, cnt),
        )
        rename_btn = bui.buttonwidget(
            parent=cnt,
            position=(155, ch - 38),
            size=(88, 26),
            label=get_lang_text('Image.renameButton'),
            color=(0.55, 0.4, 0.2), textcolor=(1, 0.85, 0.5),
            text_scale=0.6,
            on_activate_call=bui.CallStrict(self._prompt_rename, path, cnt),
        )

        def _yes() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')
            self._pick_and_close(self._pending_path)

        def _no() -> None:
            bui.containerwidget(edit=cnt, transition='out_scale')

        no_btn = bui.buttonwidget(
            parent=cnt, position=(12, 20), size=(110, 42),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_no,
        )
        yes_btn = bui.buttonwidget(
            parent=cnt, position=(cw - 127, 20), size=(110, 42),
            label=get_lang_text('Replay.send'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            on_activate_call=_yes,
        )
        bui.containerwidget(edit=cnt, cancel_button=no_btn, start_button=yes_btn)

    def _delete_replay(self, path: str, parent_cnt=None) -> None:
        import os
        name = os.path.basename(path)
        display = name[:-4] if name.endswith('.brp') else name
        try:
            os.remove(path)
            bui.screenmessage(
                f'{get_lang_text("Global.deletedSuccessfully")} "{display}"',
                color=(0.0, 1.0, 0.5),
            )
            bui.getsound('gunCocking').play()
        except Exception as exc:
            screenmessage(f'Could not delete replay: {exc}', color=(1, 0.3, 0.3))
            bui.getsound('error').play()
        if parent_cnt is not None and parent_cnt.exists():
            bui.containerwidget(edit=parent_cnt, transition='out_scale')
        self._close()

    def _prompt_rename(self, path: str, parent_cnt) -> None:
        import os
        uiscale = bui.app.ui_v1.uiscale
        rw, rh = 300, 140
        rcnt = bui.containerwidget(
            size=(rw, rh),
            color=_theme.get_color('COLOR_BACKGROUND'),
            transition='in_scale',
            toolbar_visibility='menu_minimal_no_back',
            parent=bui.get_special_widget('overlay_stack'),
            scale=(2.1 if uiscale is babase.UIScale.SMALL else
                   1.5 if uiscale is babase.UIScale.MEDIUM else 1.0),
        )

        bui.textwidget(
            parent=rcnt,
            position=(rw * 0.5, rh - 25),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Image.renameTitle'),
            scale=0.8,
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=rw - 20,
        )

        name = os.path.basename(path)
        display = name[:-4] if name.endswith('.brp') else name
        input_field = bui.textwidget(
            parent=rcnt,
            position=(15, rh - 76),
            size=(rw - 30, 36),
            editable=True,
            text=display,
            v_align='center',
            color=_theme.get_color('COLOR_PRIMARY'),
            maxwidth=rw - 40,
        )

        def _cancel_rename() -> None:
            bui.containerwidget(edit=rcnt, transition='out_scale')

        def _confirm_rename() -> None:
            new_display = (bui.textwidget(query=input_field) or '').strip()
            if not new_display:
                screenmessage(get_lang_text('Image.renameEmpty'), color=(1, 0.5, 0.5))
                return
            new_name = new_display if new_display.lower().endswith('.brp') else new_display + '.brp'
            new_path = os.path.join(os.path.dirname(path), new_name)
            if os.path.abspath(new_path) != os.path.abspath(path) and os.path.exists(new_path):
                screenmessage(get_lang_text('Image.renameExists'), color=(1, 0.5, 0.5))
                return
            try:
                if os.path.abspath(new_path) != os.path.abspath(path):
                    os.rename(path, new_path)
            except Exception:
                screenmessage('Rename failed.', color=(1, 0.5, 0.5))
                return
            self._pending_path = new_path
            if self._confirm_title.exists():
                bui.textwidget(
                    edit=self._confirm_title,
                    text=get_lang_text('Replay.confirmSend').format(name=new_name),
                )
            bui.containerwidget(edit=rcnt, transition='out_scale')
            screenmessage(get_lang_text('Image.renameDone'), color=(0, 1, 0))

        ok_btn = bui.buttonwidget(
            parent=rcnt, position=(rw - 136, 16), size=(120, 38),
            label=get_lang_text('Replay.save'),
            color=(0.2, 0.5, 0.2), textcolor=(0.5, 1, 0.5),
            on_activate_call=_confirm_rename,
        )
        cancel_btn = bui.buttonwidget(
            parent=rcnt, position=(16, 16), size=(120, 38),
            label=get_lang_text('Replay.cancel'),
            color=(0.4, 0.2, 0.2), textcolor=(1, 0.5, 0.5),
            on_activate_call=_cancel_rename,
        )
        bui.containerwidget(edit=rcnt, cancel_button=cancel_btn, start_button=ok_btn)

    def _pick_and_close(self, path: str) -> None:
        self._close()
        if self._on_done:
            self._on_done(path)

    def _close(self) -> None:
        if self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_scale')


class ImageHelpPopup(bui.Window):
    """Help popup for sending images, styled like the changelog window"""

    def __init__(self) -> None:
        uiscale = bui.app.ui_v1.uiscale
        self._width = 500
        self._height = 380

        super().__init__(
            root_widget=bui.containerwidget(
                size=(self._width, self._height),
                color=_theme.get_color('COLOR_BACKGROUND'),
                transition='in_scale',
                toolbar_visibility='menu_minimal_no_back',
                parent=bui.get_special_widget('overlay_stack'),
                on_outside_click_call=self._close,
                scale=(
                    1.8 if uiscale is babase.UIScale.SMALL else
                    1.4 if uiscale is babase.UIScale.MEDIUM else 0.95
                ),
            )
        )

        bui.textwidget(
            parent=self._root_widget,
            position=(self._width * 0.5, self._height - 22),
            size=(0, 0),
            h_align='center', v_align='center',
            text=get_lang_text('Image.helpTitle'),
            scale=1.0,
            color=_theme.get_color('COLOR_PRIMARY'),
        )

        back_btn = back_button(
            parent=self._root_widget,
            position=(30, self._height - 38),
            on_activate_call=self._close,
        )
        bui.containerwidget(edit=self._root_widget, cancel_button=back_btn)

        content_w = self._width - 60
        scroll_h = self._height - 90
        scroll_x = (self._width - content_w) * 0.5
        self._scroll = bui.scrollwidget(
            parent=self._root_widget,
            position=(scroll_x, 30),
            size=(content_w, scroll_h),
            color=_theme.get_color('COLOR_ACCENT'),
        )

        sections = [
            ('Image.helpIntro', 0.65, _theme.get_color('COLOR_PRIMARY'), 45),
            ('Image.helpLink', 0.6, (0.85, 0.85, 0.85), 60),
            ('Image.helpLocal', 0.6, (0.85, 0.85, 0.85), 60),
        ]
        local_list_chars = 60
        gap = 24
        total_h = 30
        for key, scale, _, chars in sections:
            text = get_lang_text(key)
            lines = wrap_text(text, chars)
            total_h += len(lines) * int(22 * scale) + gap
        total_h += 100

        self._inner = bui.containerwidget(
            parent=self._scroll,
            size=(content_w, total_h),
            background=False,
        )

        y = total_h - 20
        for idx, (key, scale, color, chars) in enumerate(sections):
            text = get_lang_text(key)
            lines = wrap_text(text, chars)
            wrapped = '\n'.join(lines)
            line_h = int(22 * scale)
            h = len(lines) * line_h
            y -= h
            bui.textwidget(
                parent=self._inner,
                position=(0, y),
                size=(0, 0),
                h_align='left', v_align='bottom',
                text=wrapped,
                scale=scale,
                color=color,
                flatness=1.0,
            )
            y -= gap
            if key == 'Image.helpIntro':
                y -= 10
            if key == 'Image.helpLink':
                y -= 10
                y -= 22
                bui.textwidget(
                    parent=self._inner,
                    position=(-103, y + 32),
                    size=(content_w + 83, 22),
                    h_align='left', v_align='center',
                    text=get_lang_text('Image.openConverter'),
                    scale=0.6,
                    color=(0.4, 0.7, 1.0),
                    selectable=True,
                    click_activate=True,
                    glow_type='uniform',
                    on_activate_call=self._open_converter_url,
                )
                y += 12

        media_path = os.path.abspath(MEDIA_DIRECTORY)
        Y0 = y

        # Direct path display
        path_copy_y = Y0 + 19
        path_lines = wrap_text(media_path, int((content_w - 130) / 3.5))
        bui.textwidget(
            parent=self._inner,
            position=(0, path_copy_y),
            size=(0, 0),
            h_align='left', v_align='top',
            text='\n'.join(path_lines),
            scale=0.55,
            color=(0.6, 0.6, 0.6),
            flatness=1.0,
        )
        bui.textwidget(
            parent=self._inner,
            position=(-117, path_copy_y - 58),
            size=(content_w + 87, 20),
            h_align='left', v_align='center',
            text='[' + get_lang_text('Image.copyMediaPath') + ']',
            scale=0.55,
            color=(0.4, 0.7, 1.0),
            selectable=True,
            click_activate=True,
            glow_type='uniform',
            on_activate_call=lambda: self._copy_media_path(media_path),
        )

        list_text = get_lang_text('Image.helpLocalList')
        list_lines = wrap_text(list_text, local_list_chars)
        list_h = len(list_lines) * int(22 * 0.6)
        list_y = path_copy_y - list_h - 81
        bui.textwidget(
            parent=self._inner,
            position=(0, list_y),
            size=(0, 0),
            h_align='left', v_align='bottom',
            text='\n'.join(list_lines),
            scale=0.6,
            color=(0.85, 0.85, 0.85),
            flatness=1.0,
        )

        # Open media folder section
        if babase.app.classic.platform != 'android':
            folder_y = list_y + 18
            bui.textwidget(
                parent=self._inner,
                position=(-103, folder_y),
                size=(content_w + 83, 22),
                h_align='left', v_align='center',
                text=get_lang_text('Image.openMediaFolder'),
                scale=0.6,
                color=(0.4, 0.7, 1.0),
                selectable=True,
                click_activate=True,
                glow_type='uniform',
                on_activate_call=self._open_media_folder,
            )

    def _open_converter_url(self) -> None:
        url = f'{LUX_WEB_URL}/converter-to-ppm'
        if bui.overlay_web_browser_is_supported():
            bui.overlay_web_browser_open_url(url)
        else:
            bui.open_url(url)

    def _open_media_folder(self) -> None:
        import platform
        import subprocess
        path = os.path.abspath(MEDIA_DIRECTORY)
        try:
            system = platform.system()
            if system == 'Darwin':
                subprocess.run(['open', path], check=False)
            elif system == 'Windows':
                subprocess.run(['explorer', path], check=False)
            else:
                subprocess.run(['xdg-open', path], check=False)
        except Exception:
            bui.open_url(f'file://{path}')

    def _copy_media_path(self, path: str) -> None:
        try:
            bui.clipboard_set_text(path)
            bui.screenmessage(
                get_lang_text('Image.mediaPathCopied'), color=(0.0, 1.0, 0.5)
            )
            bui.getsound('gunCocking').play()
        except Exception:
            bui.screenmessage('Could not copy path.', color=(1, 0.3, 0.3))
            bui.getsound('error').play()

    def _close(self) -> None:
        if self._root_widget.exists():
            bui.containerwidget(edit=self._root_widget, transition='out_scale')