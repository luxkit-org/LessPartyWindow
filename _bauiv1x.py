# Copyright 2026 BrotherBoard
# Free for anyone to use and share
# Discord >> @BrotherBoard

"""
bauiv1x v1.0 - Ballistica UI Extended

A widget library that extends bauiv1 with the stuff it doesn't ship
with: toasts, snackbars, dialogs, seekbars, pickers, and a batch of
platform-styled extras (Android, Windows, iOS) modeled after their
native widgets.
"""

import bauiv1 as bui
from ._constants import special_char

def overlay_parent_widget():
    virt = bui.get_virtual_screen_size()
    return bui.containerwidget(
        parent=bui.get_special_widget('overlay_stack'),
        size=virt,
        background=False,
        transition='in_scale',
        toolbar_visibility='menu_minimal_no_back',
    )

class Widget:
    """
    A bauiv1x Widget, used as subclass for all widgets

    root: Our very own container
    parent: What we are sitting on
    lerp/ease: These are for animations
    """
    def __init__(self):
        self.transitioning_out = False

    def __bool__(self):
        return (
            self.root.exists() and not
            getattr(self.parent, 'transitioning_out', False)
        )

    def exists(self):
        return bool(self)

    @staticmethod
    def lerp(a, b, t):
        return a + (b - a) * t

    @staticmethod
    def ease_out(t):
        return 1 - (1 - t) ** 3

class Toast(Widget):
    """
    A Material-style toast capsule.

    parent: The current container
    text: Capsule text
    duration: Wait before dismiss
    color: Capsule background color
    y_offset: Vertical offset from center (used with overlay_stack)
    text_color: Custom text color (defaults to white)
    on_activate_call: Callback when toast is clicked
    on_outside_click_call: Callback when clicking outside (dismiss)
    """
    def __init__(
        self,
        parent: bui.Widget,
        text: str = 'This is a toast!',
        duration: float = 3,
        color: tuple[float, float, float] = (0.0, 0.0, 0.0),
        y_offset: float = 0.0,
        text_color: tuple[float, float, float] | None = None,
        on_activate_call: 'Callable | None' = None,
        on_outside_click_call: 'Callable | None' = None,
    ):
        # direct overlay_stack children get repositioned by the stack
        # layout, so the anchored path needs the stack while the free
        # path needs our own full-screen container
        use_stack = y_offset != 0.0
        self._owned_parent = None
        if use_stack:
            parent = bui.get_special_widget('overlay_stack')
        else:
            parent = overlay_parent_widget()
            self._owned_parent = parent

        # math
        cent = parent.get_screen_space_center()
        virt = bui.get_virtual_screen_size()
        that = (hack:=bui.textwidget(
            parent=parent,
            size=(0,0)
        )).get_screen_space_center()
        hack.delete()
        pize = (
            (cent[0]-that[0])*2,
            (cent[1]-that[1])*2
        )

        # export
        super().__init__()
        self.parent = parent
        self.duration = duration
        self.color = color

        # size
        text_w = bui.get_string_width(text, True)
        if text_w <= 0 and text:
            text_w = len(text) * 30

        pad_x = 40
        height = 50
        maxwidth = virt[0] * 0.8
        width = min(maxwidth, text_w + pad_x * 2)
        size = (width, height)
        self.size = size

        # position
        base_x = -virt[0]/2 + pize[0]/2 - cent[0]
        self.root_x = base_x + (virt[0] - width) / 2
        self.root_y = -virt[1]/2 + pize[1]/2 - cent[1] + y_offset
        if not use_stack:
            self.root_y += 16.0

        # root
        self.use_stack = y_offset != 0
        if self.use_stack:
            gap = 10
            entry_y = gap
            stack_y = entry_y - (virt[1] - height) / 2
            self.root = bui.containerwidget(
                parent=parent,
                size=size,
                position=(0, 0),
                stack_offset=(0, stack_y),
                background=False,
                on_outside_click_call=on_outside_click_call,
            )
        else:
            self.root = bui.containerwidget(
                parent=parent,
                size=size,
                position=(self.root_x, self.root_y),
                background=False,
                on_outside_click_call=on_outside_click_call,
            )

        # capsule
        self.cap_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(height, height),
            color=self.color,
            opacity=0.0
        )
        self.cap_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(width - height, 0),
            size=(height, height),
            color=self.color,
            opacity=0.0
        )
        self.body_widget_bg = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=self.color,
            position=(height / 2, 0),
            size=(width - height, height),
            opacity=0.0
        )

        # text
        self.text_col = text_color if text_color is not None else (1, 1, 1)
        self.text_widget = bui.textwidget(
            parent=self.root,
            position=(0, 0),
            size=size,
            text=text,
            h_align='center',
            v_align='center',
            maxwidth=max(1.0, width - pad_x * 2),
            color=(*self.text_col, 0.0)
        )

        # click button
        if on_activate_call is not None:
            bui.buttonwidget(
                parent=self.root,
                position=(0, 0),
                size=size,
                texture=bui.gettexture('empty'),
                label='',
                enable_sound=False,
                on_activate_call=on_activate_call,
            )

        # finally
        self.life_timer = bui.AppTimer(
            0.01, lambda: (
                not self and self.delete()
            ), repeat=True
        )
        self.anim_finish = self.standby
        self.anim_in()

    def anim_in(self):
        self.anim_start = 0.0
        self.anim_end = 1.0
        self.anim_fire()

    def standby(self):
        self.anim_timer = bui.AppTimer(
            self.duration, self.dismiss
        )

    def anim_out(self):
        self.anim_start = 1.0
        self.anim_end = 0.0
        self.anim_fire()

    def anim_fire(self):
        self.anim_duration = 10
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self: return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_apply(self.anim_end)
            self.anim_finish()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        value = self.lerp(self.anim_start, self.anim_end, eased_t)
        self.anim_apply(value)

    def anim_apply(self, t):
        bui.imagewidget(self.cap_l, opacity=t)
        bui.imagewidget(self.cap_r, opacity=t)
        bui.imagewidget(self.body_widget_bg, opacity=t)
        bui.textwidget(self.text_widget, color=(*self.text_col, t))

    def dismiss(self):
        if self.transitioning_out:
            return
        self.transitioning_out = True
        self.anim_finish = self.delete
        self.anim_out()

    def delete(self):
        self.anim_timer = None
        self.life_timer = None
        self.root.delete()
        owned = getattr(self, '_owned_parent', None)
        if owned is not None and owned.exists():
            owned.delete()
        try:
            from ._notifications import _layout_toasts
            _layout_toasts()
        except Exception:
            pass

class SnackBar(Widget):
    """
    An alert that slides from the bottom of screen

    parent: The current container
    text: The text on the snack
    action_label: Action button label
    action_callback: Action button call
    duration: Wait before dismiss
    """
    def __init__(
        self,
        parent: bui.Widget,
        text: str,
        action_label: str | None = None,
        action_callback: 'Callable | None' = None,
        duration: float = 2,
        color: tuple[float, float, float] = (1,1,1)
    ):
        # math
        cent = parent.get_screen_space_center()
        virt = bui.get_virtual_screen_size()
        size = (
            virt[0],
            80
        )
        # hack
        that = (hack:=bui.textwidget(
            parent=parent,
            size=(0,0)
        )).get_screen_space_center()
        hack.delete()
        pize = (
            (cent[0]-that[0])*2,
            (cent[1]-that[1])*2
        )
        # export
        super().__init__()
        self.duration = duration
        self.parent = parent
        self.size = size
        self.color = color
        self.root_x, self.root_y = (
            -virt[0]/2 + pize[0]/2 - cent[0],
            -virt[1]/2 + pize[1]/2 - size[1]*2 - cent[1]
        )
        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            position=(
                self.root_x,
                self.root_y
            ),
            background=False
        )
        # bg
        self.background = bui.imagewidget(
            parent=self.root,
            size=(
                size[0]*1.4,
                size[1]*1.2
            ),
            position=(
                -size[0]*0.2,
                -size[1]*0.2
            ),
            texture=bui.gettexture('white'),
            color=self.color
        )
        # text
        bui.textwidget(
            parent=self.root,
            text=text,
            size=size,
            v_align='center',
            color=(0,0,0)
        )
        # action
        bui.buttonwidget(
            parent=self.root,
            button_type='square',
            texture=bui.gettexture('white'),
            color=(0,0,0),
            textcolor=(1,1,1),
            enable_sound=False,
            label=action_label,
            on_activate_call=action_callback,
            size=(
                130,
                size[1] * 0.6
            ),
            position=(
                size[0] - 130,
                size[1] * 0.2
            )
        )
        # finally
        self.life_timer = bui.AppTimer(
            0.01, lambda: (
                not self and self.delete()
            ), repeat=True
        )
        self.anim_finish = self.standby
        self.anim_in()

    def anim_in(self):
        self.anim_buff = 0
        self.anim_start = 0
        self.anim_end = self.size[1]*1.63
        self.anim_fire()

    def standby(self):
        self.anim_timer = bui.AppTimer(
            self.duration, self.dismiss
        )

    def anim_out(self):
        self.anim_start = self.anim_buff
        self.anim_end = 0
        self.anim_fire()

    def anim_fire(self):
        self.anim_duration = 30
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self: return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_buff = self.anim_end
            self.anim_finish()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.anim_buff = self.lerp(self.anim_start, self.anim_end, eased_t)

        bui.containerwidget(
            self.root,
            position=(
                self.root_x,
                self.root_y+self.anim_buff
            )
        )

    def dismiss(self):
        self.transitioning_out = True
        self.anim_finish = self.delete
        self.anim_out()

    def delete(self):
        self.anim_timer = None
        self.life_timer = None
        self.root.delete()

class Switch(Widget):
    """
    A toggle switch with a couple different visual styles

    parent: The current container
    size: Switch size
    position: Where it sits
    value: Starting on/off state
    style: Visual style
    color: Accent color when on
    on_value_change: Toggle callback
    """
    class Style:
        OUTLINE = 0
        MATERIAL = 1
        SPLIT = 2
        M3 = 3
        ICON = 4

        @staticmethod
        def name_of(value):
            for k, v in vars(Switch.Style).items():
                if v == value and not k.startswith('_'):
                    return k
            raise ValueError(f'{value} is not a valid Style')

    def __init__(
        self,
        parent: bui.Widget,
        size: tuple[float, float] = (80, 50),
        position: tuple[float, float] = (0, 0),
        value: bool = False,
        style: int = Style.OUTLINE,
        color: tuple[float, float, float] = (0, 0, 0),
        on_value_change: 'Callable[[bool], None] | None' = None
    ):
        super().__init__()
        self.parent = parent
        self.size = size
        self.value = value
        self.anim_t = 1.0 if value else 0.0
        self.style = style
        self.color = color
        self.on_value_change = on_value_change
        self.check_color: tuple[float, float, float] | None = None

        self.bleed = 0.5
        self.bg_bleed = 0.5

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )

        col = self.color if self.style != Switch.Style.SPLIT else (0.2, 0.2, 0.2)

        # borderl
        self.border_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(size[1], size[1]),
            color=col
        )
        # borderr
        self.border_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(size[0] - size[1], 0),
            size=(size[1], size[1]),
            color=col
        )
        # borderm
        self.border_m = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=col,
            position=(size[1] / 2, self.bleed),
            size=(size[0] - size[1], size[1] - self.bleed * 2.0)
        )

        # wear
        getattr(self, f'wear_{Switch.Style.name_of(self.style).lower()}')()

        # listener
        self.button = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=size,
            position=(0, 0),
            on_activate_call=self.toggle
        )

        self.anim_timer = None

    @staticmethod
    def lerp_col(a, b, t):
        return tuple(
            Widget.lerp(a[i], b[i], t) for i in range(3)
        )

    def toggle(self):
        bui.getsound('deek').play()
        self.value = not self.value
        self.anim_start = self.anim_t
        self.anim_end = 1.0 if self.value else 0.0
        self.anim_fire()
        if self.on_value_change:
            self.on_value_change(self.value)

    def set_color(self, color):
        self.color = color
        for wdg in (self.border_l, self.border_r, self.border_m):
            try:
                if wdg is not None and wdg.exists():
                    bui.imagewidget(edit=wdg, color=color)
            except Exception:
                pass
        if (self.style == Switch.Style.OUTLINE
                and hasattr(self, 'capsule_l')):
            self.track_on_col = tuple(
                max(0.0, min(1.0, c * 0.6)) for c in color)
            try:
                self.anim_apply()
            except Exception:
                pass

    def anim_fire(self):
        self.anim_duration = 20
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self: return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_t = self.anim_end
            self.anim_apply()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.anim_t = self.lerp(self.anim_start, self.anim_end, eased_t)
        self.anim_apply()

    def anim_apply(self):
        getattr(self, f'wiggle_{Switch.Style.name_of(self.style).lower()}')()

    def wear_outline(self):
        pize = self.size
        self.track_off_col = (0.15, 0.15, 0.15)
        self.track_on_col = (0.45, 0.45, 0.45)
        self.thumb_off_col = (1, 1, 1)
        self.thumb_on_col = (0.05, 0.05, 0.05)

        rim = pize[1] * 0.08
        chunk_h = pize[1] - rim * 2
        bar_w = pize[0] - pize[1]

        self.nub_size = pize[1] * 0.8
        self.nub_y = (pize[1] - self.nub_size) / 2
        gap = pize[1] * 0.1
        self.nub_lo = gap
        self.nub_hi = pize[0] - self.nub_size - gap

        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)

        # trackl
        self.capsule_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim, rim),
            size=(chunk_h, chunk_h),
            color=juice
        )
        # trackr
        self.capsule_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - pize[1] + rim, rim),
            size=(chunk_h, chunk_h),
            color=juice
        )
        # trackm
        self.capsule_bar = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=juice,
            position=(pize[1] / 2, rim + self.bg_bleed),
            size=(bar_w, chunk_h - self.bg_bleed * 2.0)
        )

        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)
        nub_x = self.lerp(self.nub_lo, self.nub_hi, self.anim_t)

        # thumb
        self.thumb = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(nub_x, self.nub_y),
            size=(self.nub_size, self.nub_size),
            color=blob
        )

    def wiggle_outline(self):
        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)
        nub_x = self.lerp(self.nub_lo, self.nub_hi, self.anim_t)

        bui.imagewidget(self.capsule_l, color=juice)
        bui.imagewidget(self.capsule_r, color=juice)
        bui.imagewidget(self.capsule_bar, color=juice)
        bui.imagewidget(
            self.thumb,
            position=(nub_x, self.nub_y),
            color=blob
        )

    def wear_material(self):
        pize = self.size
        self.track_off_col = (0.15, 0.15, 0.15)
        self.track_on_col = (0.45, 0.45, 0.45)
        self.thumb_off_col = (1, 1, 1)
        self.thumb_on_col = (0.05, 0.05, 0.05)

        rim = pize[1] * 0.08
        chunk_h = pize[1] - rim * 2
        bar_w = pize[0] - pize[1]

        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)

        # trackl
        self.capsule_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim, rim),
            size=(chunk_h, chunk_h),
            color=juice
        )
        # trackr
        self.capsule_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - pize[1] + rim, rim),
            size=(chunk_h, chunk_h),
            color=juice
        )
        # trackm
        self.capsule_bar = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=juice,
            position=(pize[1] / 2, rim + self.bg_bleed),
            size=(bar_w, chunk_h - self.bg_bleed * 2.0)
        )

        squirt_lo = 0.55
        squirt_hi = 0.82
        gap_lo = pize[1] * 0.12
        gap_hi = pize[1] * 0.08

        self.nub_lo_size = pize[1] * squirt_lo
        self.nub_hi_size = pize[1] * squirt_hi
        self.nub_lo_x = gap_lo
        self.nub_hi_x = pize[0] - self.nub_hi_size - gap_hi

        blob_size = self.lerp(self.nub_lo_size, self.nub_hi_size, self.anim_t)
        nub_x = self.lerp(self.nub_lo_x, self.nub_hi_x, self.anim_t)
        nub_y = (pize[1] - blob_size) / 2
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)

        # thumb
        self.thumb = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(nub_x, nub_y),
            size=(blob_size, blob_size),
            color=blob
        )

        # check
        res = 80
        pts = [(0.30, 0.50), (0.42, 0.38), (0.66, 0.62)]
        dot = blob_size * 0.06
        off_x = 0.05
        off_y = -0.05

        self.dots = []
        for i in range(res):
            t = i / (res - 1)
            seg = t * (len(pts) - 1)
            a = pts[int(seg)]
            b = pts[min(int(seg) + 1, len(pts) - 1)]
            f = seg - int(seg)
            px = self.lerp(a[0], b[0], f)
            py = self.lerp(a[1], b[1], f)

            dx = nub_x + (px + off_x) * blob_size - dot / 2
            dy = nub_y + (py + off_y) * blob_size - dot / 2

            dot_col = self.check_color if self.check_color else juice
            d = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('circle'),
                position=(dx, dy),
                size=(dot, dot),
                color=dot_col,
                opacity=self.anim_t
            )
            self.dots.append(d)

    def wiggle_material(self):
        pize = self.size
        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)
        blob_size = self.lerp(self.nub_lo_size, self.nub_hi_size, self.anim_t)
        nub_x = self.lerp(self.nub_lo_x, self.nub_hi_x, self.anim_t)
        nub_y = (pize[1] - blob_size) / 2

        bui.imagewidget(self.capsule_l, color=juice)
        bui.imagewidget(self.capsule_r, color=juice)
        bui.imagewidget(self.capsule_bar, color=juice)
        bui.imagewidget(
            self.thumb,
            position=(nub_x, nub_y),
            size=(blob_size, blob_size),
            color=blob
        )

        # check
        res = 80
        pts = [(0.30, 0.50), (0.42, 0.38), (0.66, 0.62)]
        dot = blob_size * 0.06
        off_x = 0.05
        off_y = -0.05

        for i in range(res):
            t = i / (res - 1)
            seg = t * (len(pts) - 1)
            a = pts[int(seg)]
            b = pts[min(int(seg) + 1, len(pts) - 1)]
            f = seg - int(seg)
            px = self.lerp(a[0], b[0], f)
            py = self.lerp(a[1], b[1], f)

            dx = nub_x + (px + off_x) * blob_size - dot / 2
            dy = nub_y + (py + off_y) * blob_size - dot / 2

            bui.imagewidget(
                self.dots[i],
                position=(dx, dy),
                size=(dot, dot),
                color=self.check_color if self.check_color else juice,
                opacity=self.anim_t
            )

    def wear_split(self):
        pize = self.size
        self.track_off_col = (0.15, 0.15, 0.15)
        self.track_on_col = (0.3, 0.3, 0.3)
        self.thumb_off_col = (1, 1, 1)
        self.thumb_on_col = (1, 1, 1)

        rim = pize[1] * 0.08
        chunk_h = pize[1] - rim * 2
        bar_w = pize[0] - pize[1]
        half = bar_w / 2

        # trackl
        self.capsule_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim, rim),
            size=(chunk_h, chunk_h),
            color=self.track_off_col
        )
        # trackr
        self.capsule_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - pize[1] + rim, rim),
            size=(chunk_h, chunk_h),
            color=self.track_on_col
        )
        # splitl
        self.split_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=self.track_off_col,
            position=(pize[1] / 2, rim + self.bg_bleed),
            size=(half, chunk_h - self.bg_bleed * 2.0)
        )
        # splitr
        self.split_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=self.track_on_col,
            position=(pize[1] / 2 + half, rim + self.bg_bleed),
            size=(half, chunk_h - self.bg_bleed * 2.0)
        )

        self.nub_size = pize[1] * 0.7
        gap = pize[1] * 0.12
        self.nub_lo_x = gap
        self.nub_hi_x = pize[0] - self.nub_size - gap
        self.nub_y = (pize[1] - self.nub_size) / 2

        nub_x = self.lerp(self.nub_lo_x, self.nub_hi_x, self.anim_t)
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)

        # thumb
        self.thumb = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(nub_x, self.nub_y),
            size=(self.nub_size, self.nub_size),
            color=blob
        )

    def wiggle_split(self):
        nub_x = self.lerp(self.nub_lo_x, self.nub_hi_x, self.anim_t)
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)

        bui.imagewidget(
            self.thumb,
            position=(nub_x, self.nub_y),
            color=blob
        )

    def wear_m3(self):
        pize = self.size
        self.track_off_col = (0.1, 0.1, 0.1)
        self.track_on_col = (0, 0, 0)
        self.thumb_off_col = (0.6, 0.6, 0.6)
        self.thumb_on_col = (1, 1, 1)

        squirt_lo = 0.55
        squirt_hi = 0.85
        gap_lo = pize[1] * 0.12
        gap_hi = pize[1] * 0.08

        self.nub_lo_size = pize[1] * squirt_lo
        self.nub_hi_size = pize[1] * squirt_hi
        self.nub_lo_x = gap_lo
        self.nub_hi_x = pize[0] - self.nub_hi_size - gap_hi

        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)
        blob_size = self.lerp(self.nub_lo_size, self.nub_hi_size, self.anim_t)
        nub_x = self.lerp(self.nub_lo_x, self.nub_hi_x, self.anim_t)
        nub_y = (pize[1] - blob_size) / 2
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)

        # filll
        self.track_fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(pize[1], pize[1]),
            color=juice,
            opacity=self.anim_t
        )
        # fillr
        self.track_fill_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - pize[1], 0),
            size=(pize[1], pize[1]),
            color=juice,
            opacity=self.anim_t
        )
        # fillm
        self.track_fill_bar = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=juice,
            position=(pize[1] / 2, self.bg_bleed),
            size=(pize[0] - pize[1], pize[1] - self.bg_bleed * 2.0),
            opacity=self.anim_t
        )

        # thumb
        self.thumb = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(nub_x, nub_y),
            size=(blob_size, blob_size),
            color=blob
        )

    def wiggle_m3(self):
        pize = self.size
        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)
        blob_size = self.lerp(self.nub_lo_size, self.nub_hi_size, self.anim_t)
        nub_x = self.lerp(self.nub_lo_x, self.nub_hi_x, self.anim_t)
        nub_y = (pize[1] - blob_size) / 2
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)

        bui.imagewidget(self.track_fill, color=juice, opacity=self.anim_t)
        bui.imagewidget(self.track_fill_r, color=juice, opacity=self.anim_t)
        bui.imagewidget(self.track_fill_bar, color=juice, opacity=self.anim_t)
        bui.imagewidget(
            self.thumb,
            position=(nub_x, nub_y),
            size=(blob_size, blob_size),
            color=blob
        )

    def wear_icon(self):
        pize = self.size
        self.track_off_col = (0.15, 0.15, 0.15)
        self.track_on_col = (0.45, 0.45, 0.45)
        self.thumb_off_col = (1, 1, 1)
        self.thumb_on_col = (0.05, 0.05, 0.05)

        rim = pize[1] * 0.08
        chunk_h = pize[1] - rim * 2
        bar_w = pize[0] - pize[1]

        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)

        # trackl
        self.capsule_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim, rim),
            size=(chunk_h, chunk_h),
            color=juice
        )
        # trackr
        self.capsule_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - pize[1] + rim, rim),
            size=(chunk_h, chunk_h),
            color=juice
        )
        # trackm
        self.capsule_bar = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=juice,
            position=(pize[1] / 2, rim + self.bg_bleed),
            size=(bar_w, chunk_h - self.bg_bleed * 2.0)
        )

        self.nub_size = pize[1] * 0.75
        gap = (pize[1] - self.nub_size) / 2
        self.nub_lo = gap
        self.nub_hi = pize[0] - self.nub_size - gap

        nub_x = self.lerp(self.nub_lo, self.nub_hi, self.anim_t)
        nub_y = gap
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)

        # thumb
        self.thumb = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(nub_x, nub_y),
            size=(self.nub_size, self.nub_size),
            color=blob
        )

        dot = self.nub_size * 0.3
        dot_x = nub_x + (self.nub_size - dot) / 2
        dot_y = nub_y + (self.nub_size - dot) / 2

        # icondot
        self.icon_dot = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(dot_x, dot_y),
            size=(dot, dot),
            color=juice
        )

    def wiggle_icon(self):
        pize = self.size
        juice = self.lerp_col(self.track_off_col, self.track_on_col, self.anim_t)
        blob = self.lerp_col(self.thumb_off_col, self.thumb_on_col, self.anim_t)
        nub_x = self.lerp(self.nub_lo, self.nub_hi, self.anim_t)
        nub_y = (pize[1] - self.nub_size) / 2

        bui.imagewidget(self.capsule_l, color=juice)
        bui.imagewidget(self.capsule_r, color=juice)
        bui.imagewidget(self.capsule_bar, color=juice)
        bui.imagewidget(
            self.thumb,
            position=(nub_x, nub_y),
            color=blob
        )

        dot = self.nub_size * 0.3
        dot_x = nub_x + (self.nub_size - dot) / 2
        dot_y = nub_y + (self.nub_size - dot) / 2

        bui.imagewidget(
            self.icon_dot,
            position=(dot_x, dot_y),
            size=(dot, dot),
            color=juice
        )

