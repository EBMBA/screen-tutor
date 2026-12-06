import subprocess

# Strings go through argv, never spliced into the AppleScript source.
_ASK = """on run argv
    activate
    set r to display dialog (item 1 of argv) default answer "" with title "Screen Tutor" buttons {"Annuler", "Demander"} default button "Demander" cancel button "Annuler"
    return text returned of r
end run"""


def ask_question(app: str) -> str | None:
    proc = subprocess.run(
        ["osascript", "-e", _ASK, f"Ta question sur {app} ?"],
        capture_output=True, text=True,
    )
    text = proc.stdout.strip()
    return text if proc.returncode == 0 and text else None
