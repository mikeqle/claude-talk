# claude-talk

Make Claude Code **speak its responses** aloud on macOS, with a global panic key
to cut speech off and a toggle that cycles short (3-sentence) → full → off.

Uses the built-in macOS `say` command — no network, no external TTS service.

## How it works

```
Claude finishes a response
        │
        ▼
 Stop hook ──► speak.py speak
                 ├─ reads the transcript, grabs the last assistant message
                 ├─ strips code blocks / markdown / links / URLs
                 ├─ short mode: keeps the first 3 sentences
                 ├─ kills any speech already playing (no overlap)
                 └─ say -v "<voice>" …   (detached, non-blocking)

You send your next message ──► UserPromptSubmit hook ──► speak.py stop
⌥⇧F2 (Hammerspoon) ───────────────────────────────────► speak.py stop
⌥⇧F3 (Hammerspoon) ───────────────────────────────────► speak.py mode toggle
```

## Components

| File | Role |
|------|------|
| `speak.py` | The engine. All logic lives here. |
| `~/.claude/settings.json` | `Stop` hook (speak) + `UserPromptSubmit` hook (auto-cancel). |
| `~/.hammerspoon/init.lua` | Global hotkeys: ⌥⇧F2 stop, ⌥⇧F3 toggle. |
| `~/.claude/speak/mode` | Persisted mode: `short` \| `full` \| `off`. |
| `~/.claude/speak/speak.pid` | PID of the currently-playing `say` process. |

## Setup

Clone this repo anywhere, then capture the two absolute paths the configs need.
Hooks and Hammerspoon run with a minimal `PATH`, so use absolute paths, not bare
`python3`.

```sh
REPO="$(pwd)"                # absolute path to this clone
PY="$(command -v python3)"   # absolute path to python3
echo "command: $PY $REPO/speak.py"
```

**1. Pick a voice.** List installed voices with `say -v '?'`. For a natural
voice, download a Premium/Enhanced one via System Settings → Accessibility →
Spoken Content → System Voice → Manage Voices. Set `VOICE` at the top of
`speak.py` to its exact name (quote names with spaces, e.g. `Zoe (Premium)`).

**2. Add the hooks** to `~/.claude/settings.json`, substituting the `$PY` and
`$REPO` values printed above:

```json
"hooks": {
  "Stop": [
    { "matcher": "", "hooks": [
      { "type": "command", "command": "<PY> <REPO>/speak.py speak" }
    ]}
  ],
  "UserPromptSubmit": [
    { "matcher": "", "hooks": [
      { "type": "command", "command": "<PY> <REPO>/speak.py stop" }
    ]}
  ]
}
```

Restart Claude Code so the hooks load.

**3. (Optional) Global hotkeys** via [Hammerspoon](https://www.hammerspoon.org).
Create `~/.hammerspoon/init.lua`:

```lua
require("hs.ipc")
local SPEAK = "<PY> <REPO>/speak.py"   -- substitute your values

hs.hotkey.bind({ "alt", "shift" }, "F2", function()  -- stop speech
  hs.execute(SPEAK .. " stop")
end)
hs.hotkey.bind({ "alt", "shift" }, "F3", function()  -- cycle short/full/off
  hs.execute(SPEAK .. " mode toggle")
end)
```

Grant Hammerspoon **Accessibility** permission (System Settings → Privacy &
Security → Accessibility), then **relaunch Hammerspoon** — it only reads that
permission at launch.

## Commands

```sh
PY="$(command -v python3)"
SPEAK="$PY /path/to/claude-talk/speak.py"   # adjust to your clone

$SPEAK stop            # cancel current speech
$SPEAK mode short      # speak only the first 3 sentences (default)
$SPEAK mode full       # speak the whole response
$SPEAK mode off        # mute entirely
$SPEAK mode toggle     # cycle short -> full -> off (spoken confirmation)
$SPEAK status          # print the current mode
```

From the Claude Code prompt you can run these with the `!` prefix, e.g.
`!/path/to/claude-talk/speak.py mode off`.

## Tuning

Edit the constants at the top of `speak.py`:

- `VOICE` — any installed `say` voice (`say -v '?'` to list).
- `MAX_SENTENCES` — how many sentences short mode reads (default 3).
- `DEFAULT_MODE` — mode used before one is set (default `short`).

## Notes

- Hooks load at Claude Code startup; after editing `settings.json`, restart
  Claude Code for the hooks to take effect. Editing `speak.py` itself needs no
  restart — the hook re-reads the script each time it fires.
- Speech is launched detached (`start_new_session`), so the hook returns
  instantly and never blocks Claude.
- `speak.py` waits briefly for the transcript's final message to flush before
  reading it, so it speaks the closing message rather than pre-tool preamble.
- `[[` / `]]` are stripped from text because `say` treats `[[...]]` as embedded
  speech commands.