class SeekBar(Widget):
    """
    A bar you can tap/drag to jump to a position

    parent: The current container
    size: Bar size
    position: Where it sits
    value: Starting thumb value
    segments: Number of click sensors
    on_seek: Seek callback
    """
    def __init__(
        self,
        parent: bui.Widget,
        size: tuple[float, float] = (400,20),
        position: tuple[float, float] = (0,0),
        value: float = 0.0,
        segments: int = 40,
        color: tuple[float, float, float] = (1,1,1),
        on_seek: 'Callable[[float], None] | None' = None,
        thumb_color: tuple[float, float, float] = (0,0,0)
    ):
        # export
        super().__init__()
        self.parent = parent
        self.size = size
        self.value = value
        self.color = color
        self.on_seek = on_seek
        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )
        # border
        pize = self.size
        border_col = (0.05,0.05,0.05)
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0,0),
            size=(pize[1],pize[1]),
            color=border_col
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0]-pize[1],0),
            size=(pize[1],pize[1]),
            color=border_col
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=border_col,
            position=(pize[1]/2,0),
            size=(pize[0]-pize[1],pize[1])
        )
        # empty
        rim = pize[1] * 0.12
        chunk = (pize[0]-rim*2, pize[1]-rim*2)
        chunk_y = rim
        empty_col = (0.55,0.55,0.55)
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim,chunk_y),
            size=(chunk[1],chunk[1]),
            color=empty_col
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim+chunk[0]-chunk[1],chunk_y),
            size=(chunk[1],chunk[1]),
            color=empty_col
        )
        self.track = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=empty_col,
            position=(rim+chunk[1]/2,chunk_y),
            size=(chunk[0]-chunk[1],chunk[1])
        )
        # fill
        self.rim = rim
        self.chunk = chunk
        self.chunk_y = chunk_y
        self.cap_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim,chunk_y),
            size=(chunk[1],chunk[1]),
            color=self.color
        )
        self.fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=self.color,
            position=(rim+chunk[1]/2,chunk_y),
            size=(max(0.0,chunk[0]*self.value-chunk[1]/2),chunk[1])
        )
        # thumb
        self.thumb_size = pize[1] * 1.5
        self.thumb = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=self.thumb_pos(self.value),
            size=(self.thumb_size,self.thumb_size),
            color=thumb_color
        )
        # sensors
        self.blip_count = segments
        self.blip_w = size[0] / segments
        self.blips = []
        for i in range(segments):
            blip = bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('empty'),
                enable_sound=False,
                label='',
                size=(self.blip_w, size[1]),
                position=(i*self.blip_w, 0),
                on_activate_call=bui.CallPartial(self.seek, i)
            )
            self.blips.append(blip)

    def thumb_pos(self, value):
        pize = self.size
        cx = pize[1]/2 + (pize[0]-pize[1])*value
        cy = pize[1]/2
        return (
            cx - self.thumb_size/2,
            cy - self.thumb_size/2
        )

    def seek(self, blip_indx):
        bui.getsound('deek').play()
        t = (blip_indx + 0.5) / self.blip_count
        self.animate_to(t)
        if self.on_seek:
            self.on_seek(t)

    def set_value(self, value):
        self.value = value
        chunk = self.chunk
        bui.imagewidget(
            self.fill,
            size=(max(0.0,chunk[0]*value-chunk[1]/2), chunk[1])
        )
        bui.imagewidget(
            self.thumb,
            position=self.thumb_pos(value)
        )

    def animate_to(self, target, duration=12):
        # lerp
        self.anim_val_start = self.value
        self.anim_val_target = target
        self.anim_val_indx = 0
        self.anim_val_duration = max(1, duration)
        self.anim_val_timer = bui.AppTimer(
            1 / 60, self.anim_val_step, repeat=True
        )

    def anim_val_step(self):
        if not self: return
        self.anim_val_indx += 1
        if self.anim_val_indx > self.anim_val_duration:
            self.anim_val_timer = None
            self.set_value(self.anim_val_target)
            return

        t = self.anim_val_indx / self.anim_val_duration
        eased_t = self.ease_out(t)
        value = self.lerp(self.anim_val_start, self.anim_val_target, eased_t)
        self.set_value(value)

class ProgressBar(Widget):
    """
    A pill-shaped bar that shows progress, no touch input

    parent: The current container
    size: Bar size
    position: Where it sits
    value: Fill amount
    indeterminate: Loop instead of fill
    """
    def __init__(
        self,
        parent: bui.Widget,
        size: tuple[float, float] = (400,20),
        position: tuple[float, float] = (0,0),
        value: float = 0.0,
        indeterminate: bool = False,
        color: tuple[float, float, float] = (1,1,1)
    ):
        # export
        super().__init__()
        self.parent = parent
        self.size = size
        self.value = value
        self.indeterminate = indeterminate
        self.color = color
        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )
        # border
        pize = self.size
        border_col = (0.05,0.05,0.05)
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0,0),
            size=(pize[1],pize[1]),
            color=border_col
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0]-pize[1],0),
            size=(pize[1],pize[1]),
            color=border_col
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=border_col,
            position=(pize[1]/2,0),
            size=(pize[0]-pize[1],pize[1])
        )
        # empty
        rim = pize[1] * 0.12
        chunk = (pize[0]-rim*2, pize[1]-rim*2)
        chunk_y = rim
        empty_col = (0.55,0.55,0.55)
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim,chunk_y),
            size=(chunk[1],chunk[1]),
            color=empty_col
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim+chunk[0]-chunk[1],chunk_y),
            size=(chunk[1],chunk[1]),
            color=empty_col
        )
        self.track = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=empty_col,
            position=(rim+chunk[1]/2,chunk_y),
            size=(chunk[0]-chunk[1],chunk[1])
        )
        # fill
        self.rim = rim
        self.chunk = chunk
        self.chunk_y = chunk_y
        self.cap_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(rim,chunk_y),
            size=(chunk[1],chunk[1]),
            color=self.color,
            opacity=0.0 if self.indeterminate else 1.0
        )
        chunk_t = 0.0 if self.indeterminate else self.value
        self.fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=self.color,
            position=(rim+chunk[1]/2,chunk_y),
            size=(max(0.0,chunk[0]*chunk_t-chunk[1]/2),chunk[1])
        )
        # chunk
        self.wave_l = None
        self.wave_r = None
        self.wave_h = None
        if self.indeterminate:
            self.wave_l = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('circle'),
                position=(rim,chunk_y),
                size=(chunk[1],chunk[1]),
                color=self.color,
                opacity=1.0
            )
            self.wave_r = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('circle'),
                position=(rim+chunk[0]-chunk[1],chunk_y),
                size=(chunk[1],chunk[1]),
                color=self.color,
                opacity=0.0
            )
            self.wave_h = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('circle'),
                position=(rim,chunk_y),
                size=(chunk[1],chunk[1]),
                color=self.color,
                opacity=0.0
            )
        # finally
        self.anim_timer = None
        if self.indeterminate:
            self.anim_indx = 0
            self.anim_timer = bui.AppTimer(
                1 / 60, self.anim_step, repeat=True
            )

    def set_value(self, value):
        self.value = value
        chunk = self.chunk
        bui.imagewidget(
            self.fill,
            size=(max(0.0,chunk[0]*value-chunk[1]/2), chunk[1])
        )

    def animate_to(self, target, duration=12):
        # lerp
        if self.indeterminate:
            return
        self.anim_val_start = self.value
        self.anim_val_target = target
        self.anim_val_indx = 0
        self.anim_val_duration = max(1, duration)
        self.anim_val_timer = bui.AppTimer(
            1 / 60, self.anim_val_step, repeat=True
        )

    def anim_val_step(self):
        if not self: return
        self.anim_val_indx += 1
        if self.anim_val_indx > self.anim_val_duration:
            self.anim_val_timer = None
            self.set_value(self.anim_val_target)
            return

        t = self.anim_val_indx / self.anim_val_duration
        eased_t = self.ease_out(t)
        value = self.lerp(self.anim_val_start, self.anim_val_target, eased_t)
        self.set_value(value)

    def anim_step(self):
        if not self: return
        rim = self.rim
        chunk = self.chunk
        chunk_y = self.chunk_y
        # radius
        radius = chunk[1] / 2

        self.anim_indx += 1
        loop = 100
        t = (self.anim_indx % loop) / loop

        # wave
        head_t = self.ease_out(min(1.0, t*1.6))
        tail_t = self.ease_out(max(0.0, (t-0.35)*1.55))

        head = self.lerp(0.0, 1.0, head_t)
        tail = self.lerp(0.0, 1.0, tail_t)
        head = max(head, tail)

        # span
        span = chunk[0] - radius*2
        head_px = rim + radius + span*head
        tail_px = rim + radius + span*tail
        w = max(0.0, head_px-tail_px)
        # clamp
        w_drawn = w if w > chunk[1] else 0.0

        bui.imagewidget(
            self.fill,
            position=(tail_px,chunk_y),
            size=(w_drawn,chunk[1])
        )
        # leftcap
        fade_span_l = 0.05
        alpha_l = 1.0 if tail <= 0.0 else max(0.0, 1.0 - tail/fade_span_l)
        bui.imagewidget(
            self.wave_l,
            opacity=alpha_l
        )
        # rightcap
        right_wall = rim + chunk[0] - radius
        cap_x = min(tail_px, right_wall) - radius
        # fade
        hold_start = 0.625
        hold_end = 1.0
        hold_mid = hold_start + (hold_end - hold_start) / 2 + 0.072
        fade_span = 0.08
        fade_t = 1.0
        if t >= hold_mid - fade_span:
            fade_t = max(0.0, (hold_mid - t) / fade_span)
        # headpos
        left_wall = rim + radius
        cap_h_x = max(head_px, left_wall) - radius
        # tailcap
        merge_t = self.ease_out(max(0.0, min(1.0, 1.0 - fade_t)))
        cap_x_merged = self.lerp(cap_x, cap_h_x, merge_t)
        alpha = (1.0 - merge_t) if w > 0.0 else 0.0
        bui.imagewidget(
            self.wave_r,
            position=(cap_x_merged, chunk_y),
            opacity=alpha
        )
        # headcap
        alpha_h = fade_t if w > 0.0 else 0.0
        bui.imagewidget(
            self.wave_h,
            position=(cap_h_x, chunk_y),
            opacity=alpha_h
        )

