from collections.abc import Callable

from AppKit import (
    NSEvent,
    NSEventMaskFlagsChanged,
    NSEventMaskKeyDown,
    NSEventMaskKeyUp,
    NSEventModifierFlagCommand,
    NSEventModifierFlagControl,
    NSEventModifierFlagOption,
    NSEventModifierFlagShift,
    NSEventTypeFlagsChanged,
    NSEventTypeKeyDown,
    NSEventTypeKeyUp,
)
from ApplicationServices import AXIsProcessTrusted

_MODIFIERS = {
    "ctrl": NSEventModifierFlagControl,
    "control": NSEventModifierFlagControl,
    "alt": NSEventModifierFlagOption,
    "option": NSEventModifierFlagOption,
    "cmd": NSEventModifierFlagCommand,
    "command": NSEventModifierFlagCommand,
    "shift": NSEventModifierFlagShift,
}
_ALL_MODIFIERS = (NSEventModifierFlagControl | NSEventModifierFlagOption
                  | NSEventModifierFlagCommand | NSEventModifierFlagShift)
_NAMED_KEYS = {"space": " "}
# Modifier keys usable alone, by hardware key code (the flags don't tell left from right).
_SOLO_KEYS = {
    "right_option": (61, NSEventModifierFlagOption),
    "right_cmd": (54, NSEventModifierFlagCommand),
    "right_ctrl": (62, NSEventModifierFlagControl),
    "right_shift": (60, NSEventModifierFlagShift),
}


def parse_hotkey(spec: str) -> tuple[int, str]:
    mods, key = 0, None
    for part in spec.lower().split("+"):
        part = part.strip(" <>")
        if part in _MODIFIERS:
            mods |= _MODIFIERS[part]
        else:
            key = _NAMED_KEYS.get(part, part)
    if not mods or not key or len(key) != 1:
        raise ValueError(
            f"Raccourci invalide : {spec!r} (ex. right_option, ctrl+alt+t ; "
            f"touches seules : {', '.join(_SOLO_KEYS)})")
    return mods, key


def register_hotkey(spec: str, on_press: Callable[[], None],
                    on_release: Callable[[], None] | None = None,
                    on_cancel: Callable[[], None] | None = None):
    """Global key monitor; handlers run on the main thread.

    on_release fires when the key or one of the modifiers is let go (hold-to-talk).
    """
    if spec.lower() in _SOLO_KEYS:
        return _register_solo(*_SOLO_KEYS[spec.lower()], on_press, on_release, on_cancel)
    mods, key = parse_hotkey(spec)

    def is_key(event) -> bool:
        # Character rather than key code, so it follows the keyboard layout (AZERTY...).
        return (event.charactersIgnoringModifiers() or "").lower() == key

    def handler(event):
        kind = event.type()
        flags = event.modifierFlags() & _ALL_MODIFIERS
        if kind == NSEventTypeKeyDown:
            if not event.isARepeat() and flags == mods and is_key(event):
                on_press()
        elif on_release is None:
            return
        elif kind == NSEventTypeKeyUp and is_key(event):
            on_release()
        elif kind == NSEventTypeFlagsChanged and (flags & mods) != mods:
            on_release()

    mask = NSEventMaskKeyDown | NSEventMaskKeyUp | NSEventMaskFlagsChanged
    return NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(mask, handler)


def _register_solo(key_code: int, flag: int, on_press, on_release, on_cancel):
    held = False

    def handler(event):
        nonlocal held
        flags = event.modifierFlags() & _ALL_MODIFIERS
        if event.type() == NSEventTypeKeyDown:
            # Typing with the key held (e.g. Option+( for "{") is not a question.
            if held:
                held = False
                if on_cancel:
                    on_cancel()
            return
        if event.keyCode() == key_code:
            if not held and flags == flag:
                held = True
                on_press()
            elif held:
                held = False
                if on_release:
                    on_release()
        elif held:
            # Another modifier joined in: a shortcut, not a question.
            held = False
            if on_cancel:
                on_cancel()

    mask = NSEventMaskKeyDown | NSEventMaskFlagsChanged
    return NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(mask, handler)


def accessibility_trusted() -> bool:
    return bool(AXIsProcessTrusted())
