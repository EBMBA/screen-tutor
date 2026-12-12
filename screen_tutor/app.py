"""The Mac window: the team's tutorial library, and big buttons to get help, follow or record a tutorial.

For people who never open a terminal. It runs the engine (`python -m screen_tutor …`) as a child
process, shows what it does in plain words, and lives in the menu bar while you work in the other app.

    python -m screen_tutor.app        (or: screen-tutor --app)
"""

import shutil
import threading
from pathlib import Path

import objc
import Quartz  # noqa: F401  (lets PyObjC hand CGColor values to Core Animation)
from AppKit import (
    NSAlert,
    NSAlertFirstButtonReturn,
    NSAlertSecondButtonReturn,
    NSAlertStyleWarning,
    NSApp,
    NSApplication,
    NSApplicationActivationPolicyRegular,
    NSBackingStoreBuffered,
    NSBezelStyleRounded,
    NSButton,
    NSButtonTypeSwitch,
    NSComboBox,
    NSSecureTextField,
    NSColor,
    NSCursor,
    NSFont,
    NSFontWeightBold,
    NSFontWeightMedium,
    NSFontWeightSemibold,
    NSImage,
    NSImageScaleProportionallyUpOrDown,
    NSImageSymbolConfiguration,
    NSImageView,
    NSMenu,
    NSMenuItem,
    NSMinYEdge,
    NSModalResponseOK,
    NSOpenPanel,
    NSPopUpButton,
    NSScrollView,
    NSSharingServicePicker,
    NSStatusBar,
    NSFocusRingTypeNone,
    NSTableCellView,
    NSTableColumn,
    NSViewMaxYMargin,
    NSViewMinYMargin,
    NSViewWidthSizable,
    NSTableView,
    NSTableViewFirstColumnOnlyAutoresizingStyle,
    NSTableViewStyleInset,
    NSTextField,
    NSVariableStatusItemLength,
    NSView,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable,
    NSWindowStyleMaskResizable,
    NSWindowStyleMaskTitled,
    NSWorkspace,
)
from Foundation import NSURL, NSFullUserName, NSIndexSet, NSMakePoint, NSMakeRect, NSMakeSize, NSObject, NSUserDefaults
from PyObjCTools import AppHelper

from . import cloud, library
from .i18n import LANGUAGES, set_language, system_language, t

ICON = Path(__file__).parent / "resources" / "icon.png"
PAD, GAP = 28, 16
CARD_H = 118
BRAND = {  # the brand palette (assets/BRAND.md)
    "ink": 0x1E3557, "teal": 0x3D7A80, "coral": 0xEC6447, "forest": 0x3F6B4A, "mustard": 0xE2B046,
}
TONES = {"info": None, "live": "teal", "done": "forest", "warning": "mustard", "error": "coral"}
LANGUAGE_NAMES = {"fr": "Français", "en": "English"}


def rgb(name: str, alpha: float = 1.0) -> NSColor:
    value = BRAND[name]
    return NSColor.colorWithSRGBRed_green_blue_alpha_(
        (value >> 16) / 255, (value >> 8 & 0xFF) / 255, (value & 0xFF) / 255, alpha)


def symbol(name: str, size: float, weight=NSFontWeightSemibold) -> NSImage | None:
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    if image is None:
        return None
    return image.imageWithSymbolConfiguration_(NSImageSymbolConfiguration.configurationWithPointSize_weight_(size, weight))


def text_label(text: str, size: float, weight=NSFontWeightMedium, color=None, wrap: bool = False) -> NSTextField:
    field = NSTextField.wrappingLabelWithString_(text) if wrap else NSTextField.labelWithString_(text)
    field.setFont_(NSFont.systemFontOfSize_weight_(size, weight))
    field.setTextColor_(color or NSColor.labelColor())
    field.setSelectable_(False)
    return field


def button(title: str, target, action: str) -> NSButton:
    b = NSButton.buttonWithTitle_target_action_(title, target, action)
    b.setBezelStyle_(NSBezelStyleRounded)
    return b


def sharing_view(people: dict, access: dict, target):
    """The sharing panel's content: two choices (the whole team / some groups or people) and the list to tick."""
    granted = {f"{g['type']}:{g['id']}" for g in access.get("grants", [])}
    boxes: list[tuple[str, NSButton]] = []
    rows: list = []  # (kind, value) top to bottom: ("head", text) or ("box", key, title)
    if people.get("groups"):
        rows.append(("head", t("ui_share_groups")))
        rows += [("box", f"group:{g['id']}", g["name"]) for g in people["groups"]]
    others = [m for m in people.get("members", []) if m["user_id"] != access.get("owner_id")]
    if others:
        rows.append(("head", t("ui_share_people")))
        rows += [("box", f"user:{m['user_id']}", (m.get("name") or m["user_id"])
                  + (f" ({t('ui_me')})" if m["user_id"] == people.get("me") else "")) for m in others]

    width, list_height = 400, min(220, max(40, 24 * len(rows) + 8))
    view = Flipped.alloc().initWithFrame_(NSMakeRect(0, 0, width, 64 + list_height))
    everyone = NSButton.radioButtonWithTitle_target_action_(t("ui_share_everyone"), target, "shareMode:")
    some = NSButton.radioButtonWithTitle_target_action_(t("ui_share_some"), target, "shareMode:")
    everyone.setFrame_(NSMakeRect(0, 0, width, 22))
    some.setFrame_(NSMakeRect(0, 26, width, 22))
    restricted = access.get("visibility") == "restricted"
    (some if restricted else everyone).setState_(1)
    scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(18, 56, width - 18, list_height))
    scroll.setHasVerticalScroller_(True)
    scroll.setBorderType_(0)
    scroll.setDrawsBackground_(False)
    listing = Flipped.alloc().initWithFrame_(NSMakeRect(0, 0, width - 36, max(list_height, 24 * len(rows) + 8)))
    y = 4
    for row in rows:
        if row[0] == "head":
            label = text_label(row[1], 11, NSFontWeightSemibold, NSColor.secondaryLabelColor())
            label.setFrame_(NSMakeRect(0, y + 4, width - 36, 16))
            listing.addSubview_(label)
        else:
            box = NSButton.checkboxWithTitle_target_action_(row[2], None, None)
            box.setFrame_(NSMakeRect(0, y, width - 36, 22))
            box.setState_(1 if row[1] in granted else 0)
            listing.addSubview_(box)
            boxes.append((row[1], box))
        y += 24
    if not rows:
        label = text_label(t("ui_share_nobody"), 12, NSFontWeightMedium, NSColor.secondaryLabelColor(), wrap=True)
        label.setFrame_(NSMakeRect(0, 4, width - 36, 32))
        listing.addSubview_(label)
    scroll.setDocumentView_(listing)
    for v in (everyone, some, scroll):
        view.addSubview_(v)
    return view, (everyone, some), boxes


