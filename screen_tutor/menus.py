"""Reads an app's real menu bar (titles and keyboard shortcuts) through the macOS
Accessibility API, so Claude quotes menu paths and shortcuts of the installed version
instead of guessing. Needs the Accessibility permission (same as the global hotkey)."""

from AppKit import NSWorkspace
from ApplicationServices import AXUIElementCopyAttributeValue, AXUIElementCreateApplication

# kAXMenuItemModifiers bits: Command is implied unless kAXMenuItemModifierNoCommand (8).
_SHIFT, _OPTION, _CONTROL, _NO_COMMAND = 1, 2, 4, 8
_SPECIAL_KEYS = {"\x7f": "Delete", "\x08": "Delete", "\r": "Return", "\x1b": "Esc", "\t": "Tab", " ": "Space"}


def _attr(element, name):
    err, value = AXUIElementCopyAttributeValue(element, name, None)
    return value if err == 0 else None


def _shortcut(item) -> str:
    char = _attr(item, "AXMenuItemCmdChar")
    if not char:
        return ""
    mods = _attr(item, "AXMenuItemCmdModifiers") or 0
    keys = []
    if mods & _CONTROL:
        keys.append("Ctrl")
    if mods & _OPTION:
        keys.append("Option")
    if mods & _SHIFT:
        keys.append("Shift")
    if not mods & _NO_COMMAND:
        keys.append("Cmd")
    keys.append(_SPECIAL_KEYS.get(char, char.upper()))
    return "+".join(keys)


def _walk(element, path: list[str], groups: dict[str, list[str]], depth: int) -> None:
    for child in _attr(element, "AXChildren") or []:
        role = _attr(child, "AXRole")
        if role == "AXMenu":
            _walk(child, path, groups, depth)
            continue
        title = (_attr(child, "AXTitle") or "").strip()
        if not title or role != "AXMenuItem":
            continue
        submenu = [c for c in (_attr(child, "AXChildren") or []) if _attr(c, "AXRole") == "AXMenu"]
        if submenu and depth < 4:
            _walk(child, path + [title], groups, depth + 1)
        else:
            shortcut = _shortcut(child)
            groups.setdefault(" > ".join(path), []).append(title + (f" [{shortcut}]" if shortcut else ""))


def menu_map(app_name: str) -> str | None:
    """One line per submenu, 'Menu > Sub : item, item [shortcut], …', or None if unavailable."""
    apps = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
            if a.localizedName() == app_name or (a.executableURL() and a.executableURL().lastPathComponent() == app_name)]
    if not apps:
        return None
    menubar = _attr(AXUIElementCreateApplication(apps[0].processIdentifier()), "AXMenuBar")
    if menubar is None:
        return None
    groups: dict[str, list[str]] = {}
    for top in _attr(menubar, "AXChildren") or []:
        title = (_attr(top, "AXTitle") or "").strip()
        if title and title != "Apple":
            _walk(top, [title], groups, 1)
    return "\n".join(f"{path} : {', '.join(items)}" for path, items in groups.items()) or None
