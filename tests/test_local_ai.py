"""Lokale KI (local_ai.py) – ohne echte Grafikkarte/Modell: Hardware-Erkennung, Download, Server-Lebenszyklus."""
import hashlib
import subprocess
import sys
from contextlib import contextmanager

import pytest

import build_llama
from smartresume import llm, local_ai

LIST_DEVICES = """load_backend: loaded Vulkan backend
Available devices:
  Vulkan0: Intel(R) UHD Graphics 770 (16234 MiB, 15000 MiB free)
  Vulkan1: NVIDIA GeForce RTX 3060 (7920 MiB, 7100 MiB free)
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTRESUME_HOME", str(tmp_path))
    return tmp_path


def test_parse_devices_skips_integrated_graphics():
    devs = local_ai.parse_devices(LIST_DEVICES)
    assert [d.name for d in devs] == ["Intel(R) UHD Graphics 770", "NVIDIA GeForce RTX 3060"]
    best = local_ai.best_device(devs)
    assert best.name == "NVIDIA GeForce RTX 3060" and best.free_mib == 7100


def test_hardware_check(monkeypatch):
    monkeypatch.setattr(local_ai, "supported", lambda: True)
    ok, text = local_ai.hardware_check(local_ai.parse_devices(LIST_DEVICES))
    assert ok and "RTX 3060" in text and "8 GB" in text
    small = local_ai.parse_devices("  Vulkan0: NVIDIA GeForce RTX 2060 (6144 MiB, 5000 MiB free)")
    ok, text = local_ai.hardware_check(small)
    assert not ok and "mindestens 8 GB" in text
    ok, text = local_ai.hardware_check(local_ai.parse_devices("  Vulkan0: Intel(R) Iris(R) Xe (8000 MiB, 7000 MiB free)"))
    assert not ok and "Keine passende Grafikkarte" in text


def test_hardware_check_without_runtime(monkeypatch):
    monkeypatch.setattr(local_ai, "server_exe", lambda: None)
    assert local_ai.hardware_check() == (False, "Die lokale KI ist in dieser Version nicht enthalten.")


def test_local_model_only_available_when_ready(monkeypatch):
    cfg = next(m for m in llm.DEFAULT_MODELS if m["provider"] == "local")
    assert cfg["label"] == local_ai.LABEL
    monkeypatch.setattr(local_ai, "ready", lambda: False)
    assert llm.resolve_key(cfg) == ""
    monkeypatch.setattr(local_ai, "ready", lambda: True)
    assert llm.resolve_key(cfg) == "local"


def test_call_local_uses_session_port_and_token(monkeypatch):
    @contextmanager
    def fake_session():
        yield 41234, "geheim"
    seen = {}

    def fake_compat(cfg, key, system, user, json_mode, max_tokens, temperature):
        seen.update(cfg=cfg, key=key, json_mode=json_mode)
        return llm.LLMResult('{"ok": true}', 10, 5, "local")
    monkeypatch.setattr(local_ai, "session", fake_session)
    monkeypatch.setattr(llm, "_call_openai_compat", fake_compat)
    cfg = next(m for m in llm.DEFAULT_MODELS if m["provider"] == "local")
    res = llm.complete_json(cfg, "local", "sys", "user")
    assert res.data == {"ok": True} and res.model == "gemma-4-e4b"
    assert seen["cfg"]["base_url"] == "http://127.0.0.1:41234/v1" and seen["key"] == "geheim" and seen["json_mode"]


def test_busy_gpu_falls_back_to_next_model(monkeypatch):
    @contextmanager
    def busy():
        raise local_ai.LocalAIError("Grafikkarte belegt", transient=True)
        yield
    monkeypatch.setattr(local_ai, "session", busy)
    local = next(m for m in llm.DEFAULT_MODELS if m["provider"] == "local")
    other = {"label": "Cloud", "provider": "fake"}
    calls = []

    def fn(cfg, key):
        calls.append(cfg["label"])
        if cfg["provider"] == "local":
            return llm.complete(cfg, key, "s", "u")
        return "cloud-ok"
    res, (cfg, _) = llm.with_fallback([(local, "local"), (other, "k")], fn)
    assert res == "cloud-ok" and calls == [local["label"], "Cloud"]


def test_server_args_are_private_and_single_slot(home):
    args = local_ai.server_args(local_ai.Path("llama-server.exe"), 5000, "tok")
    assert args[args.index("--host") + 1] == "127.0.0.1"
    assert args[args.index("--api-key") + 1] == "tok"
    assert args[args.index("-np") + 1] == "1" and "--no-webui" in args
    assert args[args.index("-m") + 1].endswith(local_ai.MODEL["file"])


# --- Download ---------------------------------------------------------------
class _Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def iter_content(self, chunk_size):
        for i in range(0, len(self.data), 4):
            yield self.data[i:i + 4]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_model(monkeypatch, payload: bytes):
    monkeypatch.setitem(local_ai.MODEL, "size", len(payload))
    monkeypatch.setitem(local_ai.MODEL, "sha256", hashlib.sha256(payload).hexdigest())
    monkeypatch.setitem(local_ai._dl, "total", len(payload))


def test_download_verifies_and_installs(home, monkeypatch):
    payload = b"GGUF-modell-inhalt-1234567890"
    _fake_model(monkeypatch, payload)
    monkeypatch.setattr("requests.get", lambda url, headers=None, **kw: _Resp(payload))
    local_ai._dl.update(running=True, cancel=False, error="", phase="download")
    local_ai._download()
    assert local_ai.installed() and local_ai.model_path().read_bytes() == payload
    assert local_ai.download_status()["phase"] == "done" and not local_ai.download_status()["running"]


def test_download_resumes_partial_file(home, monkeypatch):
    payload = b"0123456789abcdefghij"
    _fake_model(monkeypatch, payload)
    local_ai.models_dir().mkdir(parents=True)
    local_ai.model_path().with_suffix(".part").write_bytes(payload[:8])
    seen = {}

    def get(url, headers=None, **kw):
        seen["range"] = headers.get("Range")
        return _Resp(payload[8:], status=206)
    monkeypatch.setattr("requests.get", get)
    local_ai._dl.update(running=True, cancel=False, error="")
    local_ai._download()
    assert seen["range"] == "bytes=8-" and local_ai.installed()


def test_download_rejects_corrupt_file(home, monkeypatch):
    _fake_model(monkeypatch, b"richtig-richtig")
    monkeypatch.setattr("requests.get", lambda url, headers=None, **kw: _Resp(b"FALSCH-falsch!!"))
    local_ai._dl.update(running=True, cancel=False, error="")
    local_ai._download()
    assert not local_ai.installed() and "beschädigt" in local_ai.download_status()["error"]
    assert not local_ai.model_path().with_suffix(".part").exists()


# --- Server-Lebenszyklus ----------------------------------------------------
def test_session_starts_once_and_stops_when_idle(monkeypatch):
    starts = []

    def fake_start():
        starts.append(1)
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        local_ai._srv.update(proc=proc, port=1, token="t", last=local_ai.time.time())
    monkeypatch.setattr(local_ai, "_start", fake_start)
    monkeypatch.setattr(local_ai, "_watchdog_started", True)       # kein Hintergrund-Thread im Test
    try:
        with local_ai.session():
            assert local_ai.running()
            monkeypatch.setattr(local_ai, "IDLE_SECONDS", -1)
            assert not local_ai.stop_if_idle()                       # läuft gerade eine Anfrage → nicht beenden
        with local_ai.session():
            pass
        assert starts == [1]                                         # zweiter Aufruf nutzt denselben Server
        assert local_ai.stop_if_idle() and not local_ai.running()
    finally:
        local_ai.stop()


def test_build_llama_keeps_only_runtime_files():
    assert build_llama._wanted("llama-server.exe") and build_llama._wanted("ggml-cpu-haswell.dll")
    assert build_llama._wanted("mtmd.dll") and not build_llama._wanted("llama-cli-impl.dll")
    assert not build_llama._wanted("llama-bench.exe")
