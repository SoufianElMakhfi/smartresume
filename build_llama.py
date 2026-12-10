"""Legt die lokale KI-Laufzeit (llama.cpp, MIT) für die .exe/Store-App nach build/llama/.

Lädt eine fest eingestellte llama.cpp-Version (Vulkan: NVIDIA, AMD und Intel), prüft die Prüfsumme und kopiert nur,
was llama-server braucht (~90 MB entpackt). Das KI-Modell selbst ist NICHT dabei – das lädt die App erst, wenn der
Nutzer „Lokale KI aktivieren“ klickt (local_ai.py).

    python build_llama.py               # schreibt build/llama/
"""
from __future__ import annotations

import hashlib
import io
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "build" / "llama"
BUILD = "b13132"
ZIP_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/llama-{BUILD}-bin-win-vulkan-x64.zip"
ZIP_SHA256 = "19059082b3e4d7bc300a0283c15238fb0e3050d366195a4d1248df429b3c33fa"
LICENSE_URL = f"https://raw.githubusercontent.com/ggml-org/llama.cpp/{BUILD}/LICENSE"
# Ohne mtmd.dll / llama-fit-params-impl.dll startet llama-server nicht; ggml-cpu-* wählt passend zur CPU.
KEEP = {"llama-server.exe", "llama-server-impl.dll", "llama.dll", "llama-common.dll", "llama-fit-params-impl.dll",
        "mtmd.dll", "ggml.dll", "ggml-base.dll", "ggml-vulkan.dll", "libomp.dll", "LICENSE-LLVM-OpenMP"}


def _wanted(name: str) -> bool:
    return name in KEEP or (name.startswith("ggml-cpu-") and name.endswith(".dll"))


def write() -> Path:
    if (OUT / "llama-server.exe").exists() and (OUT / BUILD).exists():
        return OUT
    data = urllib.request.urlopen(ZIP_URL, timeout=300).read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != ZIP_SHA256:
        raise SystemExit(f"llama.cpp-Download hat die falsche Prüfsumme ({digest}) – Abbruch.")
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            name = Path(info.filename).name
            if not info.is_dir() and _wanted(name):
                (OUT / name).write_bytes(z.read(info))
    (OUT / "LICENSE-llama.cpp").write_bytes(urllib.request.urlopen(LICENSE_URL, timeout=60).read())
    (OUT / BUILD).write_text(ZIP_URL, encoding="utf-8")       # Marker: diese Version liegt schon da
    return OUT


def append_licenses(licenses_file: Path) -> None:
    """Hängt die Lizenzen der mitgelieferten Laufzeit an THIRD_PARTY_LICENSES.txt („Hilfe & Info“)."""
    parts = ["\n\n" + "=" * 78 + f"\nllama.cpp ({BUILD}) – lokale KI-Laufzeit (llama-server)\n" + "=" * 78 + "\n",
             (OUT / "LICENSE-llama.cpp").read_text(encoding="utf-8", errors="replace")]
    omp = OUT / "LICENSE-LLVM-OpenMP"
    if omp.exists():
        parts += ["\n\n" + "=" * 78 + "\nLLVM OpenMP (libomp.dll)\n" + "=" * 78 + "\n",
                  omp.read_text(encoding="utf-8", errors="replace")]
    with Path(licenses_file).open("a", encoding="utf-8") as f:
        f.write("".join(parts))


if __name__ == "__main__":
    print(write())
