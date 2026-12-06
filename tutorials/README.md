# Playable tutorials

A playable tutorial is a creator's step-by-step tutorial that Screen Tutor guides you through in your own app: it circles each control, waits for you to act, checks the result and helps when you get stuck. You do every click yourself.

```bash
screen-tutor --tutorial tutorials/resolve-soft-glow.tutor.md
```

```bash
screen-tutor --tutorial https://raw.githubusercontent.com/EBMBA/screen-tutor/main/tutorials/resolve-soft-glow.tutor.md
```

Screen Tutor loads the tutorial and tells you when it is ready. Switch to the app, press the hotkey once, and the first step appears. After that, every click or shortcut you make brings the next step. Hold the hotkey at any time to ask a question out loud; the tutorial then resumes where you were.

## Recording one

The quickest way: do the task once and let Screen Tutor write the file.

```bash
screen-tutor --record --author "Your Name"
```

1. Switch to the app within 5 seconds.
2. Do the task, at your own pace. Only actions in that app are recorded.
3. Hold the hotkey (Right Option) to comment a step out loud: why it matters, the trap to avoid. Your words become the step's tip.
4. Press Ctrl+C in the terminal. Claude writes the `.tutor.md` from the screenshots, the controls you used and your comments, and drops the clicks that led nowhere.

Read it over and adjust before sharing: you are the expert.

The same recording also writes a Claude skill (`<name>/SKILL.md`) for an agent that can operate the app. Pass `--no-skill` if you only want the tutorial.

## Writing one

A tutorial is a Markdown file ending in `.tutor.md`: a short header, an introduction, then one `##` section per step.

```markdown
---
title: Soft glow on highlights
author: Your Name
app: DaVinci Resolve
version: 21.1
level: beginner
duration: 5 min
language: en
---

# Soft glow on highlights

What the learner will make, and what they need before starting.

## 1. Open the Color page
Do: Switch to the Color page.
Target: Color, in the page bar at the bottom of the window (Shift+6)
Check: The viewer is in the middle and the Node Editor at the top right.
Tip: Every grade lives here.
```

| Field | Required | What it says |
|---|---|---|
| `Do` | yes (defaults to the step title) | The action, in a few words. |
| `Target` | recommended | The control to use, by its name as the app shows it (tooltip, button label, menu path) and its shortcut. Never screen coordinates: layouts differ from one learner to another. |
| `Check` | recommended | What the screen shows once the step worked. Screen Tutor checks it before moving on. |
| `Tip` | no | Your advice: why this step matters, the mistake to avoid. |

Any other text under a step is passed along as notes. Header fields other than `title`, `author`, `app` and `version` are free.

Good tutorials:

- give one action per step;
- name controls exactly as the app does, in the language of its interface;
- say which version of the app they were made with;
- keep the creator's voice in the tips: that is what makes it yours.

## Safety

A tutorial is only text. Screen Tutor reads it to know what to show; it never clicks, types or runs anything from it.

## Sharing

Publish your `.tutor.md` anywhere a raw URL can reach it (a GitHub repository, a gist), or propose it here by pull request in this folder. Only share tutorials you wrote yourself.