class Checkbox(Widget):
    """
    A checkbox with a couple different fill animations

    parent: The current container
    size: Box size
    position: Where it sits
    value: Starting checked state
    style: Fill style
    color: Fill color when checked
    on_value_change: Toggle callback
    """
    class Style:
        SQUARE = 0
        RADIAL = 1
        SWEEP_H = 2
        SWEEP_V = 3
        STAIRS = 4
        BLINDS = 5
        PINWHEEL = 6
        PULSE = 7
        COMET = 8

        @staticmethod
        def name_of(value):
            for k, v in vars(Checkbox.Style).items():
                if v == value and not k.startswith('_'):
                    return k
            raise ValueError(f'{value} is not a valid Style')

    def __init__(
        self,
        parent: bui.Widget,
        size: tuple[float, float] = (40,40),
        position: tuple[float, float] = (0,0),
        value: bool = False,
        style: int = Style.SQUARE,
        color: tuple[float, float, float] = (0,0,0),
        on_value_change: 'Callable[[bool], None] | None' = None
    ):
        # export
        super().__init__()
        self.parent = parent
        self.size = size
        self.value = value
        self.anim_t = 1.0 if value else 0.0
        self.style = style
        self.color = color
        self.on_value_change = on_value_change
        # against
        self.against = tuple(1.0 - c for c in color)
        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )
        self.thick = size[0] * 0.09
        self.outer = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=size,
            position=(0,0),
            color=(0,0,0)
        )
        # empty
        self.inner_size = (size[0]-self.thick*2, size[1]-self.thick*2)
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=self.inner_size,
            position=(self.thick, self.thick),
            color=self.against
        )
        # fill
        getattr(self, f'wear_{Checkbox.Style.name_of(self.style).lower()}')()
        # check
        self.has_check = self.style in (
            Checkbox.Style.SWEEP_H, Checkbox.Style.SWEEP_V
        )
        self.dots = []
        if self.has_check:
            res = 40
            self.pts = [(0.22,0.55),(0.42,0.30),(0.80,0.68)]
            self.dot = size[0] * 0.09
            for i in range(res):
                t = i / (res-1)
                seg = t * (len(self.pts)-1)
                a = self.pts[int(seg)]
                b = self.pts[min(int(seg)+1, len(self.pts)-1)]
                f = seg - int(seg)
                px = self.lerp(a[0], b[0], f)
                py = self.lerp(a[1], b[1], f)
                dx = px * size[0] - self.dot/2
                dy = py * size[1] - self.dot/2
                d = bui.imagewidget(
                    parent=self.root,
                    texture=bui.gettexture('circle'),
                    position=(dx, dy),
                    size=(self.dot, self.dot),
                    color=self.against,
                    opacity=self.anim_t
                )
                self.dots.append(d)
        # listener
        self.button = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=size,
            position=(0,0),
            on_activate_call=self.toggle
        )
        # finally
        self.anim_timer = None

    @staticmethod
    def lerp_col(a, b, t):
        return tuple(
            Widget.lerp(a[i], b[i], t) for i in range(3)
        )

    def toggle(self):
        bui.getsound('deek').play()
        self.value = not self.value
        self.anim_start = self.anim_t
        self.anim_end = 1.0 if self.value else 0.0
        self.anim_fire()
        if self.on_value_change:
            self.on_value_change(self.value)

    def anim_fire(self):
        base = 6 if self.value else 10
        slow_mults = {
            Checkbox.Style.PINWHEEL: 2.5,
            Checkbox.Style.COMET: 2.5,
        }
        mult = slow_mults.get(self.style, 1)
        self.anim_duration = int(base * mult)
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self: return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_t = self.anim_end
            self.anim_apply()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.anim_t = self.lerp(self.anim_start, self.anim_end, eased_t)
        self.anim_apply()

    def anim_apply(self):
        getattr(self, f'wiggle_{Checkbox.Style.name_of(self.style).lower()}')()
        if self.has_check:
            for d in self.dots:
                bui.imagewidget(d, opacity=self.anim_t)

    # square
    def wear_square(self):
        size = self.size
        d = self.lerp(0.0, self.inner_size[0] * 0.6, self.anim_t)
        self.fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(d, d),
            position=(
                size[0]/2 - d/2,
                size[1]/2 - d/2
            ),
            color=self.color
        )

    def wiggle_square(self):
        size = self.size
        d = self.lerp(0.0, self.inner_size[0] * 0.6, self.anim_t)
        bui.imagewidget(
            self.fill,
            size=(d, d),
            position=(
                size[0]/2 - d/2,
                size[1]/2 - d/2
            )
        )

    # stairs
    def wear_stairs(self):
        n = 4
        p = self.anim_t if self.value else 1.0 - self.anim_t
        step_w = self.inner_size[0] / n
        step_h = self.inner_size[1] / n
        self.stairs = []
        for i in range(n):
            lo = i / n
            hi = (i + 1) / n
            local_t = min(1.0, max(0.0, (p - lo) / (hi - lo)))
            if not self.value:
                local_t = 1.0 - local_t
            h = step_h * (i + 1) * local_t
            widget = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                size=(step_w, h),
                position=(
                    self.thick + step_w * i,
                    self.thick
                ),
                color=self.color
            )
            self.stairs.append(widget)

    def wiggle_stairs(self):
        n = 4
        p = self.anim_t if self.value else 1.0 - self.anim_t
        step_w = self.inner_size[0] / n
        step_h = self.inner_size[1] / n
        for i, widget in enumerate(self.stairs):
            lo = i / n
            hi = (i + 1) / n
            local_t = min(1.0, max(0.0, (p - lo) / (hi - lo)))
            if not self.value:
                local_t = 1.0 - local_t
            h = step_h * (i + 1) * local_t
            bui.imagewidget(
                widget,
                size=(step_w, h),
                position=(
                    self.thick + step_w * i,
                    self.thick
                )
            )

    # blinds
    def wear_blinds(self):
        n = 3
        p = self.anim_t if self.value else 1.0 - self.anim_t
        slat_h = self.inner_size[1] / n
        self.blinds = []
        for i in range(n):
            lo = i * 0.2
            hi = lo + 0.6
            local_t = min(1.0, max(0.0, (p - lo) / (hi - lo)))
            if not self.value:
                local_t = 1.0 - local_t
            w = self.inner_size[0] * local_t
            widget = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                size=(w, slat_h * 0.8),
                position=(
                    self.thick,
                    self.thick + slat_h * i + slat_h * 0.1
                ),
                color=self.color
            )
            self.blinds.append(widget)

    def wiggle_blinds(self):
        n = 3
        p = self.anim_t if self.value else 1.0 - self.anim_t
        slat_h = self.inner_size[1] / n
        for i, widget in enumerate(self.blinds):
            lo = i * 0.2
            hi = lo + 0.6
            local_t = min(1.0, max(0.0, (p - lo) / (hi - lo)))
            if not self.value:
                local_t = 1.0 - local_t
            w = self.inner_size[0] * local_t
            bui.imagewidget(
                widget,
                size=(w, slat_h * 0.8),
                position=(
                    self.thick,
                    self.thick + slat_h * i + slat_h * 0.1
                )
            )

    # radial
    def wear_radial(self):
        size = self.size
        d = self.lerp(0.0, self.inner_size[0], self.anim_t)
        self.fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            size=(d, d),
            position=(
                size[0]/2 - d/2,
                size[1]/2 - d/2
            ),
            color=self.color
        )

    def wiggle_radial(self):
        size = self.size
        d = self.lerp(0.0, self.inner_size[0], self.anim_t)
        bui.imagewidget(
            self.fill,
            size=(d, d),
            position=(
                size[0]/2 - d/2,
                size[1]/2 - d/2
            )
        )

    # sweep_h
    def wear_sweep_h(self):
        w = self.lerp(0.0, self.inner_size[0], self.anim_t)
        if self.value:
            x = self.thick
        else:
            x = self.thick + self.inner_size[0] - w
        self.fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(w, self.inner_size[1]),
            position=(x, self.thick),
            color=self.color
        )

    def wiggle_sweep_h(self):
        w = self.lerp(0.0, self.inner_size[0], self.anim_t)
        if self.value:
            x = self.thick
        else:
            x = self.thick + self.inner_size[0] - w
        bui.imagewidget(self.fill, size=(w, self.inner_size[1]), position=(x, self.thick))

    # sweep_v
    def wear_sweep_v(self):
        h = self.lerp(0.0, self.inner_size[1], self.anim_t)
        if self.value:
            y = self.thick + self.inner_size[1] - h
        else:
            y = self.thick
        self.fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(self.inner_size[0], h),
            position=(self.thick, y),
            color=self.color
        )

    def wiggle_sweep_v(self):
        h = self.lerp(0.0, self.inner_size[1], self.anim_t)
        if self.value:
            y = self.thick + self.inner_size[1] - h
        else:
            y = self.thick
        bui.imagewidget(self.fill, size=(self.inner_size[0], h), position=(self.thick, y))

    # pinwheel
    def wear_pinwheel(self):
        qw = self.inner_size[0] / 2
        qh = self.inner_size[1] / 2
        p = self.anim_t if self.value else 1.0 - self.anim_t
        self.quads = []
        origins = [
            (self.thick, self.thick + qh),
            (self.thick + qw, self.thick + qh),
            (self.thick + qw, self.thick),
            (self.thick, self.thick),
        ]
        for i, origin in enumerate(origins):
            lo = i / 4
            hi = lo + 0.4
            local_t = min(1.0, max(0.0, (p - lo) / (hi - lo)))
            if not self.value:
                local_t = 1.0 - local_t
            d = min(qw, qh) * local_t
            cx = origin[0] + qw/2
            cy = origin[1] + qh/2
            widget = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                size=(d, d),
                position=(cx - d/2, cy - d/2),
                color=self.color
            )
            self.quads.append(widget)

    def wiggle_pinwheel(self):
        qw = self.inner_size[0] / 2
        qh = self.inner_size[1] / 2
        p = self.anim_t if self.value else 1.0 - self.anim_t
        origins = [
            (self.thick, self.thick + qh),
            (self.thick + qw, self.thick + qh),
            (self.thick + qw, self.thick),
            (self.thick, self.thick),
        ]
        for i, (widget, origin) in enumerate(zip(self.quads, origins)):
            lo = i / 4
            hi = lo + 0.4
            local_t = min(1.0, max(0.0, (p - lo) / (hi - lo)))
            if not self.value:
                local_t = 1.0 - local_t
            d = min(qw, qh) * local_t
            cx = origin[0] + qw/2
            cy = origin[1] + qh/2
            bui.imagewidget(
                widget,
                size=(d, d),
                position=(cx - d/2, cy - d/2)
            )

    # pulse
    def wear_pulse(self):
        size = self.size
        p = self.anim_t
        cx, cy = size[0]/2, size[1]/2
        core_d = self.inner_size[0] * p
        self.pulse_core = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            size=(core_d, core_d),
            position=(cx - core_d/2, cy - core_d/2),
            color=self.color
        )
        glow_d = self.inner_size[0] * min(1.0, p * 1.25)
        glow_o = 0.35 * (1.0 - p) if 0.0 < p < 1.0 else 0.0
        self.pulse_glow = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            size=(glow_d, glow_d),
            position=(cx - glow_d/2, cy - glow_d/2),
            color=self.color,
            opacity=glow_o
        )

    def wiggle_pulse(self):
        size = self.size
        p = self.anim_t
        cx, cy = size[0]/2, size[1]/2
        core_d = self.inner_size[0] * p
        bui.imagewidget(
            self.pulse_core,
            size=(core_d, core_d),
            position=(cx - core_d/2, cy - core_d/2)
        )
        glow_d = self.inner_size[0] * min(1.0, p * 1.25)
        glow_o = 0.35 * (1.0 - p) if 0.0 < p < 1.0 else 0.0
        bui.imagewidget(
            self.pulse_glow,
            size=(glow_d, glow_d),
            position=(cx - glow_d/2, cy - glow_d/2),
            opacity=glow_o
        )

    # comet
    def wear_comet(self):
        size = self.size
        p = self.anim_t
        cx, cy = size[0]/2, size[1]/2
        d = self.inner_size[0] * p
        self.comet_fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            size=(d, d),
            position=(cx - d/2, cy - d/2),
            color=self.color,
            opacity=0.55
        )
        margin = self.inner_size[0] * 0.12
        corners = [
            (self.thick + margin, self.thick + margin),
            (self.thick + self.inner_size[0] - margin, self.thick + margin),
            (self.thick + self.inner_size[0] - margin, self.thick + self.inner_size[1] - margin),
            (self.thick + margin, self.thick + self.inner_size[1] - margin),
            (self.thick + margin, self.thick + margin),
        ]
        head_d = size[0] * 0.16
        self.comet_dots = []
        tails = 5
        for i in range(tails):
            spacing = 0.09
            tp = p - i * spacing
            tp = min(1.0, max(0.0, tp))
            leg = tp * 4
            leg_i = min(3, int(leg))
            leg_t = leg - leg_i
            a = corners[leg_i]
            b = corners[leg_i + 1]
            dd = head_d * (1.0 - i / tails * 0.6)
            dx = self.lerp(a[0], b[0], leg_t) - dd/2
            dy = self.lerp(a[1], b[1], leg_t) - dd/2
            visible = 0.0 < p < 1.0 and tp > 0.0
            widget = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('circle'),
                size=(dd, dd),
                position=(dx, dy),
                color=self.color,
                opacity=(1.0 - i / tails * 0.8) if visible else 0.0
            )
            self.comet_dots.append(widget)

    def wiggle_comet(self):
        size = self.size
        p = self.anim_t
        cx, cy = size[0]/2, size[1]/2
        d = self.inner_size[0] * p
        bui.imagewidget(self.comet_fill, size=(d, d), position=(cx - d/2, cy - d/2))
        margin = self.inner_size[0] * 0.12
        corners = [
            (self.thick + margin, self.thick + margin),
            (self.thick + self.inner_size[0] - margin, self.thick + margin),
            (self.thick + self.inner_size[0] - margin, self.thick + self.inner_size[1] - margin),
            (self.thick + margin, self.thick + self.inner_size[1] - margin),
            (self.thick + margin, self.thick + margin),
        ]
        head_d = size[0] * 0.16
        tails = 5
        for i, widget in enumerate(self.comet_dots):
            spacing = 0.09
            tp = p - i * spacing
            tp = min(1.0, max(0.0, tp))
            leg = tp * 4
            leg_i = min(3, int(leg))
            leg_t = leg - leg_i
            a = corners[leg_i]
            b = corners[leg_i + 1]
            dd = head_d * (1.0 - i / tails * 0.6)
            dx = self.lerp(a[0], b[0], leg_t) - dd/2
            dy = self.lerp(a[1], b[1], leg_t) - dd/2
            visible = 0.0 < p < 1.0 and tp > 0.0
            bui.imagewidget(
                widget,
                size=(dd, dd),
                position=(dx, dy),
                opacity=(1.0 - i / tails * 0.8) if visible else 0.0
            )

class Dialog(Widget):
    """
    A modal dialog.

    parent: The current container
    title: Title bar text
    text: Body message
    action_label: Confirm button label
    action_callback: Confirm button call
    cancel_label: Cancel button label
    cancel_callback: Cancel button call
    color: Body color
    """

    # scale
    BG_SCALE_MIN = 0.85
    BG_SCALE_MAX = 1.0

    def __init__(
        self,
        parent: bui.Widget | None = None,
        title: str = 'Dialog',
        text: str = '',
        action_label: str = 'OK',
        action_callback: 'Callable | None' = None,
        cancel_label: str | None = 'Cancel',
        cancel_callback: 'Callable | None' = None,
        color: tuple[float, float, float] = (0.94, 0.94, 0.94)
    ):
        # layout
        pize = (420, 240)
        margin = 16
        titlebar_h = 36
        btn_size = (100, 32)
        btn_gap = 16
        icon_size = titlebar_h * 0.7

        # export
        super().__init__()
        self.parent = parent or bui.get_special_widget('overlay_stack')
        self.size = pize
        self.color = color

        # root
        self.root = bui.containerwidget(
            parent=self.parent,
            transition='none',
            size=pize,
            background=False
        )

        # body
        self.bg_pize = pize
        self.bg_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=pize,
            position=(0, 0),
            color=self.color,
            opacity=0.0
        )

        # border
        self.border_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(pize[0] + 2, pize[1] + 2),
            position=(-1, -1),
            color=(0.6, 0.6, 0.6),
            opacity=0.0
        )
        self.border_fill_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=pize,
            position=(0, 0),
            color=self.color,
            opacity=0.0
        )

        # titlebar
        titlebar_y = pize[1] - titlebar_h
        self.titlebar_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(pize[0], titlebar_h),
            position=(0, titlebar_y),
            color=(0.88, 0.88, 0.88),
            opacity=0.0
        )

        # icon
        icon_head_x = margin * 0.5
        icon_head_y = titlebar_y + (titlebar_h - icon_size) / 2
        self.icon_head_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(icon_size, icon_size),
            position=(icon_head_x, icon_head_y),
            color=(0.5, 0.5, 0.5),
            opacity=0.0
        )
        eye_size = icon_size * 0.16
        eye_y = icon_head_y + icon_size * 0.58
        eye_l_x = icon_head_x + icon_size * 0.22
        eye_r_x = icon_head_x + icon_size * 0.62
        self.icon_eye_l_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(eye_size, eye_size),
            position=(eye_l_x, eye_y),
            color=self.color,
            opacity=0.0
        )
        self.icon_eye_r_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(eye_size, eye_size),
            position=(eye_r_x, eye_y),
            color=self.color,
            opacity=0.0
        )
        mouth_w = icon_size * 0.55
        mouth_h = icon_size * 0.09
        mouth_x = icon_head_x + (icon_size - mouth_w) / 2
        mouth_y = icon_head_y + icon_size * 0.2
        self.icon_mouth_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(mouth_w, mouth_h),
            position=(mouth_x, mouth_y),
            color=self.color,
            opacity=0.0
        )

        # titlebar
        title_x = icon_head_x * 2 + icon_size - margin
        title_w = pize[0] - title_x - margin - titlebar_h
        self.title_col = (0.1, 0.1, 0.1)
        self.title_widget = bui.textwidget(
            parent=self.root,
            position=(title_x, titlebar_y),
            size=(title_w, titlebar_h),
            text=title,
            v_align='center',
            maxwidth=title_w - 8,
            scale=0.85,
            color=(*self.title_col, 0.0)
        )

        # close
        close_size = titlebar_h * 0.9
        close_inset = (titlebar_h - close_size) / 2
        self.close_textcol = (0.1, 0.1, 0.1)
        self.close_btn = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=(0.88, 0.88, 0.88),
            textcolor=(*self.close_textcol, 0.0),
            enable_sound=False,
            size=(close_size, close_size),
            position=(pize[0] - close_size - close_inset, titlebar_y + close_inset),
            label=special_char(
                bui.SpecialChar.CLOSE
            ),
            on_activate_call=self.dismiss,
            opacity=0.0
        )

        # body
        body_top = titlebar_y
        body_bottom = btn_size[1] + margin*2
        self.body_col = (0.15, 0.15, 0.15)
        self.body_widget = bui.textwidget(
            parent=self.root,
            position=(margin, body_bottom),
            size=(pize[0] - margin*2, body_top - body_bottom),
            text=text,
            h_align='left',
            v_align='center',
            maxwidth=pize[0] - margin*2,
            color=(*self.body_col, 0.0)
        )

        # buttons
        btn_y = margin
        rip = pize[0] - margin

        self.cancel_btn = None
        if cancel_label:
            cancel_x = rip - btn_size[0]
            self.cancel_textcol = (1, 1, 1)
            self.cancel_btn = bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                color=(0.45, 0.45, 0.45),
                textcolor=(*self.cancel_textcol, 0.0),
                enable_sound=False,
                size=btn_size,
                position=(cancel_x, btn_y),
                label=cancel_label,
                on_activate_call=bui.CallPartial(
                    self.press, cancel_callback
                ),
                opacity=0.0
            )
            action_x = cancel_x - btn_gap - btn_size[0]
        else:
            action_x = rip - btn_size[0]

        self.action_textcol = (1, 1, 1)
        self.action_btn = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=(0.0, 0.0, 0.0),
            textcolor=(*self.action_textcol, 0.0),
            enable_sound=False,
            size=btn_size,
            position=(action_x, btn_y),
            label=action_label,
            on_activate_call=bui.CallPartial(
                self.press, action_callback
            ),
            opacity=0.0
        )

        # finally
        self.life_timer = bui.AppTimer(
            0.01, lambda: (
                not self and self.delete()
            ), repeat=True
        )
        self.anim_timer = None
        self.anim_in()

    def anim_in(self):
        # background
        self.anim_start = self.BG_SCALE_MIN
        self.anim_end = self.BG_SCALE_MAX
        self.anim_apply(self.anim_start)
        self.anim_fire()

    def anim_out(self):
        self.anim_start = self.BG_SCALE_MAX
        self.anim_end = self.BG_SCALE_MIN
        self.anim_fire()

    def anim_fire(self):
        self.anim_duration = 10
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self.root.exists():
            self.anim_timer = None
            return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_apply(self.anim_end)
            if self.transitioning_out:
                self.delete()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        value = self.lerp(self.anim_start, self.anim_end, eased_t)
        self.anim_apply(value)

    def anim_apply(self, t):
        # background
        scale_span = self.BG_SCALE_MAX - self.BG_SCALE_MIN
        fade_t = (t - self.BG_SCALE_MIN) / scale_span if scale_span else 1.0
        fade_t = max(0.0, min(1.0, fade_t))

        bg_w = self.bg_pize[0] * t
        bg_h = self.bg_pize[1] * t
        extra_x = self.bg_pize[0] - bg_w
        extra_y = self.bg_pize[1] - bg_h
        bui.imagewidget(
            self.bg_widget,
            size=(bg_w, bg_h),
            position=(extra_x/2, extra_y/2),
            opacity=fade_t
        )
        # fade
        bui.imagewidget(self.border_widget, opacity=fade_t)
        bui.imagewidget(self.border_fill_widget, opacity=fade_t)
        bui.imagewidget(self.titlebar_widget, opacity=fade_t)
        bui.imagewidget(self.icon_head_widget, opacity=fade_t)
        bui.imagewidget(self.icon_eye_l_widget, opacity=fade_t)
        bui.imagewidget(self.icon_eye_r_widget, opacity=fade_t)
        bui.imagewidget(self.icon_mouth_widget, opacity=fade_t)
        bui.textwidget(self.title_widget, color=(*self.title_col, fade_t))
        bui.textwidget(self.body_widget, color=(*self.body_col, fade_t))
        bui.buttonwidget(
            self.close_btn,
            opacity=fade_t,
            textcolor=(*self.close_textcol, fade_t)
        )
        if self.cancel_btn:
            bui.buttonwidget(
                self.cancel_btn,
                opacity=fade_t,
                textcolor=(*self.cancel_textcol, fade_t)
            )
        bui.buttonwidget(
            self.action_btn,
            opacity=fade_t,
            textcolor=(*self.action_textcol, fade_t)
        )

    def press(self, callback):
        bui.getsound('deek').play()
        if callback:
            callback()
        self.dismiss()

    def dismiss(self):
        if self.transitioning_out:
            return
        bui.getsound('deek').play()
        self.transitioning_out = True
        self.anim_out()

    def delete(self):
        self.anim_timer = None
        self.life_timer = None
        self.root.delete()

