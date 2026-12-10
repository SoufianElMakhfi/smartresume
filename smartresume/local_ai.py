"""Lokale KI: Bewerbungen auf der eigenen Grafikkarte schreiben – ohne Key, ohne Internet, ohne Kontingent.

- Laufzeit: llama-server (llama.cpp, MIT, Vulkan → NVIDIA/AMD/Intel) liegt der .exe/Store-App bei (build_llama.py).
- Modell: Gemma 4 E4B (Google, Apache 2.0, ~4,6 GB). Wird erst geladen, wenn der Nutzer „Lokale KI aktivieren“
  klickt – nach home_dir()/models, mit Prüfsumme und Fortsetzen nach Abbruch.
- Ziel-Hardware: Grafikkarte mit 8 GB (z. B. RTX 3060). Gemessen: ~5,5 GB belegt, ~20 s pro Bewerbung.
- Der Server läuft nur bei Bedarf und beendet sich nach IDLE_SECONDS ohne Nutzung (Grafikspeicher wieder frei).
  Er hört nur auf 127.0.0.1 und verlangt einen zufälligen Schlüssel – andere Programme/Webseiten kommen nicht ran.
"""
from __future__ import annotations

import atexit
import hashlib
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import paths

LABEL = "Lokale KI (Gemma 4, auf diesem PC)"
MODEL = {
    "name": "Gemma 4 E4B",
    "file": "gemma-4-E4B-it-Q4_0.gguf",
    # feste Version (Commit), damit die Prüfsumme immer passt
    "url": "https://huggingface.co/ggml-org/gemma-4-E4B-it-GGUF/resolve/8903cb408c7df39cde2ed15fac397e6d7be92951/"
           "gemma-4-E4B-it-Q4_0.gguf",
    "size": 4_590_807_392,
    "sha256": "a555b900214b477d8880e7832e0b8925e139b0159640036b09fe472b6f2097f2",
}
MIN_VRAM_MIB = 7000       # 8-GB-Karten melden ~7900 MiB
NEED_FREE_MIB = 5800      # Modell + Kontext + Rechenpuffer; weniger frei → Spiel o. Ä. läuft, lieber ausweichen
CONTEXT = 12288           # Bewerbung ~4k, CV-Import (Lebenslauf + 6k Antwort) braucht mehr
IDLE_SECONDS = 300
START_TIMEOUT = 180

_INTEGRATED = re.compile(r"UHD|Iris|Intel\(R\) Graphics|Radeon\(TM\) Graphics|Radeon Graphics|llvmpipe|Basic Render",
                         re.IGNORECASE)
_DEV_RE = re.compile(r"^\s*([A-Za-z]+\d+):\s*(.+?)\s*\((\d+) MiB,\s*(\d+) MiB free\)", re.MULTILINE)
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def gb_de(x: float) -> str:
    """4.3 → „4,3“ (deutsches Dezimalkomma)."""
    return f"{x:.1f}".replace(".", ",")


class LocalAIError(RuntimeError):
    def __init__(self, msg: str, transient: bool = False):
        super().__init__(msg)
        self.transient = transient


# ---------------------------------------------------------------------------
# Dateien
# ---------------------------------------------------------------------------
def models_dir() -> Path:
    return paths.home_dir() / "models"


def model_path() -> Path:
    return models_dir() / MODEL["file"]


def installed() -> bool:
    p = model_path()
    return p.is_file() and p.stat().st_size == MODEL["size"]


def server_exe() -> Path | None:
    """llama-server.exe aus dem Programmordner (bzw. build/llama beim Start aus dem Quellcode)."""
    if os.environ.get("SMARTRESUME_LLAMA_SERVER"):
        p = Path(os.environ["SMARTRESUME_LLAMA_SERVER"])
        return p if p.is_file() else None
    for folder in (paths.app_dir() / "llama", paths.app_dir() / "build" / "llama"):
        if (folder / "llama-server.exe").is_file():
            return folder / "llama-server.exe"
    return None


def supported() -> bool:
    return sys.platform == "win32" and server_exe() is not None


def ready() -> bool:
    """Eingerichtet und nutzbar (Laufzeit dabei + Modell vollständig geladen)."""
    return supported() and installed()


# ---------------------------------------------------------------------------
# Hardware
# ---------------------------------------------------------------------------
@dataclass
class Device:
    id: str
    name: str
    total_mib: int
    free_mib: int

    @property
    def integrated(self) -> bool:
        return bool(_INTEGRATED.search(self.name))


