#!/usr/bin/env python3
"""Cupo de agy (Antigravity) en el formato de `hermes usage --json`.

Lee `agy -p "/usage"`: es un comando local, no gasta tokens ni envía ningún mensaje al modelo.
Salida: {"provider": "agy", "plan": ..., "windows": [{"label", "used_percent", "resets_at"}]}.
La cuota que no se pueda leer se omite: nunca se inventa un 100 % libre.
"""
import json
import os
import shutil
import subprocess
import sys

# (grupo de agy, id de la ventana) -> nombre que entiende usage.py (LABELS) y WezTerm.
# El orden importa: WezTerm muestra solo las dos primeras (5 h y semana).
WANTED = [
    ("Gemini Models", "gemini-5h", "Current session"),
    ("Gemini Models", "gemini-weekly", "Current week"),
]
ARGON_LABEL = "Argon week"
# ai-usage.timer runs with systemd's PATH, which lacks ~/.local/bin where agy lives.
AGY = shutil.which("agy") or os.path.expanduser("~/.local/bin/agy")


def parse(data: dict) -> dict:
    command = (data.get("command") or {}).get("data") or {}
    buckets: dict[tuple[str, str], dict] = {}
    argon = None
    for group in command.get("groups") or []:
        for bucket in group.get("buckets") or []:
            buckets[(group.get("name"), bucket.get("id"))] = bucket
            if "argon" in str(group.get("name", "")).lower() and bucket.get("window") == "weekly":
                argon = bucket
    wanted = [(buckets.get((g, i)), label) for g, i, label in WANTED] + [(argon, ARGON_LABEL)]
    windows = []
    for bucket, label in wanted:
        fraction = bucket.get("remaining_fraction") if bucket else None
        if bucket is None or not isinstance(fraction, (int, float)) or isinstance(fraction, bool) \
                or not 0 <= fraction <= 1:
            continue
        windows.append({"label": label, "used_percent": round(100 - fraction * 100, 1),
                        "resets_at": bucket.get("reset_time")})
    return {"provider": "agy", "plan": "Google AI Pro", "windows": windows,
            "unavailable_reason": None if windows else "agy no devolvió cuota"}


def main() -> int:
    try:
        # A background poll must never start agy's interactive Google sign-in: when the token can't be
        # refreshed (e.g. offline) agy opens a browser tab on every run. No display = no browser.
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER")}
        res = subprocess.run([AGY, "-p", "/usage", "--output-format", "json", "--print-timeout", "25s"],
                             capture_output=True, text=True, timeout=30, env=env, stdin=subprocess.DEVNULL)
        out = parse(json.loads(res.stdout))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        out = {"provider": "agy", "windows": [], "unavailable_reason": "no pude leer el cupo de agy"}
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["windows"] else 1


if __name__ == "__main__":
    sys.exit(main())
