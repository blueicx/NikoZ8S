#!/usr/bin/env python3
"""Run the staged Nikon Z8 whole-guest gate before any camera write.

The gate extracts a local, simulation-only MAIN payload from each reviewed
update package, then drives YCX81's interactive QEMU Lab through its localhost
API.  It runs stock C 3.11 first, then Fenestra p0, g1, a1 and d1.  Each custom
stage checks a blank virtual card, SAFE.FLAG bypass and an active extension
card.  Any boot, menu, unknown-MMIO or panic failure stops the sequence.

This program never enumerates a camera, accesses a removable card, invokes
Nikon Update, or flashes firmware.  Derived MAIN files remain in the local run
directory and must not be published or treated as update packages.
"""

from __future__ import annotations

import argparse
import binascii
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable


STOCK_PACKAGE = "work/z8-c0311-raw-pre/evidence/Z_8_0311.bin"
BASE_PACKAGE = "work/z8-fenestra-r31/from-stock/Z_8_0416.bin"
G1_PACKAGE = (
    "work/z8-fenestra-r31/"
    "output-niko-r31-ycx81-profile-final-v2/Z_8_0416.bin"
)
A1_PACKAGE = (
    "work/z8-fenestra-r31/"
    "output-niko-r31-af-cardwav-gyro-final-wrapper/Z_8_0416.bin"
)
D1_PACKAGE = (
    "work/z8-fenestra-r31/"
    "output-niko-r31-dynaf-cardwav-gyro/Z_8_0416.bin"
)
QEMU_COMMIT = "d371ead7b3804a90342a6b57bc5bc3d55124ab62"


@dataclass(frozen=True)
class Stage:
    key: str
    package: str
    module_name: str
    package_bytes: int
    package_sha256: str
    main_bytes: int
    main_sha256: str
    card_modes: tuple[str, ...]


STAGES: tuple[Stage, ...] = (
    Stage(
        "stock",
        STOCK_PACKAGE,
        "eg2070_0311b0.bi",
        99_051_117,
        "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96",
        81_807_709,
        "2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853",
        ("blank",),
    ),
    Stage(
        "p0",
        BASE_PACKAGE,
        "eg2070_0416p0.bi",
        99_051_117,
        "f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5",
        81_807_709,
        "34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609",
        ("blank", "safeflag", "nofenestra"),
    ),
    Stage(
        "g1",
        G1_PACKAGE,
        "eg2070_0416g1.bi",
        99_099_821,
        "761c97a82f5ae8b0f008a584b95802cfbd58e3766961cf9ccf57dcf6d5777d71",
        81_856_413,
        "f51fa43c4e01ead88e54b48c53f2c70a43d7164b4de3ebafe8bbcea0d675ebdf",
        ("blank", "safeflag", "nofenestra"),
    ),
    Stage(
        "a1",
        A1_PACKAGE,
        "eg2070_0416a1.bi",
        99_099_821,
        "8594d09c710f33df956c1af7ca205c6d2dfa996c6f754e4b83b22c25aa33a3df",
        81_856_413,
        "ec213ffd44678e4f8125881f7def0eb81487bd29aa0dc009bb676998b658aa55",
        ("blank", "safeflag", "nofenestra"),
    ),
    Stage(
        "d1",
        D1_PACKAGE,
        "eg2070_0416d1.bi",
        99_099_821,
        "81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029",
        81_856_413,
        "51aff338259a8b72a942f3db63d88f91471d653fddab810931ed87d68a80ecb6",
        ("blank", "safeflag", "nofenestra"),
    ),
)
STAGE_ORDER = tuple(stage.key for stage in STAGES)


