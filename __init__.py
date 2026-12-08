# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import babase

import party._camera as _camera
import party._gather as _gather
import party._replays as _replays
import party._servers as _servers
from party._constants import (
    CFG_NAME_UI_SCALE,
    CFG_NAME_CAMERA_AUTO_RESTORE,
    CFG_NAME_CAMERA_LAST_USED,
)
from party._storage import lparty_config
from party.party import LessPartyWindow
from party._network import (
    GlobalChatSession,
    FriendsSession,
    ensure_global_session,
    ensure_friends_session,
)


def _apply_saved_uiscale() -> None:
    saved = lparty_config.get(CFG_NAME_UI_SCALE)
    if not saved:
        return
    uiscale_map = {
        '0': babase.UIScale.LARGE,
        '1': babase.UIScale.MEDIUM,
        '2': babase.UIScale.SMALL,
    }
    scale = uiscale_map.get(str(saved))
    if scale is not None:
        babase.app.set_ui_scale(scale)


def _setup_camera_auto_restore() -> None:
    try:
        import _babase
        import bascenev1 as _bs

        _orig_on_begin = _bs.Activity.on_begin

        def _patched_on_begin(self) -> None:
            _orig_on_begin(self)
            if not lparty_config.get(CFG_NAME_CAMERA_AUTO_RESTORE, True):
                return
            if not isinstance(self, _bs.GameActivity):
                return
            last = lparty_config.get(CFG_NAME_CAMERA_LAST_USED)
            if not last:
                return

            def _restore() -> None:
                try:
                    if (
                        not last
                        or not last.get('pos')
                        or not last.get('target')
                    ):
                        return
                    _babase.set_camera_manual(True)
                    _babase.set_camera_position(*last['pos'])
                    _babase.set_camera_target(*last['target'])
                except Exception:
                    pass

            _bs.timer(0.5, _restore)

        _bs.Activity.on_begin = _patched_on_begin
    except Exception:
        pass


babase.apptimer(0.5, _apply_saved_uiscale)
babase.apptimer(0.6, _replays.start_auto_replay_monitor)
babase.apptimer(0.65, _servers.start_recent_servers_monitor)
babase.apptimer(0.7, _setup_camera_auto_restore)
babase.apptimer(0.8, _camera.apply_saved_tint)


__all__ = [
    'LessPartyWindow',
    'GlobalChatSession',
    'FriendsSession',
    'ensure_global_session',
    'ensure_friends_session',
]
