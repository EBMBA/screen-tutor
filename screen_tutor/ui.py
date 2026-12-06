import subprocess

from .i18n import t

# Strings go through argv, never spliced into the AppleScript source.
_ASK = """on run argv
    activate
    set r to display dialog (item 1 of argv) default answer "" with title "Screen Tutor" buttons {(item 3 of argv), (item 2 of argv)} default button (item 2 of argv) cancel button (item 3 of argv)
    return text returned of r
end run"""


def ask_question(app: str) -> str | None:
    proc = subprocess.run(
        ["osascript", "-e", _ASK, t("dialog_prompt", app=app), t("dialog_ask"), t("dialog_cancel")],
        capture_output=True, text=True,
    )
    text = proc.stdout.strip()
    return text if proc.returncode == 0 and text else None
