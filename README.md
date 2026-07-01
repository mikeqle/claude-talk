# claude-talk

Make Claude Code **speak its responses** aloud on macOS, with a global panic key
to cut speech off and a toggle between a short (3-sentence) and full read.

Uses the built-in macOS `say` command with the **Zoe (Premium)** voice — no
network, no external TTS service.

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
                 └─ say -v "Zoe (Premium)" …   (detached, non-blocking)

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

## Commands

```sh
PY=python3
SPEAK="$PY /path/to/claude-talk/speak.py"

$SPEAK stop            # cancel current speech
$SPEAK mode short      # speak only the first 3 sentences (default)
$SPEAK mode full       # speak the whole response
$SPEAK mode off        # mute entirely
$SPEAK mode toggle     # flip short <-> full (spoken confirmation)
$SPEAK status          # print the current mode
```

From the Claude Code prompt you can run these with the `!` prefix, e.g.
`!python3 /path/to/claude-talk/speak.py mode off`.

## Hotkeys

| Shortcut | Action |
|----------|--------|
| ⌥⇧F2 | Stop all speech immediately |
| ⌥⇧F3 | Toggle short / full read |

Hotkeys require Hammerspoon to have **Accessibility** permission
(System Settings → Privacy & Security → Accessibility → enable Hammerspoon).

## Tuning

Edit the constants at the top of `speak.py`:

- `VOICE` — any installed `say` voice (`say -v '?'` to list). Premium/Enhanced
  voices are downloaded via System Settings → Accessibility → Spoken Content →
  System Voice → Manage Voices.
- `MAX_SENTENCES` — how many sentences short mode reads (default 3).
- `DEFAULT_MODE` — mode used before one is set (default `short`).

## Notes

- Hooks load at Claude Code startup; after editing `settings.json`, restart
  Claude Code for the hooks to take effect.
- Speech is launched detached (`start_new_session`), so the hook returns
  instantly and never blocks Claude.
- `[[` / `]]` are stripped from text because `say` treats `[[...]]` as embedded
  speech commands.