class Notification(Widget):
    """
    A notification, bottom-right corner.

    parent: The current container
    title: Top title text
    text: Body text
    duration: Wait before dismiss
    action_label: Primary button label
    action_callback: Primary button call
    secondary_label: Secondary button label
    secondary_callback: Secondary button call
    """
    NOTIF_BTN_ALPHA = 0.15
    NOTIF_OPACITY = 0.55

    def __init__(
        self,
        parent: bui.Widget,
        title: str = 'Notification',
        text: str = 'This is a notification!\nPick a button below to dismiss it.',
        duration: float = 4,
        action_label: str | None = 'Dismiss',
        action_callback: 'Callable | None' = None,
        secondary_label: str | None = 'OK',
        secondary_callback: 'Callable | None' = None,
        color: tuple[float, float, float] = (0.94, 0.94, 0.94),
        stack_offset: tuple[float, float] | None = None
    ):
        # math
        cent = parent.get_screen_space_center()
        virt = bui.get_virtual_screen_size()
        that = (hack:=bui.textwidget(
            parent=parent,
            size=(0,0)
        )).get_screen_space_center()
        hack.delete()
        pize = (
            (cent[0]-that[0])*2,
            (cent[1]-that[1])*2
        )

        # export
        super().__init__()
        self.duration = duration
        self.parent = parent
        self.color = color

        # size
        size = (360, 150)
        self.size = size

        # position
        self.root_x = virt[0]/2 + pize[0]/2 - size[0] - cent[0]
        self.root_y = -virt[1]/2 + pize[1]/2 - cent[1]

        # root
        root_kw: dict = dict(
            parent=parent,
            size=size,
            background=False
        )
        if stack_offset is not None:
            root_kw['stack_offset'] = stack_offset
        else:
            root_kw['position'] = (self.root_x, self.root_y)
        self.root = bui.containerwidget(**root_kw)

        # body
        self.bg_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=size,
            position=(0, 0),
            color=self.color,
            opacity=0.0
        )
        self.border_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(size[0]+2, size[1]+2),
            position=(-1, -1),
            color=(0.6, 0.6, 0.6),
            opacity=0.0
        )
        self.border_fill_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=size,
            position=(0, 0),
            color=self.color,
            opacity=0.0
        )

        # icon
        margin = 14
        icon_size = 22
        icon_x = margin * 0.5
        icon_y = size[1] - icon_size - margin * 0.7
        self.icon_head_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(icon_size, icon_size),
            position=(icon_x, icon_y),
            color=(0.5, 0.5, 0.5),
            opacity=0.0
        )
        eye_size = icon_size * 0.16
        eye_y = icon_y + icon_size * 0.58
        eye_l_x = icon_x + icon_size * 0.22
        eye_r_x = icon_x + icon_size * 0.62
        self.icon_eye_l_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(eye_size, eye_size),
            position=(eye_l_x, eye_y),
            color=self.color,
            opacity=0.0
        )
        self.icon_eye_r_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(eye_size, eye_size),
            position=(eye_r_x, eye_y),
            color=self.color,
            opacity=0.0
        )
        mouth_w = icon_size * 0.55
        mouth_h = icon_size * 0.09
        mouth_x = icon_x + (icon_size - mouth_w) / 2
        mouth_y = icon_y + icon_size * 0.2
        self.icon_mouth_widget = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(mouth_w, mouth_h),
            position=(mouth_x, mouth_y),
            color=self.color,
            opacity=0.0
        )

        # title
        title_x = icon_x * 2 + icon_size - margin
        title_w = size[0] - title_x - margin
        self.title_col = (0.1, 0.1, 0.1)
        self.title_widget = bui.textwidget(
            parent=self.root,
            position=(title_x, icon_y),
            size=(title_w, icon_size),
            text=title,
            v_align='center',
            maxwidth=title_w - 8,
            scale=0.8,
            color=(*self.title_col, 0.0)
        )

        # buttons
        btn_h = 32
        btn_row_gap = 24
        btn_y = margin * 0.7
        row_left = margin
        row_right = size[0] - margin
        row_w = row_right - row_left

        if action_label and secondary_label:
            btn_w = (row_w - btn_row_gap) / 2
            action_x = row_left
            secondary_x = row_left + btn_w + btn_row_gap
        else:
            btn_w = row_w
            action_x = row_left
            secondary_x = row_left
        btn_size = (btn_w, btn_h)

        self.action_btn = None
        if action_label:
            self.action_textcol = (0.1, 0.1, 0.1)
            self.action_btn = bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                color=(0.0, 0.0, 0.0),
                textcolor=(*self.action_textcol, 0.0),
                enable_sound=False,
                size=btn_size,
                position=(action_x, btn_y),
                label=action_label,
                on_activate_call=bui.CallPartial(
                    self.press, action_callback
                ),
                opacity=0.0
            )

        self.secondary_btn = None
        if secondary_label:
            self.secondary_textcol = (0.1, 0.1, 0.1)
            self.secondary_btn = bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                color=(0.0, 0.0, 0.0),
                textcolor=(*self.secondary_textcol, 0.0),
                enable_sound=False,
                size=btn_size,
                position=(secondary_x, btn_y),
                label=secondary_label,
                on_activate_call=bui.CallPartial(
                    self.press, secondary_callback
                ),
                opacity=0.0
            )

        # body
        body_top = icon_y - 4
        body_bottom = btn_size[1] + margin * 1.4
        self.body_col = (0.15, 0.15, 0.15)
        self.body_widget = bui.textwidget(
            parent=self.root,
            position=(margin, body_bottom),
            size=(size[0] - margin*2, body_top - body_bottom),
            text=text,
            h_align='left',
            v_align='center',
            maxwidth=size[0] - margin*2,
            color=(*self.body_col, 0.0)
        )

        # finally
        self.life_timer = bui.AppTimer(
            0.01, lambda: (
                not self and self.delete()
            ), repeat=True
        )
        self.anim_finish = self.standby
        self.anim_in()

    def anim_in(self):
        self.anim_start = 0.0
        self.anim_end = self.NOTIF_OPACITY
        self.anim_fire()

    def standby(self):
        self.anim_timer = bui.AppTimer(
            self.duration, self.dismiss
        )

    def anim_out(self):
        self.anim_start = self.NOTIF_OPACITY
        self.anim_end = 0.0
        self.anim_fire()

    def anim_fire(self):
        self.anim_duration = 10
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self: return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_apply(self.anim_end)
            self.anim_finish()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        value = self.lerp(self.anim_start, self.anim_end, eased_t)
        self.anim_apply(value)

    def anim_apply(self, t):
        bui.imagewidget(self.bg_widget, opacity=t)
        bui.imagewidget(self.border_widget, opacity=t)
        bui.imagewidget(self.border_fill_widget, opacity=t)
        bui.imagewidget(self.icon_head_widget, opacity=t)
        bui.imagewidget(self.icon_eye_l_widget, opacity=t)
        bui.imagewidget(self.icon_eye_r_widget, opacity=t)
        bui.imagewidget(self.icon_mouth_widget, opacity=t)
        # title
        title_t = min(1.0, t * 2)
        bui.textwidget(self.title_widget, color=(*self.title_col, title_t))
        bui.textwidget(self.body_widget, color=(*self.body_col, t))

        # buttons
        bg_ratio = min(1.0, t / self.NOTIF_OPACITY) if self.NOTIF_OPACITY else t
        btn_bg_t = bg_ratio * self.NOTIF_BTN_ALPHA
        btn_text_t = bg_ratio
        if self.secondary_btn:
            bui.buttonwidget(
                self.secondary_btn,
                opacity=btn_bg_t,
                textcolor=(*self.secondary_textcol, btn_text_t)
            )
        if self.action_btn:
            bui.buttonwidget(
                self.action_btn,
                opacity=btn_bg_t,
                textcolor=(*self.action_textcol, btn_text_t)
            )

    def press(self, callback):
        bui.getsound('deek').play()
        if callback:
            callback()
        self.dismiss()

    def dismiss(self):
        if self.transitioning_out:
            return
        self.transitioning_out = True
        self.anim_finish = self.delete
        self.anim_out()

    def delete(self):
        self.anim_timer = None
        self.life_timer = None
        self.root.delete()

class SidePane(Widget):
    """
    A sliding navigation drawer.

    parent: The current container
    title: Top header label
    text: Optional description
    width: Pane width
    color: Pane bg color
    """

    def __init__(
        self,
        parent: bui.Widget,
        title: str = 'SidePane',
        text: str | None = None,
        width: float = 300,
        color: tuple[float, float, float] = (0.0, 0.0, 0.0)
    ):
        # probe
        cent = parent.get_screen_space_center()
        virt = bui.get_virtual_screen_size()
        that = (hack := bui.textwidget(
            parent=parent,
            size=(0, 0)
        )).get_screen_space_center()
        hack.delete()
        pize = (
            (cent[0] - that[0]) * 2,
            (cent[1] - that[1]) * 2
        )

        super().__init__()
        self.parent = parent
        self.color = color
        self.size = (width, virt[1])

        # position
        base_x = -virt[0] / 2 + pize[0] / 2 - cent[0]
        base_y = -virt[1] / 2 + pize[1] / 2 - cent[1]

        self.root_x = base_x - self.size[0] * 1.5
        self.root_y = base_y

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=self.size,
            position=(self.root_x, self.root_y),
            background=False
        )

        # bleed
        mult = 1.9
        bgw = self.size[0] * mult
        blx = bgw - self.size[0]
        bly = self.size[1] * 0.25

        self.background = bui.imagewidget(
            parent=self.root,
            size=(
                bgw,
                self.size[1] + bly * 2
            ),
            position=(
                -blx,
                -bly
            ),
            texture=bui.gettexture('white'),
            color=self.color
        )

        # border
        bui.imagewidget(
            parent=self.root,
            size=(1.5, self.size[1] + bly * 2),
            position=(self.size[0], -bly),
            texture=bui.gettexture('white'),
            color=(0.22, 0.22, 0.22)
        )

        # header
        top_y = self.size[1] - 46
        csz = 32

        # scale
        tsc = 1.4
        tmw = self.size[0] - csz - 14
        tox = (tsc - 1.0) * (tmw / 2.0)

        # title
        bui.textwidget(
            parent=self.root,
            position=(tox, top_y),
            size=(tmw, 36),
            text=title,
            scale=tsc,
            color=(1, 1, 1),
            v_align='center',
            maxwidth=tmw
        )

        # close
        bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=(0.12, 0.12, 0.12),
            textcolor=(1, 1, 1),
            enable_sound=False,
            size=(csz, csz),
            position=(self.size[0] - csz - 8, top_y + 2),
            label=special_char(bui.SpecialChar.CLOSE),
            on_activate_call=self.dismiss
        )

        curr_y = top_y - 6

        # desc
        if text:
            curr_y -= 30
            dsc = 0.75
            dw = self.size[0] - 8
            dox = (dsc - 1.0) * (dw / 2.0)

            bui.textwidget(
                parent=self.root,
                position=(dox, curr_y),
                size=(dw, 28),
                text=text,
                scale=dsc,
                color=(0.6, 0.6, 0.6),
                v_align='top',
                maxwidth=dw
            )

        # separator
        curr_y -= 12
        bui.imagewidget(
            parent=self.root,
            size=(self.size[0], 1.5),
            position=(0, curr_y),
            texture=bui.gettexture('white'),
            color=(0.22, 0.22, 0.22)
        )

        # expose
        self.margin = 16
        self.content_w = self.size[0] - self.margin * 2
        self.curr_y = curr_y

        # lifecycle
        self.life_timer = bui.AppTimer(
            0.01, lambda: (
                not self and self.delete()
            ), repeat=True
        )
        self.anim_finish = None
        self.anim_in()

    def anim_in(self):
        self.anim_buff = 0.0
        self.anim_start = 0.0
        self.anim_end = self.size[0] * 1.5
        self.anim_fire()

    def anim_out(self):
        self.anim_start = self.anim_buff
        self.anim_end = 0.0
        self.anim_fire()

    def anim_fire(self):
        self.anim_duration = 20
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self:
            return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_buff = self.anim_end
            if self.anim_finish:
                self.anim_finish()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.anim_buff = self.lerp(self.anim_start, self.anim_end, eased_t)

        bui.containerwidget(
            self.root,
            position=(
                self.root_x + self.anim_buff,
                self.root_y
            )
        )

    def press(self, callback):
        bui.getsound('deek').play()
        if callback:
            callback()
        self.dismiss()

    def dismiss(self):
        if self.transitioning_out:
            return
        bui.getsound('deek').play()
        self.transitioning_out = True
        self.anim_finish = self.delete
        self.anim_out()

    def delete(self):
        self.anim_timer = None
        self.life_timer = None
        self.root.delete()

class Dropdown(Widget):
    """
    A pop-out selection menu with live overlay

    parent: The current container
    choices: List of options
    selected_index: Starting choice
    position: Where it sits
    size: Header size
    color: Box color
    textcolor: Label color
    accent_color: Accent color
    on_value_change: Change callback/
    """

    def __init__(
        self,
        parent: bui.Widget,
        choices: list[str],
        selected_index: int = 0,
        position: tuple[float, float] = (0, 0),
        size: tuple[float, float] = (300, 40),
        color: tuple[float, float, float] = (1.0, 1.0, 1.0),
        textcolor: tuple[float, float, float] = (0.1, 0.1, 0.1),
        accent_color: tuple[float, float, float] = (0.0, 0.47, 0.84),
        on_value_change: 'Callable[[int, str], None] | None' = None
    ):
        super().__init__()
        self.parent = parent
        self.choices = choices or ['']
        self.selected_index = max(0, min(selected_index, len(self.choices) - 1))
        self.position = position
        self.size = size
        self.color = color
        self.textcolor = textcolor
        self.accent_color = accent_color
        self.on_value_change = on_value_change

        self.is_open = False
        self.anim_t = 0.0
        self.anim_timer = None
        self.flyout = None

        self.border_col = (0.65, 0.65, 0.65)
        self.border_thick = 1.2
        self.item_h = max(28.0, size[1] * 0.9)
        self.total_menu_h = self.item_h * len(self.choices)

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )
        # border
        self.header_border = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=size,
            position=(0, 0),
            color=self.border_col
        )
        # fill
        self.header_bg = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(size[0] - self.border_thick * 2, size[1] - self.border_thick * 2),
            position=(self.border_thick, self.border_thick),
            color=self.color
        )
        # line
        self.header_accent_line = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(size[0], 2.0),
            position=(0, 0),
            color=self.border_col
        )
        # label
        self.header_label = bui.textwidget(
            parent=self.root,
            position=(14, 0),
            size=(size[0] - 50, size[1]),
            text=self.choices[self.selected_index],
            v_align='center',
            h_align='left',
            color=self.textcolor,
            maxwidth=size[0] - 50
        )
        # arrow
        self.header_arrow = bui.textwidget(
            parent=self.root,
            position=(size[0] - 32, 0),
            size=(24, size[1]),
            text=special_char(bui.SpecialChar.DOWN_ARROW),
            color=(0.3, 0.3, 0.3),
            scale=0.75,
            v_align='center',
            h_align='center'
        )
        # button
        self.header_btn = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=size,
            position=(0, 0),
            on_activate_call=self.toggle
        )

        self.item_bgs = []
        self.item_bars = []
        self.item_texts = []
        self.item_btns = []

        self.life_timer = bui.AppTimer(
            0.01, lambda: (
                not self and self.delete(hard=False)
            ), repeat=True
        )

    @staticmethod
    def lerp_col(a, b, t):
        return tuple(Widget.lerp(a[i], b[i], t) for i in range(3))

    def build_flyout(self):
        self.kill_flyout()

        flyout_pos = (
            self.position[0],
            self.position[1] - self.total_menu_h
        )

        # flyout
        self.flyout = bui.containerwidget(
            parent=self.parent,
            size=(self.size[0], self.total_menu_h),
            position=flyout_pos,
            background=False
        )
        # shell
        self.menu_border = bui.imagewidget(
            parent=self.flyout,
            texture=bui.gettexture('white'),
            size=(self.size[0], 0),
            position=(0, self.total_menu_h),
            color=self.border_col,
            opacity=0.0
        )
        # body
        self.menu_bg = bui.imagewidget(
            parent=self.flyout,
            texture=bui.gettexture('white'),
            size=(self.size[0] - self.border_thick * 2, 0),
            position=(self.border_thick, self.total_menu_h),
            color=self.color,
            opacity=0.0
        )

        self.item_bgs = []
        self.item_bars = []
        self.item_texts = []
        self.item_btns = []

        for i, text in enumerate(self.choices):
            item_y = self.total_menu_h - (i + 1) * self.item_h
            # shade
            tint = bui.imagewidget(
                parent=self.flyout,
                texture=bui.gettexture('white'),
                size=(self.size[0] - self.border_thick * 2, self.item_h),
                position=(self.border_thick, item_y),
                color=(0.88, 0.88, 0.88),
                opacity=0.0
            )
            self.item_bgs.append(tint)
            # pill
            bar = bui.imagewidget(
                parent=self.flyout,
                texture=bui.gettexture('white'),
                size=(3.5, self.item_h * 0.55),
                position=(self.border_thick + 2, item_y + self.item_h * 0.225),
                color=self.accent_color,
                opacity=0.0
            )
            self.item_bars.append(bar)
            # item
            txt = bui.textwidget(
                parent=self.flyout,
                position=(16, item_y),
                size=(self.size[0] - 32, self.item_h),
                text=text,
                v_align='center',
                h_align='left',
                color=(*self.textcolor, 0.0),
                maxwidth=self.size[0] - 32
            )
            self.item_texts.append(txt)
            # sensor
            btn = bui.buttonwidget(
                parent=self.flyout,
                texture=bui.gettexture('empty'),
                enable_sound=False,
                label='',
                size=(self.size[0], self.item_h),
                position=(0, item_y),
                on_activate_call=bui.CallPartial(self.select, i)
            )
            self.item_btns.append(btn)

    def kill_flyout(self):
        if self.flyout and self.flyout.exists():
            self.flyout.delete()
        self.flyout = None
        self.item_bgs = []
        self.item_bars = []
        self.item_texts = []
        self.item_btns = []

    def toggle(self):
        bui.getsound('deek').play()
        self.is_open = not self.is_open
        if self.is_open and (self.flyout is None or not self.flyout.exists()):
            self.build_flyout()
        bui.textwidget(
            edit=self.header_arrow,
            text=special_char(bui.SpecialChar.UP_ARROW if self.is_open
                             else bui.SpecialChar.DOWN_ARROW))

        self.anim_start = self.anim_t
        self.anim_end = 1.0 if self.is_open else 0.0
        self.anim_fire()

    def select(self, index: int):
        if not self.is_open or self.transitioning_out:
            return
        bui.getsound('deek').play()
        self.selected_index = index
        bui.textwidget(self.header_label, text=self.choices[index])
        if self.on_value_change:
            self.on_value_change(index, self.choices[index])
        self.toggle()

    def anim_fire(self):
        self.anim_duration = 10
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self:
            return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.anim_t = self.anim_end
            self.anim_apply()
            if not self.is_open:
                self.kill_flyout()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.anim_t = self.lerp(self.anim_start, self.anim_end, eased_t)
        self.anim_apply()

    def anim_apply(self):
        accent_col = self.lerp_col(self.border_col, self.accent_color, self.anim_t)
        bui.imagewidget(self.header_accent_line, color=accent_col)

        if not self.flyout or not self.flyout.exists():
            return

        curr_h = self.total_menu_h * self.anim_t
        bg_y = self.total_menu_h - curr_h

        bui.imagewidget(
            self.menu_border,
            size=(self.size[0], curr_h),
            position=(0, bg_y),
            opacity=self.anim_t
        )
        bui.imagewidget(
            self.menu_bg,
            size=(self.size[0] - self.border_thick * 2, max(0.0, curr_h - self.border_thick)),
            position=(self.border_thick, bg_y),
            opacity=self.anim_t
        )

        for i in range(len(self.choices)):
            item_threshold = (i + 0.2) * self.item_h
            if curr_h > item_threshold:
                item_fade = min(1.0, (curr_h - item_threshold) / (self.item_h * 0.8))
            else:
                item_fade = 0.0

            alpha = item_fade * self.anim_t
            bui.textwidget(self.item_texts[i], color=(*self.textcolor, alpha))

            if i == self.selected_index:
                bui.imagewidget(self.item_bgs[i], opacity=alpha * 0.45)
                bui.imagewidget(self.item_bars[i], opacity=alpha)
            else:
                bui.imagewidget(self.item_bgs[i], opacity=0.0)
                bui.imagewidget(self.item_bars[i], opacity=0.0)

    def delete(self, hard=True):
        self.anim_timer = None
        self.life_timer = None
        if not hard: return
        self.kill_flyout()
        self.root.delete()

