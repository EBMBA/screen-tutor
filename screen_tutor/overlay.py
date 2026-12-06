import math
from collections.abc import Callable

import objc
from AppKit import (
    NSAttributedString,
    NSBackingStoreBuffered,
    NSBezierPath,
    NSColor,
    NSEvent,
    NSEventMaskLeftMouseDown,
    NSFont,
    NSFontAttributeName,
    NSForegroundColorAttributeName,
    NSMakeRect,
    NSMutableParagraphStyle,
    NSParagraphStyleAttributeName,
    NSScreen,
    NSScreenSaverWindowLevel,
    NSStringDrawingUsesLineFragmentOrigin,
    NSTextAlignmentCenter,
    NSView,
    NSWindow,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowCollectionBehaviorStationary,
    NSWindowStyleMaskBorderless,
)
from PyObjCTools import AppHelper

from .brain import Pointer

RING_RADIUS = 26
CAPTION_MAX_WIDTH = 760
CAPTION_PADDING = 18
CAPTION_MARGIN = 70


def _text(s: str, size: float, bold: bool = False, center: bool = False) -> NSAttributedString:
    font = NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size)
    attrs = {NSFontAttributeName: font, NSForegroundColorAttributeName: NSColor.whiteColor()}
    if center:
        para = NSMutableParagraphStyle.alloc().init()
        para.setAlignment_(NSTextAlignmentCenter)
        attrs[NSParagraphStyleAttributeName] = para
    return NSAttributedString.alloc().initWithString_attributes_(s, attrs)


def _draw_pointer(x: float, y: float, label: str, width: float, height: float) -> None:
    red = NSColor.systemRedColor()
    halo_r = RING_RADIUS + 10
    red.colorWithAlphaComponent_(0.18).setFill()
    NSBezierPath.bezierPathWithOvalInRect_(
        NSMakeRect(x - halo_r, y - halo_r, 2 * halo_r, 2 * halo_r)).fill()
    ring = NSBezierPath.bezierPathWithOvalInRect_(
        NSMakeRect(x - RING_RADIUS, y - RING_RADIUS, 2 * RING_RADIUS, 2 * RING_RADIUS))
    ring.setLineWidth_(4)
    red.setStroke()
    ring.stroke()
    if not label:
        return
    text = _text(label, 14, bold=True)
    size = text.size()
    w, h = size.width + 18, size.height + 8
    left = min(max(x - w / 2, 8), width - w - 8)
    below = y + halo_r + 6
    top = below if below + h < height - 8 else y - halo_r - 6 - h
    red.setFill()
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        NSMakeRect(left, top, w, h), h / 2, h / 2).fill()
    text.drawAtPoint_((left + 9, top + 4))


def _draw_caption(caption: str, pointer_y: float | None, width: float, height: float) -> None:
    text = _text(caption, 17, center=True)
    max_w = min(CAPTION_MAX_WIDTH, width - 80)
    bounds = text.boundingRectWithSize_options_((max_w, 10000), NSStringDrawingUsesLineFragmentOrigin)
    text_w, text_h = math.ceil(bounds.size.width), math.ceil(bounds.size.height)
    box_w, box_h = text_w + 2 * CAPTION_PADDING, text_h + 2 * CAPTION_PADDING
    left = (width - box_w) / 2
    # Keep the caption away from the target: top of the screen when it sits low.
    at_top = pointer_y is not None and pointer_y > height * 0.6
    top = CAPTION_MARGIN if at_top else height - CAPTION_MARGIN - box_h
    NSColor.colorWithWhite_alpha_(0.08, 0.85).setFill()
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        NSMakeRect(left, top, box_w, box_h), 14, 14).fill()
    text.drawInRect_(NSMakeRect(left + CAPTION_PADDING, top + CAPTION_PADDING, text_w, text_h))


class OverlayView(NSView):
    def initWithFrame_(self, frame):
        self = objc.super(OverlayView, self).initWithFrame_(frame)
        if self is None:
            return None
        self.caption_text = ""
        self.pointer = None
        return self

    def isFlipped(self):
        # Top-left origin, same as screenshot coordinates.
        return True

    def drawRect_(self, rect):
        size = self.bounds().size
        p = self.pointer
        if p is not None:
            _draw_pointer(p.x, p.y, p.label, size.width, size.height)
        if self.caption_text:
            _draw_caption(self.caption_text, p.y if p else None, size.width, size.height)


class Overlay:
    """Transparent, click-through window over one screen, moved to the screen being explained.

    Coordinates are local to that screen, top-left origin. Main thread only.
    """

    def __init__(self, on_hide: Callable[[], None] | None = None):
        frame = NSScreen.screens()[0].frame()
        self.width, self.height = frame.size.width, frame.size.height
        self.display = None
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
        win.setOpaque_(False)
        win.setBackgroundColor_(NSColor.clearColor())
        win.setHasShadow_(False)
        win.setIgnoresMouseEvents_(True)
        win.setLevel_(NSScreenSaverWindowLevel)
        win.setReleasedWhenClosed_(False)
        win.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorStationary)
        self.view = OverlayView.alloc().initWithFrame_(NSMakeRect(0, 0, self.width, self.height))
        win.setContentView_(self.view)
        self.window = win
        self.on_hide = on_hide
        self._click_monitor = None
        self._generation = 0

    def move_to(self, display) -> None:
        """Covers that screen (a capture.Display) from now on."""
        if display is None or display == self.display:
            return
        self.display = display
        self.width, self.height = display.width, display.height
        self.window.setFrame_display_(display.cocoa_frame(NSScreen.screens()[0].frame().size.height), False)
        self.view.setFrame_(NSMakeRect(0, 0, self.width, self.height))

    def show(self, caption: str, pointer: Pointer | None = None, timeout: float = 30.0, display=None) -> None:
        self.move_to(display)
        if pointer and not (0 <= pointer.x <= self.width and 0 <= pointer.y <= self.height):
            pointer = None
        self._generation += 1
        self.view.caption_text = caption
        self.view.pointer = pointer
        self.view.setNeedsDisplay_(True)
        self.window.orderFrontRegardless()
        if self._click_monitor is None:
            # The user's next click (hopefully on the target) dismisses the hint.
            self._click_monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                NSEventMaskLeftMouseDown, lambda _event: self.hide())
        AppHelper.callLater(timeout, self._expire, self._generation)

    def _expire(self, generation: int) -> None:
        if generation == self._generation:
            self.hide()

    def hide(self) -> None:
        if self._click_monitor is not None:
            NSEvent.removeMonitor_(self._click_monitor)
            self._click_monitor = None
        if self.window.isVisible():
            self.window.orderOut_(None)
            if self.on_hide:
                self.on_hide()
