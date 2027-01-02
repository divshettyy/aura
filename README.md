# Aura — Local Voice Assistant for Windows

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://python.org)
[![Windows](https://img.shields.io/badge/platform-Windows-blue)](https://microsoft.com/windows)
[![MIT License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-532%20passing-brightgreen)](tests/)
[![Last Commit](https://img.shields.io/github/last-commit/divshettyy/aura)](https://github.com/divshettyy/aura/commits)

> Wake word → offline STT → permission-gated actions → Claude brain.  
> Speech recognition and built-in phrases run on-device. Free-form requests use the authenticated Claude CLI and send prompt text to the model provider.

---

## Aura Remote 2 for Android and Windows

[Android APK](https://github.com/divshettyy/aura/raw/main/remote/downloads/Aura-Remote-0.2.0.apk) · [Windows companion and source](https://github.com/divshettyy/aura/raw/main/remote/downloads/Aura-Windows-0.2.0.zip) · [Pairing guide](remote/START-HERE.txt) · [SHA-256 checksums](remote/SHA256SUMS)

This optional preview runs separately from the desktop assistant. Pair Android 9+ and Windows 10/11 through Tailscale. Extract the ZIP, run `windows/Aura Tray.cmd`, then open **Pairing details** from the tray. The APK installs alongside the first preview and requires fresh pairing.

Use push-to-talk for media, battery status, reminders and notes. The phone can speak results, queue ideas offline and notify you when you mark an Aura task done on Windows. The phone uses Android biometrics for selected actions. Muse requests open a draft in your email app for you to review and send from a verified address. Replies stay in Muse or email.

The laptop must be awake and running the companion. Background alerts may be delayed. Physical phone, Windows tray and mobile-data checks are still pending. See the [source and build notes](remote/BUILD.txt).

## Features

| Feature | Detail |
|---------|--------|
| Wake word | "Hey Jarvis" — configurable threshold, local detection |
| Offline STT | faster-whisper — speech-to-text with no internet |
| 44 built-in tools | Volume, brightness, apps, files, clipboard, calculator, timers, and more |
| Permission gate | Every destructive action requires spoken confirmation |
| Claude brain | Free-form requests answered by Claude (local CLI, API fallback) |
| Hotkey | Ctrl+Alt+J for instant activation without wake word |
| Fast | Built-in phrases: 1.5–1.8s · Claude responses: ~5.5s |

---

## Architecture

```
Microphone
  └── Wake word detector (local, openWakeWord)
        └── Speech-to-text (faster-whisper — fully offline)
              ├── Built-in phrase matcher ──► response in 1.5s
              └── Claude brain (CLI) ──────► response in 5.5s
                    └── Action executor (permission-gated)
                          └── TTS output (Windows SAPI)
```

---

## Quick Start

**Requirements:** Windows 10/11, Python 3.10+. Wake-word and speech models download on first setup; after that, recognition runs offline.

```powershell
# 1. Clone and install
git clone https://github.com/divshettyy/aura
cd aura
.\install.ps1

# 2. Health check
aura doctor

# 3. Test a command (no mic needed)
aura once "what time is it"
aura once "set volume to 40"

# 4. Full voice mode
aura run
```

---

## 44 Built-in Tools

### System & Hardware
| Tool | What it does |
|------|-------------|
| `volume_set / volume_change` | Set or adjust speaker volume |
| `mute` | Toggle mute |
| `brightness_set / brightness_change` | Adjust screen brightness |
| `dark_mode` | Toggle Windows dark/light mode |
| `media` | Play, pause, next, previous |
| `lock_screen` | Lock the PC |
| `power` | Sleep, restart, shutdown |
| `screenshot` | Capture screen |
| `system_status` | CPU, RAM, disk, battery, uptime |

### Apps & Windows
| Tool | What it does |
|------|-------------|
| `open_app` | Launch any app by name |
| `close_app` | Close a running app |
| `list_apps` | List configured apps |
| `window` | Minimize, maximize, close focused window |
| `empty_recycle_bin` | Empty the recycle bin |

### Web & Browser
| Tool | What it does |
|------|-------------|
| `open_url` | Open any URL in default browser |
| `open_site` | Open a named site (google, github, …) |
| `search_site` | Search a site by name + query |
| `compose_email` | Open Gmail draft (never auto-sends) |
| `calendar_draft` | Pre-fill a Google Calendar event |

### Files & Clipboard
| Tool | What it does |
|------|-------------|
| `files_search` | Search within allowed folders |
| `clipboard_read` | Read clipboard content |
| `clipboard_write` | Write text to clipboard |
| `type_text` | Type text into the focused window |

### Time & Utility
| Tool | What it does |
|------|-------------|
| `get_time` | Current time and date |
| `date_info` | Weekday of a date, days until/since |
| `calculate` | Safe math expression evaluator |
| `stopwatch` | Start, stop, lap |
| `reminder_set` | Set a spoken reminder |
| `reminders_list` | List pending reminders |
| `reminder_cancel` | Cancel a reminder |

### Aura Controls
| Tool | What it does |
|------|-------------|
| `run_routine` | Run a named routine (sequence of commands) |
| `list_routines` | List available routines |
| `run_command` | Run a trusted saved command |
| `stop_listening` | Put Aura to sleep |
| `capabilities` | List all available tools |

---

## Configuration

Edit `%APPDATA%\Aura\config.yaml`:

```yaml
voice:
  wake_phrase: "hey jarvis"
  wake_threshold: 0.30      # lower = more sensitive
  language: en-us

brain:
  # Local Claude CLI client for the hosted model
  claude_command: [claude]

files:
  roots:
    - "%USERPROFILE%\\Documents"
    - "%USERPROFILE%\\Desktop"

apps:
  notepad: notepad.exe
  browser: msedge.exe
```

---

## Privacy

- **No audio upload** — openWakeWord + faster-whisper run entirely on-device
- **Model requests** — Free-form requests send prompt text (never raw audio) via the configured Claude CLI/account. Built-in phrases are handled locally.
- **Permission gate** — file writes, app launches, power ops all require spoken confirmation
- **Muse adapter (interface only)** — text-only seam for asking Muse about
  memory/mail/reminders. There is **no public API to a personal Muse agent
  today**, so Aura does not invent one: the planned transport is Muse Mail
  (async email from an address you verified with Muse; the reply appears in
  Muse/email and Aura cannot read it back yet). No transport is implemented
  yet — the default adapter sends nothing, routing needs a spoken "yes"
  showing the exact text, every request is audit-logged by hash + length,
  raw audio/files are never sent, and failure falls back to the local brain.
  Voice conversation with Muse works in the Muse mobile/web apps, not via Aura.

---

## Tests

```powershell
%LOCALAPPDATA%\Aura\venv\Scripts\python.exe -m pytest -q tests/
# 532 passed, 1 skipped
```

Test suite includes 318+ phrase sentences with must-not-match cases to prevent over-triggering.

### Offline recorder diagnostics

Run `python -m aura.voice.check_wav --demo` for a generated test tone, or
`python -m aura.voice.check_wav path/to/sample.wav` for an existing local
16 kHz mono 16-bit PCM WAV of at most 60 seconds. The diagnostic reports
threshold, detection, retained timing, and clipped samples as JSON. It does
not start the microphone, speech recognition, or any automation, and does
not write or upload audio. A WAV replay is not a live headset test.

---

## Honest limits

- Windows-only; the full voice loop still needs proof with the owner's
  voice/headset on their laptop (see CHANGELOG).
- Email and calendar are draft/open-only — no real send/create APIs yet.
- Scheduler (`aura/scheduler.py`, off by default): persistent
  one-shot/daily/weekly jobs fired by the automation tick while Aura
  runs, through the same policy gate as clock rules. It is not Windows
  Task Scheduler and does not wake the laptop; missed jobs beyond a
  2-hour grace are skipped, not replayed.
- No in-app/UI automation yet: `aura/ui_automation.py` is a scaffold
  (named-control actions, app allowlist, password fields blocked,
  confirm-before-run, audit) whose shipped backend refuses plainly and
  clicks nothing. A real backend needs Windows UI Automation proof on
  the owner's laptop first. Muse integration is interface-only so far
  (`aura/brain/muse_adapter.py`): no transport, no credentials, nothing is
  sent. The Muse Mail transport ships only after a real round-trip on the
  owner's laptop with a verified sender address entered locally.

## Contributing

Use the [issue tracker](https://github.com/divshettyy/aura/issues) to propose a tool or report a bug.

---

## License

MIT © Divith Shetty
