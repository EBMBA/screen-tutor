"""The Mac window: the team's tutorial library, and big buttons to get help, follow or record a tutorial.

For people who never open a terminal. It runs the engine (`python -m screen_tutor …`) as a child
process, shows what it does in plain words, and lives in the menu bar while you work in the other app.

    python -m screen_tutor.app        (or: screen-tutor --app)
"""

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
from Foundation import NSURL, NSFullUserName, NSIndexSet, NSMakeRect, NSMakeSize, NSObject, NSUserDefaults
from PyObjCTools import AppHelper

from . import library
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


class Controller(NSObject):
    def init(self):
        self = objc.super(Controller, self).init()
        if self is None:
            return None
        self.defaults = NSUserDefaults.standardUserDefaults()
        language = self.defaults.stringForKey_("language")
        self.language = language if language in LANGUAGES else system_language()
        self.speak = not self.defaults.boolForKey_("mute")
        model = self.defaults.stringForKey_("model")
        self.model = model if model in [m for m, _ in library.MODELS] else None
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
        self.model_popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(NSMakeRect(0, 0, 170, 26), False)
        for alias, name in library.MODELS:
            self.model_popup.addItemWithTitle_(name or t("ui_model_default"))
        self.model_popup.selectItemAtIndex_([m for m, _ in library.MODELS].index(self.model))
        self.model_popup.setTarget_(self)
        self.model_popup.setAction_("changeModel:")
        self.model_popup.setToolTip_(t("ui_model"))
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

        for view in (self.logo, self.name, self.tagline, self.model_popup, self.language_popup, self.voice, *self.cards, self.section,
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
        self.model_popup.setFrame_(NSMakeRect(w - PAD - 130 - 10 - 170, PAD, 170, 26))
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

    def reload(self, select=None):
        self.entries = library.scan()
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

    # ---- actions ----

    @objc.python_method
    def start(self, mode: str, tutorial: Path | None = None) -> None:
        if self.engine.running:
            self.alert(t("ui_busy"))
            return
        cmd = library.engine_command(mode, tutorial=tutorial, language=self.language, author=NSFullUserName() or "",
                                     mute=not self.speak, model=self.model)
        self.engine.start(mode, cmd)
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
        entry = self.selected()
        if entry:
            picker = NSSharingServicePicker.alloc().initWithItems_([NSURL.fileURLWithPath_(str(entry.path))])
            picker.showRelativeToRect_ofView_preferredEdge_(sender.bounds(), sender, NSMinYEdge)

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
        alert.setInformativeText_(t("ui_delete_text"))
        alert.addButtonWithTitle_(t("ui_delete"))
        alert.addButtonWithTitle_(t("ui_cancel"))
        if alert.runModal() == NSAlertFirstButtonReturn:
            NSWorkspace.sharedWorkspace().recycleURLs_completionHandler_(
                [NSURL.fileURLWithPath_(str(entry.path))], lambda urls, error: AppHelper.callAfter(self.reload, None))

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

    def changeModel_(self, sender):
        alias, name = library.MODELS[sender.indexOfSelectedItem()]
        self.model = alias
        if alias:
            self.defaults.setObject_forKey_(alias, "model")
        else:
            self.defaults.removeObjectForKey_("model")
        name = name or t("ui_model_default")
        busy = self.engine.running
        self.set_status(library.Status(t("ui_model_next" if busy else "ui_model_set", model=name),
                                       "live" if busy else "info"))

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
