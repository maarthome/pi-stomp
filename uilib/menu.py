# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of pi-stomp.
#
# pi-stomp is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# pi-stomp is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with pi-stomp.  If not, see <https://www.gnu.org/licenses/>.

import time

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from typing_extensions import override

from uilib.box import Box
from uilib.config import Config
from uilib.dialog import Dialog
from uilib.glyphs import BadgeGlyph
from uilib.misc import InputEvent, TextHAlign, get_text_size, trace
from uilib.rich_text import RichTextWidget, Segment, TextSeg
from uilib.text import Button, ScrollingText, TextWidget


DEFAULT_WIDTH = 240

# Must match plugins/chrome.py.
FOOTER_GAP = 2
FOOTER_H = 28

@dataclass(frozen=True)
class FooterButton:
    text: str
    action: Callable[[], None]
    span: int = 1  # grid columns to occupy


FooterSlot = FooterButton | None  # None is an empty grid column


@dataclass(frozen=True)
class BadgedLabel:
    """A plain-text row label with a marker badge anchored to the left of the
    (still centered) text — see `TextWidget.set_badge` and the Badges
    section in `uilib/README.md`. `char` is None for an unbadged row."""

    text: str
    char: str | None = None


@dataclass(frozen=True)
class DisabledLabel:
    """A row you can see but cannot select: it paints dim and NAV goes past it.
    Put the reason in `text`, e.g. "LAUNCHKEY (read-only)"."""

    text: str


# A menu row label: a plain string, a badged string (see `BadgedLabel`), a
# dimmed unselectable string (see `DisabledLabel`), or a sequence of `Segment`s
# (rendered as a `RichTextWidget` — emoji-style glyphs, spacers for left/right
# alignment, etc.).
Label = str | BadgedLabel | DisabledLabel | Sequence[Segment]

DISABLED_FG = (110, 110, 110)


def row_label(text: str, *, enabled: bool) -> Label:
    return text if enabled else DisabledLabel(text)


# Action stored in slot 1 of a `MenuItem`. The menu framework never invokes
# this directly — the per-item callable is decorative context that the
# menu-level `action` callback unpacks from `data` at click time. Typed
# loosely (any signature) so existing callers (`self._dismiss`, bound methods
# with mismatched arities) keep type-checking.
MenuAction = Callable[..., Any]

# Menu items are positional tuples — callers construct them inline as
# `(label, action, arg)`, `(label, action, arg, selected)`, or
# `(label, action, arg, selected, long_action)`. The 5-tuple form is consumed
# by user-supplied menu-level actions (e.g. `lcd.draw_selection_menu` dispatches
# `long_action` on LONG_CLICK) — Menu itself only reads slots 0 and 3.
# Slot 3 may be `None` when callers want to pass slot 4 without a selection flag.
MenuItem = (
    tuple[Label, MenuAction | None, Any]
    | tuple[Label, MenuAction | None, Any, bool | None]
    | tuple[Label, MenuAction | None, Any, bool | None, MenuAction | None]
)


def _item_label(i: MenuItem) -> Label:
    return i[0]


def label_key(label: Label) -> str:
    """Stable identity for a label. Rich labels reduce to their text; their
    segment lists are rebuilt per render and never compare equal."""
    if isinstance(label, str):
        return label
    if isinstance(label, (BadgedLabel, DisabledLabel)):
        return label.text
    return "".join(s.text for s in label if isinstance(s, TextSeg))


def _item_selected(i: MenuItem) -> bool:
    return len(i) >= 4 and bool(i[3])