class GateError(RuntimeError):
    """A precondition, QEMU run or acceptance assertion failed."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_value(repo: Path, *args: str) -> str | None:
    if not repo.is_dir():
        return None
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return completed.stdout.strip() if completed.returncode == 0 else None


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(path)


def stage_by_key(key: str) -> Stage:
    for stage in STAGES:
        if stage.key == key:
            return stage
    raise GateError(f"Unknown stage: {key}")


def selected_stages(keys: list[str] | None) -> list[Stage]:
    if not keys:
        return list(STAGES)
    requested = set(keys)
    unknown = requested.difference(STAGE_ORDER)
    if unknown:
        raise GateError("Unknown stage names: " + ", ".join(sorted(unknown)))
    # Preserve the reviewed dependency order even if the CLI order differs.
    return [stage for stage in STAGES if stage.key in requested]


def configure_package_imports(root: Path) -> tuple[type[Any], Any]:
    paths = (
        root / "tools/python",
        root / "work/z8-c0311-gyro/py",
        root / "work/z8-c0311-gyro/Z8_4.52V3功能打包工具/toolkit",
        root / "external/fenestra-z8/research/z8-live/nfp-builder",
    )
    for path in reversed(paths):
        text = str(path)
        if path.is_dir() and text not in sys.path:
            sys.path.insert(0, text)
    try:
        from z8cardwav import stack
        from z8prores.package import Package
    except ImportError as error:
        raise GateError(
            "Nikon package decoder is unavailable. Check the bundled Python "
            "path and the pinned Fenestra checkout."
        ) from error
    return Package, stack


def inspect_package(path: Path, stage: Stage) -> dict[str, object]:
    if not path.is_file():
        raise GateError(f"{stage.key}: package is missing: {path}")
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != stage.package_bytes:
        raise GateError(
            f"{stage.key}: package length is {size}, expected {stage.package_bytes}"
        )
    if digest != stage.package_sha256:
        raise GateError(
            f"{stage.key}: package SHA-256 is {digest}, "
            f"expected {stage.package_sha256}"
        )
    return {
        "path": str(path),
        "bytes": size,
        "sha256": digest,
        "module_name": stage.module_name,
    }


def prepare_stage_main(
    root: Path,
    stage: Stage,
    output: Path,
) -> dict[str, object]:
    """Extract and verify the simulation MAIN without writing an update file."""
    Package, stack = configure_package_imports(root)
    package_path = root / stage.package
    package_record = inspect_package(package_path, stage)
    stock_path = root / STOCK_PACKAGE
    if not stock_path.is_file():
        raise GateError(f"Stock C 3.11 decoder input is missing: {stock_path}")

    stock = Package(stock_path.read_bytes())
    packet = package_path.read_bytes()
    eg = stack.unpack(stock, packet, stage.module_name)
    if len(eg) <= 2 or binascii.crc_hqx(eg, 0) != 0:
        raise GateError(f"{stage.key}: extracted EG is invalid")
    main = eg[:-2]
    digest = sha256_bytes(main)
    if len(main) != stage.main_bytes:
        raise GateError(
            f"{stage.key}: MAIN length is {len(main)}, expected {stage.main_bytes}"
        )
    if digest != stage.main_sha256:
        raise GateError(
            f"{stage.key}: MAIN SHA-256 is {digest}, expected {stage.main_sha256}"
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        if not output.is_file() or sha256_file(output) != stage.main_sha256:
            raise GateError(f"Refusing to overwrite a different MAIN: {output}")
        write_method = "reused"
    else:
        temporary = output.with_name(output.name + ".tmp")
        temporary.write_bytes(main)
        if sha256_file(temporary) != stage.main_sha256:
            temporary.unlink(missing_ok=True)
            raise GateError(f"{stage.key}: local MAIN readback differs")
        temporary.replace(output)
        write_method = "written"
    return {
        "package": package_record,
        "main": {
            "path": str(output),
            "bytes": len(main),
            "sha256": digest,
            "write_method": write_method,
            "publishable": False,
            "role": "local QEMU-only MAIN derived from the reviewed package",
        },
    }


def prepare_all(
    root: Path,
    run_root: Path,
    stages: list[Stage],
) -> dict[str, object]:
    records: dict[str, object] = {}
    for stage in stages:
        records[stage.key] = prepare_stage_main(
            root,
            stage,
            run_root / "main" / f"{stage.key}.main",
        )
    return records


def status_issues(status: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    if status.get("error"):
        issues.append(f"lab error: {status['error']}")
    for key in ("z8_unk", "z9_unk", "panics"):
        value = status.get(key)
        if value != 0:
            issues.append(f"{key}={value!r}")
    diag = status.get("diag")
    if isinstance(diag, dict) and diag.get("err_nz") is True:
        issues.append("diag.err_nz=true")
    return issues


def card_mode_issues(
    stage: Stage,
    mode: str,
    status: dict[str, Any],
) -> list[str]:
    if stage.key == "stock":
        return []
    diag = status.get("diag")
    if not isinstance(diag, dict):
        return ["NikonFirmwarePatch diagnostics are absent"]
    control = diag.get("nofenestra")
    if not isinstance(control, dict):
        return ["no-Fenestra control state is absent"]
    issues: list[str] = []
    bypass = control.get("safe_bypass")
    enabled = control.get("enabled_mask")
    if mode in {"blank", "safeflag"} and bypass != 1:
        issues.append(f"{mode}: safe_bypass={bypass!r}, expected 1")
    if mode == "safeflag" and control.get("bypass_reason") != 2:
        issues.append(
            "safeflag: bypass_reason="
            f"{control.get('bypass_reason')!r}, expected 2"
        )
    if mode == "nofenestra":
        if bypass != 0:
            issues.append(f"nofenestra: safe_bypass={bypass!r}, expected 0")
        if enabled in (0, "0x0", "0", None):
            issues.append(f"nofenestra: enabled_mask={enabled!r}, expected nonzero")
    return issues


def menu_signature(status: dict[str, Any]) -> tuple[int, int]:
    diag = status.get("diag")
    menu = diag.get("menu") if isinstance(diag, dict) else None
    if not isinstance(menu, dict):
        return (0, 0)
    page = menu.get("page_id", menu.get("page", 0))
    selected = menu.get("selected", menu.get("raw_selected", 0))
    return (int(page or 0), int(selected or 0))


def _json_request(url: str, *, data: object | None = None) -> dict[str, Any]:
    payload = None
    headers: dict[str, str] = {}
    if data is not None:
        payload = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url,
        data=payload,
        headers=headers,
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        value = json.loads(response.read().decode("utf-8"))
    if not isinstance(value, dict):
        raise GateError(f"Unexpected JSON response from {url}")
    return value


class LabClient:
    def __init__(self, port: int):
        self.base = f"http://127.0.0.1:{port}"

    def status(self) -> dict[str, Any]:
        return _json_request(self.base + "/api/status")

    def key(self, key: str, hold_ms: int = 300) -> dict[str, Any]:
        return _json_request(
            self.base + "/api/key",
            data={"key": key, "hold_s": hold_ms / 1000.0},
        )

    def stop(self) -> dict[str, Any]:
        return _json_request(self.base + "/api/stop", data={})

    def screenshot(self) -> bytes:
        with urllib.request.urlopen(
            self.base + "/api/screenshot.png", timeout=20
        ) as response:
            data = response.read()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise GateError("Screenshot endpoint did not return a PNG")
        return data


def wait_until(
    probe: Callable[[], tuple[bool, Any]],
    *,
    timeout: float,
    interval: float,
    label: str,
    process: subprocess.Popen[bytes] | None = None,
) -> Any:
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise GateError(
                f"Lab exited with {process.returncode} while waiting for {label}"
            )
        try:
            done, last = probe()
            if done:
                return last
        except (OSError, ValueError, urllib.error.URLError) as error:
            last = repr(error)
        time.sleep(interval)
    raise GateError(f"Timed out waiting for {label}; last={last!r}")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def ensure_raw(qemu_root: Path, raw: Path) -> Path:
    if raw.is_file():
        return raw
    generator = qemu_root / "tools/make_cmos.py"
    if not generator.is_file():
        raise GateError(f"Synthetic Bayer generator is missing: {generator}")
    raw.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [sys.executable, str(generator), "--output", str(raw)],
        cwd=qemu_root,
        check=False,
    )
    if completed.returncode or not raw.is_file():
        raise GateError("Could not generate the synthetic NZ9RAW1 input")
    return raw


def _stop_lab(
    process: subprocess.Popen[bytes],
    client: LabClient | None,
    *,
    timeout: float = 20,
) -> None:
    if client is not None and process.poll() is None:
        try:
            client.stop()
        except Exception:
            pass
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and process.poll() is None:
            try:
                phase = str(client.status().get("phase", ""))
                if "停止" in phase:
                    break
            except Exception:
                pass
            time.sleep(0.2)
    if process.poll() is None:
        if os.name == "posix":
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
        else:
            process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(os.getpgid(process.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.wait(timeout=5)


def run_session(
    *,
    stage: Stage,
    mode: str,
    main: Path,
    qemu_root: Path,
    qemu_binary: Path,
    raw: Path,
    session_dir: Path,
    boot_timeout: float,
    action_timeout: float,
    skip_menu: bool,
) -> dict[str, object]:
    session_dir.mkdir(parents=True, exist_ok=False)
    lab_script = qemu_root / "lab/z8_lab.py"
    if not lab_script.is_file():
        raise GateError(f"Interactive QEMU Lab is missing: {lab_script}")
    port = _free_port()
    command = [
        sys.executable,
        str(lab_script),
        "--main",
        str(main),
        "--qemu",
        str(qemu_binary),
        "--raw",
        str(raw),
        "--output",
        str(session_dir),
        "--card-mode",
        mode,
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    stdout_path = session_dir / "lab-stdout.log"
    stderr_path = session_dir / "lab-stderr.log"
    with stdout_path.open("wb") as stdout_handle, stderr_path.open(
        "wb"
    ) as stderr_handle:
        process = subprocess.Popen(
            command,
            cwd=qemu_root,
            stdin=subprocess.DEVNULL,
            stdout=stdout_handle,
            stderr=stderr_handle,
            start_new_session=(os.name == "posix"),
        )
    client: LabClient | None = None
    try:
        client = LabClient(port)

        def ready_for_probe() -> tuple[bool, dict[str, Any]]:
            value = client.status()
            if value.get("error"):
                raise GateError(f"Lab worker error: {value['error']}")
            issues = status_issues(value) + card_mode_issues(stage, mode, value)
            ready = (
                bool(value.get("booted"))
                and bool(value.get("ready"))
                and not issues
            )
            return ready, value

        initial = wait_until(
            ready_for_probe,
            timeout=boot_timeout,
            interval=0.5,
            label=f"{stage.key}/{mode} live view and diagnostics",
            process=process,
        )
        issues = status_issues(initial) + card_mode_issues(stage, mode, initial)
        if issues:
            raise GateError(f"{stage.key}/{mode}: " + "; ".join(issues))
        write_json(session_dir / "status-initial.json", initial)
        initial_png = wait_until(
            lambda: (
                True,
                client.screenshot(),
            ),
            timeout=action_timeout,
            interval=0.5,
            label=f"{stage.key}/{mode} initial screenshot",
            process=process,
        )
        (session_dir / "initial.png").write_bytes(initial_png)

        menu_status: dict[str, Any] | None = None
        if not skip_menu:
            before = menu_signature(initial)
            client.key("menu")
            menu_status = wait_until(
                lambda: (
                    menu_signature(value := client.status()) != before
                    and menu_signature(value)[0] != 0,
                    value,
                ),
                timeout=action_timeout,
                interval=0.5,
                label=f"{stage.key}/{mode} native menu",
                process=process,
            )
            issues = status_issues(menu_status)
            if issues:
                raise GateError(
                    f"{stage.key}/{mode} menu: " + "; ".join(issues)
                )
            write_json(session_dir / "status-menu.json", menu_status)
            (session_dir / "menu.png").write_bytes(client.screenshot())
            client.key("menu")
            final = wait_until(
                lambda: (
                    menu_signature(value := client.status())[0] == 0,
                    value,
                ),
                timeout=action_timeout,
                interval=0.5,
                label=f"{stage.key}/{mode} live-view return",
                process=process,
            )
        else:
            final = client.status()

        issues = status_issues(final)
        if issues:
            raise GateError(f"{stage.key}/{mode} final: " + "; ".join(issues))
        write_json(session_dir / "status-final.json", final)
        record = {
            "status": "PASS",
            "stage": stage.key,
            "card_mode": mode,
            "main_sha256": stage.main_sha256,
            "boot_to_menu": not skip_menu,
            "z8_unknown_count": final.get("z8_unk"),
            "z9_unknown_count": final.get("z9_unk"),
            "panic_count": final.get("panics"),
            "menu": (final.get("diag") or {}).get("menu"),
            "screenshots": {
                "initial": str(session_dir / "initial.png"),
                "menu": str(session_dir / "menu.png")
                if (session_dir / "menu.png").is_file()
                else None,
            },
            "camera_verified": False,
            "device_write_performed": False,
        }
        write_json(session_dir / "result.json", record)
        return record
    except Exception as error:
        failure = {
            "status": "FAIL",
            "stage": stage.key,
            "card_mode": mode,
            "error": f"{type(error).__name__}: {error}",
            "camera_verified": False,
            "device_write_performed": False,
        }
        write_json(session_dir / "result.json", failure)
        raise
    finally:
        _stop_lab(process, client)


def environment_record(
    root: Path,
    qemu_root: Path,
    qemu_binary: Path | None,
    raw: Path | None,
) -> dict[str, object]:
    qemu_head = git_value(qemu_root, "rev-parse", "HEAD")
    qemu_dirty = bool(git_value(qemu_root, "status", "--porcelain"))
    return {
        "platform": platform.platform(),
        "python": sys.version,
        "posix_required_for_qemu_lab": os.name == "posix",
        "root": str(root),
        "qemu_root": str(qemu_root),
        "qemu_source_head": qemu_head,
        "qemu_source_reviewed": qemu_head == QEMU_COMMIT,
        "qemu_source_dirty": qemu_dirty,
        "qemu_binary": str(qemu_binary) if qemu_binary else None,
        "qemu_binary_exists": bool(qemu_binary and qemu_binary.is_file()),
        "raw": str(raw) if raw else None,
        "raw_exists": bool(raw and raw.is_file()),
    }


def run_gate(
    *,
    root: Path,
    qemu_root: Path,
    qemu_binary: Path,
    raw: Path,
    run_root: Path,
    stages: list[Stage],
    boot_timeout: float,
    action_timeout: float,
    skip_menu: bool,
) -> dict[str, object]:
    if os.name != "posix":
        raise GateError(
            "The YCX81 QEMU Lab requires Linux, WSL2 or macOS; "
            "native Windows is unsupported."
        )
    if not qemu_binary.is_file():
        raise GateError(f"qemu-system-aarch64 is missing: {qemu_binary}")
    if not os.access(qemu_binary, os.X_OK):
        raise GateError(f"qemu-system-aarch64 is not executable: {qemu_binary}")
    qemu_head = git_value(qemu_root, "rev-parse", "HEAD")
    qemu_dirty = bool(git_value(qemu_root, "status", "--porcelain"))
    if qemu_head != QEMU_COMMIT:
        raise GateError(
            "YCX81/z8-qemu is not at the reviewed commit: "
            f"expected {QEMU_COMMIT}, found {qemu_head!r}"
        )
    if qemu_dirty:
        raise GateError("YCX81/z8-qemu checkout is dirty; refusing an unpinned run")
    version = subprocess.run(
        [str(qemu_binary), "--version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if version.returncode:
        raise GateError("qemu-system-aarch64 --version failed")

    run_root.mkdir(parents=True, exist_ok=True)
    prepared = prepare_all(root, run_root, stages)
    raw = ensure_raw(qemu_root, raw)
    sessions: list[dict[str, object]] = []
    try:
        for stage in stages:
            main = Path(prepared[stage.key]["main"]["path"])
            for mode in stage.card_modes:
                session_dir = (
                    run_root
                    / "sessions"
                    / f"{stage.key}-{mode}-{time.strftime('%Y%m%d-%H%M%S')}"
                )
                if session_dir.exists():
                    raise GateError(f"Session output already exists: {session_dir}")
                print(
                    f"[QEMU gate] {stage.key}/{mode}: starting",
                    file=sys.stderr,
                    flush=True,
                )
                sessions.append(
                    run_session(
                        stage=stage,
                        mode=mode,
                        main=main,
                        qemu_root=qemu_root,
                        qemu_binary=qemu_binary,
                        raw=raw,
                        session_dir=session_dir,
                        boot_timeout=boot_timeout,
                        action_timeout=action_timeout,
                        skip_menu=skip_menu,
                    )
                )
                print(
                    f"[QEMU gate] {stage.key}/{mode}: PASS",
                    file=sys.stderr,
                    flush=True,
                )
    except Exception as error:
        write_json(
            run_root / "result.json",
            {
                "status": "QEMU_PREFLASH_GATE_FAIL",
                "error": f"{type(error).__name__}: {error}",
                "stages": [stage.key for stage in stages],
                "sessions": sessions,
                "completed_session_count": len(sessions),
                "extracted_main": prepared,
                "qemu": {
                    "version": version.stdout.strip(),
                    "binary": str(qemu_binary),
                    "binary_sha256": sha256_file(qemu_binary),
                    "source_head": qemu_head,
                },
                "environment": environment_record(
                    root, qemu_root, qemu_binary, raw
                ),
                "camera_verified": False,
                "full_qemu": False,
                "device_write_performed": False,
            },
        )
        raise
    report = {
        "status": "QEMU_PREFLASH_GATE_PASS",
        "qualification": "WHOLE_GUEST_QEMU_PASS_PHYSICAL_CAMERA_UNPROVEN",
        "stages": [stage.key for stage in stages],
        "sessions": sessions,
        "session_count": len(sessions),
        "staged_order": [stage.key for stage in STAGES],
        "extracted_main": prepared,
        "qemu": {
            "version": version.stdout.strip(),
            "binary": str(qemu_binary),
            "binary_sha256": sha256_file(qemu_binary),
            "source_head": qemu_head,
        },
        "environment": environment_record(root, qemu_root, qemu_binary, raw),
        "camera_verified": False,
        "full_qemu": True,
        "device_write_performed": False,
        "firmware_update_acceptance_proven": False,
        "same_frame_h265_link_proven": False,
    }
    write_json(run_root / "result.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(r"D:/NIK"))
    parser.add_argument(
        "--qemu-root",
        type=Path,
        help="YCX81/z8-qemu checkout (default: <root>/external/YCX81-z8-qemu)",
    )
    parser.add_argument(
        "--qemu",
        type=Path,
        help="Linux/macOS qemu-system-aarch64 built from the pinned checkout",
    )
    parser.add_argument(
        "--raw",
        type=Path,
        help="Synthetic NZ9RAW1 input (default: <run-root>/input.raw)",
    )
    parser.add_argument(
        "--run-root",
        type=Path,
        help="Local output directory (default: <root>/work/z8-fenestra-r31/qemu-gate)",
    )
    parser.add_argument(
        "--stages",
        nargs="+",
        choices=STAGE_ORDER,
        help="Subset to prepare or run; reviewed dependency order is preserved",
    )
    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="Extract and verify local QEMU MAIN files without starting QEMU",
    )
    parser.add_argument("--boot-timeout", type=float, default=240.0)
    parser.add_argument("--action-timeout", type=float, default=90.0)
    parser.add_argument(
        "--skip-menu",
        action="store_true",
        help="Only check live-view boot and safety state",
    )
    parser.add_argument(
        "--skip-prerequisite-check",
        action="store_true",
        help="Allow a non-stock stage subset without preparing earlier stages",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    qemu_root = (
        args.qemu_root.resolve()
        if args.qemu_root
        else root / "external/YCX81-z8-qemu"
    )
    run_root = (
        args.run_root.resolve()
        if args.run_root
        else root / "work/z8-fenestra-r31/qemu-gate"
    )
    raw = args.raw.resolve() if args.raw else run_root / "input.raw"
    stages = selected_stages(args.stages)
    if not args.skip_prerequisite_check and stages and stages[0].key != "stock":
        raise GateError(
            "A standalone custom-stage run must include stock first. "
            "Pass --stages stock ... or explicitly use "
            "--skip-prerequisite-check."
        )

    run_root.mkdir(parents=True, exist_ok=True)
    prepared = prepare_all(root, run_root, stages)
    if args.prepare_only:
        record = {
            "status": "QEMU_INPUTS_PREPARED_NOT_RUN",
            "stages": [stage.key for stage in stages],
            "prepared": prepared,
            "environment": environment_record(
                root, qemu_root, args.qemu.resolve() if args.qemu else None, raw
            ),
            "run_command_required_on": "Linux, WSL2 or macOS",
            "camera_verified": False,
            "full_qemu": False,
            "device_write_performed": False,
        }
        write_json(run_root / "prepare.json", record)
        print(json.dumps(record, ensure_ascii=False, indent=2))
        return

    if args.qemu is None:
        raise GateError(
            "Pass --qemu /path/to/qemu-system-aarch64 or use --prepare-only"
        )
    report = run_gate(
        root=root,
        qemu_root=qemu_root,
        qemu_binary=args.qemu.resolve(),
        raw=raw,
        run_root=run_root,
        stages=stages,
        boot_timeout=args.boot_timeout,
        action_timeout=args.action_timeout,
        skip_menu=args.skip_menu,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (
        GateError,
        OSError,
        ValueError,
        KeyError,
        json.JSONDecodeError,
        subprocess.SubprocessError,
    ) as error:
        raise SystemExit(f"ERROR: {error}")
