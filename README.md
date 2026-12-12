<p align="center">
  <img src="assets/hero.svg" alt="Screen Tutor: shows you the way, you take the step" width="100%">
</p>

# Screen Tutor

Hold a key, ask your question out loud, let go: Claude looks at your screen, answers aloud and in a caption, and circles the control to use. It remembers the conversation.

It only guides you: you do the clicking. Many AI tools do the work in your place; Screen Tutor shows you where to go, step after step, so the skill stays with you.

Built first for DaVinci Resolve (app profile, official manual, icon atlas), it works with any macOS app. It speaks English or French.

**For teams.** The colleague who knows how the ERP really works records a task once, explaining it out loud; Claude turns it into a step-by-step tutorial. A new hire then follows it in the real software, guided by Screen Tutor. Finance, HR, sales, operations: every know-how becomes something anyone can replay, from a Mac app that needs no terminal.

<p align="center">
  <img src="assets/app-window.png" alt="The Screen Tutor window: ask for help, record a tutorial, add a tutorial, and the team's tutorial library" width="760">
</p>

## Requirements

- An **Apple Silicon** Mac (the local speech engines run on MLX), macOS 14 or later.
- [Claude Code](https://claude.com/claude-code) installed and signed in (`claude` in a terminal): Screen Tutor uses it as its brain, with your own account.
- [uv](https://docs.astral.sh/uv/) and `ffmpeg` (`brew install uv ffmpeg`); the local engines use `ffmpeg` to read audio.
- In System Settings > Privacy & Security, for the terminal that runs the app:
  - **Screen Recording**: otherwise captures are blank.
  - **Accessibility**: otherwise the global hotkey is not detected (a warning is shown at launch).
  - **Microphone**: asked on the first recording.

  Restart the terminal after granting a permission.

## Install and run

As a tool, from GitHub:

```bash
uv tool install "screen-tutor[all] @ git+https://github.com/EBMBA/screen-tutor"
```

```bash
screen-tutor --model sonnet
```

Or from source:

```bash
git clone https://github.com/EBMBA/screen-tutor && cd screen-tutor
```

```bash
uv sync --extra all
```

```bash
uv run screen-tutor --model sonnet
```

Hold **Right Option** (⌥ right of the space bar), speak, let go. A short sound marks the start and end of listening, and your transcribed question shows while Claude thinks. Typing another key while holding Right Option (⌥+( for "{" on some layouts…) cancels the recording. Pressing again cuts the current answer. Your next click (or 30 s) dismisses the overlay, which lets clicks through.

The first launch downloads the local models (once, a few minutes).

**Language**: the conversation follows your macOS language (French if macOS is in French, English otherwise). Force it with `--language en` or `--language fr` (or `SCREEN_TUTOR_LANGUAGE`). It sets Claude's answers, the captions, the typed-question dialog, how timecodes are read aloud and the speech-recognition language. If you speak another language, Claude answers in yours.

**Several screens**: Screen Tutor looks at the screen under your mouse when you press the key, and shows the circle and caption there. During a tutorial it follows the screen you just clicked on.

## The Mac app

For people who never open a terminal: a window with three big buttons and the team's tutorial library.

```bash
scripts/make-app.sh --install
```

This builds a self-contained `Screen Tutor.app` (about 1.3 GB): its own Python 3.12 and every dependency, at the versions of `uv.lock`, live inside the bundle, so it keeps working if the checkout moves or goes away. It needs [uv](https://docs.astral.sh/uv/) to build (it fetches a relocatable Python once), and copies the app to `/Applications`. Open it from Launchpad or the Dock. On the Mac, Claude Code (`claude`, signed in) is still required; the speech models download on first use. `scripts/make-app.sh --dev` builds a small app that runs the checkout's `.venv` instead, and `uv run screen-tutor --app` opens the same window without building anything.

- **Ask for help**: starts the voice tutor; hold Right Option and ask about any software.
- **Record a tutorial**: you have 5 seconds to switch to the software, then do the task as usual, holding Right Option to explain a step out loud. Come back to Screen Tutor (its Dock icon) and click **Finish recording**: Claude writes the tutorial (and a Claude skill) into the library.
- **Add a tutorial**: from a `.tutor.md` file or a link.
- **Team tutorials**: double-click one to follow it on your own case: Screen Tutor adapts to what is really on your screen (another supplier, other amounts). **Share…** sends the file by Mail, AirDrop or Messages; anyone with Screen Tutor can play it.
- **Settings** (the gear, or ⌘,): the Claude model (Fable, Opus, Sonnet, Haiku, or Claude Code's default), the voice engine and voice (Qwen3-TTS, macOS voices, ElevenLabs), the transcription engine (Parakeet, Whisper, Voxtral, or none for typed questions) and the microphone. Engines that are not installed are greyed out; the ElevenLabs and Mistral API keys are kept in the macOS Keychain and handed to the engine at start. Changes apply from the next start.
- **Team knowledge**: the library is also what Claude knows. Ask any day ("Which cost center for a training invoice?") and it reads the matching tutorial, follows your team's way of doing it and says whose tutorial it comes from. `--library DIR` points it at another folder.

The library is the folder `~/Documents/Screen Tutor/Tutorials` (skills go to `~/Documents/Screen Tutor/Skills`): put it in a shared drive folder (iCloud, OneDrive, Google Drive…) by moving it and leaving a symlink, or set `SCREEN_TUTOR_HOME` to share the whole folder. The window shows what the tutor is doing in plain words, and stays in the menu bar and the Dock while you work in the other app. Grant Screen Recording, Accessibility and Microphone to **Screen Tutor** when macOS asks (if System Settings lists Python or your terminal instead, grant them there).

## Screen Tutor Cloud (optional)

By default the tutor runs on your own Claude Code (`claude`, signed in). Teams with a Screen Tutor
Cloud subscription can use the hosted service instead: no `claude` needed on each Mac, the team's
tutorials and sharing rules live on the service, and usage follows the organisation's plan.

- In the app: **Settings → Brain → Screen Tutor Cloud**, then **Sign in…**. The browser opens; sign in
  with your company account, pick the organisation and approve the code shown. The app keeps a device
  token in the Keychain (`screen-tutor` / `SCREEN_TUTOR_CLOUD_TOKEN`); **Sign out** revokes it.
- From the terminal: `screen-tutor --login`, then `screen-tutor --brain cloud`.
- `SCREEN_TUTOR_CLOUD_URL` points to another instance (default `https://screen-tutor-api.emetral.fr`).

- **Team library**: the tutorials shared with you are kept in sync in `~/Documents/Screen Tutor/Team`
  (at launch, after signing in and after each recording; only what changed is downloaded) and listed in
  the window, marked *Team*, next to your own. Deleting one there deletes it on the service, for
  everyone (its author or an administrator only). Signing out removes that copy from the Mac.
- **Recording**: the service writes the tutorial (and the skill) from your recording, then publishes it
  to the team library; if publishing fails it stays in your own `Tutorials` folder.

Speech recognition and voice stay on the Mac in both modes.

## Latency

About **2 s** from releasing the key to the first sound (measured on an M1 Pro, `qwen` voice); the very first question after launch takes ~6 s.

- A single Claude Code process stays open: no CLI start-up per question, and the conversation keeps its memory. It starts over after 5 min without a question (or 15 questions), in the background.
- The capture goes straight into the message (no file-reading tool), and the process runs without your MCP servers, plugins, settings or tools: each question costs a few thousand tokens, however heavy your own Claude Code setup is.
- The answer is streamed; the voice starts at the first sentence (or first comma), and the next sentence is synthesized while the previous one plays.

## Step-by-step tutorials

For a task that takes several actions ("add a serial node after node 3 and name it Contrast"), Claude gives one step at a time. As soon as you act (click or shortcut), Screen Tutor waits 1.2 s for the screen to update, takes a new capture and asks Claude for the next step, without you pressing the key again. Claude checks that the step worked and corrects you otherwise ("your click landed on node 02…"). It never makes you redo a step just because its effect is too small to see on the capture (a marker, a keyframe). The tutorial ends when the task is done, after 25 steps or 10 min without action; a new spoken question replaces it.

## Playable tutorials

Creators can turn their tutorials into playable ones: a short Markdown file (`*.tutor.md`) listing the steps, the control each one uses, what the screen should show once it worked, and their tips. Screen Tutor then guides the learner through it in their own project, in the creator's order and words, checking every step and answering questions along the way. The file is only text: it never clicks or runs anything.

```bash
screen-tutor --tutorial tutorials/resolve-soft-glow.tutor.md
```

Switch to the app and press the hotkey once to start; each action then brings the next step, with its number in the caption ("Step 3/10"). A tutorial can also be loaded from a URL. See [`tutorials/`](tutorials/README.md) for the format and a first tutorial (a soft glow on highlights in DaVinci Resolve).

Creators don't have to write the file by hand: they can record it.

```bash
screen-tutor --record --author "Your Name"
```

Switch to the app within 5 s and do the task once, as you would on camera. Hold the hotkey to say why a step matters or what to avoid. Press Ctrl+C in the terminal when you are done: Claude turns the clicks, shortcuts, typed text and your comments into a `.tutor.md` (about a minute), dropping the clicks that led nowhere and keeping your words as tips. Read it over before sharing. The raw recording is kept in `~/Library/Application Support/screen-tutor/recordings`.

**Record it once, teach it twice.** The same recording also gives a Claude skill (`<name>/SKILL.md`): the same task written for an agent that can operate the app, with the steps, the exact controls, what to check after each one, the pitfalls and when the task is done. The tutorial teaches a person to do it; the skill lets an agent do it for those who already know how. Copy the folder into `~/.claude/skills/` to use it with Claude Code, or pass `--no-skill` to write only the tutorial.

## Icon atlas

So that Claude recognizes small unlabeled icons, Screen Tutor learns their names from the app's tooltips:

```bash
uv run screen-tutor --learn-icons
```

You have 5 s to switch to the app (for instance Resolve, on the Color page); the screen learned is the one under the mouse. Claude spots the icons area by area, then the mouse hovers each of them, **never clicking**: the tooltip is read by OCR (Vision, on device) and stored with the icon's image. Count about 2 s per icon, a few minutes per screen. Don't touch the mouse meanwhile: moving it stops the learning. What is learned is saved as it goes, and a new run resumes where it stopped (icons already learned and icons without a tooltip are skipped). Run it on each page of Resolve; the atlas grows with each pass (`~/Library/Application Support/screen-tutor/atlas`). The atlas belongs to your machine and is not shipped with the project: for the 8 pages of Resolve 21.1, count ~300 icons and about twenty minutes. A spot already learned is skipped only if the same icon is visible there: two pages can have different icons at the same place.

At each question, the atlas icons present on screen are found by pixel comparison (~0.3 s). An icon is recognized only if the difference is small next to its own contrast; otherwise a dark icon of another page would "match" any dark area. Claude gets their names and exact positions ("Timeline Resolution", "Bypass Color Grades and Fusion Effects"…), and the circle lands right on them. If the window layout changes (or you move the app to another screen), learn again.

## App knowledge and pointing

- **Official manual**: for Resolve, the 21.1 manual installed with the app (4,351 pages) is converted to text on first launch (~12 s, once, in `~/Library/Caches/screen-tutor/manuals`). Claude searches it itself, in English, only when in doubt; you then hear "Let me check…" (5 to 10 s more).
- **Real menus**: at the first question about an app, Screen Tutor reads its menu bar through macOS Accessibility (every path of the installed version, ~0.5 s) and gives it to Claude. It quotes exact paths ("View > Bypass Color and Fusion > Bypass All Grades") instead of guessing them. This works for any app.
- **Profiles** (`screen_tutor/profiles.py`): a short sheet per app, today DaVinci Resolve 21.1 (pages, Color page layout, safe shortcuts).
- **Two-look pointing**: Claude points on the whole capture; a second Claude session looks at a sharp close-up (full Retina resolution) of that area and puts the circle at the exact center of the control. The circle shows only if both looks agree (less than 20 points apart): no circle rather than a wrong one.
- When Claude is not sure what an icon missing from the atlas is, it says so (`POINT?`): no circle, and it gives the shortcut or the menu instead.

## Speech recognition: three engines

| `--stt` | Where | Speed (M1 Pro, one sentence) | Strengths | Limits |
|---|---|---|---|---|
| `parakeet` (default) | local | ~0.5 s | Fastest, 25 European languages | Mangles some proper nouns |
| `whisper` | local | ~1.4 s | 99 languages, takes the app name as a vocabulary hint | Slower |
| `voxtral` | Mistral API | network-bound | Best for French in benchmarks, ~$0.003/min | `MISTRAL_API_KEY`, audio leaves the Mac |
| `none` | — | — | Question typed in a dialog | — |

An energy gate drops recordings without speech: on silence, local engines make up text.

## Voice: three engines

| `--tts` | Where | First sound | Strengths | Limits |
|---|---|---|---|---|
| `qwen` (default) | local (Qwen3-TTS 0.6B, MLX) | ~0.3-0.7 s | Natural, streamed, free | ~2 GB of memory |
| `say` | local (macOS) | ~1 s | Nothing to install | Robotic, unless a "Premium" voice is downloaded |
| `elevenlabs` | ElevenLabs API (Flash v2.5) | ~0.2 s + network | Most natural | Paid, `ELEVENLABS_API_KEY` |

- `--voice` picks the voice: for `qwen`, `serena` (default), `vivian`, `ryan`, `aiden`…; for `say`, a macOS voice name (`say -v '?'`); for `elevenlabs`, a voice ID (or `ELEVENLABS_VOICE_ID`).
- `--mute` turns speech off.
- More natural `say` voice: download a "Premium" voice in System Settings > Accessibility > Spoken Content > System Voice, then pass its name to `--voice`.

## Other options

- `--once "Where is the Color page?"`: a single typed question, no hotkey.
- `--tutorial FILE_OR_URL`: play a creator's tutorial.
- `--record [OUT]`, `--author NAME`, `--no-skill`: record a demonstration and write a playable tutorial (and a Claude skill) from it.
- `--hotkey`: a lone key (`right_option`, `right_cmd`, `right_ctrl`, `right_shift`) or a combination (`"ctrl+alt+cmd+t"`).
- `--mic MacBook`: forces a microphone by part of its name (otherwise the system one). Handy with AirPods: macOS often makes them the default input while they are attached to the iPhone and send no sound. The app detects it and tells you.
- `--model opus` or `haiku` (or `SCREEN_TUTOR_MODEL`).

## Privacy

- **Sent to Anthropic** (through Claude Code, with your account): the capture of the screen under the mouse at each question, the text of your question, the names of recognized icons and the app's menu list. Don't ask a question while sensitive information is on screen.
- **Stays on the Mac**: your voice (`parakeet` and `whisper` engines), speech synthesis (`qwen`, `say`), the converted manual, the icon atlas. The `voxtral` and `elevenlabs` engines send the audio and the text to Mistral and ElevenLabs respectively.
- Screen Tutor keeps nothing besides the manual cache and the atlas (`~/Library/Caches/screen-tutor`, `~/Library/Application Support/screen-tutor`); captures are deleted after each question.

## Development

```bash
uv sync --extra all --group dev
```

```bash
uv run pytest
```

## Layout

- `screen_tutor/capture.py`: connected screens, full-resolution capture of the screen under the mouse, a copy shrunk to 1.15 MP for Claude, sharp crops for the close-up.
- `screen_tutor/menus.py`: reads an app's menu bar through Accessibility.
- `screen_tutor/profiles.py`: per-app sheets (DaVinci Resolve 21.1) and where their manual lives.
- `screen_tutor/atlas.py`: learns icons from their tooltips (hover, Vision OCR) and recognizes them by pixel comparison.
- `screen_tutor/manuals.py`: converts a PDF manual to text (one file per section, through PDFKit).
- `screen_tutor/audio.py`: 16 kHz recording (through `mic_process.py`, a process killed on stop: stopping PortAudio can hang on macOS), silence gate, dead-microphone detection.
- `screen_tutor/stt.py`: the `Transcriber` interface and the three recognition engines.
- `screen_tutor/brain.py`: `ClaudeSessionBrain`, the persistent streamed Claude Code session (a `POINT x y label` line, then the spoken text); `locate()` for the close-up look.
- `screen_tutor/speech.py`: the `Voice` interface, the three voice engines, and `Speaker` (sentence queue, instant cut).
- `screen_tutor/player.py`: audio player in a separate process that can be killed instantly.
- `screen_tutor/overlay.py`: transparent AppKit window, circle + label + caption, on the screen being explained.
- `screen_tutor/hotkey.py`: global hold-to-talk hotkey through `NSEvent` (follows the keyboard layout, AZERTY included).
- `screen_tutor/record.py`: record mode: actions, screenshots and spoken comments, then Claude writes the tutorial and the skill.
- `screen_tutor/tutorial.py`: the `*.tutor.md` format and what Claude keeps in mind while playing one.
- `screen_tutor/i18n.py`: captions and messages in English and French.
- `screen_tutor/ui.py`: the typed-question dialog.
- `screen_tutor/app.py`: the Mac window (library, help, play, record), its menu-bar and Dock menus.
- `screen_tutor/library.py`: the tutorial library, the engine child process, and its log turned into plain-words status.
- `scripts/make-app.sh`: builds `Screen Tutor.app` around this checkout.
- `screen_tutor/__main__.py`: AppKit loop on the main thread; microphone, transcription, voice and Claude each on their own thread.

The prompts sent to Claude are written in French; they tell it which language to answer in.

## Brand

Logo, animation and sharing visuals live in [`assets/`](assets/BRAND.md), with the story behind them, the palette and the files to use. The product ad (`assets/share/screen-tutor-ad.mp4`, and `-fr`), with its voice-over and a cappella music, is made by [`assets/video/`](assets/BRAND.md#the-ad).

## License

[MIT](LICENSE). The models downloaded on first launch have their own licenses: Parakeet TDT 0.6B v3 (NVIDIA, CC BY 4.0), Whisper large-v3-turbo (OpenAI, MIT), Qwen3-TTS (Alibaba, Apache 2.0).

Independent project, not affiliated with Blackmagic Design or Anthropic. DaVinci Resolve is a trademark of Blackmagic Design; its manual is read from your installation and is not redistributed.
