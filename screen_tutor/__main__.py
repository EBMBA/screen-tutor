import argparse
import os
import sys
import signal
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from AppKit import (
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSEvent,
    NSEventMaskKeyDown,
    NSEventMaskLeftMouseDown,
    NSEventTypeLeftMouseDown,
)
from PyObjCTools import AppHelper

from .audio import SAMPLE_RATE, Recorder, has_speech, is_dead, write_wav
from .atlas import LIST_PROMPT, learn, load_atlas, visible_icons
from .brain import GROUND_PROMPT, ClaudeSessionBrain, Pointer, tutor_prompt
from .capture import capture_screen, display_at, display_under_mouse, displays, frontmost_app, mouse_location
from .hotkey import accessibility_trusted, register_hotkey
from .manuals import CACHE, ensure_manual
from .profiles import MANUALS
from .overlay import Overlay
from .i18n import LANGUAGES, set_language, system_language, t
from .tutorial import START as TUTORIAL_START
from .tutorial import context as tutorial_context
from .tutorial import load as load_tutorial
from .speech import TTS_ENGINES, Speaker, make_voice
from .stt import ENGINES, make_transcriber
from .ui import ask_question

DEFAULT_HOTKEY = "right_option"
MIN_SPEECH_SECONDS = 0.4
MAX_SPEECH_SECONDS = 30
SNAP_POINTS = 12  # a pointer this close to a recognized atlas icon snaps onto it
STEP_SETTLE_SECONDS = 1.2  # after the user's action, wait for the app's screen to update
LESSON_IDLE_SECONDS = 600
MAX_LESSON_STEPS = 25
LISTEN_START_SOUND ="/System/Library/Sounds/Tink.aiff"
LISTEN_END_SOUND = "/System/Library/Sounds/Pop.aiff"


