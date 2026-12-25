#!/usr/bin/env python3
"""AI subscription limits (5h / weekly) for Herdr and WezTerm.

  usage.py --collect   fetch every source in parallel and write CACHE (run by the
                       ai-usage.timer every 2 minutes)
  usage.py             the Herdr popup: draws CACHE at once; r refreshes, q/Esc closes

Sources:
  * Claude: every account managed by claude-swap (`cswap list --json`), one row each.
    Only the alias/number is kept — never the email or organization id.
  * Extra providers (optional) in $HERDR_PLUGIN_CONFIG_DIR/providers.json, e.g. agy:

    [{"label": "Antigravity", "command": ["python3", "agy_usage.py"]}]

    Any command printing {"plan", "windows": [{"label", "used_percent", "resets_at"}]} works.
None of these send a model request; they only read limits.
"""
import curses
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

# The systemd timer runs with a PATH that lacks ~/.local/bin, so resolve tools explicitly.
STALE_SECONDS = 600  # older usage readings are shown as stale
CSWAP = shutil.which("cswap") or str(Path.home() / ".local/bin/cswap")
HERE = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("AI_USAGE_CACHE", Path.home() / ".cache/ai-usage.json"))
CONFIG = Path(os.environ.get("HERDR_PLUGIN_CONFIG_DIR")
              or Path.home() / ".config/herdr/plugins/config/miguel.ai-usage") / "providers.json"
LABELS = {"Current session": "Sesión (5h)", "Session": "Sesión (5h)", "Current week": "Semana",
          "Weekly": "Semana", "Fable week": "Semana Fable", "Argon week": "Semana Argon"}


def _window(label: str, w) -> dict | None:
    if not isinstance(w, dict) or not isinstance(w.get("pct"), (int, float)):
        return None
    return {"label": label, "used_percent": w["pct"], "resets_at": w.get("resetsAt")}


def fetch_cswap() -> list[dict]:
    """One row per claude-swap account. Keeps alias/number only (no email, no org id)."""
    try:
        res = subprocess.run([CSWAP, "list", "--json"], capture_output=True, text=True, timeout=60)
        data = json.loads(res.stdout)
    except subprocess.TimeoutExpired:
        return [{"label": "Claude", "error": "cswap no respondió en 60 s"}]
    except (OSError, ValueError):
        return [{"label": "Claude", "error": "no pude leer `cswap list --json`"}]
    rows = []
    for acc in data.get("accounts") or []:
        name = acc.get("alias") or f"cuenta {acc.get('number', '?')}"
        usage = acc.get("usage") or {}
        windows = [_window("Current session", usage.get("fiveHour")),
                   _window("Current week", usage.get("sevenDay"))]
        windows += [_window(f"{s.get('name', '?')} week", s) for s in usage.get("scoped") or []]
        row = {"label": f"Claude ({name})", "account": name, "active": bool(acc.get("active")),
               "windows": [w for w in windows if w]}
        if acc.get("usageStatus") not in (None, "ok"):
            row["error"] = f"estado de uso: {acc.get('usageStatus')}"
        age = acc.get("usageAgeSeconds")
        if isinstance(age, (int, float)) and age > STALE_SECONDS:
            # cswap keeps the last good reading when it can't refresh (e.g. the account hit its limit).
            row["stale"] = True
            row["details"] = [f"⚠ dato de hace {span(int(age))}: puede estar agotada"]
        rows.append(row)
    return rows or [{"label": "Claude", "error": "cswap no tiene cuentas (cswap add)"}]


def fetch(provider: dict) -> dict:
    cmd = [str(HERE / c) if c.endswith(".py") and (HERE / c).is_file() else c
           for c in provider.get("command", [])]
    out = {"label": provider.get("label", "?"), "account": provider.get("account")}
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                             env={**os.environ, **provider.get("env", {})})
        data = json.loads(res.stdout)
        if not isinstance(data, dict):
            raise ValueError
        if res.returncode:
            return {**out, "error": "la consulta falló; cuota desconocida"}
        if provider.get("account"):
            if data.get("account") != provider["account"] or not data.get("available"):
                return {**out, "error": "cuenta distinta o cuota no disponible"}
            data = data["usage"]
        if "--provider" in cmd and data.get("provider") != cmd[cmd.index("--provider") + 1]:
            return {**out, "error": "otro proveedor respondió; no lo muestro"}
        return {**out, "plan": data.get("plan"), "windows": data.get("windows") or [],
                "details": data.get("details") or [], "error": data.get("unavailable_reason")}
    except subprocess.TimeoutExpired:
        return {**out, "error": "no respondió en 30 s"}
    except (OSError, ValueError):
        return {**out, "error": "no pude leer el uso"}