class Menu(Dialog):
    """A pop-up menu panel with lines of text to select.

    `items` is a list of `MenuItem` tuples; the first element is the label.

    `scrolling_rows` marquees any row whose label is wider than its box, so a
    menu of long filenames stays readable. Off by default: a row in motion is a
    dirty rect every tick.
    """

    scrolling_rows: bool = False

    def __init__(self, items: list[MenuItem], font=None,
                 width: int | None = None, max_height: int | None = None,
                 text_halign: TextHAlign = TextHAlign.CENTRE,
                 auto_dismiss: bool = True, dismiss_option: bool = False,
                 default_item: str | None = None,
                 footer: Sequence[FooterSlot] | None = None, **kwargs) -> None:
        self.max_height = max_height
        self.width = width
        self.items: list[MenuItem] = items
        self.auto_dismiss = auto_dismiss
        self.footer: list[FooterSlot] = list(footer) if footer else []
        if not any(self.footer) and (auto_dismiss is False or dismiss_option is True):
            # without auto_dismiss provide a back arrow to close menu
            self.items.append(('\u2b05', self._dismiss, None))
        if font is None:
            font = Config().get_font('default')
        self.font = font
        self.item_h: int = 0
        self.text_halign = text_halign
        self.default_item = default_item
        # Typed mirror of the `data` attribute stashed on each row widget, so
        # readers don't have to getattr their way back to the source item.
        self._row_items: dict[object, MenuItem] = {}
        self._scroll_key: tuple[int, ...] = ()
        self._scroll_anchor: float | None = None
        self._scroll_seen: float = 0.0
        super(Menu, self).__init__(width=0, height=0, **kwargs)

        # Create item widgets
        h = 0
        for i in self.items:
            w = self._make_row_widget(i, Box.xywh(0, h, self.box.width, self.item_h))
            if self.default_item is not None and label_key(_item_label(i)) == self.default_item:
                self.sel_widget(w)
            h = h + self.item_h

        self._build_footer(h)
        self.refresh()

    def _build_footer(self, y: int) -> None:
        """Lay the footer out as an even grid. Buttons enter the selection list
        last, so a rotate off the final item lands on them."""
        if not any(self.footer):
            return
        columns = sum(1 if slot is None else slot.span for slot in self.footer)
        col_w = (self.box.width - FOOTER_GAP * (columns + 1)) // columns
        font = Config().get_font('small')
        _, text_h = get_text_size('Close', font)
        v_margin = max(0, (FOOTER_H - text_h) // 2)
        col = 0
        for slot in self.footer:
            if slot is None:
                col = col + 1
                continue
            b = Button(
                box=Box.xywh(
                    FOOTER_GAP * (col + 1) + col_w * col,
                    y + FOOTER_GAP,
                    col_w * slot.span + FOOTER_GAP * (slot.span - 1),
                    FOOTER_H,
                ),
                text=slot.text,
                font=font,
                v_margin=v_margin,
                outline_radius=4,
                parent=self,
                action=(lambda _e, _d, a=slot.action: a()),
            )
            self.add_sel_widget(b)
            col = col + slot.span

    def _make_row_widget(self, item: MenuItem, b: Box) -> TextWidget | RichTextWidget:
        t = _item_label(item)
        disabled = isinstance(t, DisabledLabel)
        if isinstance(t, (str, BadgedLabel, DisabledLabel)):
            text = t if isinstance(t, str) else t.text
            if _item_selected(item):
                text = '\u2714 ' + text
            badge = BadgeGlyph(t.char) if isinstance(t, BadgedLabel) and t.char is not None else None
            # A disabled row is not `selectable`, thus `_get_margins` drops the
            # selection-rectangle inset and lifts the text. Pass the inset that the
            # other rows compute, to keep one baseline down the menu.
            inset = self.sel_width if disabled else None
            kind = ScrollingText if self.scrolling_rows and badge is None else TextWidget
            extra = {"scroll_unselected": True} if kind is ScrollingText else {}
            w: TextWidget | RichTextWidget = kind(
                box=b, text_halign=self.text_halign, font=self.font,
                text=text, badge=badge, parent=self, action=self._item_action,
                h_margin=inset, v_margin=inset,
                fgnd_color=DISABLED_FG if disabled else self.fgnd_color, **extra)
        else:
            # Rich rows ignore `selected` for now — the checkmark prefix
            # only makes sense on string labels.
            w = RichTextWidget(box=b, segments=t, font=self.font,
                               h_margin=5, v_margin=1,
                               parent=self, action=self._item_action)
        # Stash the source item on the widget for `_item_action` to recover.
        setattr(w, 'data', item)
        self._row_items[w] = item
        if not disabled:
            self.add_sel_widget(w)
        return w

    @override
    def tick(self) -> None:
        """Move every overflowing row as one.

        Rows share a clock and a speed; the travel is set by the longest name,
        and a shorter row simply stops when its own tail is flush. Each row on
        its own timer is unreadable. Dialog.tick is a no-op, so without this
        nothing moves; only the panel on top of the stack is ticked, so a
        buried menu costs nothing.
        """
        super().tick()
        if not self.scrolling_rows:
            return
        rows = [w for w in self._row_items if isinstance(w, ScrollingText)]
        if not rows:
            return

        key = tuple(id(w) for w in rows)
        if key != self._scroll_key:          # menu rebuilt - start over
            self._scroll_key = key
            self._scroll_anchor = None

        span = max((w.scroll_span() for w in rows), default=0)
        if span <= 0:
            for w in rows:
                w.apply_scroll(0)
            return

        lead = rows[0]
        travel = span / lead.pixels_per_second
        period = lead.pause_start_sec + travel + lead.pause_end_sec + travel

        now = time.monotonic()
        if self._scroll_anchor is None or now - self._scroll_seen > 0.25:
            self._scroll_anchor = now       # a stalled menu restarts, never jumps
        self._scroll_seen = now

        # `gone` is how far the group has travelled on the current leg. Out, a
        # row moves from 0 and parks at its own end; back, it leaves its end at
        # the same instant as every other row and parks at 0. Clamping only the
        # outbound leg would hold a short row still while the long one caught
        # up, so the return looked staggered.
        t = (now - self._scroll_anchor) % period
        outbound = True
        if t < lead.pause_start_sec:
            gone = 0.0
        elif t < lead.pause_start_sec + travel:
            gone = (t - lead.pause_start_sec) * lead.pixels_per_second
        elif t < lead.pause_start_sec + travel + lead.pause_end_sec:
            gone = float(span)
        else:
            outbound = False
            gone = (t - lead.pause_start_sec - travel - lead.pause_end_sec) * lead.pixels_per_second

        for w in rows:
            reach = w.scroll_span()
            w.apply_scroll(int(min(reach, gone) if outbound else max(0.0, reach - gone)))

    def selected_label(self) -> str | None:
        """Label key of the row under the cursor. Menus that rebuild in place
        use it to restore the selection across the rebuild."""
        item = self._row_items.get(self.sel_ref)
        return None if item is None else label_key(_item_label(item))

    def _scroll_delta(self, box: Box, movex: int, movey: int, orig_box: Box):
        # Vertical movement only, pixel-precise (no page-snap, no y0==0 reset)
        return 0, movey

    def _dismiss(self, arg=None):
        stack = self._get_stack()
        if stack:
            stack.pop_panel(self)

    def _item_action(self, event, source):
        trace(self, "item action !", event, source)
        if event == InputEvent.CLICK or event == InputEvent.LONG_CLICK:
            data = source.data
            action = self.action
            if self.auto_dismiss:
                self._dismiss()
            if action is not None:
                action(event, data)

    def _adjust_box(self):
        trace(self, "menu box adjust, parent=", self.parent)

        # Calculate height and width
        #
        # TODO: Make margins configurable
        #
        # Note: we assume the height of a line is constant. This might be a tad
        # optimistic but it helps getting smooth scrolling.
        #
        # TODO: Re-adjust item widgets here instead of in constructor. Right
        # now we rely on the pass done in the constructor (without a parent)
        # because it calculates item_h which is then use to layout the menu
        # items. But we could just pile them on top of each other and move
        # them once attached.
        #
        w = self.width if self.width is not None else DEFAULT_WIDTH
        v_margin = 0
        # Row height = max across all items so a tall rich row (e.g. a glyph
        # bigger than the text line) doesn't get clipped. Strings measure via
        # get_text_size; rich rows measure each segment.
        _, line_h = get_text_size('', self.font)
        item_h = line_h
        for i in self.items:
            t = _item_label(i)
            if isinstance(t, (str, BadgedLabel, DisabledLabel)):
                _, th = get_text_size(t if isinstance(t, str) else t.text, self.font)
                th = th + v_margin * 2
            else:
                # Rich rows: 1px top inset, no bottom padding.
                th = max((seg.measure(self.font)[1] for seg in t), default=line_h)
                th = th + 1
            if th > item_h:
                item_h = th
        self.item_h = item_h
        h = item_h * len(self.items)
        if self.footer:
            h = h + FOOTER_H + FOOTER_GAP * 2
        mh = self.max_height
        if mh is not None and h > mh:
            # Content taller than viewport: enable JIT paint with a tall backing image
            self.virtual = True
            self._content_height = h
            h = mh
        self.box = Box.xywh(0,0,w,h)
        super(Menu,self)._adjust_box()