def cue(sound: str) -> None:
    subprocess.Popen(["afplay", "-v", "0.4", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def learn_icons(model: str | None) -> None:
    lister = ClaudeSessionBrain(model=model, system_prompt=LIST_PROMPT, max_turns=60)
    threading.Thread(target=lister.start, daemon=True).start()
    for n in range(5, 0, -1):
        print(f"Switch to the app to learn; starting in {n} s, then leave the mouse alone…", flush=True)
        time.sleep(1)
    app, display = frontmost_app(), display_under_mouse()
    print(f"[atlas] learning the icons of {app} on screen {display.name} "
          f"(moving the mouse stops it)", flush=True)
    learned = learn(app, lister, display)
    print(f"[atlas] {learned} icons learned for {app}; atlas total: {len(load_atlas(app))}")


def cloud_client(language: str):
    """The Screen Tutor Cloud client, signed in with the device token (environment, else Keychain)."""
    from .cloud import signed_in_client
    return signed_in_client(language)


def cloud_login(language: str) -> None:
    """Device flow in the terminal: opens the browser, waits for the approval, keeps the token in the Keychain."""
    from .cloud import TOKEN_KEY, CloudClient, CloudError
    from .library import set_key
    client = CloudClient(language=language)
    try:
        flow = client.start_login()
        print(f"[cloud] code {flow['user_code']}: approve it in the browser ({flow['verification_uri_complete']})",
              flush=True)
        subprocess.run(["open", flow["verification_uri_complete"]], check=False)
        got = client.wait_for_login(flow)
    except CloudError as exc:
        print(f"[cloud] {exc}", flush=True)
        sys.exit(1)
    set_key(TOKEN_KEY, got["token"])
    print(f"[cloud] signed in to {got.get('org_name') or got['org_id']}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(prog="screen-tutor")
    parser.add_argument("--hotkey", default=DEFAULT_HOTKEY, help=f"hold-to-talk key or combination (default: {DEFAULT_HOTKEY})")
    parser.add_argument("--stt", choices=(*ENGINES, "none"), default="parakeet",
                        help="speech recognition (default: parakeet); none = typed question")
    parser.add_argument("--language", choices=LANGUAGES, default=os.environ.get("SCREEN_TUTOR_LANGUAGE"),
                        help="conversation language, fr or en (default: the macOS language)")
    parser.add_argument("--once", metavar="QUESTION", help="a single typed question, no hotkey")
    parser.add_argument("--model", help="model passed to claude (e.g. sonnet)")
    parser.add_argument("--tts", choices=TTS_ENGINES, default="qwen",
                        help="speech synthesis (default: qwen, local and natural)")
    parser.add_argument("--voice", help="voice: qwen = serena, ryan…; say = macOS voice name (say -v '?'); "
                                        "elevenlabs = voice ID")
    parser.add_argument("--mute", action="store_true", help="do not read answers aloud")
    parser.add_argument("--mic", help="microphone to use, by part of its name (e.g. MacBook); "
                                      "default: the system microphone")
    parser.add_argument("--tutorial", metavar="FILE_OR_URL",
                        help="play a creator's tutorial (*.tutor.md): Screen Tutor guides you through its steps")
    parser.add_argument("--record", nargs="?", const="", metavar="OUT",
                        help="record a demonstration and write a playable tutorial from it "
                             "(OUT: the *.tutor.md to write; default: named after its title)")
    parser.add_argument("--author", help="author name written in recorded tutorials")
    parser.add_argument("--skills", metavar="DIR",
                        help="with --record: folder for the skill (default: next to the tutorial)")
    parser.add_argument("--team", metavar="DIR",
                        help="with --record --brain cloud: the Mac's copy of the team library, where the "
                             "published tutorial is written")
    parser.add_argument("--library", metavar="DIR",
                        help="the team's tutorials Claude may draw on (default: ~/Documents/Screen Tutor/Tutorials)")
    parser.add_argument("--app", action="store_true", help="open the Mac window (library, play, record)")
    parser.add_argument("--no-skill", action="store_true",
                        help="with --record: write only the tutorial, not the Claude skill (SKILL.md)")
    parser.add_argument("--learn-icons", action="store_true",
                        help="learn the icon names of the frontmost app (hovers their tooltips)")
    parser.add_argument("--brain", choices=("claude", "cloud"), default="claude",
                        help="claude = your own Claude Code on this Mac (default); cloud = Screen Tutor Cloud")
    parser.add_argument("--login", action="store_true",
                        help="sign this Mac in to Screen Tutor Cloud (opens the browser), then exit")
    args = parser.parse_args()
    args.language = args.language or system_language()
    set_language(args.language)
    if args.app:
        from .app import main as app_main
        app_main()
        return
    if args.learn_icons:
        learn_icons(args.model)
        return
    if args.login:
        cloud_login(args.language)
        return
    if args.record is not None:
        from .record import record_main
        record_main(args)
        return

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    overlay = Overlay(on_hide=AppHelper.stopEventLoop if args.once else None)
    CACHE.mkdir(parents=True, exist_ok=True)

    def prepare_manuals() -> None:
        for name, pdf in set(MANUALS.values()):
            try:
                ensure_manual(name, pdf)
            except Exception as exc:
                print(f"[manual] {name}: {exc}")

    threading.Thread(target=prepare_manuals, daemon=True).start()
    from .library import TUTORIALS
    library = Path(args.library).expanduser() if args.library else TUTORIALS
    if args.brain == "cloud":
        from .cloud import CloudBrain
        client = cloud_client(args.language)
        brain = CloudBrain(client, model=args.model)
    else:
        brain = ClaudeSessionBrain(model=args.model, manuals=CACHE, library=library,
                                   system_prompt=tutor_prompt(args.language))
    # A playable tutorial: its steps stay in Claude's context, with the step reached so far.
    course = {"tutorial": None, "step": 0, "started": False}
    if args.tutorial:
        try:
            course["tutorial"] = load_tutorial(args.tutorial)
        except Exception as exc:
            print(f"[error] tutorial {args.tutorial}: {exc}")
            sys.exit(1)
        tut = course["tutorial"]
        brain.context = lambda: tutorial_context(tut, course["step"])
        if args.brain == "cloud":  # a team tutorial: its plays count in the admins' insights
            from .library import TEAM
            path = Path(args.tutorial).expanduser()
            if path.exists() and path.resolve().parent == TEAM.resolve():
                course["team_name"] = path.name
        print(f"[tutorial] \u201c{tut.title}\u201d" + (f" by {tut.author}" if tut.author else "")
              + f", {len(tut.steps)} steps")
    # Second session, no conversation: the zoomed look that places the circle precisely.
    if args.brain == "cloud":
        grounder = CloudBrain(client, model=args.model, system_prompt=GROUND_PROMPT, remember=False)
    else:
        grounder = ClaudeSessionBrain(model=args.model, system_prompt=GROUND_PROMPT, max_turns=20)
    for session in (brain, grounder):
        threading.Thread(target=session.start, daemon=True).start()
    busy = threading.Lock()

    voice = args.stt != "none" and not args.once
    transcriber = make_transcriber(args.stt, args.language) if voice else None
    # MLX arrays are tied to the thread that made them: all STT work stays on one thread.
    stt_thread = ThreadPoolExecutor(max_workers=1)
    recorder = Recorder(args.mic)
    # PortAudio calls stay off the main thread: stream.stop() there deadlocks with CoreAudio.
    audio_thread = ThreadPoolExecutor(max_workers=1)
    audio_ready = threading.Event()
    recorded = {"samples": None, "mic": None, "released_at": 0.0}  # mic: Future of recorder.start()
    listening = {"on": False}  # main thread only
    recorded_nothing = np.zeros(0, np.float32)
    def voice_ready(error) -> None:
        if error:
            print(f"[error] voice {args.tts}: {error}")
        else:
            print(f"[{args.tts}] voice ready")

    timing = {"t0": 0.0}

    def audio_started() -> None:
        if timing["t0"]:  # answers only, not "Je n'ai rien entendu"
            print(f"[voice] first sound {time.monotonic() - timing['t0']:.1f}s after the question")
            timing["t0"] = 0.0

    speaker = None if args.mute else Speaker(make_voice(args.tts, args.voice, args.language),
                                             voice_ready, audio_started)

    # Tutorial: after an answer ending in [SUITE], the user's next action triggers the next step.
    lesson = {"active": False, "gen": 0, "steps": 0, "last": 0.0}
    screen = {"display": None}  # the screen being explained: captured, and where the overlay goes

    def present(caption: str, pointer=None, speak: bool = False) -> None:
        # During a tutorial the hint stays up until the user acts.
        timeout = LESSON_IDLE_SECONDS if lesson["active"] else 30.0
        AppHelper.callAfter(overlay.show, caption, pointer, timeout, screen["display"])
        if speak and speaker:
            speaker.say(caption)

    def listen(tmp: Path, hint: str) -> str | None:
        try:
            mic = recorded["mic"].result()
        except Exception as exc:
            print(f"[error] microphone: {exc}")
            present(t("mic_unavailable", error=exc))
            return None
        print(f"[mic] {mic}")
        if not audio_ready.wait(MAX_SPEECH_SECONDS):
            # Key release missed (focus change, lost event): stop anyway.
            AppHelper.callAfter(on_release)
            audio_ready.wait()
        samples = recorded["samples"]
        if len(samples) < MIN_SPEECH_SECONDS * SAMPLE_RATE:
            print("[too short]")
            AppHelper.callAfter(overlay.hide)
            return None
        if is_dead(samples):
            print(f"[dead mic] {mic} sent only zeros")
            present(t("mic_dead", mic=mic))
            return None
        if not has_speech(samples):
            print(f"[silence] {len(samples) / SAMPLE_RATE:.1f}s, peak {np.abs(samples).max():.4f}")
            present(t("heard_nothing"), speak=True)
            return None
        wav = write_wav(samples, tmp / "question.wav")
        start = time.monotonic()
        text = stt_thread.submit(transcriber.transcribe, wav, hint).result()
        print(f"[{transcriber.name} in {time.monotonic() - start:.2f}s] {text!r}")
        if not text:
            present(t("heard_nothing"), speak=True)
        return text or None

    def run_once(question: str | None, step: dict | None = None) -> bool:
        time.sleep(0.15)  # let the previous overlay leave the screen before capturing
        with tempfile.TemporaryDirectory(prefix="screen-tutor-") as tmp:
            # The screen under the mouse: where the user is working, and just clicked during a tutorial.
            display = display_at(*step["click"]) if step and step["click"] else display_under_mouse()
            if display != screen["display"]:
                AppHelper.callAfter(overlay.hide)  # the hint was on another screen
            screen["display"] = display
            capture = capture_screen(Path(tmp) / "screen.png", display)
            where = f", screen {display.name}" if len(displays()) > 1 else ""
            print(f"[capture] {capture.width}x{capture.height}{where}, frontmost app: {capture.frontmost_app}")
            question_was_spoken = question is None and voice and step is None
            if step is not None:
                question = step_message(step, capture)
            elif question_was_spoken:
                if not audio_ready.is_set():
                    present(t("listening"))
                question = listen(Path(tmp), capture.frontmost_app)
            elif question is None:
                question = ask_question(capture.frontmost_app)
            if not question:
                return False
            print(f"[question] {question}")
            # Show what was understood while Claude thinks: a bad transcription is spotted at once.
            if question_was_spoken:
                present(t("quote", text=question))
            else:
                present(t("looking_step") if step else t("looking"))
            # Typed questions have no key release: time from here.
            t0 = recorded["released_at"] if question_was_spoken else time.monotonic()
            timing["t0"] = t0
            reply = {"pointer": None, "text": "", "first": None}
            refining: list[threading.Thread] = []
            try:
                icons = visible_icons(capture.frontmost_app, capture.full_path, capture.points_width)
            except Exception as exc:
                print(f"[atlas] {exc}")
                icons = []
            if icons:
                print(f"[atlas] {len(icons)} icons recognized on screen")

            def refine(coarse) -> None:
                start = time.monotonic()
                try:
                    exact = grounder.locate(capture, coarse, question, tmp)
                except Exception as exc:  # includes Disagreement: no circle either way
                    print(f"[zoom] {exc}")
                    exact = None
                if exact:
                    print(f"[zoom {time.monotonic() - start:.1f}s] ({exact.x}, {exact.y}) "
                          f"(shift {exact.x - coarse.x:+d}, {exact.y - coarse.y:+d})")
                    reply["pointer"] = exact
                    present(reply["text"] or "…", exact)
                else:
                    # Not confirmed up close: no circle rather than a wrong one.
                    print(f"[zoom {time.monotonic() - start:.1f}s] not confirmed, no circle")

            def on_pointer(pointer) -> None:
                known = pointer and min(icons, default=None,
                                        key=lambda i: abs(i.x - pointer.x) + abs(i.y - pointer.y))
                if known and abs(known.x - pointer.x) <= SNAP_POINTS and abs(known.y - pointer.y) <= SNAP_POINTS:
                    # An icon learned from its tooltip: exact name and position, no zoom needed.
                    print(f"[atlas pointer] ({round(known.x)}, {round(known.y)}) {known.name}")
                    reply["pointer"] = Pointer(round(known.x), round(known.y), known.name)
                    present(reply["text"] or "…", reply["pointer"])
                elif pointer and not pointer.sure:
                    print(f"[uncertain pointer, no circle] ({pointer.x}, {pointer.y}) {pointer.label}")
                elif pointer:
                    print(f"[coarse pointer] ({pointer.x}, {pointer.y}) {pointer.label}")
                    # The circle waits for the zoomed look: a wrong circle is worse than a late one.
                    thread = threading.Thread(target=refine, args=(pointer,), daemon=True)
                    refining.append(thread)
                    thread.start()

            def on_sentence(sentence: str) -> None:
                if reply["first"] is None:
                    reply["first"] = time.monotonic() - t0
                    print(f"[first word {reply['first']:.1f}s after the question]")
                reply["text"] = f"{reply['text']} {sentence}".strip()
                present(reply["text"], reply["pointer"])
                if speaker:
                    speaker.say(sentence)

            def on_tool(name: str) -> None:
                print(f"[manual] Claude is searching the manual ({name})")
                if not reply.get("searching"):
                    reply["searching"] = True
                    present(t("checking_manual"), speak=True)

            answer = brain.ask(question, capture, on_pointer, on_sentence, on_tool, icons)
            print(f"[full answer {time.monotonic() - t0:.1f}s] {answer.text}")
            for thread in refining:
                thread.join(timeout=30)  # the crop lives in tmp, removed when this block ends
            lesson["steps"] = lesson["steps"] + 1 if step else 1
            lesson["last"] = time.monotonic()
            tut = course["tutorial"]
            if tut and answer.step:
                course["step"] = min(answer.step, len(tut.steps))
                print(f"[tutorial] step {course['step']}/{len(tut.steps)}")
            max_steps = max(MAX_LESSON_STEPS, 3 * len(tut.steps)) if tut else MAX_LESSON_STEPS
            lesson["active"] = answer.status == "suite" and lesson["steps"] < max_steps
            if tut and answer.status == "fin":
                print(f"[tutorial] \u201c{tut.title}\u201d finished")
                report_tutorial("tutorial_done")
            if lesson["active"] and tut and course["step"]:
                progress = t("step_progress", n=course["step"], total=len(tut.steps))
                present(f"{progress} · {reply['text'] or '…'}", reply["pointer"])
                print("[tutorial] the next step comes after your next action")
            elif lesson["active"]:
                print(f"[tutorial] step {lesson['steps']}: the next one comes after your next action")
                present(reply["text"] or "…", reply["pointer"])  # re-shown with the tutorial's long timeout
            elif step or answer.status == "fin":
                print("[tutorial] done")
            return True

    def step_message(step: dict, capture) -> str:
        if step["click"]:
            # The click in global points, told in the capture's pixels like everything Claude sees.
            d = capture.display
            x = round((step["click"][0] - d.left) * capture.width / capture.points_width)
            y = round((step["click"][1] - d.top) * capture.height / capture.points_height)
            action = f"Il vient de cliquer en ({x}, {y}) sur la capture."
        else:
            action = "Il vient de taper au clavier."
        return (f"[Suite du tutoriel] {action} Voici l'écran maintenant. Si l'étape a réussi, donne la suivante "
                f"(ou [FIN] si la tâche est terminée) ; sinon, dis-lui comment corriger.")

    def worker(question: str | None = None, step: dict | None = None) -> None:
        try:
            shown = run_once(question, step)
        except Exception as exc:
            print(f"[error] {exc}")
            present(t("error", error=exc))
            shown = True
        finally:
            busy.release()
        if args.once and not shown:
            AppHelper.callAfter(AppHelper.stopEventLoop)

    def on_user_action(event) -> None:
        """Any click or key press while a tutorial waits: the next step, once the screen has settled."""
        if not lesson["active"]:
            return
        if time.monotonic() - lesson["last"] > LESSON_IDLE_SECONDS:
            lesson["active"] = False
            print("[tutorial] dropped (idle)")
            return
        click = None
        if event.type() == NSEventTypeLeftMouseDown:
            click = mouse_location()  # global points, top-left origin
        lesson["gen"] += 1
        # Debounced: several clicks or a typed word make one step, judged after the last one.
        AppHelper.callLater(STEP_SETTLE_SECONDS, run_step, lesson["gen"], {"click": click}, 0)

    def run_step(gen: int, step: dict, tries: int) -> None:
        if gen != lesson["gen"] or not lesson["active"]:
            return
        if not busy.acquire(blocking=False):
            if tries < 20:  # still answering the previous step: try again shortly
                AppHelper.callLater(0.5, run_step, gen, step, tries + 1)
            return
        overlay.hide()
        if speaker:
            speaker.stop()
        threading.Thread(target=worker, args=(None, step), daemon=True).start()

    def report_tutorial(kind: str) -> None:
        name = course.get("team_name")
        if not name or course.get(kind):
            return
        course[kind] = True  # once per run
        seconds = round(time.monotonic() - course["started_at"]) if kind == "tutorial_done" else None
        threading.Thread(target=client.report, args=(kind, name, seconds), daemon=True).start()

    def on_press(question: str | None = None) -> None:
        if not busy.acquire(blocking=False):
            return
        if course["tutorial"] and not course["started"]:
            # The first press starts the tutorial: no question to record.
            course["started"] = True
            course["started_at"] = time.monotonic()
            report_tutorial("tutorial_start")
            lesson["gen"] += 1
            overlay.hide()
            threading.Thread(target=worker, args=(TUTORIAL_START,), daemon=True).start()
            return
        lesson["gen"] += 1  # a new question cancels a pending tutorial step
        overlay.hide()
        if speaker:
            speaker.stop()  # or the microphone records the previous answer
        if voice:
            audio_ready.clear()
            listening["on"] = True
            recorded["mic"] = audio_thread.submit(recorder.start)
            cue(LISTEN_START_SOUND)
        threading.Thread(target=worker, args=(question,), daemon=True).start()

    def finish_recording(keep: bool) -> None:
        recorded["released_at"] = time.monotonic()
        samples = recorder.stop()
        recorded["samples"] = samples if keep else recorded_nothing
        audio_ready.set()

    def on_release() -> None:
        if listening["on"]:
            listening["on"] = False
            audio_thread.submit(finish_recording, True)
            cue(LISTEN_END_SOUND)

    def on_cancel() -> None:
        if listening["on"]:
            listening["on"] = False
            audio_thread.submit(finish_recording, False)
            print("[cancelled: another key was typed]")

    if args.once:
        AppHelper.callAfter(on_press, args.once)
    else:
        if transcriber:
            def warmed(future) -> None:
                if future.exception():
                    print(f"[error] {transcriber.name}: {future.exception()}")
                else:
                    print(f"[{transcriber.name}] model ready")
            stt_thread.submit(transcriber.warm_up).add_done_callback(warmed)
        if not accessibility_trusted():
            print("[warning] The global hotkey needs the Accessibility permission for this terminal "
                  "(System Settings > Privacy & Security > Accessibility); then restart.")
        monitor = register_hotkey(args.hotkey, on_press,
                                  on_release if voice else None, on_cancel if voice else None)
        if monitor is None:
            print("[error] Could not install the global hotkey.")
        NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSEventMaskLeftMouseDown | NSEventMaskKeyDown, on_user_action)
        how = "hold" if voice else "press"
        print(f"Screen Tutor ready: {how} {args.hotkey} ({args.stt}). Ctrl+C to quit.")
        if course["tutorial"]:
            tut = course["tutorial"]
            key = args.hotkey.replace("_", " ").title()
            AppHelper.callLater(1.0, present, t("tutorial_ready", title=tut.title, app=tut.app or "the app", hotkey=key))

    def quit_now(*_) -> None:
        if speaker:
            speaker.stop()
        print("\nBye.")
        os._exit(0)  # the STT thread and MLX would otherwise hold the exit

    signal.signal(signal.SIGINT, quit_now)

    def heartbeat() -> None:
        # Python only runs signal handlers when it gets control back from the AppKit loop.
        AppHelper.callLater(0.5, heartbeat)

    heartbeat()
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
