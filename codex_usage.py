#!/usr/bin/env python3
"""Codex limits in the usage.py provider format, read from Codex's own local session logs.

Codex records a `rate_limits` snapshot in ~/.codex/sessions/**/*.jsonl after each turn. We take
the newest one: no network, no tokens, no model request. Only lines containing "rate_limits" are
parsed; conversation content is never read into the output.
Output: {"provider": "codex", "plan": ..., "windows": [...], "details": ["dato de hace X"]}.
If Codex has never been used here, prints an "unavailable_reason" instead of inventing 100 % free.
"""
import glob
import json
import os
import sys
from datetime import datetime, timezone

SESSIONS = os.path.join(os.environ.get("CODEX_HOME", os.path.expanduser("~/.codex")), "sessions")
NAMES = {300: "Current session", 10080: "Current week"}


def latest_snapshot(max_files: int = 20):
    files = sorted(glob.glob(os.path.join(SESSIONS, "**", "*.jsonl"), recursive=True),
                   key=os.path.getmtime, reverse=True)[:max_files]
    best = None
    for f in files:
        try:
            with open(f, errors="replace") as fh:
                for line in fh:
                    if '"rate_limits"' not in line:
                        continue
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    p = ev.get("payload") or {}
                    rl = p.get("rate_limits") or (p.get("info") or {}).get("rate_limits")
                    ts = ev.get("timestamp") or ""
                    # Codex also logs other limits (e.g. limit_id "premium") with no windows; skip them.
                    if not isinstance(rl, dict) or not (to_window(rl.get("primary")) or to_window(rl.get("secondary"))):
                        continue
                    if best is None or ts > best[0]:
                        best = (ts, rl)
        except OSError:
            continue
    return best


def to_window(w):
    if not isinstance(w, dict) or not isinstance(w.get("used_percent"), (int, float)):
        return None
    mins = w.get("window_minutes")
    label = NAMES.get(mins, f"Ventana {mins // 60} h" if isinstance(mins, int) else "Ventana")
    resets = w.get("resets_at")
    iso = (datetime.fromtimestamp(resets, timezone.utc).isoformat(timespec="seconds")
           if isinstance(resets, (int, float)) else None)
    return {"label": label, "used_percent": w["used_percent"], "resets_at": iso}


def parse(snapshot) -> dict:
    if not snapshot:
        return {"provider": "codex", "windows": [],
                "unavailable_reason": "sin datos: usa Codex una vez y aparecerá"}
    ts, rl = snapshot
    windows = [w for w in (to_window(rl.get("primary")), to_window(rl.get("secondary"))) if w]
    out = {"provider": "codex", "plan": rl.get("plan_type"), "windows": windows, "details": []}
    try:
        age = int((datetime.now(timezone.utc) - datetime.fromisoformat(ts.replace("Z", "+00:00")))
                  .total_seconds())
        h, m = divmod(age // 60, 60)
        out["details"].append(f"dato de tu último uso de Codex (hace {h} h {m} min)" if h
                              else f"dato de tu último uso de Codex (hace {m} min)")
    except ValueError:
        pass
    return out


if __name__ == "__main__":
    json.dump(parse(latest_snapshot()), sys.stdout)