def parse_devices(text: str) -> list[Device]:
    return [Device(m[0], m[1], int(m[2]), int(m[3])) for m in _DEV_RE.findall(text or "")]


def devices() -> list[Device]:
    exe = server_exe()
    if not exe:
        return []
    try:
        out = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=60,
                             creationflags=_NO_WINDOW, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return []
    return parse_devices(out.stdout + "\n" + out.stderr)


def best_device(devs: list[Device]) -> Device | None:
    gpus = [d for d in devs if not d.integrated]
    return max(gpus, key=lambda d: d.total_mib) if gpus else None


def hardware_check(devs: list[Device] | None = None) -> tuple[bool, str]:
    """(geeignet, Text für die Oberfläche)."""
    if not supported():
        return False, "Die lokale KI ist in dieser Version nicht enthalten."
    dev = best_device(devices() if devs is None else devs)
    if not dev:
        return False, ("Keine passende Grafikkarte gefunden. Die lokale KI braucht eine eigene Grafikkarte mit "
                       "mindestens 8 GB Speicher (z. B. NVIDIA RTX 3060, AMD RX 6600 XT).")
    gb = round(dev.total_mib / 1024)
    if dev.total_mib < MIN_VRAM_MIB:
        return False, (f"{dev.name} hat {gb} GB Grafikspeicher – die lokale KI braucht mindestens 8 GB. "
                       "Nutze stattdessen einen kostenlosen API-Key oder den Abo-Modus.")
    return True, f"{dev.name} · {gb} GB Grafikspeicher"


# ---------------------------------------------------------------------------
# Download (im Hintergrund, Fortschritt per download_status())
# ---------------------------------------------------------------------------
_dl_lock = threading.Lock()
_dl: dict = {"running": False, "done": 0, "total": MODEL["size"], "phase": "", "error": "", "cancel": False}


def download_status() -> dict:
    with _dl_lock:
        return {k: v for k, v in _dl.items() if k != "cancel"}


def start_download() -> None:
    with _dl_lock:
        if _dl["running"]:
            return
        _dl.update(running=True, error="", cancel=False, phase="download", done=0)
    threading.Thread(target=_download, daemon=True, name="local-ai-download").start()


def cancel_download() -> None:
    with _dl_lock:
        _dl["cancel"] = True


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8 << 20), b""):
            with _dl_lock:
                if _dl["cancel"]:
                    raise InterruptedError
            h.update(chunk)
    return h.hexdigest()


def _download() -> None:
    import requests

    target, part = model_path(), model_path().with_suffix(".part")
    try:
        models_dir().mkdir(parents=True, exist_ok=True)
        have = part.stat().st_size if part.exists() else 0
        if shutil.disk_usage(models_dir()).free < MODEL["size"] - have + 500 * 2**20:
            raise LocalAIError(f"Zu wenig Speicherplatz – es werden ca. {gb_de(MODEL['size'] / 2**30)} GB frei benötigt.")
        headers = {"Range": f"bytes={have}-"} if have else {}
        with requests.get(MODEL["url"], headers=headers, stream=True, timeout=30) as r:
            if r.status_code == 200:
                have = 0                                     # Server kann nicht fortsetzen → neu beginnen
            elif r.status_code != 206:
                raise LocalAIError(f"Download fehlgeschlagen (HTTP {r.status_code}).")
            with part.open("ab" if have else "wb") as f:
                done = have
                for chunk in r.iter_content(chunk_size=1 << 20):
                    with _dl_lock:
                        if _dl["cancel"]:
                            raise InterruptedError
                        _dl["done"] = done
                    f.write(chunk)
                    done += len(chunk)
        with _dl_lock:
            _dl.update(done=done, phase="verify")
        if part.stat().st_size != MODEL["size"] or _sha256(part) != MODEL["sha256"]:
            part.unlink(missing_ok=True)
            raise LocalAIError("Die heruntergeladene Datei ist beschädigt – bitte erneut versuchen.")
        os.replace(part, target)
        with _dl_lock:
            _dl.update(phase="done")
    except InterruptedError:
        with _dl_lock:
            _dl.update(phase="", error="")
    except LocalAIError as e:
        with _dl_lock:
            _dl.update(phase="", error=str(e))
    except Exception as e:  # noqa: BLE001 – Netzwerkfehler aller Art; Teil-Datei bleibt zum Fortsetzen liegen
        with _dl_lock:
            _dl.update(phase="", error=f"Download unterbrochen ({type(e).__name__}) – „Fortsetzen“ macht dort weiter.")
    finally:
        with _dl_lock:
            _dl["running"] = False