def collect() -> dict:
    CACHE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with CACHE.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _collect()


def _collect() -> dict:
    try:
        providers = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        providers = []
    with ThreadPoolExecutor(max(1, len(providers) + 1)) as pool:
        claude = pool.submit(fetch_cswap)
        extra = list(pool.map(fetch, providers))
    results = claude.result() + extra
    active = next((r["account"] for r in results if r.get("active")), None)
    data = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "providers": results, "primary": active}
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(CACHE)   # atomic: readers never see half a file
    return data


def read_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def span(secs: int) -> str:
    d, rem = divmod(max(secs, 0), 86400)
    h, m = divmod(rem // 60, 60)
    return f"{d} d {h} h" if d else (f"{h} h {m} min" if h else f"{m} min")


def renews(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    secs = int((dt - datetime.now(timezone.utc)).total_seconds())
    local = dt.astimezone()
    when = local.strftime("%H:%M") if secs < 86400 else local.strftime("%a %d %H:%M")
    return "se renueva ya" if secs <= 0 else f"se renueva en {span(secs)} ({when})"


def color_for(left: float) -> int:
    return 3 if left <= 15 else (2 if left <= 40 else 1)


def draw(scr, data: dict, busy: bool):
    scr.erase()
    h, w = scr.getmaxyx()
    y = 1

    def put(x, text, attr=0):
        if 0 <= y < h - 1 and x < w - 1:
            scr.addnstr(y, x, text, w - 1 - x, attr)

    put(2, "Uso de IA", curses.A_BOLD)
    put(12, "· lo que te queda en cada plan", curses.A_DIM)
    y += 1
    put(2, f"Cuenta activa de Claude: {data.get('primary') or '?'}  ·  cambiar: cswap switch <alias>",
        curses.A_DIM)
    y += 2
    if not data.get("providers"):
        put(2, "Cargando…" if busy else "Sin datos todavía: pulsa r.")
    bar_w = max(10, min(28, w - 70))
    for p in data.get("providers", []):
        label = p.get("label", "?") + ("  [ACTIVA]" if p.get("active") else "")
        put(2, label, curses.A_BOLD)
        if p.get("plan") and isinstance(p["plan"], str):
            put(3 + len(label), f"· {p['plan']}", curses.A_DIM)
        y += 1
        if p.get("error"):
            put(4, f"No disponible: {p['error']}", curses.color_pair(3))
            y += 1
        for win in p.get("windows", []):
            used = win.get("used_percent")
            if not isinstance(used, (float, int)) or isinstance(used, bool) or not 0 <= used <= 100:
                put(4, LABELS.get(win.get("label"), "Ventana") + ": sin datos", curses.color_pair(3))
                y += 1
                continue
            left = 100 - used
            fill = int(round(bar_w * left / 100))
            put(4, LABELS.get(win.get("label"), win.get("label", "?")))
            put(19, "━" * fill, curses.color_pair(color_for(left)) | curses.A_BOLD)
            put(19 + fill, "━" * (bar_w - fill), curses.A_DIM)
            put(21 + bar_w, f"{left:3.0f}% libre", (curses.color_pair(2) | curses.A_DIM) if p.get("stale")
                else curses.color_pair(color_for(left)) | curses.A_BOLD)
            put(33 + bar_w, renews(win.get("resets_at")), curses.A_DIM)
            y += 1
        for detail in p.get("details", []):
            put(4, str(detail), curses.color_pair(2) if p.get("stale") else curses.A_DIM)
            y += 1
        y += 1
    try:
        age = int(time.time() - datetime.fromisoformat(data["updated"]).timestamp())
        stamp = "ahora mismo" if age < 60 else f"hace {span(age)}"
    except (KeyError, ValueError):
        stamp = "nunca"
    status = "actualizando…" if busy else f"actualizado {stamp}"
    if h > 2:
        scr.addnstr(h - 2, 2, f"r actualizar   q cerrar   ·   {status}   ·   se actualiza solo cada 2 min", w - 3, curses.A_DIM)
    scr.refresh()


def main(scr):
    curses.curs_set(0)
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_GREEN, -1)
    curses.init_pair(2, curses.COLOR_YELLOW, -1)
    curses.init_pair(3, curses.COLOR_RED, -1)
    scr.timeout(500)
    proc = None
    while True:
        busy = proc is not None and proc.poll() is None
        draw(scr, read_cache(), busy)
        key = scr.getch()
        if key in (ord("q"), ord("Q"), 27):
            return
        if key in (ord("r"), ord("R")) and not busy:
            proc = subprocess.Popen([sys.executable, __file__, "--collect"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    if sys.argv[1:] == ["--collect"]:
        collect()
    else:
        os.environ.setdefault("ESCDELAY", "25")
        curses.wrapper(main)