class ColorPicker(Widget):
    """
    A palette box with selectable color swatches

    parent: The current container
    colors: List of color tuples, or an int to auto-generate that many
    selected_index: Starting color index
    position: Where it sits
    size: Picker size
    columns: Columns in grid
    margin: Padding from outer border
    gap: Gap between color swatches
    frame_color: Selector frame color
    on_color_pick: Color callback
    """

    def __init__(
        self,
        parent: bui.Widget,
        colors: 'list[tuple[float, float, float]] | int | None' = None,
        selected_index: int = 0,
        position: tuple[float, float] = (0, 0),
        size: tuple[float, float] = (500, 84),
        columns: int = 10,
        margin: float = 10.0,
        gap: float = 6.0,
        frame_color: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bg_color: tuple[float, float, float] = (1.0, 1.0, 1.0),
        on_color_pick: 'Callable[[int, tuple[float, float, float]], None] | None' = None
    ):
        super().__init__()
        self.parent = parent

        if isinstance(colors, int):
            count = colors
        elif colors:
            count = None
        else:
            count = 10

        if count is not None:
            self.colors = []
            for i in range(count):
                h = i / count
                sector = int(h * 6)
                frac = h * 6 - sector

                p = 0.95 * (1 - 0.85)
                q = 0.95 * (1 - frac * 0.85)
                t = 0.95 * (1 - (1 - frac) * 0.85)

                rgb_options = [
                    (0.95, t, p),
                    (q, 0.95, p),
                    (p, 0.95, t),
                    (p, q, 0.95),
                    (t, p, 0.95),
                    (0.95, q, t),
                ]

                self.colors.append(rgb_options[sector % 6])
        else:
            self.colors = colors

        self.columns = max(1, columns)
        self.selected_index = max(0, min(selected_index, len(self.colors) - 1))
        self.size = size
        self.margin = margin
        self.gap = gap
        self.frame_color = frame_color
        self.on_color_pick = on_color_pick

        self.border_thick = 1.5
        self.rows = (len(self.colors) + self.columns - 1) // self.columns

        inner_w = size[0] - (self.margin * 2.0)
        inner_h = size[1] - (self.margin * 2.0)
        self.tile_w = (inner_w - (self.columns - 1) * self.gap) / self.columns
        self.tile_h = (inner_h - (self.rows - 1) * self.gap) / self.rows

        self.pad = 2.0
        self.thick = 2.0
        self.frame_w = self.tile_w + self.pad * 2
        self.frame_h = self.tile_h + self.pad * 2

        init_x, init_y = self.tile_pos(self.selected_index)
        self.cur_x = init_x - self.pad
        self.cur_y = init_y - self.pad
        self.tar_x = self.cur_x
        self.tar_y = self.cur_y
        self.src_x = self.cur_x
        self.src_y = self.cur_y

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )
        # border
        self.outer_border = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=size,
            position=(0, 0),
            color=(0.0, 0.0, 0.0)
        )
        # fill
        self.inner_bg = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(size[0] - self.border_thick * 2, size[1] - self.border_thick * 2),
            position=(self.border_thick, self.border_thick),
            color=bg_color
        )

        self.tiles = []
        for i, col_val in enumerate(self.colors):
            tx, ty = self.tile_pos(i)
            # rim
            bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                size=(self.tile_w, self.tile_h),
                position=(tx, ty),
                color=(0.78, 0.78, 0.78)
            )
            # tile
            tile = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                size=(self.tile_w - 2.0, self.tile_h - 2.0),
                position=(tx + 1.0, ty + 1.0),
                color=col_val
            )
            self.tiles.append(tile)
            # sensor
            bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('empty'),
                enable_sound=False,
                label='',
                size=(self.tile_w, self.tile_h),
                position=(tx, ty),
                on_activate_call=bui.CallPartial(self.select, i)
            )

        # top
        self.frame_top = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(self.frame_w, self.thick),
            position=(self.cur_x, self.cur_y + self.frame_h - self.thick),
            color=self.frame_color
        )
        # bottom
        self.frame_bottom = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(self.frame_w, self.thick),
            position=(self.cur_x, self.cur_y),
            color=self.frame_color
        )
        # left
        self.frame_left = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(self.thick, self.frame_h),
            position=(self.cur_x, self.cur_y),
            color=self.frame_color
        )
        # right
        self.frame_right = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(self.thick, self.frame_h),
            position=(self.cur_x + self.frame_w - self.thick, self.cur_y),
            color=self.frame_color
        )

        self.life_timer = bui.AppTimer(
            0.01, lambda: (
                not self and self.delete(hard=False)
            ), repeat=True
        )
        self.anim_timer = None
        self._pending_pick: tuple[int, tuple[float, float, float]] | None = None

    def tile_pos(self, index: int) -> tuple[float, float]:
        col = index % self.columns
        row = index // self.columns
        tx = self.margin + col * (self.tile_w + self.gap)
        ty = self.size[1] - self.margin - (row + 1) * self.tile_h - row * self.gap
        return tx, ty

    def select(self, index: int):
        bui.getsound('deek').play()
        self.selected_index = index
        tx, ty = self.tile_pos(index)
        self.src_x = self.cur_x
        self.src_y = self.cur_y
        self.tar_x = tx - self.pad
        self.tar_y = ty - self.pad
        self._pending_pick = (index, self.colors[index])
        self.anim_fire()

    def anim_fire(self):
        self.anim_duration = 12
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(
            1 / 60, self.anim_step, repeat=True
        )

    def anim_step(self):
        if not self:
            return
        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.cur_x = self.tar_x
            self.cur_y = self.tar_y
            self.anim_apply()
            if self._pending_pick is not None:
                pick = self._pending_pick
                self._pending_pick = None
                if self.on_color_pick:
                    self.on_color_pick(pick[0], pick[1])
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.cur_x = self.lerp(self.src_x, self.tar_x, eased_t)
        self.cur_y = self.lerp(self.src_y, self.tar_y, eased_t)
        self.anim_apply()

    def anim_apply(self):
        bui.imagewidget(
            self.frame_top,
            position=(self.cur_x, self.cur_y + self.frame_h - self.thick)
        )
        bui.imagewidget(
            self.frame_bottom,
            position=(self.cur_x, self.cur_y)
        )
        bui.imagewidget(
            self.frame_left,
            position=(self.cur_x, self.cur_y)
        )
        bui.imagewidget(
            self.frame_right,
            position=(self.cur_x + self.frame_w - self.thick, self.cur_y)
        )

    def delete(self, hard=True):
        self.anim_timer = None
        self.life_timer = None
        self._pending_pick = None
        hard and self.root.delete()

class TextBox(Widget):
    """
    An editable text input box with a blinking selector

    parent: The current container
    text: Initial text
    hint: Placeholder hint
    position: Where it sits
    size: Box size
    scale: Text scaling factor
    on_text_change: Text change callback
    """

    def __init__(
        self,
        parent: bui.Widget,
        text: str = '',
        hint: str = 'Write Something...',
        position: tuple[float, float] = (0, 0),
        size: tuple[float, float] = (300, 40),
        scale: float = 1.0,
        on_text_change: 'Callable[[str], None] | None' = None
    ):
        super().__init__()
        self.parent = parent
        self.text = text
        self.hint = hint
        self.size = size
        self.scale = scale
        self.on_text_change = on_text_change

        self.focused = False
        self.blink_state = False
        self.border_thick = 1.2
        self.pad_left = 14.0

        clear_sz = size[1] - 12.0
        clear_x = size[0] - clear_sz - 6.0
        clear_y = 6.0
        self.clear_sz = clear_sz
        self.max_text_w = clear_x - self.pad_left - 8.0

        text_x = (
            self.pad_left + (self.scale - 1.0) * (self.max_text_w / 2.0)
            if self.scale != 1.0
            else self.pad_left
        )
        self.text_x = text_x

        cursor_h = size[1] * 0.52
        self.cursor_y = (size[1] - cursor_h) / 2.0
        self.cursor_h = cursor_h

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )
        # border
        self.border = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=size,
            position=(0, 0),
            color=(0.0, 0.0, 0.0)
        )
        # fill
        self.bg = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(size[0] - self.border_thick * 2.0, size[1] - self.border_thick * 2.0),
            position=(self.border_thick, self.border_thick),
            color=(1.0, 1.0, 1.0)
        )
        # button
        self.button = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=size,
            position=(0, 0),
            on_activate_call=self.press,
            on_select_call=self.focus
        )
        # engine
        self.engine = bui.textwidget(
            parent=self.root,
            size=(0, 0),
            position=(-999, -999),
            text=self.text,
            editable=True
        )
        # hint
        self.hint_widget = bui.textwidget(
            parent=self.root,
            position=(self.text_x, 0),
            size=(self.max_text_w, size[1]),
            text=self.hint,
            v_align='center',
            h_align='left',
            scale=self.scale,
            color=(0.55, 0.55, 0.55, 0.0 if self.text else 0.5),
            maxwidth=self.max_text_w
        )
        # label
        self.label_widget = bui.textwidget(
            parent=self.root,
            position=(self.text_x, 0),
            size=(self.max_text_w, size[1]),
            text=self.text,
            v_align='center',
            h_align='left',
            scale=self.scale,
            color=(0.1, 0.1, 0.1),
            maxwidth=self.max_text_w
        )
        # blinker
        self.blinker = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(1.8, self.cursor_h),
            position=(self.pad_left, self.cursor_y),
            color=(0.1, 0.1, 0.1),
            opacity=0.0
        )
        # clear
        self.clear_btn = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            enable_sound=False,
            size=(clear_sz, clear_sz),
            position=(clear_x, clear_y),
            color=(0.88, 0.88, 0.88),
            textcolor=(0.45, 0.45, 0.45),
            label=special_char(bui.SpecialChar.CLOSE),
            on_activate_call=self.clear
        )

        self.blink_timer = None
        self.update_blinker_pos()
        self.poll_timer = bui.AppTimer(1 / 60, self.poll, repeat=True)

    def focus(self):
        if self.focused:
            return
        self.focused = True
        bui.textwidget(self.hint_widget, color=(0.55, 0.55, 0.55, 0.0))
        self.update_blinker_pos()
        self.reset_blink()

    def unfocus(self):
        if not self.focused:
            return
        self.focused = False
        self.stop_blink()
        bui.textwidget(
            self.hint_widget,
            color=(0.55, 0.55, 0.55, 0.0 if self.text else 0.5)
        )

    def press(self):
        bui.getsound('deek').play()
        self.engine.activate()
        self.focus()

    def clear(self):
        bui.getsound('deek').play()
        self.text = ''
        bui.textwidget(self.engine, text='')
        bui.textwidget(self.label_widget, text='')
        hint_alpha = 0.0 if self.focused else 0.5
        bui.textwidget(self.hint_widget, color=(0.55, 0.55, 0.55, hint_alpha))
        self.update_blinker_pos()
        if self.focused:
            self.reset_blink()
        else:
            self.stop_blink()
        if self.on_text_change:
            self.on_text_change('')

    def update_blinker_pos(self):
        text_w = bui.get_string_width(self.text, suppress_warning=True) * self.scale if self.text else 0.0
        max_visual_w = self.max_text_w * self.scale
        cx = min(self.pad_left + text_w + 1.5, self.pad_left + max_visual_w)
        bui.imagewidget(self.blinker, position=(cx, self.cursor_y))

    def reset_blink(self):
        self.blink_state = True
        bui.imagewidget(self.blinker, opacity=1.0)
        self.blink_timer = bui.AppTimer(0.45, self.toggle_blink, repeat=True)

    def stop_blink(self):
        self.blink_timer = None
        self.blink_state = False
        bui.imagewidget(self.blinker, opacity=0.0)

    def toggle_blink(self):
        if not self.root.exists() or getattr(self.parent, 'transitioning_out', False):
            self.stop_blink()
            return
        if not self.focused:
            self.stop_blink()
            return
        self.blink_state = not self.blink_state
        bui.imagewidget(
            self.blinker,
            opacity=1.0 if self.blink_state else 0.0
        )

    def poll(self):
        if not self.root.exists() or getattr(self.parent, 'transitioning_out', False):
            self.poll_timer = None
            self.stop_blink()
            return

        if (
            self.focused
            and hasattr(self.parent, 'get_selected_child')
            and self.parent.get_selected_child() != self.root
        ):
            self.unfocus()

        current = bui.textwidget(query=self.engine)
        if current != self.text:
            self.text = current
            bui.textwidget(self.label_widget, text=self.text)
            hint_alpha = 0.0 if (self.focused or self.text) else 0.5
            bui.textwidget(self.hint_widget, color=(0.55, 0.55, 0.55, hint_alpha))
            self.update_blinker_pos()
            if self.focused:
                self.reset_blink()
            else:
                self.stop_blink()
            if self.on_text_change:
                self.on_text_change(self.text)