class Flipped(NSView):
    """Top-down coordinates, like a page."""

    def isFlipped(self):
        return True


class Card(Flipped):
    """A big colored button: an icon, a title and one line of explanation."""

    def initWithColor_symbol_title_subtitle_(self, color, icon, title, subtitle):
        self = objc.super(Card, self).initWithFrame_(NSMakeRect(0, 0, 200, CARD_H))
        if self is None:
            return None
        self.setWantsLayer_(True)
        self.layer().setBackgroundColor_(color.CGColor())
        self.layer().setCornerRadius_(14)
        white = NSColor.whiteColor()
        self.icon = NSImageView.imageViewWithImage_(symbol(icon, 22))
        self.icon.setContentTintColor_(white)
        self.title = text_label(title, 16, NSFontWeightBold, white)
        self.subtitle = text_label(subtitle, 12, NSFontWeightMedium, white.colorWithAlphaComponent_(0.86), wrap=True)
        self.hit = NSButton.alloc().initWithFrame_(self.bounds())
        self.hit.setTransparent_(True)
        self.hit.setTitle_("")
        for view in (self.icon, self.title, self.subtitle, self.hit):
            self.addSubview_(view)
        return self

    @objc.python_method
    def place(self, frame) -> None:
        self.setFrame_(frame)
        w = frame.size.width
        self.icon.setFrame_(NSMakeRect(18, 16, 28, 28))
        self.title.setFrame_(NSMakeRect(18, 52, w - 36, 22))
        self.subtitle.setFrame_(NSMakeRect(18, 76, w - 36, 34))
        self.hit.setFrame_(self.bounds())

    def resetCursorRects(self):
        self.addCursorRect_cursor_(self.bounds(), NSCursor.pointingHandCursor())


PREFS_DOMAIN = "io.github.ebmba.screen-tutor"
PREF_KEYS = ("language", "mute", "model", "tts", "voice", "stt", "mic", "brain", "cloud_org")
# Where earlier versions kept them: the Python interpreter's own domain (the bundled one, then the dev venv's).
OLD_DOMAINS = ("python3.12", "org.python.python")


def app_defaults(domain: str = PREFS_DOMAIN, old_domains: tuple[str, ...] = OLD_DOMAINS) -> NSUserDefaults:
    """The app's settings under its own identifier, not the Python interpreter's (shared by any script).

    The first time, the settings of earlier versions are copied over: each key from the first old domain
    that has it.
    """
    defaults = NSUserDefaults.alloc().initWithSuiteName_(domain)
    if not defaults.boolForKey_("migrated"):
        olds = [NSUserDefaults.standardUserDefaults().persistentDomainForName_(d) or {} for d in old_domains]
        for key in PREF_KEYS:
            if defaults.objectForKey_(key) is None and (value := next((o[key] for o in olds if key in o), None)):
                defaults.setObject_forKey_(value, key)
        defaults.setBool_forKey_(True, "migrated")
    return defaults


