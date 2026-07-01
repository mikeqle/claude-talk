# Learnings

Non-obvious gotchas hit while building the TTS hook. Kept here so a future
change (or a future session) doesn't rediscover them the hard way.

## Hammerspoon reads Accessibility permission only at launch

Global hotkeys (`hs.hotkey.bind`) need Accessibility permission, but
Hammerspoon checks it **when it launches**. Granting the permission while
Hammerspoon is already running does nothing — the bindings register but the
event-tap stays inert, so keys silently do nothing.

**Fix:** relaunch Hammerspoon after granting Accessibility. Verify with
`hs -c "return hs.accessibilityState()"` → should print `true`, and
`hs -c "return #hs.hotkey.getHotkeys()"` for the bind count. (The `hs` CLI
requires `require("hs.ipc")` in `init.lua`, and it hangs if Hammerspoon can't
service the request — guard CLI calls with `perl -e 'alarm 4; exec @ARGV' hs -c …`.)

## Claude Code logs each content block as a separate transcript entry

In the session JSONL, one assistant turn is split across multiple rows: a
`thinking` row, a `text` row, a `tool_use` row, etc. — each with
`"type":"assistant"`. So the *last* assistant row is frequently a
`tool_use`-only row with **no text**, and naively reading "the last assistant
entry" yields an empty string.

**Fix:** scan all assistant rows and keep the last one that actually yields
text (`last_assistant_text` in `speak.py`).

## The Stop hook can fire before the final message is flushed

The `Stop` hook fires a beat before Claude Code finishes writing the closing
assistant message to the transcript. Reading the transcript immediately then
returns the *previous* text block (e.g. pre-tool-call preamble) instead of the
real conclusion — so TTS speaks the wrong thing on multi-block responses.

**Fix:** poll the transcript until the last assistant text stops changing
(two equal reads), capped at 1.5s (`wait_for_last_text` in `speak.py`). Costs
~110ms when the transcript is already complete.

## Misc

- `say` returns exit 0 for an unknown voice — it silently falls back to the
  default. Confirm a voice is real with `say -v '?' | grep -i <name>`, or
  render two voices to files and compare (identical bytes = fallback).
- macOS Premium/Enhanced voices are **not** under `/System/Library/Speech/Voices`
  or the AssetsV2 stores; don't go hunting the filesystem to confirm a download.
  Just check `say -v '?'` and compare rendered audio.
- `say` treats `[[ … ]]` as embedded speech commands — strip double brackets
  from any text before speaking.
- Hooks re-read the external script from disk every invocation, so editing
  `speak.py` takes effect immediately; only changes to hook *registration* in
  `settings.json` need a Claude Code restart.