class DynamicIsland(Widget):
    """
    An expanding top activity capsule with auto timeout

    parent: The current container
    title: Expanded title
    subtitle: Expanded subtitle
    action_label: Action button label
    duration: Auto dismiss timeout
    color: Capsule color
    accent_color: Accent color
    on_action_call: Action button call
    anchor: (center_x, top_y) inside parent. When given, the
        screen-space math is skipped, so the island can be placed
        on parents that are not the full screen.
    expand_lift: Pixels to raise the container as it expands.
        0 keeps the expanded top pinned at the anchor.
    """

    def __init__(
        self,
        parent: bui.Widget,
        title: str = 'Activity',
        subtitle: str = 'Running Task',
        action_label: str = 'Dismiss',
        duration: float = 3.5,
        color: tuple[float, float, float] = (0.05, 0.05, 0.05),
        accent_color: tuple[float, float, float] = (0.0, 0.78, 0.35),
        on_action_call: 'Callable | None' = None,
        stack_offset: tuple[float, float] | None = None,
        anchor: tuple[float, float] | None = None,
        expand_lift: float = 0.0,
    ):
        super().__init__()
        self.parent = parent
        self.title = title
        self.subtitle = subtitle
        self.action_label = action_label
        self.duration = duration
        self.color = color
        self.accent_color = accent_color
        self.on_action_call = on_action_call
        self.expand_lift = expand_lift

        self._has_stack_offset = stack_offset is not None

        self.expanded = False
        self.transitioning_out = False
        self.expanded_btn = None

        self.slide_t = 0.0
        self.slide_start = 0.0
        self.slide_target = 1.0
        self.slide_idx = 0
        self.slide_duration = 16

        self.expand_t = 0.0
        self.expand_start = 0.0
        self.expand_target = 0.0
        self.expand_idx = 0
        self.expand_duration = 14

        self.wave_idx = 0
        self.anim_timer = None
        self.auto_timer = None
        self.wave_timer = None

        cent = parent.get_screen_space_center()
        virt = bui.get_virtual_screen_size()
        that = (hack := bui.textwidget(parent=parent, size=(0, 0))).get_screen_space_center()
        hack.delete()
        pize = ((cent[0] - that[0]) * 2.0, (cent[1] - that[1]) * 2.0)

        base_x = -virt[0] / 2.0 + pize[0] / 2.0 - cent[0]
        base_y = -virt[1] / 2.0 + pize[1] / 2.0 - cent[1]

        self.screen_cx = base_x + virt[0] / 2.0
        self.screen_top = base_y + virt[1]
        self.hidden_top = self.screen_top + 80.0
        self.visible_top = self.screen_top - 47.0
        if anchor is not None:
            self.screen_cx = anchor[0]
            self.visible_top = anchor[1]
            self.hidden_top = anchor[1] + 80.0

        self.w_min = 250.0
        self.h_min = 36.0
        self.cr_min = 18.0

        self.w_max = 380.0
        self.h_max = 155.0
        self.cr_max = 28.0

        title_w = self.w_max - 70.0
        title_scale = 0.9
        self.title_w = title_w
        self.title_scale = title_scale
        self.title_x = 50.0 + (title_scale - 1.0) * (title_w / 2.0)

        desc_w = self.w_max - 70.0
        desc_scale = 0.7
        self.desc_w = desc_w
        self.desc_scale = desc_scale
        self.desc_x = 50.0 + (desc_scale - 1.0) * (desc_w / 2.0)

        # root
        root_kw: dict = dict(
            parent=parent,
            size=(self.w_min, self.h_min),
            background=False
        )
        if stack_offset is not None:
            root_kw['stack_offset'] = stack_offset
        else:
            root_kw['position'] = (self.screen_cx - self.w_min / 2.0, self.hidden_top - self.h_min)
        self.root = bui.containerwidget(**root_kw)
        # ctl
        self.c_tl = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, self.h_min - self.cr_min * 2.0),
            size=(self.cr_min * 2.0, self.cr_min * 2.0),
            color=self.color
        )
        # ctr
        self.c_tr = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(self.w_min - self.cr_min * 2.0, self.h_min - self.cr_min * 2.0),
            size=(self.cr_min * 2.0, self.cr_min * 2.0),
            color=self.color
        )
        # cbl
        self.c_bl = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(self.cr_min * 2.0, self.cr_min * 2.0),
            color=self.color
        )
        # cbr
        self.c_br = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(self.w_min - self.cr_min * 2.0, 0),
            size=(self.cr_min * 2.0, self.cr_min * 2.0),
            color=self.color
        )
        # midh
        self.r_h = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(self.cr_min, 0),
            size=(self.w_min - self.cr_min * 2.0, self.h_min),
            color=self.color
        )
        # midl
        self.r_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(0, self.cr_min),
            size=(self.cr_min, max(0.0, self.h_min - self.cr_min * 2.0)),
            color=self.color
        )
        # midr
        self.r_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(self.w_min - self.cr_min, self.cr_min),
            size=(self.cr_min, max(0.0, self.h_min - self.cr_min * 2.0)),
            color=self.color
        )

        # cicon
        self.compact_icon = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(14.0, self.h_min / 2.0 - 5.0),
            size=(10.0, 10.0),
            color=self.accent_color
        )
        # ctext
        self.compact_text = bui.textwidget(
            parent=self.root,
            position=(-11.0, 0),
            size=(self.w_min - 35.0, self.h_min),
            text=self.title,
            scale=0.45,
            v_align='center',
            h_align='left',
            color=(0.95, 0.95, 0.95),
            maxwidth=self.w_min - 35.0
        )
        # cwave
        self.compact_wave = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(self.w_min - 22.0, self.h_min / 2.0 - 4.0),
            size=(8.0, 8.0),
            color=self.accent_color
        )
        # csensor
        self.compact_sensor = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=(self.w_min, self.h_min),
            position=(0, 0),
            on_activate_call=self.expand,
            on_select_call=self.reset_timer
        )

        # eicon
        self.expanded_icon = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(20.0, self.h_max - 44.0),
            size=(22.0, 22.0),
            color=self.accent_color,
            opacity=0.0
        )
        # etitle
        self.expanded_title = bui.textwidget(
            parent=self.root,
            position=(self.title_x, self.h_max - 38.0),
            size=(self.title_w, 20.0),
            text=self.title,
            scale=self.title_scale,
            v_align='center',
            h_align='left',
            color=(1.0, 1.0, 1.0, 0.0),
            maxwidth=self.title_w
        )
        # edesc
        wrapped_subtitle = self._wrap_text(self.subtitle, 35)
        self.expanded_desc = bui.textwidget(
            parent=self.root,
            position=(self.desc_x, self.h_max - 70.0),
            size=(self.desc_w, 16.0),
            text=wrapped_subtitle,
            scale=self.desc_scale,
            v_align='center',
            h_align='left',
            color=(0.65, 0.65, 0.68, 0.0),
            maxwidth=self.desc_w
        )
        # ptrk
        self.prog_track = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(45.0, 52.0),
            size=(0.0, 3.5),
            color=(0.22, 0.22, 0.24),
            opacity=0.0
        )
        # pfill
        self.prog_fill = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(45.0, 52.0),
            size=(0.0, 3.5),
            color=self.accent_color,
            opacity=0.0
        )
        # ecollapse
        self.title_sensor = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=(self.w_max, 46.0),
            position=(0, self.h_max - 46.0),
            on_activate_call=self.press_collapse,
            on_select_call=self.reset_timer
        )

        self.reset_timer()
        self.animate_to(slide_target=1.0)
        self.poll_timer = bui.AppTimer(1 / 30, self.poll, repeat=True)

    @staticmethod
    def _wrap_text(text: str, max_chars: int) -> str:
        words = text.split()
        lines = []
        current = ''
        for word in words:
            if current and len(current) + 1 + len(word) > max_chars:
                lines.append(current)
                current = word
            else:
                current = f'{current} {word}'.strip() if current else word
        if current:
            lines.append(current)
        return '\n'.join(lines)

    def create_action_btn(self):
        if self.expanded_btn:
            return
        w = self.lerp(self.w_min, self.w_max, self.expand_t)
        # eaction
        self.expanded_btn = bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            color=(0.18, 0.18, 0.20),
            textcolor=(1.0, 1.0, 1.0, 0.0),
            enable_sound=False,
            size=(max(0.0, w - 90.0), 30.0),
            position=(45.0, 14.0),
            label=self.action_label,
            on_activate_call=self.press_action,
            on_select_call=self.reset_timer,
            opacity=0.0
        )

    def destroy_action_btn(self):
        if self.expanded_btn:
            if self.expanded_btn.exists():
                self.expanded_btn.delete()
            self.expanded_btn = None

    def reset_timer(self):
        if self.transitioning_out:
            return
        self.auto_timer = bui.AppTimer(self.duration, self.dismiss)

    def expand(self):
        if self.expanded or self.transitioning_out:
            return
        bui.getsound('deek').play()
        self.expanded = True
        self.reset_timer()
        self.create_action_btn()
        if not self.wave_timer:
            self.wave_timer = bui.AppTimer(1 / 60, self.wave_step, repeat=True)
        self.animate_to(expand_target=1.0)

    def press_collapse(self):
        bui.getsound('deek').play()
        self.collapse()

    def collapse(self):
        if not self.expanded or self.transitioning_out:
            return
        self.expanded = False
        self.reset_timer()
        self.destroy_action_btn()
        self.animate_to(expand_target=0.0)

    def press_action(self):
        bui.getsound('deek').play()
        if self.on_action_call:
            self.on_action_call()
        self.dismiss()

    def dismiss(self):
        if self.transitioning_out:
            return
        self.transitioning_out = True
        self.auto_timer = None
        self.wave_timer = None
        self.destroy_action_btn()
        self.animate_to(slide_target=0.0, expand_target=0.0)

    def animate_to(self, slide_target: float | None = None, expand_target: float | None = None):
        if slide_target is not None:
            self.slide_start = self.slide_t
            self.slide_target = slide_target
            self.slide_idx = 0
        if expand_target is not None:
            self.expand_start = self.expand_t
            self.expand_target = expand_target
            self.expand_idx = 0

        if not self.anim_timer:
            self.anim_timer = bui.AppTimer(1 / 60, self.anim_step, repeat=True)

    def wave_step(self):
        if not self.root.exists() or not self.expanded:
            self.wave_timer = None
            return
        self.wave_idx += 1
        self.update_progress_bar()

    def update_progress_bar(self):
        w = self.lerp(self.w_min, self.w_max, self.expand_t)
        cur_track_w = max(0.0, w - 90.0)
        e_alpha = max(0.0, (self.expand_t - 0.45) / 0.55)

        loop = 80
        t = (self.wave_idx % loop) / float(loop)
        head_t = self.ease_out(min(1.0, t * 1.5))
        tail_t = self.ease_out(max(0.0, (t - 0.25) * 1.33))

        head = self.lerp(0.0, 1.0, head_t)
        tail = self.lerp(0.0, 1.0, tail_t)

        fill_x = 45.0 + cur_track_w * tail
        fill_w = max(0.0, cur_track_w * (head - tail))

        bui.imagewidget(
            self.prog_track,
            position=(45.0, 52.0),
            size=(cur_track_w, 3.5),
            opacity=e_alpha * 0.45
        )
        bui.imagewidget(
            self.prog_fill,
            position=(fill_x, 52.0),
            size=(fill_w, 3.5),
            opacity=e_alpha
        )

    def anim_step(self):
        if not self.root.exists() or getattr(self.parent, 'transitioning_out', False):
            self.anim_timer = None
            return

        moving_slide = self.slide_t != self.slide_target
        moving_expand = self.expand_t != self.expand_target

        if moving_slide:
            self.slide_idx += 1
            st = min(1.0, self.slide_idx / self.slide_duration)
            eased_st = self.ease_out(st)
            self.slide_t = self.lerp(self.slide_start, self.slide_target, eased_st)

        if moving_expand:
            self.expand_idx += 1
            et = min(1.0, self.expand_idx / self.expand_duration)
            eased_et = self.ease_out(et)
            self.expand_t = self.lerp(self.expand_start, self.expand_target, eased_et)

        self.anim_apply()

        if not moving_slide and not moving_expand:
            self.anim_timer = None
            if self.slide_t <= 0.0 and self.transitioning_out:
                self.delete()

    def anim_apply(self):
        w = self.lerp(self.w_min, self.w_max, self.expand_t)
        h = self.lerp(self.h_min, self.h_max, self.expand_t)
        cr = self.lerp(self.cr_min, self.cr_max, self.expand_t)
        cy = 60.0 * max(0.0, 1.0 - self.expand_t * 2.5)

        if self._has_stack_offset:
            bui.containerwidget(self.root, size=(w, h))
        else:
            anchor_top = self.lerp(self.hidden_top, self.visible_top, self.slide_t)
            x = self.screen_cx - w / 2.0
            y = anchor_top - h + self.expand_lift * self.expand_t
            bui.containerwidget(self.root, position=(x, y), size=(w, h))

        bui.imagewidget(self.c_tl, position=(0, cy + h - cr * 2.0), size=(cr * 2.0, cr * 2.0))
        bui.imagewidget(self.c_tr, position=(w - cr * 2.0, cy + h - cr * 2.0), size=(cr * 2.0, cr * 2.0))
        bui.imagewidget(self.c_bl, position=(0, cy), size=(cr * 2.0, cr * 2.0))
        bui.imagewidget(self.c_br, position=(w - cr * 2.0, cy), size=(cr * 2.0, cr * 2.0))
        bui.imagewidget(self.r_h, position=(cr, cy), size=(max(0.0, w - cr * 2.0), h))
        bui.imagewidget(self.r_l, position=(0, cy + cr), size=(cr, max(0.0, h - cr * 2.0)))
        bui.imagewidget(self.r_r, position=(w - cr, cy + cr), size=(cr, max(0.0, h - cr * 2.0)))

        c_alpha = max(0.0, 1.0 - self.expand_t * 2.5)
        bui.imagewidget(self.compact_icon, position=(14.0, cy + self.h_min / 2.0 - 5.0), opacity=c_alpha)
        bui.imagewidget(self.compact_wave, position=(w - 22.0, cy + self.h_min / 2.0 - 4.0), opacity=c_alpha)
        bui.textwidget(self.compact_text, position=(-11.0, cy), color=(0.95, 0.95, 0.95, c_alpha))
        bui.buttonwidget(
            self.compact_sensor,
            position=(0, cy),
            size=(w if not self.expanded else 0.0, h if not self.expanded else 0.0)
        )

        e_alpha = max(0.0, (self.expand_t - 0.5) / 0.5)
        slide_f = max(0.0, (self.expand_t - 0.45) / 0.55)
        slide_x = (1.0 - self.ease_out(slide_f)) * 14.0

        title_pos_x = self.title_x + slide_x
        desc_pos_x = self.desc_x + slide_x

        max_t_w = max(1.0, (w - 50.0 - slide_x - 18.0) / self.title_scale)
        max_d_w = max(1.0, (w - 50.0 - slide_x - 18.0) / self.desc_scale)

        bui.imagewidget(self.expanded_icon, position=(20.0, h - 44.0), opacity=e_alpha)
        bui.textwidget(
            self.expanded_title,
            position=(title_pos_x, h - 38.0),
            maxwidth=max_t_w,
            color=(1.0, 1.0, 1.0, e_alpha)
        )
        bui.textwidget(
            self.expanded_desc,
            position=(desc_pos_x, h - 70.0),
            maxwidth=max_d_w,
            color=(0.65, 0.65, 0.68, e_alpha)
        )
        bui.buttonwidget(
            self.title_sensor,
            position=(0, h - 46.0),
            size=(w if self.expanded else 0.0, 46.0 if self.expanded else 0.0)
        )

        self.update_progress_bar()

        if self.expanded_btn:
            bui.buttonwidget(
                self.expanded_btn,
                position=(45.0, 14.0),
                size=(max(0.0, w - 90.0), 30.0),
                opacity=e_alpha,
                textcolor=(1.0, 1.0, 1.0, e_alpha)
            )

    def poll(self):
        if not self.root.exists() or getattr(self.parent, 'transitioning_out', False):
            self.poll_timer = None
            return

        if self.expanded and hasattr(self.parent, 'get_selected_child'):
            if self.parent.get_selected_child() != self.root:
                self.collapse()

    def delete(self):
        self.anim_timer = None
        self.auto_timer = None
        self.wave_timer = None
        self.poll_timer = None
        self.destroy_action_btn()
        self.root.delete()

class ActionSheet(Widget):
    """
    A bottom action menu with a detached cancel card

    parent: The current container
    items: List of tuples (label, callback, is_destructive)
    title: Optional header title
    text: Optional header message
    cancel_label: Cancel button label
    cancel_callback: Cancel callback
    """

    def __init__(
        self,
        parent: bui.Widget,
        items: list[tuple[str, 'Callable | None', bool]],
        title: str | None = None,
        text: str | None = None,
        cancel_label: str = 'Cancel',
        cancel_callback: 'Callable | None' = None,
        current_option: str | None = None
    ):
        super().__init__()
        self.parent = parent
        self.items = list(items)
        self.cancel_callback = cancel_callback
        self.current_index = -1
        if current_option is not None:
            for i, item in enumerate(self.items):
                if item[0] == current_option:
                    self.items.insert(0, self.items.pop(i))
                    self.current_index = 0
                    break

        cent = parent.get_screen_space_center()
        virt = bui.get_virtual_screen_size()
        # hack
        that = (hack := bui.textwidget(parent=parent, size=(0, 0))).get_screen_space_center()
        hack.delete()
        pize = ((cent[0] - that[0]) * 2.0, (cent[1] - that[1]) * 2.0)

        sheet_w = min(420.0, virt[0] * 0.9)
        self.sheet_w = sheet_w
        row_h = 48.0
        cancel_h = 48.0
        gap = 10.0
        cr = 14.0

        header_h = 0.0
        if title or text:
            header_h = 46.0 if (title and text) else 36.0

        card_h = header_h + len(items) * row_h
        total_h = card_h + gap + cancel_h + 16.0
        self.total_h = total_h

        base_x = -virt[0] / 2.0 + pize[0] / 2.0 - cent[0]
        base_y = -virt[1] / 2.0 + pize[1] / 2.0 - cent[1]
        self.root_x = base_x + (virt[0] - sheet_w) / 2.0
        self.start_y = base_y - total_h - 20.0
        self.target_y = base_y + 16.0
        self.cur_y = self.start_y

        dimmer_w = virt[0] * 2.5
        dimmer_h = virt[1] * 2.5
        dim_x = (sheet_w - dimmer_w) / 2.0
        dim_y = -dimmer_h / 2.0

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=(sheet_w, total_h),
            position=(self.root_x, self.start_y),
            background=False
        )
        # dimmer
        self.dimmer = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            size=(dimmer_w, dimmer_h),
            position=(dim_x, dim_y),
            color=(0.0, 0.0, 0.0),
            opacity=0.0
        )
        # backdrop
        bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=(dimmer_w, dimmer_h),
            position=(dim_x, dim_y),
            on_activate_call=self.dismiss
        )

        card_y = cancel_h + gap
        card_col = (0.95, 0.95, 0.96)
        # topleft
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, card_y + card_h - cr * 2.0),
            size=(cr * 2.0, cr * 2.0),
            color=card_col
        )
        # topright
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(sheet_w - cr * 2.0, card_y + card_h - cr * 2.0),
            size=(cr * 2.0, cr * 2.0),
            color=card_col
        )
        # botleft
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, card_y),
            size=(cr * 2.0, cr * 2.0),
            color=card_col
        )
        # botright
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(sheet_w - cr * 2.0, card_y),
            size=(cr * 2.0, cr * 2.0),
            color=card_col
        )
        # cardh
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(cr, card_y),
            size=(sheet_w - cr * 2.0, card_h),
            color=card_col
        )
        # cardv
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(0, card_y + cr),
            size=(sheet_w, card_h - cr * 2.0),
            color=card_col
        )

        curr_y = card_y + card_h
        if title or text:
            if title:
                curr_y -= 22.0
                # title
                bui.textwidget(
                    parent=self.root,
                    position=(0, curr_y),
                    size=(sheet_w, 20.0),
                    text=title,
                    scale=0.75,
                    v_align='center',
                    h_align='center',
                    color=(0.35, 0.35, 0.38),
                    maxwidth=sheet_w - 30.0
                )
            if text:
                curr_y -= 18.0
                # desc
                bui.textwidget(
                    parent=self.root,
                    position=(0, curr_y),
                    size=(sheet_w, 18.0),
                    text=text,
                    scale=0.65,
                    v_align='center',
                    h_align='center',
                    color=(0.55, 0.55, 0.58),
                    maxwidth=sheet_w - 30.0
                )
            curr_y -= 6.0

        self.item_widgets = []
        for i, (label, callback, is_destructive) in enumerate(self.items):
            curr_y -= row_h
            # divider
            bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                size=(sheet_w, 0.8),
                position=(0, curr_y + row_h),
                color=(0.82, 0.82, 0.84)
            )
            col = (0.92, 0.20, 0.18) if is_destructive else (0.0, 0.47, 0.95)
            # action
            self.item_widgets.append(bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('empty'),
                color=(1.0, 1.0, 1.0),
                textcolor=col,
                enable_sound=False,
                size=(sheet_w, row_h),
                position=(0, curr_y),
                label=label,
                on_activate_call=bui.CallPartial(self.press, callback, i)
            ))
            if i == self.current_index:
                icon_size = row_h - 18.0
                bui.imagewidget(
                    parent=self.root,
                    texture=bui.gettexture('achievementCrossHair'),
                    size=(icon_size, icon_size),
                    position=(
                        sheet_w - icon_size - 14.0,
                        curr_y + (row_h - icon_size) * 0.5,
                    ),
                    color=(0.6, 0.3, 1.0),
                )

        cancel_col = (1.0, 1.0, 1.0)
        # cancell
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(cancel_h, cancel_h),
            color=cancel_col
        )
        # cancelr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(sheet_w - cancel_h, 0),
            size=(cancel_h, cancel_h),
            color=cancel_col
        )
        # cancelm
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(cancel_h / 2.0, 0),
            size=(sheet_w - cancel_h, cancel_h),
            color=cancel_col
        )
        # cancel
        bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            textcolor=(0.0, 0.47, 0.95),
            enable_sound=False,
            size=(sheet_w, cancel_h),
            position=(0, 0),
            label=cancel_label,
            on_activate_call=bui.CallPartial(self.press, self.cancel_callback)
        )

        self.anim_finish = None
        self.keep_open = False
        self.pressed_widget = None
        self.anim_in()

    def press(self, callback: 'Callable | None', index: 'int | None' = None):
        bui.getsound('deek').play()
        self.pressed_widget = None
        if index is not None and index < len(self.item_widgets):
            widget = self.item_widgets[index]
            if widget.exists():
                self.pressed_widget = widget
        if callback:
            callback()
        if self.keep_open:
            return
        self.dismiss()

    def anim_in(self):
        self.anim_start = self.start_y
        self.anim_end = self.target_y
        self.anim_fire()

    def anim_out(self):
        self.anim_start = self.cur_y
        self.anim_end = self.start_y
        self.anim_fire()

    def anim_fire(self):
        self.anim_duration = 14
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(1 / 60, self.anim_step, repeat=True)

    def anim_step(self):
        if not self.root.exists():
            self.anim_timer = None
            return

        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.cur_y = self.anim_end
            self.anim_apply()
            if self.anim_finish:
                self.anim_finish()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.cur_y = self.lerp(self.anim_start, self.anim_end, eased_t)
        self.anim_apply()

    def anim_apply(self):
        bui.containerwidget(self.root, position=(self.root_x, self.cur_y))
        span = self.target_y - self.start_y
        ratio = (self.cur_y - self.start_y) / span if span else 1.0
        bui.imagewidget(self.dimmer, opacity=max(0.0, min(0.4, ratio * 0.4)))

    def dismiss(self):
        if self.transitioning_out:
            return
        bui.getsound('deek').play()
        self.transitioning_out = True
        self.anim_finish = self.delete
        self.anim_out()

    def delete(self):
        self.anim_timer = None
        self.root.delete()