class Controller(NSObject):
    def init(self):
        self = objc.super(Controller, self).init()
        if self is None:
            return None
        self.defaults = app_defaults()
        language = self.defaults.stringForKey_("language")
        self.language = language if language in LANGUAGES else system_language()
        self.speak = not self.defaults.boolForKey_("mute")
        self.settings_window = None
        model = self.defaults.stringForKey_("model")
        self.model = model if model in [m for m, _ in library.MODELS] else None
        self.cloud_login_code = None  # shown in Settings while the browser sign-in is pending
        self.sync_lock = threading.Lock()
        set_language(self.language)
        library.ensure_library()
        self.entries: list = []
        self.status = library.Status(t("ui_ready"))
        self.engine = library.Engine(lambda line: AppHelper.callAfter(self.engineLine_, line),
                                     lambda code: AppHelper.callAfter(self.engineExited_, code))
        self.window = None
        self.build_menu()
        self.build_status_item()
        self.build_window()
        self.reload(None)
        self.sync_team()
        return self

    # ---- window ----

    @objc.python_method
    def build_window(self) -> None:
        frame = self.window.frame() if self.window else None
        if self.window is None:
            style = (NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable
                     | NSWindowStyleMaskResizable)
            self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, 900, 640), style, NSBackingStoreBuffered, False)
            self.window.setTitle_("Screen Tutor")
            self.window.setMinSize_(NSMakeSize(760, 560))
            self.window.setReleasedWhenClosed_(False)
            self.window.setDelegate_(self)
            self.window.center()
            self.window.setFrameAutosaveName_("ScreenTutorMain")
        root = Flipped.alloc().initWithFrame_(self.window.contentView().bounds())
        self.window.setContentView_(root)
        if frame:
            self.window.setFrame_display_(frame, True)

        icon = NSImage.alloc().initWithContentsOfFile_(str(ICON))
        self.logo = NSImageView.imageViewWithImage_(icon) if icon else NSImageView.alloc().init()
        self.logo.setImageScaling_(NSImageScaleProportionallyUpOrDown)
        self.logo.setWantsLayer_(True)
        self.logo.layer().setCornerRadius_(14)
        self.logo.layer().setMasksToBounds_(True)
        self.name = text_label("Screen Tutor", 26, NSFontWeightBold)
        self.tagline = text_label(t("ui_tagline"), 13, NSFontWeightMedium, NSColor.secondaryLabelColor())

        self.language_popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(NSMakeRect(0, 0, 120, 26), False)
        for code in LANGUAGES:
            self.language_popup.addItemWithTitle_(LANGUAGE_NAMES[code])
        self.language_popup.selectItemAtIndex_(LANGUAGES.index(self.language))
        self.language_popup.setTarget_(self)
        self.language_popup.setAction_("changeLanguage:")
        self.gear = NSButton.buttonWithImage_target_action_(symbol("gearshape", 15, NSFontWeightMedium), self, "showSettings:")
        self.gear.setBezelStyle_(NSBezelStyleRounded)
        self.gear.setToolTip_(t("ui_settings_title"))
        self.voice = NSButton.checkboxWithTitle_target_action_(t("ui_voice"), self, "changeVoice:")
        self.voice.setButtonType_(NSButtonTypeSwitch)
        self.voice.setState_(1 if self.speak else 0)

        self.cards = [
            Card.alloc().initWithColor_symbol_title_subtitle_(rgb("teal"), "questionmark.bubble.fill",
                                                              t("ui_help"), t("ui_help_sub")),
            Card.alloc().initWithColor_symbol_title_subtitle_(rgb("coral"), "record.circle",
                                                              t("ui_record"), t("ui_record_sub")),
            Card.alloc().initWithColor_symbol_title_subtitle_(rgb("ink"), "square.and.arrow.down.fill",
                                                              t("ui_import"), t("ui_import_sub")),
        ]
        for card, action in zip(self.cards, ("help:", "record:", "importTutorial:")):
            card.hit.setTarget_(self)
            card.hit.setAction_(action)

        self.section = text_label(t("ui_library"), 15, NSFontWeightBold)
        self.table = NSTableView.alloc().initWithFrame_(NSMakeRect(0, 0, 600, 300))
        self.table.setStyle_(NSTableViewStyleInset)
        self.table.setRowHeight_(34)
        self.table.setFocusRingType_(NSFocusRingTypeNone)
        self.table.setUsesAlternatingRowBackgroundColors_(True)
        self.table.setColumnAutoresizingStyle_(NSTableViewFirstColumnOnlyAutoresizingStyle)
        for key, title, width in (("title", t("ui_col_title"), 330), ("app", t("ui_col_app"), 170),
                                  ("steps", t("ui_col_steps"), 70), ("author", t("ui_col_author"), 150)):
            column = NSTableColumn.alloc().initWithIdentifier_(key)
            column.setTitle_(title)
            column.setWidth_(width)
            column.setMinWidth_(60)
            self.table.addTableColumn_(column)
        self.table.setDataSource_(self)
        self.table.setDelegate_(self)
        self.table.setTarget_(self)
        self.table.setDoubleAction_("play:")
        self.scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(0, 0, 600, 300))
        self.scroll.setDocumentView_(self.table)
        self.scroll.setHasVerticalScroller_(True)
        self.scroll.setBorderType_(0)
        self.empty = text_label(t("ui_empty"), 14, NSFontWeightMedium, NSColor.secondaryLabelColor())

        self.play_button = button(t("ui_play"), self, "play:")
        self.play_button.setKeyEquivalent_("\r")
        self.share_button = button(t("ui_share"), self, "share:")
        self.show_button = button(t("ui_show"), self, "reveal:")
        self.delete_button = button(t("ui_delete"), self, "delete:")

        self.dot = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10))
        self.dot.setWantsLayer_(True)
        self.dot.layer().setCornerRadius_(5)
        self.status_text = text_label("", 13, NSFontWeightMedium)
        self.status_text.cell().setTruncatesLastVisibleLine_(True)
        self.stop_button = button(t("ui_stop"), self, "stop:")

        for view in (self.logo, self.name, self.tagline, self.gear, self.language_popup, self.voice, *self.cards, self.section,
                     self.scroll, self.empty, self.play_button, self.share_button, self.show_button,
                     self.delete_button, self.dot, self.status_text, self.stop_button):
            root.addSubview_(view)
        self.layout()
        self.show_status()

    @objc.python_method
    def layout(self) -> None:
        size = self.window.contentView().bounds().size
        w, h = size.width, size.height
        self.logo.setFrame_(NSMakeRect(PAD, PAD - 4, 60, 60))
        self.name.setFrame_(NSMakeRect(PAD + 74, PAD, w - PAD * 2 - 74 - 320, 32))
        self.tagline.setFrame_(NSMakeRect(PAD + 75, PAD + 34, w - PAD * 2 - 330, 20))
        self.language_popup.setFrame_(NSMakeRect(w - PAD - 130, PAD, 130, 26))
        self.gear.setFrame_(NSMakeRect(w - PAD - 130 - 8 - 40, PAD - 1, 40, 28))
        self.voice.sizeToFit()
        vw = self.voice.frame().size.width
        self.voice.setFrame_(NSMakeRect(w - PAD - vw, PAD + 34, vw, 20))

        top = PAD + 86
        card_w = (w - PAD * 2 - GAP * 2) / 3
        for i, card in enumerate(self.cards):
            card.place(NSMakeRect(PAD + i * (card_w + GAP), top, card_w, CARD_H))

        top += CARD_H + 26
        self.section.setFrame_(NSMakeRect(PAD, top, 400, 22))
        top += 30
        bottom = h - 108
        self.scroll.setFrame_(NSMakeRect(PAD - 8, top, w - PAD * 2 + 16, bottom - top))
        self.empty.sizeToFit()
        ew = self.empty.frame().size.width
        self.empty.setFrame_(NSMakeRect((w - ew) / 2, top + (bottom - top) / 2 - 10, ew, 20))

        y = h - 96
        x = PAD
        for b in (self.play_button, self.share_button, self.show_button):
            b.sizeToFit()
            bw = b.frame().size.width + 16
            b.setFrame_(NSMakeRect(x, y, bw, 32))
            x += bw + 8
        self.delete_button.sizeToFit()
        dw = self.delete_button.frame().size.width + 16
        self.delete_button.setFrame_(NSMakeRect(w - PAD - dw, y, dw, 32))

        y = h - 46
        self.dot.setFrame_(NSMakeRect(PAD + 2, y + 6, 10, 10))
        self.stop_button.sizeToFit()
        sw = self.stop_button.frame().size.width + 16
        self.stop_button.setFrame_(NSMakeRect(w - PAD - sw, y - 4, sw, 30))
        self.status_text.setFrame_(NSMakeRect(PAD + 22, y + 1, w - PAD * 2 - sw - 36, 20))

    def windowDidResize_(self, notification):
        self.layout()

    def windowShouldClose_(self, sender):
        sender.orderOut_(None)  # the app stays in the menu bar
        return False

    # ---- menu bar ----

    @objc.python_method
    def build_menu(self) -> None:
        bar = NSMenu.alloc().init()
        app_item, edit_item = NSMenuItem.alloc().init(), NSMenuItem.alloc().init()
        bar.addItem_(app_item)
        bar.addItem_(edit_item)
        app_menu = NSMenu.alloc().init()
        app_menu.addItemWithTitle_action_keyEquivalent_(t("ui_open"), "showWindow:", "o").setTarget_(self)
        app_menu.addItemWithTitle_action_keyEquivalent_(t("ui_settings"), "showSettings:", ",").setTarget_(self)
        app_menu.addItem_(NSMenuItem.separatorItem())
        app_menu.addItemWithTitle_action_keyEquivalent_(t("ui_quit"), "terminate:", "q")
        app_item.setSubmenu_(app_menu)
        edit = NSMenu.alloc().initWithTitle_("Edit")
        for title, action, key in (("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"),
                                   ("Select All", "selectAll:", "a")):
            edit.addItemWithTitle_action_keyEquivalent_(title, action, key)
        edit_item.setSubmenu_(edit)
        NSApp.setMainMenu_(bar)

    @objc.python_method
    def build_status_item(self) -> None:
        self.status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        image = symbol("graduationcap.fill", 14)
        if image:
            image.setTemplate_(True)
        self.status_item.button().setImage_(image)
        self.status_menu = NSMenu.alloc().init()
        self.status_menu.setAutoenablesItems_(False)
        self.menu_status = self.status_menu.addItemWithTitle_action_keyEquivalent_("", None, "")
        self.menu_status.setEnabled_(False)
        self.status_menu.addItem_(NSMenuItem.separatorItem())
        self.menu_stop = self.status_menu.addItemWithTitle_action_keyEquivalent_(t("ui_stop"), "stop:", "")
        self.menu_stop.setTarget_(self)
        self.menu_open = self.status_menu.addItemWithTitle_action_keyEquivalent_(t("ui_open"), "showWindow:", "")
        self.menu_open.setTarget_(self)
        self.status_menu.addItem_(NSMenuItem.separatorItem())
        self.menu_quit = self.status_menu.addItemWithTitle_action_keyEquivalent_(t("ui_quit"), "terminate:", "")
        self.status_item.setMenu_(self.status_menu)

    # ---- table ----

    def numberOfRowsInTableView_(self, table):
        return len(self.entries)

    def tableView_viewForTableColumn_row_(self, table, column, row):
        entry = self.entries[row]
        key = column.identifier()
        if key == "steps":
            value = str(entry.steps) if entry.tutorial else "–"
        elif key == "title" and entry.error:
            value = f"⚠︎ {entry.title}"
        elif key == "author" and entry.team:
            value = " · ".join(v for v in (entry.author, t("ui_team")) if v)
        else:
            value = getattr(entry, key)
        width = column.width()
        cell = NSTableCellView.alloc().initWithFrame_(NSMakeRect(0, 0, width, 34))
        field = text_label(value, 13, NSFontWeightSemibold if key == "title" else NSFontWeightMedium,
                           None if key == "title" else NSColor.secondaryLabelColor())
        field.setFrame_(NSMakeRect(2, 8, width - 4, 18))
        field.setAutoresizingMask_(NSViewWidthSizable | NSViewMinYMargin | NSViewMaxYMargin)
        field.cell().setTruncatesLastVisibleLine_(True)
        field.setLineBreakMode_(4)  # truncate the tail
        cell.addSubview_(field)
        cell.setTextField_(field)
        return cell

    def tableViewSelectionDidChange_(self, notification):
        self.update_buttons()

    @objc.python_method
    def selected(self):
        row = self.table.selectedRow()
        return self.entries[row] if 0 <= row < len(self.entries) else None

    @objc.python_method
    def update_buttons(self) -> None:
        entry = self.selected()
        busy = self.engine.running
        self.play_button.setEnabled_(bool(entry and entry.tutorial) and not busy)
        for b in (self.share_button, self.show_button, self.delete_button):
            b.setEnabled_(entry is not None)
        for card in self.cards[:2]:
            card.setAlphaValue_(0.45 if busy else 1.0)
        self.stop_button.setHidden_(not busy)
        self.stop_button.setTitle_(t("ui_finish") if self.engine.mode == "record" else t("ui_stop"))
        self.menu_stop.setEnabled_(busy)
        self.menu_stop.setTitle_(t("ui_finish") if self.engine.mode == "record" else t("ui_stop"))
        self.empty.setHidden_(bool(self.entries))

    @objc.python_method
    def cloud_on(self) -> bool:
        return self.setting("brain") == "cloud" and bool(library.get_key(cloud.TOKEN_KEY))

    def reload(self, select=None):
        self.entries = (library.scan_team() if self.cloud_on() else []) + library.scan()
        self.table.reloadData()
        rows = [i for i, e in enumerate(self.entries) if select is not None and e.path == Path(select)]
        if rows or self.entries:
            self.table.selectRowIndexes_byExtendingSelection_(NSIndexSet.indexSetWithIndex_(rows[0] if rows else 0),
                                                               False)
        self.update_buttons()

    # ---- status ----

    @objc.python_method
    def set_status(self, status) -> None:
        self.status = status
        self.show_status()

    @objc.python_method
    def show_status(self) -> None:
        tone = TONES.get(self.status.tone)
        color = rgb(tone) if tone else NSColor.tertiaryLabelColor()
        self.dot.layer().setBackgroundColor_(color.CGColor())
        self.status_text.setStringValue_(self.status.text)
        self.menu_status.setTitle_(self.status.text[:80])
        recording = self.engine.running and self.engine.mode == "record"
        self.status_item.button().setTitle_(" REC" if recording else "")
        self.update_buttons()
        self.layout()

    def engineLine_(self, line):
        status = library.status_for(line, self.engine.mode, t)
        if status:
            self.set_status(status)
            if status.path:
                self.reload(status.path)

    def engineExited_(self, code):
        if self.status.tone == "live":
            self.set_status(library.Status(t("ui_stopped")))
        else:
            self.show_status()
        if self.engine.mode == "record":
            self.reload(self.status.path)
            self.showWindow_(None)
        self.sync_team()

    # ---- actions ----

    @objc.python_method
    def start(self, mode: str, tutorial: Path | None = None) -> None:
        if self.engine.running:
            self.alert(t("ui_busy"))
            return
        cmd = library.engine_command(mode, tutorial=tutorial, language=self.language, author=NSFullUserName() or "",
                                     mute=not self.speak, model=self.model, tts=self.setting("tts"),
                                     voice=self.setting("voice"), stt=self.setting("stt"), mic=self.setting("mic"),
                                     brain=self.setting("brain"))
        self.engine.start(mode, cmd, library.engine_env())
        self.set_status(library.Status("…", "live"))
        NSApp.hide_(None)  # back to the software the person is learning

    def help_(self, sender):
        self.start("help")

    def play_(self, sender):
        entry = self.selected()
        if entry and entry.tutorial:
            self.start("play", entry.path)

    def record_(self, sender):
        if self.engine.running:
            self.alert(t("ui_busy"))
            return
        alert = NSAlert.alloc().init()
        alert.setMessageText_(t("ui_record_title"))
        alert.setInformativeText_(t("ui_record_text"))
        alert.addButtonWithTitle_(t("ui_start"))
        alert.addButtonWithTitle_(t("ui_cancel"))
        if alert.runModal() == NSAlertFirstButtonReturn:
            self.start("record")

    def importTutorial_(self, sender):
        alert = NSAlert.alloc().init()
        alert.setMessageText_(t("ui_import_title"))
        alert.setInformativeText_(t("ui_import_text"))
        link = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 360, 24))
        link.setPlaceholderString_("https://…/tutorial.tutor.md")
        alert.setAccessoryView_(link)
        alert.addButtonWithTitle_(t("ui_import_link"))
        alert.addButtonWithTitle_(t("ui_import_file"))
        alert.addButtonWithTitle_(t("ui_cancel"))
        alert.window().setInitialFirstResponder_(link)
        answer = alert.runModal()
        if answer == NSAlertFirstButtonReturn and link.stringValue().strip():
            self.import_from(link.stringValue())
        elif answer == NSAlertSecondButtonReturn:
            panel = NSOpenPanel.openPanel()
            panel.setAllowsMultipleSelection_(True)
            panel.setCanChooseDirectories_(False)
            if panel.runModal() == NSModalResponseOK:
                for url in panel.URLs():
                    self.import_from(url.path())

    @objc.python_method
    def import_from(self, source: str) -> None:
        def work() -> None:
            try:
                path = library.import_tutorial(source)
                title = library.scan_one(path).title
                AppHelper.callAfter(self.imported_, (path, library.Status(t("ui_imported", title=title), "done")))
            except Exception as exc:
                AppHelper.callAfter(self.imported_, (None, library.Status(t("ui_import_failed", error=exc), "error")))

        threading.Thread(target=work, daemon=True).start()

    def imported_(self, result):
        path, status = result
        self.set_status(status)
        self.reload(path)

    def share_(self, sender):
        """With Screen Tutor Cloud: choose who in the team sees it (or publish it first); always: send a copy."""
        entry = self.selected()
        if not entry:
            return
        if not self.cloud_on():
            self.send_copy(sender)
            return
        menu = NSMenu.alloc().init()
        first = ("ui_share_team", "shareTeam:") if entry.team else ("ui_publish_team", "publishTeam:")
        for key, action in (first, ("ui_send_copy", "sendCopy:")):
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(t(key), action, "")
            item.setTarget_(self)
            menu.addItem_(item)
        menu.popUpMenuPositioningItem_atLocation_inView_(None, NSMakePoint(0, sender.bounds().size.height + 4), sender)

    def sendCopy_(self, sender):
        self.send_copy(self.share_button)

    @objc.python_method
    def send_copy(self, anchor) -> None:
        entry = self.selected()
        if entry:
            picker = NSSharingServicePicker.alloc().initWithItems_([NSURL.fileURLWithPath_(str(entry.path))])
            picker.showRelativeToRect_ofView_preferredEdge_(anchor.bounds(), anchor, NSMinYEdge)

    # ---- sharing with the team (Screen Tutor Cloud) ----

    def shareTeam_(self, sender):
        entry = self.selected()
        if entry and entry.team:
            self.set_status(library.Status(t("ui_share_loading"), "live"))
            threading.Thread(target=self.load_sharing, args=(entry.cloud_name, entry.title), daemon=True).start()

    def publishTeam_(self, sender):
        entry = self.selected()
        if not entry or entry.team:
            return
        self.set_status(library.Status(t("ui_publishing", title=entry.title), "live"))
        threading.Thread(target=self.publish_now, args=(entry.path, entry.title), daemon=True).start()

    @objc.python_method
    def publish_now(self, path: Path, title: str) -> None:
        """A tutorial of this Mac goes to the team library (under a free name), then its sharing opens."""
        try:
            client = cloud.signed_in_client(self.language)
            name = client.publish(path.read_text(encoding="utf-8"), path.name.removesuffix(".tutor.md"))
        except (cloud.CloudError, OSError) as exc:
            AppHelper.callAfter(self.set_status, library.Status(str(exc), "error"))
            return
        AppHelper.callAfter(self.set_status, library.Status(t("ui_published", title=title), "done"))
        self.sync_team_now()
        self.load_sharing(name, title)

    @objc.python_method
    def load_sharing(self, name: str, title: str) -> None:
        try:
            client = cloud.signed_in_client(self.language)
            people, access = client.directory(), client.access(name)
        except cloud.CloudError as exc:
            AppHelper.callAfter(self.set_status, library.Status(str(exc), "error"))
            return
        AppHelper.callAfter(self.show_sharing, (name, title, people, access))

    @objc.python_method
    def show_sharing(self, args):
        name, title, people, access = args
        self.show_status()
        view, (everyone, some), boxes = sharing_view(people, access, self)
        self.share_radios, self.share_boxes = (everyone, some), boxes
        self.shareMode_(None)

        alert = NSAlert.alloc().init()
        alert.setMessageText_(t("ui_share_title", title=title))
        alert.setInformativeText_(t("ui_share_text"))
        alert.setAccessoryView_(view)
        alert.addButtonWithTitle_(t("ui_share_save"))
        alert.addButtonWithTitle_(t("ui_cancel"))
        while alert.runModal() == NSAlertFirstButtonReturn:
            checked = [key for key, box in boxes if box.state()]
            if some.state() and not checked:
                warn = NSAlert.alloc().init()
                warn.setMessageText_(t("ui_share_pick"))
                warn.runModal()
                continue
            visibility = "restricted" if some.state() else "org"
            threading.Thread(target=self.save_sharing, args=(name, title, visibility, cloud.grants_from(checked)),
                             daemon=True).start()
            break
        self.share_radios, self.share_boxes = (), []

    def shareMode_(self, sender):
        if len(getattr(self, "share_radios", ())) == 2:
            some = self.share_radios[1].state() == 1
            for _, box in self.share_boxes:
                box.setEnabled_(some)

    @objc.python_method
    def save_sharing(self, name: str, title: str, visibility: str, grants: list[dict]) -> None:
        try:
            cloud.signed_in_client(self.language).set_access(name, visibility, grants)
        except cloud.CloudError as exc:
            AppHelper.callAfter(self.set_status, library.Status(str(exc), "error"))
            return
        AppHelper.callAfter(self.set_status, library.Status(t("ui_share_saved", title=title), "done"))

    def reveal_(self, sender):
        entry = self.selected()
        if entry:
            NSWorkspace.sharedWorkspace().activateFileViewerSelectingURLs_([NSURL.fileURLWithPath_(str(entry.path))])

    def delete_(self, sender):
        entry = self.selected()
        if not entry:
            return
        alert = NSAlert.alloc().init()
        alert.setAlertStyle_(NSAlertStyleWarning)
        alert.setMessageText_(t("ui_delete_title", title=entry.title))
        alert.setInformativeText_(t("ui_team_delete_text") if entry.team else t("ui_delete_text"))
        alert.addButtonWithTitle_(t("ui_delete"))
        alert.addButtonWithTitle_(t("ui_cancel"))
        if alert.runModal() != NSAlertFirstButtonReturn:
            return
        if entry.team:  # on the service: gone for the whole team (author or admin only)
            threading.Thread(target=self.delete_team, args=(entry.cloud_name,), daemon=True).start()
            return
        NSWorkspace.sharedWorkspace().recycleURLs_completionHandler_(
            [NSURL.fileURLWithPath_(str(entry.path))], lambda urls, error: AppHelper.callAfter(self.reload, None))

    @objc.python_method
    def delete_team(self, name: str) -> None:
        try:
            cloud.signed_in_client(self.language).delete_tutorial(name)
        except cloud.CloudError as exc:
            AppHelper.callAfter(self.set_status, library.Status(str(exc), "error"))
            return
        self.sync_team_now()

    # ---- the team library (Screen Tutor Cloud) ----

    @objc.python_method
    def sync_team(self) -> None:
        if self.cloud_on():
            threading.Thread(target=self.sync_team_now, daemon=True).start()

    @objc.python_method
    def sync_team_now(self) -> None:
        """Mirrors the team library into ~/Documents/Screen Tutor/Team, then refreshes the list."""
        with self.sync_lock:
            try:
                cloud.sync_library(cloud.signed_in_client(self.language), library.TEAM)
            except (cloud.CloudError, OSError) as exc:
                AppHelper.callAfter(self.set_status, library.Status(t("ui_sync_failed", error=exc), "error"))
        AppHelper.callAfter(self.reload_keeping_selection)

    def reload_keeping_selection(self):
        entry = self.selected()
        self.reload(entry.path if entry else None)

    def stop_(self, sender):
        self.engine.stop()

    def showWindow_(self, sender):
        self.window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)

    def changeLanguage_(self, sender):
        self.language = LANGUAGES[sender.indexOfSelectedItem()]
        self.defaults.setObject_forKey_(self.language, "language")
        set_language(self.language)
        self.build_menu()
        self.status_menu = None
        NSStatusBar.systemStatusBar().removeStatusItem_(self.status_item)
        self.build_status_item()
        if self.status.tone in ("info",):
            self.status = library.Status(t("ui_ready"))
        self.build_window()
        self.reload(None)

    # ---- settings window ----

    @objc.python_method
    def setting(self, key: str) -> str | None:
        value = self.defaults.stringForKey_(key)
        return str(value) if value else None

    @objc.python_method
    def save(self, key: str, value: str | None) -> None:
        if value:
            self.defaults.setObject_forKey_(value, key)
        else:
            self.defaults.removeObjectForKey_(key)
        if self.engine.running:
            self.set_status(library.Status(t("ui_next_start"), "live"))

    @objc.python_method
    def popup(self, items: list[tuple[str | None, str, bool]], selected: str | None, action: str) -> NSPopUpButton:
        """items: (value, title, enabled)."""
        button = NSPopUpButton.alloc().initWithFrame_pullsDown_(NSMakeRect(0, 0, 300, 26), False)
        button.setAutoenablesItems_(False)
        for value, title, enabled in items:
            button.addItemWithTitle_(title)
            button.lastItem().setEnabled_(enabled)
            button.lastItem().setRepresentedObject_(value or "")
        values = [v or None for v, _, _ in items]
        button.selectItemAtIndex_(values.index(selected) if selected in values else 0)
        button.setTarget_(self)
        button.setAction_(action)
        return button

    @objc.python_method
    def option_items(self, options, none_title: str = "") -> list:
        items = []
        for value, name, module, key in options:
            where = t("ui_online") if key else t("ui_local")
            title = name or none_title
            if value != "none":
                title = f"{title} · {where}"
            ok = library.installed(module)
            items.append((value, title if ok else f"{title} ({t('ui_not_installed')})", ok))
        return items

    def showSettings_(self, sender):
        if self.settings_window is None:
            self.settings_window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, 540, 470), NSWindowStyleMaskTitled | NSWindowStyleMaskClosable, NSBackingStoreBuffered, False)
            self.settings_window.setReleasedWhenClosed_(False)
            self.settings_window.center()
        self.settings_window.setTitle_(t("ui_settings_title"))
        self.build_settings()
        self.settings_window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)

    @objc.python_method
    def build_settings(self) -> None:
        root = Flipped.alloc().initWithFrame_(NSMakeRect(0, 0, 540, 470))
        self.settings_window.setContentView_(root)
        tts = self.setting("tts") or library.TTS_OPTIONS[0][0]
        stt = self.setting("stt") or library.STT_OPTIONS[0][0]
        rows = []

        def row(title: str, control, height: int = 26) -> None:
            rows.append((title, control, height))

        def section(title: str) -> None:
            rows.append((title, None, 0))

        brain = self.setting("brain") or "claude"
        section(t("ui_brain"))
        self.brain_popup = self.popup([("claude", t("ui_brain_local"), True), ("cloud", t("ui_brain_cloud"), True)],
                                      brain, "changeBrain:")
        row(t("ui_engine"), self.brain_popup)
        if brain == "cloud":
            signed_in = bool(library.get_key(cloud.TOKEN_KEY))
            if self.cloud_login_code:
                title = t("ui_cloud_waiting", code=self.cloud_login_code)
            elif signed_in:
                title = t("ui_cloud_sign_out", org=self.setting("cloud_org") or "Screen Tutor Cloud")
            else:
                title = t("ui_cloud_sign_in")
            self.cloud_button = button(title, self, "cloudAccount:")
            self.cloud_button.setEnabled_(not self.cloud_login_code)
            row(t("ui_cloud_account"), self.cloud_button, 30)

        section("Claude")
        self.model_popup = self.popup([(m, n or t("ui_model_default"), True) for m, n in library.MODELS], self.model,
                                      "changeModel:")
        row(t("ui_model"), self.model_popup)

        section(t("ui_voice_engine"))
        self.tts_popup = self.popup(self.option_items(library.TTS_OPTIONS), tts, "changeTTS:")
        row(t("ui_engine"), self.tts_popup)
        self.voice_box = NSComboBox.alloc().initWithFrame_(NSMakeRect(0, 0, 300, 26))
        names = library.QWEN_VOICES if tts == "qwen" else library.say_voices(self.language) if tts == "say" else []
        self.voice_box.addItemsWithObjectValues_(names)
        self.voice_box.setPlaceholderString_(t("ui_voice_default"))
        self.voice_box.setStringValue_(self.setting("voice") or "")
        self.voice_box.setTarget_(self)
        self.voice_box.setAction_("changeVoiceName:")
        row(t("ui_voice_name"), self.voice_box)
        if tts == "elevenlabs":
            row(t("ui_api_key"), self.key_field("ELEVENLABS_API_KEY"))

        section(t("ui_stt"))
        self.stt_popup = self.popup(self.option_items(library.STT_OPTIONS, t("ui_stt_none")), stt, "changeSTT:")
        row(t("ui_engine"), self.stt_popup)
        if stt == "voxtral":
            row(t("ui_api_key"), self.key_field("MISTRAL_API_KEY"))
        mics = [(None, t("ui_mic_default"), True)] + [(m, m, True) for m in library.microphones()]
        self.mic_popup = self.popup(mics, self.setting("mic"), "changeMic:")
        row(t("ui_mic"), self.mic_popup)

        y = 24
        for title, control, height in rows:
            if control is None:
                label = text_label(title, 13, NSFontWeightBold)
                label.setFrame_(NSMakeRect(24, y + (8 if y > 24 else 0), 300, 18))
                root.addSubview_(label)
                y += 34 if y > 24 else 26
                continue
            label = text_label(title, 13, NSFontWeightMedium, NSColor.secondaryLabelColor())
            label.setAlignment_(2)  # right
            label.setFrame_(NSMakeRect(24, y + 4, 170, 18))
            control.setFrame_(NSMakeRect(206, y, 300, height))
            root.addSubview_(label)
            root.addSubview_(control)
            y += height + 12
        hint = text_label(t("ui_settings_hint"), 12, NSFontWeightMedium, NSColor.secondaryLabelColor(), wrap=True)
        hint.setFrame_(NSMakeRect(24, y + 14, 492, 34))
        root.addSubview_(hint)
        frame = self.settings_window.frame()
        height = y + 70 + (frame.size.height - self.settings_window.contentView().frame().size.height)
        self.settings_window.setFrame_display_(NSMakeRect(frame.origin.x, frame.origin.y + frame.size.height - height,
                                                         540, height), True)
        root.setFrame_(NSMakeRect(0, 0, 540, y + 70))

    @objc.python_method
    def key_field(self, name: str) -> NSSecureTextField:
        field = NSSecureTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 300, 24))
        field.setStringValue_(library.get_key(name))
        field.setPlaceholderString_(name)
        field.cell().setSendsActionOnEndEditing_(True)
        field.setIdentifier_(name)
        field.setTarget_(self)
        field.setAction_("changeKey:")
        return field

    def changeBrain_(self, sender):
        self.save("brain", sender.selectedItem().representedObject() or None)
        self.build_settings()
        self.reload(None)
        self.sync_team()

    def cloudAccount_(self, sender):
        if library.get_key(cloud.TOKEN_KEY):
            token = library.get_key(cloud.TOKEN_KEY)
            threading.Thread(target=cloud.CloudClient(token=token, language=self.language).sign_out,
                             daemon=True).start()
            library.set_key(cloud.TOKEN_KEY, "")
            self.save("cloud_org", None)
            shutil.rmtree(library.TEAM, ignore_errors=True)  # the team's tutorials stay with the team
            self.build_settings()
            self.reload(None)
            return
        threading.Thread(target=self.cloud_sign_in, daemon=True).start()

    @objc.python_method
    def cloud_sign_in(self) -> None:
        """Device flow: show the code, open the browser, wait for the approval, keep the token."""
        client = cloud.CloudClient(language=self.language)
        try:
            flow = client.start_login()
            self.cloud_login_code = flow["user_code"]
            AppHelper.callAfter(self.build_settings)
            AppHelper.callAfter(lambda: NSWorkspace.sharedWorkspace().openURL_(
                NSURL.URLWithString_(flow["verification_uri_complete"])))
            got = client.wait_for_login(flow)  # gives up when the code expires (10 min)
            library.set_key(cloud.TOKEN_KEY, got["token"])
            AppHelper.callAfter(self.save, "cloud_org", got.get("org_name") or got.get("org_id"))
            self.sync_team_now()
        except cloud.CloudError as exc:
            if exc.code != "cancelled":
                AppHelper.callAfter(self.set_status, library.Status(t("ui_cloud_failed", error=exc), "error"))
        finally:
            self.cloud_login_code = None
            AppHelper.callAfter(self.build_settings)

    def changeModel_(self, sender):
        self.model = sender.selectedItem().representedObject() or None
        self.save("model", self.model)

    def changeTTS_(self, sender):
        value = sender.selectedItem().representedObject() or None
        if value != (self.setting("tts") or library.TTS_OPTIONS[0][0]):
            self.save("voice", None)  # a voice name belongs to its engine
        self.save("tts", value)
        self.build_settings()

    def changeVoiceName_(self, sender):
        self.save("voice", sender.stringValue().strip() or None)

    def changeSTT_(self, sender):
        self.save("stt", sender.selectedItem().representedObject() or None)
        self.build_settings()

    def changeMic_(self, sender):
        self.save("mic", sender.selectedItem().representedObject() or None)

    def changeKey_(self, sender):
        library.set_key(str(sender.identifier()), sender.stringValue().strip())

    def changeVoice_(self, sender):
        self.speak = bool(sender.state())
        self.defaults.setBool_forKey_(not self.speak, "mute")

    @objc.python_method
    def alert(self, text: str) -> None:
        alert = NSAlert.alloc().init()
        alert.setMessageText_(text)
        alert.runModal()

    # ---- application ----

    def applicationDockMenu_(self, app):
        menu = NSMenu.alloc().init()
        menu.setAutoenablesItems_(False)
        if self.engine.running:
            item = menu.addItemWithTitle_action_keyEquivalent_(
                t("ui_finish") if self.engine.mode == "record" else t("ui_stop"), "stop:", "")
            item.setTarget_(self)
        return menu

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
        self.showWindow_(None)
        return True

    def applicationWillTerminate_(self, notification):
        self.engine.kill()


def main() -> None:
    from Foundation import NSBundle, NSProcessInfo

    # The process is Python: give the menu bar and the Dock the app's own name.
    info = NSBundle.mainBundle().localizedInfoDictionary() or NSBundle.mainBundle().infoDictionary()
    if info is not None:
        info["CFBundleName"] = "Screen Tutor"
    NSProcessInfo.processInfo().setProcessName_("Screen Tutor")
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    icon = NSImage.alloc().initWithContentsOfFile_(str(ICON))
    if icon:
        app.setApplicationIconImage_(icon)
    controller = Controller.alloc().init()
    app.setDelegate_(controller)
    controller.showWindow_(None)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