def partial_bytes() -> int:
    part = model_path().with_suffix(".part")
    return part.stat().st_size if part.exists() else 0


def remove_model() -> None:
    stop()
    for p in (model_path(), model_path().with_suffix(".part")):
        p.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Server: bei Bedarf starten, nach Leerlauf beenden
# ---------------------------------------------------------------------------
_srv_lock = threading.RLock()
_srv: dict = {"proc": None, "port": 0, "token": "", "last": 0.0, "busy": 0}
_watchdog_started = False
_job = None   # Windows-Job: stirbt SmartResume, wird auch llama-server beendet (Grafikspeicher bleibt nicht belegt)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def server_args(exe: Path, port: int, token: str) -> list[str]:
    return [str(exe), "-m", str(model_path()), "-ngl", "99", "-c", str(CONTEXT), "-np", "1", "-fa", "on",
            "--host", "127.0.0.1", "--port", str(port), "--api-key", token,
            "--reasoning-budget", "0", "--jinja", "--no-webui"]


def _kill_with_parent(proc: subprocess.Popen) -> None:
    global _job
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class _Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class _Io(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class _Ext(ctypes.Structure):
            _fields_ = [("Basic", _Basic), ("Io", _Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.windll.kernel32
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        if _job is None:
            job = k32.CreateJobObjectW(None, None)
            info = _Ext()
            info.Basic.LimitFlags = 0x2000                       # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
            _job = job
        k32.AssignProcessToJobObject(wintypes.HANDLE(_job), wintypes.HANDLE(int(proc._handle)))  # noqa: SLF001
    except Exception:  # noqa: BLE001 – nur Absicherung; Leerlauf-Ende und atexit greifen trotzdem
        pass


def _alive() -> bool:
    p = _srv["proc"]
    return p is not None and p.poll() is None


def _log_file() -> Path:
    folder = paths.home_dir() / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "lokale-ki.log"


def _start() -> None:
    import requests

    exe = server_exe()
    if not exe or not installed():
        raise LocalAIError("Die lokale KI ist nicht eingerichtet (KI einrichten → Lokale KI).")
    dev = best_device(devices())
    if dev and dev.free_mib < NEED_FREE_MIB:
        raise LocalAIError(f"Die Grafikkarte ist gerade stark belegt (nur {gb_de(dev.free_mib / 1024)} GB frei, z. B. durch "
                           "ein Spiel) – die lokale KI weicht aus.", transient=True)
    port, token = _free_port(), secrets.token_urlsafe(24)
    log = _log_file().open("w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(server_args(exe, port, token), stdout=subprocess.DEVNULL, stderr=log,
                            stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    _kill_with_parent(proc)
    _srv.update(proc=proc, port=port, token=token, last=time.time())
    deadline = time.time() + START_TIMEOUT
    while time.time() < deadline:
        if proc.poll() is not None:
            _srv["proc"] = None
            raise LocalAIError("Die lokale KI ließ sich nicht starten (Details: logs/lokale-ki.log).", transient=True)
        try:
            if requests.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.5)
    stop()
    raise LocalAIError("Die lokale KI startet zu langsam – bitte erneut versuchen.", transient=True)


def stop() -> None:
    with _srv_lock:
        p = _srv["proc"]
        _srv["proc"] = None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()


def stop_if_idle() -> bool:
    with _srv_lock:
        if _alive() and not _srv["busy"] and time.time() - _srv["last"] > IDLE_SECONDS:
            stop()
            return True
    return False


def _watchdog() -> None:
    while True:
        time.sleep(15)
        stop_if_idle()


@contextmanager
def session():
    """Liefert (port, token) eines laufenden Servers; startet ihn bei Bedarf. Während der Anfrage kein Leerlauf-Ende."""
    global _watchdog_started
    with _srv_lock:
        if not _alive():
            _start()
        _srv["busy"] += 1
        if not _watchdog_started:
            _watchdog_started = True
            threading.Thread(target=_watchdog, daemon=True, name="local-ai-idle").start()
        port, token = _srv["port"], _srv["token"]
    try:
        yield port, token
    finally:
        with _srv_lock:
            _srv["busy"] -= 1
            _srv["last"] = time.time()


def running() -> bool:
    with _srv_lock:
        return _alive()


atexit.register(stop)