class SegmentedControl(Widget):
    """
    A sliding capsule tab selector

    parent: The current container
    segments: List of segment labels
    selected_index: Starting segment index
    position: Where it sits
    size: Selector size
    color: Track background color
    thumb_color: Active pill color
    on_value_change: Change callback
    """

    def __init__(
        self,
        parent: bui.Widget,
        segments: list[str],
        selected_index: int = 0,
        position: tuple[float, float] = (0, 0),
        size: tuple[float, float] = (300, 36),
        color: tuple[float, float, float] = (0.88, 0.88, 0.90),
        thumb_color: tuple[float, float, float] = (1.0, 1.0, 1.0),
        on_value_change: 'Callable[[int, str], None] | None' = None
    ):
        super().__init__()
        self.parent = parent
        self.segments = segments or ['']
        self.selected_index = max(0, min(selected_index, len(self.segments) - 1))
        self.size = size
        self.color = color
        self.thumb_color = thumb_color
        self.on_value_change = on_value_change

        self.border_thick = 1.2
        self.inset = 3.0
        self.pill_h = size[1] - self.inset * 2.0
        self.seg_w = (size[0] - self.inset * 2.0) / len(self.segments)

        self.cur_x = self.inset + self.selected_index * self.seg_w
        self.src_x = self.cur_x
        self.tar_x = self.cur_x
        self.anim_timer = None

        inner_h = size[1] - self.border_thick * 2.0
        inner_w = size[0] - self.border_thick * 2.0
        t_h = inner_h - 0.6

        border_col = (0.0, 0.0, 0.0)

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )
        # borderl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(size[1], size[1]),
            color=border_col
        )
        # borderr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(size[0] - size[1], 0),
            size=(size[1], size[1]),
            color=border_col
        )
        # borderm
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(size[1] / 2.0, 0),
            size=(size[0] - size[1], size[1]),
            color=border_col
        )
        # trackl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(self.border_thick, self.border_thick),
            size=(inner_h, inner_h),
            color=self.color
        )
        # trackr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(size[0] - self.border_thick - inner_h, self.border_thick),
            size=(inner_h, inner_h),
            color=self.color
        )
        # trackm
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(self.border_thick + inner_h / 2.0, self.border_thick),
            size=(inner_w - inner_h, t_h),
            color=self.color
        )
        # thumbl
        self.thumb_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(self.cur_x, self.inset),
            size=(self.pill_h, self.pill_h),
            color=self.thumb_color
        )
        # thumbr
        self.thumb_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(self.cur_x + self.seg_w - self.pill_h, self.inset),
            size=(self.pill_h, self.pill_h),
            color=self.thumb_color
        )
        # thumbm
        self.thumb_m = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(self.cur_x + self.pill_h / 2.0, self.inset),
            size=(self.seg_w - self.pill_h, self.pill_h),
            color=self.thumb_color
        )

        self.labels = []
        for i, text in enumerate(self.segments):
            seg_x = self.inset + i * self.seg_w
            col = (0.08, 0.08, 0.08) if i == self.selected_index else (0.45, 0.45, 0.48)
            # label
            lbl = bui.textwidget(
                parent=self.root,
                position=(seg_x, 0),
                size=(self.seg_w, size[1]),
                text=text,
                scale=0.82,
                v_align='center',
                h_align='center',
                color=col,
                maxwidth=self.seg_w - 6.0
            )
            self.labels.append(lbl)
            # sensor
            bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('empty'),
                enable_sound=False,
                label='',
                size=(self.seg_w, size[1]),
                position=(seg_x, 0),
                on_activate_call=bui.CallPartial(self.select, i)
            )

    def select(self, index: int):
        if index == self.selected_index:
            return
        bui.getsound('deek').play()
        self.selected_index = index
        self.src_x = self.cur_x
        self.tar_x = self.inset + index * self.seg_w

        for i, lbl in enumerate(self.labels):
            col = (0.08, 0.08, 0.08) if i == index else (0.45, 0.45, 0.48)
            bui.textwidget(lbl, color=col)

        self.anim_fire()
        if self.on_value_change:
            self.on_value_change(index, self.segments[index])

    def anim_fire(self):
        self.anim_duration = 12
        self.anim_indx = 0
        self.anim_timer = bui.AppTimer(1 / 60, self.anim_step, repeat=True)

    def anim_step(self):
        if not self.root.exists() or getattr(self.parent, 'transitioning_out', False):
            self.anim_timer = None
            return

        self.anim_indx += 1
        if self.anim_indx > self.anim_duration:
            self.anim_timer = None
            self.cur_x = self.tar_x
            self.anim_apply()
            return

        t = self.anim_indx / self.anim_duration
        eased_t = self.ease_out(t)
        self.cur_x = self.lerp(self.src_x, self.tar_x, eased_t)
        self.anim_apply()

    def anim_apply(self):
        bui.imagewidget(self.thumb_l, position=(self.cur_x, self.inset))
        bui.imagewidget(
            self.thumb_r,
            position=(self.cur_x + self.seg_w - self.pill_h, self.inset)
        )
        bui.imagewidget(
            self.thumb_m,
            position=(self.cur_x + self.pill_h / 2.0, self.inset)
        )

    def delete(self):
        self.anim_timer = None
        self.root.delete()

class ColorSlider(Widget):
    """
    A dual capsule slider for hue and brightness

    parent: The current container
    position: Where it sits
    size: Card size
    hue: Starting hue
    val: Starting brightness
    segments: Visual and sensor resolution
    on_color_change: Color callback
    bg_color: Inner card background color
    """
    def __init__(
        self,
        parent: bui.Widget,
        position: tuple[float, float] = (0, 0),
        size: tuple[float, float] = (500, 124),
        hue: float = 0.0,
        val: float = 1.0,
        segments: int = 90,
        on_color_change: 'Callable[[tuple[float, float, float]], None] | None' = None,
        bg_color: tuple[float, float, float] = (1, 1, 1)
    ):
        super().__init__()
        self.parent = parent
        self.size = size
        self.hue = hue
        self.val = val
        self.segments = max(10, segments)
        self.on_color_change = on_color_change
        self.bg_color = bg_color

        self.anim_hue_timer = None
        self.anim_val_timer = None

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )

        pize = self.size
        cr = 22.0
        bth = 1.5

        # ctl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, pize[1] - cr * 2),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # ctr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - cr * 2, pize[1] - cr * 2),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # cbl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # cbr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - cr * 2, 0),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # cardh
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(cr, 0),
            size=(pize[0] - cr * 2, pize[1]),
            color=(0, 0, 0)
        )
        # cardv
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(0, cr),
            size=(pize[0], pize[1] - cr * 2),
            color=(0, 0, 0)
        )

        icr = cr - bth
        # fctl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(bth, pize[1] - bth - icr * 2),
            size=(icr * 2, icr * 2),
            color=self.bg_color
        )
        # fctr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - bth - icr * 2, pize[1] - bth - icr * 2),
            size=(icr * 2, icr * 2),
            color=self.bg_color
        )
        # fcbl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(bth, bth),
            size=(icr * 2, icr * 2),
            color=self.bg_color
        )
        # fcbr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - bth - icr * 2, bth),
            size=(icr * 2, icr * 2),
            color=self.bg_color
        )
        # fcardh
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(bth + icr, bth),
            size=(pize[0] - (bth + icr) * 2, pize[1] - bth * 2),
            color=self.bg_color
        )
        # fcardv
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(bth, bth + icr),
            size=(pize[0] - bth * 2, pize[1] - (bth + icr) * 2),
            color=self.bg_color
        )

        pad_x = 22.0
        cw = pize[0] - pad_x * 2
        ch = 34.0
        self.cw = cw
        self.ch = ch
        self.pad_x = pad_x

        y_top = pize[1] - ch - 18.0
        y_bot = 18.0
        self.y_top = y_top
        self.y_bot = y_bot

        self.build_capsule(pad_x, y_top, cw, ch)
        self.build_capsule(pad_x, y_bot, cw, ch)

        bar_x = pad_x + bth + (ch - bth * 2) / 2
        bar_w = cw - bth * 2 - (ch - bth * 2)
        self.bar_x = bar_x
        self.bar_w = bar_w

        # capl
        self.hue_cap_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pad_x + bth, y_top + bth),
            size=(ch - bth * 2, ch - bth * 2),
            color=self.hsv_to_rgb(0.0, 1.0, 1.0)
        )
        # capr
        self.hue_cap_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pad_x + cw - ch + bth, y_top + bth),
            size=(ch - bth * 2, ch - bth * 2),
            color=self.hsv_to_rgb(1.0, 1.0, 1.0)
        )

        # hueslices
        sw = bar_w / self.segments
        self.hue_slices = []
        for i in range(self.segments):
            col = self.hsv_to_rgb(i / self.segments, 1.0, 1.0)
            sl = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                position=(bar_x + i * sw, y_top + bth),
                size=(sw + 0.5, ch - bth * 2),
                color=col
            )
            self.hue_slices.append(sl)

        # valcapl
        self.val_cap_l = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pad_x + bth, y_bot + bth),
            size=(ch - bth * 2, ch - bth * 2),
            color=(0, 0, 0)
        )
        # valcapr
        self.val_cap_r = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pad_x + cw - ch + bth, y_bot + bth),
            size=(ch - bth * 2, ch - bth * 2),
            color=self.hsv_to_rgb(self.hue, 1.0, 1.0)
        )

        # valslices
        self.val_slices = []
        for i in range(self.segments):
            col = self.hsv_to_rgb(self.hue, 1.0, i / self.segments)
            sl = bui.imagewidget(
                parent=self.root,
                texture=bui.gettexture('white'),
                position=(bar_x + i * sw, y_bot + bth),
                size=(sw + 0.5, ch - bth * 2),
                color=col
            )
            self.val_slices.append(sl)

        sel_sz = ch + 4.0
        self.sel_sz = sel_sz

        # hueselborder
        self.h_sel_out = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=self.calc_sel_pos(self.hue, y_top),
            size=(sel_sz, sel_sz),
            color=(0, 0, 0)
        )
        # hueselring
        self.h_sel_mid = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=self.calc_sel_inner(self.hue, y_top, 2.0),
            size=(sel_sz - 4.0, sel_sz - 4.0),
            color=(1, 1, 1)
        )
        # hueseldot
        self.h_sel_in = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=self.calc_sel_inner(self.hue, y_top, 4.0),
            size=(sel_sz - 8.0, sel_sz - 8.0),
            color=self.hsv_to_rgb(self.hue, 1.0, 1.0)
        )

        # valselborder
        self.v_sel_out = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=self.calc_sel_pos(self.val, y_bot),
            size=(sel_sz, sel_sz),
            color=(0, 0, 0)
        )
        # valselring
        self.v_sel_mid = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=self.calc_sel_inner(self.val, y_bot, 2.0),
            size=(sel_sz - 4.0, sel_sz - 4.0),
            color=(1, 1, 1)
        )
        # valseldot
        self.v_sel_in = bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=self.calc_sel_inner(self.val, y_bot, 4.0),
            size=(sel_sz - 8.0, sel_sz - 8.0),
            color=self.get_color()
        )

        # huesensors
        sensor_w = cw / self.segments
        for i in range(self.segments):
            bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('empty'),
                enable_sound=False,
                label='',
                size=(sensor_w, ch),
                position=(pad_x + i * sensor_w, y_top),
                on_activate_call=bui.CallPartial(self.seek_hue, i)
            )

        # valsensors
        for i in range(self.segments):
            bui.buttonwidget(
                parent=self.root,
                texture=bui.gettexture('empty'),
                enable_sound=False,
                label='',
                size=(sensor_w, ch),
                position=(pad_x + i * sensor_w, y_bot),
                on_activate_call=bui.CallPartial(self.seek_val, i)
            )

    @staticmethod
    def hsv_to_rgb(h, s, v):
        i = int(h * 6.0)
        f = (h * 6.0) - i
        p = v * (1.0 - s)
        q = v * (1.0 - s * f)
        t = v * (1.0 - s * (1.0 - f))
        i = i % 6
        if i == 0: return (v, t, p)
        if i == 1: return (q, v, p)
        if i == 2: return (p, v, t)
        if i == 3: return (p, q, v)
        if i == 4: return (t, p, v)
        if i == 5: return (v, p, q)

    def get_color(self):
        return self.hsv_to_rgb(self.hue, 1.0, self.val)

    def build_capsule(self, x, y, w, h):
        bth = 1.5
        # border
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(x, y),
            size=(h, h),
            color=(0, 0, 0)
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(x + w - h, y),
            size=(h, h),
            color=(0, 0, 0)
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(x + h / 2, y),
            size=(w - h, h),
            color=(0, 0, 0)
        )
        # body
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(x + bth, y + bth),
            size=(h - bth * 2, h - bth * 2),
            color=(1, 1, 1)
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(x + w - h + bth, y + bth),
            size=(h - bth * 2, h - bth * 2),
            color=(1, 1, 1)
        )
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(x + h / 2, y + bth),
            size=(w - h, h - bth * 2),
            color=(1, 1, 1)
        )

    def calc_sel_pos(self, val, y):
        cx = self.bar_x + self.bar_w * val
        cy = y + self.ch / 2
        return (cx - self.sel_sz / 2, cy - self.sel_sz / 2)

    def calc_sel_inner(self, val, y, inset):
        cx = self.bar_x + self.bar_w * val
        cy = y + self.ch / 2
        sz = self.sel_sz - inset * 2
        return (cx - sz / 2, cy - sz / 2)

    def seek_hue(self, indx):
        bui.getsound('deek').play()
        target = (indx + 0.5) / self.segments
        if self.anim_hue_timer is not None:
            self.anim_hue_timer = None
            self.hue = self.anim_hue_target
        self.anim_hue_start = self.hue
        self.anim_hue_target = target
        self.anim_hue_indx = 0
        self.anim_hue_dur = 22
        self.anim_hue_timer = bui.AppTimer(1 / 60, self.anim_hue_step, repeat=True)

    def anim_hue_step(self):
        if not self: return
        self.anim_hue_indx += 1
        if self.anim_hue_indx > self.anim_hue_dur:
            self.anim_hue_timer = None
            self.set_hue(self.anim_hue_target, fire=True)
            return
        t = self.anim_hue_indx / self.anim_hue_dur
        self.set_hue(self.lerp(self.anim_hue_start, self.anim_hue_target, self.ease_out(t)))

    def set_hue(self, val, fire=False):
        self.hue = max(0.0, min(1.0, val))
        bui.imagewidget(self.h_sel_out, position=self.calc_sel_pos(self.hue, self.y_top))
        bui.imagewidget(self.h_sel_mid, position=self.calc_sel_inner(self.hue, self.y_top, 2.0))
        bui.imagewidget(
            self.h_sel_in,
            position=self.calc_sel_inner(self.hue, self.y_top, 4.0),
            color=self.hsv_to_rgb(self.hue, 1.0, 1.0)
        )
        bui.imagewidget(self.val_cap_r, color=self.hsv_to_rgb(self.hue, 1.0, 1.0))
        for i, s in enumerate(self.val_slices):
            col = self.hsv_to_rgb(self.hue, 1.0, i / self.segments)
            bui.imagewidget(s, color=col)
        bui.imagewidget(self.v_sel_in, color=self.get_color())
        if fire and self.on_color_change:
            self.on_color_change(self.get_color())

    def seek_val(self, indx):
        bui.getsound('deek').play()
        target = (indx + 0.5) / self.segments
        if self.anim_val_timer is not None:
            self.anim_val_timer = None
            self.val = self.anim_val_target
        self.anim_val_start = self.val
        self.anim_val_target = target
        self.anim_val_indx = 0
        self.anim_val_dur = 22
        self.anim_val_timer = bui.AppTimer(1 / 60, self.anim_val_step, repeat=True)

    def anim_val_step(self):
        if not self: return
        self.anim_val_indx += 1
        if self.anim_val_indx > self.anim_val_dur:
            self.anim_val_timer = None
            self.set_val(self.anim_val_target, fire=True)
            return
        t = self.anim_val_indx / self.anim_val_dur
        self.set_val(self.lerp(self.anim_val_start, self.anim_val_target, self.ease_out(t)))

    def set_val(self, val, fire=False):
        self.val = max(0.0, min(1.0, val))
        bui.imagewidget(self.v_sel_out, position=self.calc_sel_pos(self.val, self.y_bot))
        bui.imagewidget(self.v_sel_mid, position=self.calc_sel_inner(self.val, self.y_bot, 2.0))
        bui.imagewidget(
            self.v_sel_in,
            position=self.calc_sel_inner(self.val, self.y_bot, 4.0),
            color=self.get_color()
        )
        if fire and self.on_color_change:
            self.on_color_change(self.get_color())

    def delete(self):
        self.anim_hue_timer = None
        self.anim_val_timer = None
        self.root.delete()

class Stepper(Widget):
    """
    A bordered counter or list cycler with step buttons

    parent: The current container
    position: Where it sits
    size: Box size
    style: Numeric or list style
    value: Starting count
    min_val: Minimum limit
    max_val: Maximum limit
    step: Adjustment step
    choices: Options for list style
    selected_index: Starting list index
    on_value_change: Change callback
    """
    class Style:
        NUMERIC = 1
        LIST = 2

    def __init__(
        self,
        parent: bui.Widget,
        position: tuple[float, float] = (0, 0),
        size: tuple[float, float] = (190, 44),
        style: int = Style.NUMERIC,
        value: int = 1,
        min_val: int = 0,
        max_val: int = 99,
        step: int = 1,
        choices: list[str] | None = None,
        selected_index: int = 0,
        on_value_change: 'Callable[[int | str], None] | None' = None
    ):
        super().__init__()
        self.parent = parent
        self.size = size
        self.style = Stepper.Style.LIST if choices or style == Stepper.Style.LIST else Stepper.Style.NUMERIC
        self.value = value
        self.min_val = min_val
        self.max_val = max_val
        self.step = step
        self.choices = choices or ['']
        self.index = max(0, min(selected_index, len(self.choices) - 1))
        self.on_value_change = on_value_change

        # root
        self.root = bui.containerwidget(
            parent=parent,
            size=size,
            background=False,
            position=position
        )

        pize = self.size
        cr = 12.0
        bth = 1.5

        # ctl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, pize[1] - cr * 2),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # ctr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - cr * 2, pize[1] - cr * 2),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # cbl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(0, 0),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # cbr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - cr * 2, 0),
            size=(cr * 2, cr * 2),
            color=(0, 0, 0)
        )
        # cardh
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(cr, 0),
            size=(pize[0] - cr * 2, pize[1]),
            color=(0, 0, 0)
        )
        # cardv
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(0, cr),
            size=(pize[0], pize[1] - cr * 2),
            color=(0, 0, 0)
        )

        icr = cr - bth
        # fctl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(bth, pize[1] - bth - icr * 2),
            size=(icr * 2, icr * 2),
            color=(1, 1, 1)
        )
        # fctr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - bth - icr * 2, pize[1] - bth - icr * 2),
            size=(icr * 2, icr * 2),
            color=(1, 1, 1)
        )
        # fcbl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(bth, bth),
            size=(icr * 2, icr * 2),
            color=(1, 1, 1)
        )
        # fcbr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('circle'),
            position=(pize[0] - bth - icr * 2, bth),
            size=(icr * 2, icr * 2),
            color=(1, 1, 1)
        )
        # fcardh
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(bth + icr, bth),
            size=(pize[0] - (bth + icr) * 2, pize[1] - bth * 2),
            color=(1, 1, 1)
        )
        # fcardv
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(bth, bth + icr),
            size=(pize[0] - bth * 2, pize[1] - (bth + icr) * 2),
            color=(1, 1, 1)
        )

        btn_w = pize[1] * 1.05
        mid_w = pize[0] - btn_w * 2

        # divl
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(btn_w, bth),
            size=(1.2, pize[1] - bth * 2),
            color=(0.82, 0.82, 0.84)
        )
        # divr
        bui.imagewidget(
            parent=self.root,
            texture=bui.gettexture('white'),
            position=(pize[0] - btn_w, bth),
            size=(1.2, pize[1] - bth * 2),
            color=(0.82, 0.82, 0.84)
        )

        is_list = self.style == Stepper.Style.LIST
        minus_txt = special_char(bui.SpecialChar.DOWN_ARROW) if is_list else '-'
        plus_txt = special_char(bui.SpecialChar.UP_ARROW) if is_list else '+'
        sym_sc = 0.85 if is_list else 1.35
        cur_txt = self.choices[self.index] if is_list else str(self.value)

        # minustxt
        self.minus_lbl = bui.textwidget(
            parent=self.root,
            position=(0, 0),
            size=(btn_w, pize[1]),
            text=minus_txt,
            scale=sym_sc,
            v_align='center',
            h_align='center',
            color=(0.1, 0.1, 0.1)
        )
        # plustxt
        self.plus_lbl = bui.textwidget(
            parent=self.root,
            position=(pize[0] - btn_w, 0),
            size=(btn_w, pize[1]),
            text=plus_txt,
            scale=sym_sc,
            v_align='center',
            h_align='center',
            color=(0.1, 0.1, 0.1)
        )
        # valtxt
        self.val_lbl = bui.textwidget(
            parent=self.root,
            position=(btn_w, 0),
            size=(mid_w, pize[1]),
            text=cur_txt,
            scale=0.9 if is_list else 1.05,
            v_align='center',
            h_align='center',
            color=(0.1, 0.1, 0.1),
            maxwidth=mid_w - 6.0
        )

        # minusbtn
        bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=(btn_w, pize[1]),
            position=(0, 0),
            on_activate_call=self.dec,
            repeat=True
        )
        # plusbtn
        bui.buttonwidget(
            parent=self.root,
            texture=bui.gettexture('empty'),
            enable_sound=False,
            label='',
            size=(btn_w, pize[1]),
            position=(pize[0] - btn_w, 0),
            on_activate_call=self.inc,
            repeat=True
        )

        self.update_ui()

    def update_ui(self):
        if self.style == Stepper.Style.LIST:
            bui.textwidget(self.val_lbl, text=self.choices[self.index])
            at_min = self.index <= 0
            at_max = self.index >= len(self.choices) - 1
        else:
            bui.textwidget(self.val_lbl, text=str(self.value))
            at_min = self.value <= self.min_val
            at_max = self.value >= self.max_val

        min_col = (0.6, 0.6, 0.6) if at_min else (0.1, 0.1, 0.1)
        plus_col = (0.6, 0.6, 0.6) if at_max else (0.1, 0.1, 0.1)
        bui.textwidget(self.minus_lbl, color=min_col)
        bui.textwidget(self.plus_lbl, color=plus_col)

    def dec(self):
        if self.style == Stepper.Style.LIST:
            if self.index <= 0: return
            bui.getsound('deek').play()
            self.index -= 1
            self.update_ui()
            if self.on_value_change:
                self.on_value_change(self.choices[self.index])
        else:
            if self.value <= self.min_val: return
            bui.getsound('deek').play()
            self.value = max(self.min_val, self.value - self.step)
            self.update_ui()
            if self.on_value_change:
                self.on_value_change(self.value)

    def inc(self):
        if self.style == Stepper.Style.LIST:
            if self.index >= len(self.choices) - 1: return
            bui.getsound('deek').play()
            self.index += 1
            self.update_ui()
            if self.on_value_change:
                self.on_value_change(self.choices[self.index])
        else:
            if self.value >= self.max_val: return
            bui.getsound('deek').play()
            self.value = min(self.max_val, self.value + self.step)
            self.update_ui()
            if self.on_value_change:
                self.on_value_change(self.value)

    def set_value(self, val: int):
        self.value = max(self.min_val, min(self.max_val, val))
        self.update_ui()

    def set_index(self, indx: int):
        self.index = max(0, min(len(self.choices) - 1, indx))
        self.update_ui()

    def delete(self):
        self.root.delete()

