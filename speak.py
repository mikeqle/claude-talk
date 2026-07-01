#!/usr/bin/env python3
"""Speak Claude Code responses aloud through the macOS `say` command.

Subcommands:
  speak            Read the Stop-hook JSON payload from stdin, extract the last
                   assistant message, clean it up, and speak it (detached).
  stop             Cancel any speech currently playing.
  mode MODE        Set verbosity: short | full | off | status, or
                   toggle to cycle short -> full -> off -> short.
  status           Print the current mode.

State lives in ~/.claude/speak/:
  mode        one of short | full | off   (default: short)
  speak.pid   PID of the currently-playing `say` process

Wired up via two Claude Code hooks (Stop -> speak, UserPromptSubmit -> stop)
and two Hammerspoon hotkeys (opt-shift-F2 -> stop, opt-shift-F3 -> mode toggle).
"""
import os
import re
import sys
import json
import time
import signal
import subprocess

VOICE = "Zoe (Premium)"
DEFAULT_MODE = "short"
MAX_SENTENCES = 3

STATE_DIR = os.path.expanduser("~/.claude/speak")
MODE_FILE = os.path.join(STATE_DIR, "mode")
PID_FILE = os.path.join(STATE_DIR, "speak.pid")
VALID_MODES = ("short", "full", "off")  # also the toggle cycle order
MODE_SPEECH = {"short": "short read", "full": "full read", "off": "speech off"}


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------
def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def get_mode():
    try:
        with open(MODE_FILE) as fh:
            m = fh.read().strip()
        if m in VALID_MODES:
            return m
    except FileNotFoundError:
        pass
    return DEFAULT_MODE


def set_mode(mode):
    ensure_state_dir()
    with open(MODE_FILE, "w") as fh:
        fh.write(mode + "\n")


# ---------------------------------------------------------------------------
# speech control
# ---------------------------------------------------------------------------
def stop_speech():
    """Kill the tracked say process, plus any stray say as a backstop."""
    try:
        with open(PID_FILE) as fh:
            pid = int(fh.read().strip())
        os.kill(pid, signal.SIGTERM)
    except (FileNotFoundError, ValueError, ProcessLookupError):
        pass
    subprocess.run(["killall", "say"], stderr=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL)
    try:
        os.remove(PID_FILE)
    except FileNotFoundError:
        pass


def speak_detached(text):
    """Launch `say` in its own session so it outlives this process."""
    stop_speech()  # never overlap two voices
    ensure_state_dir()
    proc = subprocess.Popen(
        ["say", "-v", VOICE, text],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    with open(PID_FILE, "w") as fh:
        fh.write(str(proc.pid))


# ---------------------------------------------------------------------------
# transcript extraction + text cleaning
# ---------------------------------------------------------------------------
def _entry_text(obj):
    """Extract plain text from an assistant transcript entry (or '')."""
    content = obj.get("message", {}).get("content")
    if isinstance(content, str):
        return content.strip()
    parts = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
    return "\n".join(parts).strip()


def last_assistant_text(transcript_path):
    """Return the last assistant text in a JSONL transcript.

    Claude Code logs each content block as its own entry, so the final
    assistant row is frequently a tool_use/thinking-only row with no text.
    Scan for the last row that actually yields text.
    """
    text = ""
    with open(transcript_path) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("type") == "assistant":
                candidate = _entry_text(obj)
                if candidate:
                    text = candidate
    return text


def clean_for_speech(text):
    """Strip markdown/code/urls so `say` reads natural prose, not syntax."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)   # fenced code
    text = re.sub(r"`([^`]*)`", r"\1", text)              # inline code
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)     # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links -> text
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)     # headers
    text = re.sub(r"(?m)^\s*>\s?", "", text)              # blockquotes
    text = re.sub(r"(?m)^\s*[-*+]\s+", "", text)          # bullet markers
    text = re.sub(r"(?m)^\s*\d+\.\s+", "", text)          # numbered markers
    text = re.sub(r"(?m)^\s*\|.*$", "", text)             # table rows
    text = re.sub(r"[*_~]{1,3}", "", text)                # bold/italic marks
    text = re.sub(r"https?://\S+", " link ", text)        # bare urls
    text = text.replace("[[", "").replace("]]", "")       # `say` command escape
    text = re.sub(r"\s+", " ", text).strip()              # collapse whitespace
    return text


def wait_for_last_text(transcript_path, tries=15, interval=0.1):
    """Poll the transcript until the last assistant text stops changing.

    The Stop hook can fire a beat before Claude Code finishes flushing the
    final assistant message to the JSONL. A naive read then returns the
    previous text block (e.g. pre-tool-call preamble) instead of the real
    closing message. Wait until two consecutive reads agree, so a late flush
    of the final block is picked up. Caps at tries*interval seconds.
    """
    prev = None
    for _ in range(tries):
        cur = last_assistant_text(transcript_path)
        if cur and cur == prev:
            return cur
        prev = cur
        time.sleep(interval)
    return prev or ""


def first_sentences(text, n):
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return " ".join(sentences[:n]).strip()


# ---------------------------------------------------------------------------
# actions
# ---------------------------------------------------------------------------
def do_speak():
    mode = get_mode()
    if mode == "off":
        return
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    transcript = payload.get("transcript_path", "")
    transcript = os.path.expanduser(transcript) if transcript else ""
    if not transcript or not os.path.exists(transcript):
        return
    text = clean_for_speech(wait_for_last_text(transcript))
    if mode == "short":
        text = first_sentences(text, MAX_SENTENCES)
    if text:
        speak_detached(text)


def do_mode(arg):
    if arg == "toggle":
        current = get_mode()
        idx = VALID_MODES.index(current) if current in VALID_MODES else -1
        new = VALID_MODES[(idx + 1) % len(VALID_MODES)]  # short -> full -> off
        set_mode(new)
        # brief spoken confirmation (not tracked; short and harmless)
        subprocess.Popen(["say", "-v", VOICE, MODE_SPEECH[new]],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        print(new)
    elif arg in VALID_MODES:
        if arg == "off":
            stop_speech()
        set_mode(arg)
        print(arg)
    else:
        print(get_mode())


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "speak"
    if cmd == "speak":
        do_speak()
    elif cmd == "stop":
        stop_speech()
    elif cmd == "mode":
        do_mode(args[1] if len(args) > 1 else "status")
    elif cmd == "status":
        print(get_mode())
    else:
        print("usage: speak.py [speak|stop|mode short|full|off|toggle|status]",
              file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