class DemoWindow:
    """
    A scratch window that shows off every widget style side by side

    src: Widget to transition from
    """
    def __init__(self, src=None):
        # root
        y = 310
        self.parent = bui.get_special_widget(
            'overlay_stack'
        )
        self.root = bui.containerwidget(
            parent=self.parent,
            transition=(
                src
                and 'in_scale'
                or 'in_left'
            ),
            size=(600,y),
            scale_origin_stack_offset=(
                src and
                src.get_screen_space_center()
                or (0,0)
            ),
            color=(1.2,1.2,1.2)
        )
        # close
        bui.containerwidget(
            self.root,
            cancel_button=(
                bui.buttonwidget(
                    parent=self.root,
                    size=(50,50),
                    position=(50,y-75),
                    label=special_char(
                        bui.SpecialChar.CLOSE
                    ),
                    on_activate_call=bui.CallPartial(
                        bui.containerwidget,
                        self.root,
                        transition='out_scale'
                    ),
                    color=(1.2,1.2,1.2),
                    textcolor=(0,0,0)
                )
            )
        )
        # title
        bui.textwidget(
            parent=self.root,
            position=(50,y-75),
            size=(500,50),
            text='bauiv1x',
            h_align='center',
            v_align='center',
            scale=2,
            flatness=-2,
            color=(0,0,0)
        )
        # android
        y -= 150
        self.android_btn = bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='Android',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.android_demo
        )
        # windows
        y -= 60
        self.windows_btn = bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='Windows',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.windows_demo
        )
        # ios
        y -= 60
        self.ios_btn = bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='iOS',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.ios_demo
        )

    def android_demo(self):
        # bye
        bui.containerwidget(
            self.root,
            transition='out_left'
        )
        y = 520
        # root
        self.root = bui.containerwidget(
            parent=bui.get_special_widget(
                'overlay_stack'
            ),
            transition='in_scale',
            size=(600,y),
            scale_origin_stack_offset=(
                self.android_btn.get_screen_space_center()
            ),
            color=(1.2,1.2,1.2)
        )
        # close
        bui.containerwidget(
            self.root,
            cancel_button=(
                bui.buttonwidget(
                    parent=self.root,
                    size=(50,50),
                    position=(50,y-75),
                    label=special_char(
                        bui.SpecialChar.BACK
                    ),
                    on_activate_call=lambda: (
                        bui.containerwidget(
                            self.root,
                            transition='out_scale'
                       ), DemoWindow()
                    ),
                    color=(1.2,1.2,1.2),
                    textcolor=(0,0,0)
                )
            )
        )
        # title
        bui.textwidget(
            parent=self.root,
            position=(50,y-75),
            size=(500,50),
            text='Android',
            h_align='center',
            v_align='center',
            scale=2,
            flatness=-2,
            color=(0,0,0)
        )
        # toast
        y -= 150
        self.toast_btn = bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='Toast',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.show_toast,
            enable_sound=False
        )
        # snackbar
        y -= 60
        self.android_btn = bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='SnackBar',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.show_snackbar,
            enable_sound=False
        )
        # switch
        y -= 70
        size = (80,50)
        lip = 50
        rip = 550
        goo = rip - lip - size[0]
        blorp = 5
        gap = goo / (blorp - 1)
        self.switch_widget = Switch(
            parent=self.root,
            position=(lip + gap*0, y),
            size=size
        )
        self.switch_widget_2 = Switch(
            parent=self.root,
            position=(lip + gap*1, y),
            size=size,
            style=Switch.Style.MATERIAL
        )
        self.switch_widget_3 = Switch(
            parent=self.root,
            position=(lip + gap*2, y),
            size=size,
            style=Switch.Style.SPLIT
        )
        self.switch_widget_4 = Switch(
            parent=self.root,
            position=(lip + gap*3, y),
            size=size,
            style=Switch.Style.M3
        )
        self.switch_widget_5 = Switch(
            parent=self.root,
            position=(lip + gap*4, y),
            size=size,
            style=Switch.Style.ICON
        )
        # seekbar
        y -= 40
        self.seekbar_widget = SeekBar(
            parent=self.root,
            position=(50,y),
            size=(500,20),
            value=0.3,
            on_seek=lambda t: self.progress_widget_2.animate_to(1.0 - t)
        )
        # progress
        y -= 40
        self.progress_widget = ProgressBar(
            parent=self.root,
            position=(50,y),
            size=(500,20),
            indeterminate=True
        )
        # progress2
        y -= 40
        self.progress_widget_2 = ProgressBar(
            parent=self.root,
            position=(50,y),
            size=(500,20),
            value=0.6
        )
        # checkbox
        y -= 60
        size = (40,40)
        lip = 50
        rip = 550
        goo = rip - lip - size[0]
        blorp = 9
        gap = goo / (blorp - 1)
        self.checkbox_widget = Checkbox(
            parent=self.root,
            position=(lip + gap*0, y),
            size=size,
            style=Checkbox.Style.SQUARE,
            value=True,
            color=(0,0,0)
        )
        self.checkbox_widget_2 = Checkbox(
            parent=self.root,
            position=(lip + gap*1, y),
            size=size,
            style=Checkbox.Style.RADIAL,
            value=True,
            color=(1,1,1)
        )
        self.checkbox_widget_3 = Checkbox(
            parent=self.root,
            position=(lip + gap*2, y),
            size=size,
            style=Checkbox.Style.SWEEP_H,
            value=True,
            color=(0,0,0)
        )
        self.checkbox_widget_4 = Checkbox(
            parent=self.root,
            position=(lip + gap*3, y),
            size=size,
            style=Checkbox.Style.SWEEP_V,
            value=True,
            color=(1,1,1)
        )
        self.checkbox_widget_5 = Checkbox(
            parent=self.root,
            position=(lip + gap*4, y),
            size=size,
            style=Checkbox.Style.STAIRS,
            value=True,
            color=(0,0,0)
        )
        self.checkbox_widget_6 = Checkbox(
            parent=self.root,
            position=(lip + gap*5, y),
            size=size,
            style=Checkbox.Style.BLINDS,
            value=True,
            color=(1,1,1)
        )
        self.checkbox_widget_7 = Checkbox(
            parent=self.root,
            position=(lip + gap*6, y),
            size=size,
            style=Checkbox.Style.PINWHEEL,
            value=True,
            color=(0,0,0)
        )
        self.checkbox_widget_8 = Checkbox(
            parent=self.root,
            position=(lip + gap*7, y),
            size=size,
            style=Checkbox.Style.PULSE,
            value=True,
            color=(1,1,1)
        )
        self.checkbox_widget_9 = Checkbox(
            parent=self.root,
            position=(lip + gap*8, y),
            size=size,
            style=Checkbox.Style.COMET,
            value=True,
            color=(0,0,0)
        )

    def show_snackbar(self):
        bui.getsound('deek').play()
        if (
            (snack:=getattr(self,'snackbar',None))
            and not snack.transitioning_out
        ):
            snack.dismiss()
            return
        self.snackbar = SnackBar(
            parent=self.root,
            text='This is a SnackBar! Press the button to dismiss it.',
            action_label='OKAY',
            action_callback=lambda: (
                self.snackbar.dismiss()
                or bui.getsound('deek').play()
            )
        )

    def show_toast(self):
        bui.getsound('deek').play()
        existing = getattr(self, 'toast', None)
        if existing and not existing.transitioning_out:
            existing.dismiss()
            return
        self.toast = Toast(
            parent=self.root,
            text='This is a toast!'
        )

    def show_dialog(self):
        bui.getsound('deek').play()
        Dialog(
            parent=bui.get_special_widget('overlay_stack'),
            title='Dialog',
            text='This is a Dialog! Press a button below.',
            action_label='OK',
            cancel_label='Cancel'
        )

    def show_notification(self):
        bui.getsound('deek').play()
        existing = getattr(self, 'notification', None)
        if existing:
            existing.dismiss()
            return
        self.notification = Notification(
            parent=self.root,
            title='Notification',
            text='This is a notification!\nPick a button below to dismiss it.'
        )

    def windows_demo(self):
        # bye
        bui.containerwidget(
            self.root,
            transition='out_left'
        )
        # root
        y = 550
        self.root = bui.containerwidget(
            parent=bui.get_special_widget(
                'overlay_stack'
            ),
            transition='in_scale',
            size=(600,y),
            scale_origin_stack_offset=(
                self.windows_btn.get_screen_space_center()
            ),
            color=(1.2,1.2,1.2)
        )
        # close
        bui.containerwidget(
            self.root,
            cancel_button=(
                bui.buttonwidget(
                    parent=self.root,
                    size=(50,50),
                    position=(50,y-75),
                    label=special_char(
                        bui.SpecialChar.BACK
                    ),
                    on_activate_call=lambda: (
                        bui.containerwidget(
                            self.root,
                            transition='out_scale'
                       ), DemoWindow()
                    ),
                    color=(1.2,1.2,1.2),
                    textcolor=(0,0,0),
                )
            )
        )
        # title
        bui.textwidget(
            parent=self.root,
            position=(50,y-75),
            size=(500,50),
            text='Windows',
            h_align='center',
            v_align='center',
            scale=2,
            flatness=-2,
            color=(0,0,0)
        )
        # dialog
        y -= 150
        self.windows_btn = bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='Dialog',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.show_dialog,
            enable_sound=False
        )
        # toast
        y -= 60
        bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='Notification',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.show_notification,
            enable_sound=False
        )
        # sidepane
        y -= 60
        bui.buttonwidget(
            parent=self.root,
            position=(50,y),
            size=(500,50),
            label='SidePane',
            color=(1,1,1),
            textcolor=(0,0,0),
            on_activate_call=self.show_sidepane,
            enable_sound=False
        )
        # dropdown
        y -= 60
        self.dropdown_widget = Dropdown(
            parent=self.root,
            position=(50, y),
            size=(500, 44),
            choices=[
                'Temu Spaz',
                'Another Bomb',
                'Wait What',
                'Silly Me',
                'Bottom Text'
            ],
            selected_index=2
        )
        # picker
        y -= 100
        self.picker_widget = ColorPicker(
            parent=self.root,
            position=(50, y),
            size=(500, 84),
            columns=10,
            colors=20,
            selected_index=5
        )
        # textbox
        y -= 60
        self.textbox_widget = TextBox(
            parent=self.root,
            position=(50, y),
            size=(500, 42)
        )

    def show_sidepane(self):
        bui.getsound('deek').play()
        existing = getattr(self, 'sidepane', None)
        if existing and not existing.transitioning_out:
            existing.dismiss()
            return

        # instantiate
        pane = SidePane(
            parent=self.root,
            title='SidePane',
            text='Customize settings and preferences.'
        )
        self.sidepane = pane

        # layout
        margin = pane.margin
        content_w = pane.content_w
        curr_y = pane.curr_y

        # helper
        def scalex(base_x: float, width: float, scale: float) -> float:
            return base_x + (scale - 1.0) * (width / 2.0)

        # checkboxes
        csz = (30, 30)
        items = ['Unlock Greatness', 'Be Happy', 'Thrive']
        cts = 0.85
        ctw = content_w - csz[0] - 10
        ctx = scalex(margin, ctw, cts)

        for label in items:
            curr_y -= 44
            # text
            bui.textwidget(
                parent=pane.root,
                position=(ctx, curr_y),
                size=(ctw, csz[1]),
                text=label,
                scale=cts,
                color=(0.95, 0.95, 0.95),
                v_align='center',
                maxwidth=ctw
            )
            # checkbox
            Checkbox(
                parent=pane.root,
                position=(margin + content_w - csz[0], curr_y),
                size=csz,
                style=Checkbox.Style.SQUARE,
                value=True,
                color=(0, 0, 0)
            )

        # separator
        curr_y -= 16
        bui.imagewidget(
            parent=pane.root,
            size=(content_w, 1.5),
            position=(margin, curr_y),
            texture=bui.gettexture('white'),
            color=(0.22, 0.22, 0.22)
        )

        # buttons
        curr_y -= 46
        bg = 14
        bw = (content_w - bg) / 2
        bh = 34

        # close
        bui.buttonwidget(
            parent=pane.root,
            texture=bui.gettexture('white'),
            color=(0.12, 0.12, 0.12),
            textcolor=(0.9, 0.9, 0.9),
            enable_sound=False,
            size=(bw, bh),
            position=(margin, curr_y),
            label='Close',
            on_activate_call=pane.dismiss
        )

        # dismiss
        bui.buttonwidget(
            parent=pane.root,
            texture=bui.gettexture('white'),
            color=(0.12, 0.12, 0.12),
            textcolor=(0.9, 0.9, 0.9),
            enable_sound=False,
            size=(bw, bh),
            position=(margin + bw + bg, curr_y),
            label='Dismiss',
            on_activate_call=pane.dismiss
        )

        # separator
        curr_y -= 16
        bui.imagewidget(
            parent=pane.root,
            size=(content_w, 1.5),
            position=(margin, curr_y),
            texture=bui.gettexture('white'),
            color=(0.22, 0.22, 0.22)
        )

        # seekbar
        curr_y -= 26
        csc = 0.8
        cx = scalex(margin, content_w, csc)

        # text
        bui.textwidget(
            parent=pane.root,
            position=(cx, curr_y),
            size=(content_w, 20),
            text='Cool Level',
            scale=csc,
            color=(0.85, 0.85, 0.85),
            v_align='center',
            maxwidth=content_w
        )

        curr_y -= 26
        bar = SeekBar(
            parent=pane.root,
            position=(margin, curr_y),
            size=(content_w, 18),
            value=0.75,
            color=(1, 1, 1),
            thumb_color=(0.7,0.7,0.7)
        )
        # thumb
        bui.imagewidget(bar.thumb, color=(0.7, 0.7, 0.7))

        # save
        sh = 36
        sy = margin * 1.5
        bui.buttonwidget(
            parent=pane.root,
            texture=bui.gettexture('white'),
            color=(1,1,1),
            textcolor=(0,0,0),
            enable_sound=False,
            size=(content_w, sh),
            position=(margin, sy),
            label='Save',
            on_activate_call=lambda: (
                bui.getsound('gunCocking').play() or pane.dismiss()
            )
        )

    def ios_demo(self):
        # bye
        bui.containerwidget(
            self.root,
            transition='out_left'
        )
        # root
        y = 534
        self.root = bui.containerwidget(
            parent=bui.get_special_widget(
                'overlay_stack'
            ),
            transition='in_scale',
            size=(600,y),
            scale_origin_stack_offset=(
                self.ios_btn.get_screen_space_center()
            ),
            color=(1.2,1.2,1.2)
        )
        # close
        bui.containerwidget(
            self.root,
            cancel_button=(
                bui.buttonwidget(
                    parent=self.root,
                    size=(50,50),
                    position=(50,y-75),
                    label=special_char(
                        bui.SpecialChar.BACK
                    ),
                    on_activate_call=lambda: (
                        bui.containerwidget(
                            self.root,
                            transition='out_scale'
                       ), DemoWindow()
                    ),
                    color=(1.2,1.2,1.2),
                    textcolor=(0,0,0),
                )
            )
        )
        # title
        bui.textwidget(
            parent=self.root,
            position=(50,y-75),
            size=(500,50),
            text='iOS',
            h_align='center',
            v_align='center',
            scale=2,
            flatness=-2,
            color=(0,0,0)
        )
        # island
        y -= 150
        bui.buttonwidget(
            parent=self.root,
            position=(50, y),
            size=(500, 50),
            label='DynamicIsland',
            color=(1, 1, 1),
            textcolor=(0, 0, 0),
            enable_sound=False,
            on_activate_call=self.show_island
        )
        # actionsheet
        y -= 60
        bui.buttonwidget(
            parent=self.root,
            position=(50, y),
            size=(500, 50),
            label='ActionSheet',
            color=(1, 1, 1),
            textcolor=(0, 0, 0),
            enable_sound=False,
            on_activate_call=self.show_actionsheet
        )
        # segment
        y -= 60
        self.segment_widget = SegmentedControl(
            parent=self.root,
            position=(50, y),
            size=(500, 42),
            segments=['Respect','Power','Banana'],
            selected_index=1
        )
        # colorslider
        y -= 144
        self.colorslider_widget = ColorSlider(
            parent=self.root,
            position=(50, y),
            size=(500, 124),
            hue=0.15,
            val=0.9
        )
        # stepper
        y -= 60
        self.stepper_widget = Stepper(
            parent=self.root,
            position=(50, y),
            size=(160, 44),
            value=3,
            min_val=1,
            max_val=10
        )
        # liststepper
        self.list_stepper_widget = Stepper(
            parent=self.root,
            position=(226, y),
            size=(324, 44),
            style=Stepper.Style.LIST,
            choices=['Light', 'Medium', 'Heavy', 'Insane'],
            selected_index=1
        )

    def show_island(self):
        bui.getsound('deek').play()
        island = getattr(self, 'island', None)
        if island and island.exists() and not island.transitioning_out:
            if island.expanded:
                island.collapse()
            else:
                island.dismiss()
            return
        self.island = DynamicIsland(
            parent=self.root,
            title='Now Playing',
            subtitle='Rick Astley - Never Gonna Give You Up',
            action_label='Dismiss'
        )

    def show_actionsheet(self):
        bui.getsound('deek').play()
        ActionSheet(
            parent=self.root,
            title='Spaz Management',
            text='Select what happens to the poor spaz',
            items=[
                ('Give Ice Bombs', lambda:bui.getsound('powerup01').play(), False),
                ('Provide Gloves', lambda:bui.getsound('powerup01').play(), False),
                ('Kill Spaz', lambda:bui.getsound('spazDeath01').play(), True),
            ],
            cancel_label='Cancel'
        )

# ba_meta require api 9
# ba_meta export babase.Plugin
class Demo(bui.Plugin):
    """
    Plugin entry point that pops open the DemoWindow
    """
    def has_settings_ui(self):
        return True
    def show_settings_ui(self, src):
        DemoWindow(src)
