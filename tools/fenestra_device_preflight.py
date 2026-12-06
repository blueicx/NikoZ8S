#!/usr/bin/env python3
"""Prepare an offline-only Fenestra r31 device test and recovery plan.

The tool validates reviewed package identities and recovery inputs, then emits
a staged physical-test plan and an evidence template. It never enumerates a
camera, writes a memory card, flashes firmware, or changes device state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


FENESTRA_COMMIT = "a2bd99b4fb63e370a127e4b5fc690d20d4239420"
QEMU_COMMIT = "34f6977ecfac3ceb642caff4dc927b695c2854a5"
COMBINED_IDENTITY = "04.16.g1"


@dataclass(frozen=True)
class ArtifactSpec:
    key: str
    relative_path: str
    role: str
    expected_bytes: int
    expected_sha256: str


ARTIFACTS = (
    ArtifactSpec(
        "stock_c311",
        "work/z8-c0311-raw-pre/evidence/Z_8_0311.bin",
        "untouched official C 3.11 recovery input",
        99_051_117,
        "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96",
    ),
    ArtifactSpec(
        "stock_c312",
        "work/z8-c0312-raw-pre/evidence/Z_8_0312.bin",
        "untouched official C 3.12 recovery input",
        99_051_117,
        "d662dd9dd5da937cb418162c238065e918dcefafd47b47537c3f934d39e83037",
    ),
    ArtifactSpec(
        "fenestra_base",
        "work/z8-fenestra-r31/from-stock/Z_8_0416.bin",
        "untouched Fenestra V71.7-r31 golden package",
        99_051_117,
        "f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5",
    ),
    ArtifactSpec(
        "combined",
        "work/z8-fenestra-r31/output-niko-r31-ycx81-profile-final-v2/Z_8_0416.bin",
        "Fenestra r31 with card-WAV and Gyro",
        99_099_821,
        "761c97a82f5ae8b0f008a584b95802cfbd58e3766961cf9ccf57dcf6d5777d71",
    ),
)


class PreflightError(RuntimeError):
    """A required artifact or source identity does not match the review."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise PreflightError(f"JSON root is not an object: {path}")
    return value


def git_value(repo: Path, *args: str) -> str | None:
    if not repo.is_dir():
        return None
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def inspect_artifact(root: Path, spec: ArtifactSpec) -> dict[str, object]:
    path = root / spec.relative_path
    if not path.is_file():
        raise PreflightError(f"Required {spec.role} is missing: {path}")
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != spec.expected_bytes:
        raise PreflightError(
            f"{spec.role} length mismatch: expected {spec.expected_bytes}, got {size}"
        )
    if digest != spec.expected_sha256:
        raise PreflightError(
            f"{spec.role} SHA-256 mismatch: expected {spec.expected_sha256}, got {digest}"
        )
    return {
        "path": str(path),
        "role": spec.role,
        "bytes": size,
        "sha256": digest,
        "identity_match": True,
    }


def _require_mapping(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise PreflightError(f"{label} is not a JSON object")
    return value


def inspect(root: Path) -> dict[str, object]:
    root = root.resolve()
    artifacts = {spec.key: inspect_artifact(root, spec) for spec in ARTIFACTS}
    combined_dir = (
        root
        / "work/z8-fenestra-r31/output-niko-r31-ycx81-profile-final-v2"
    )
    base_dir = root / "work/z8-fenestra-r31/from-stock"

    base_manifest = load_json(base_dir / "manifest.json")
    combined_manifest = load_json(combined_dir / "manifest.json")
    verification = load_json(combined_dir / "verification.json")
    integration = load_json(combined_dir / "ycx81-integration.json")

    if base_manifest.get("output_sha256") != ARTIFACTS[2].expected_sha256:
        raise PreflightError("Fenestra base manifest does not match the golden hash")
    if combined_manifest.get("identity") != COMBINED_IDENTITY:
        raise PreflightError("Combined manifest identity is not 04.16.g1")
    if combined_manifest.get("output_sha256") != ARTIFACTS[3].expected_sha256:
        raise PreflightError("Combined manifest does not match the candidate package")
    if verification.get("status") != "STATIC_AND_PACKAGE_CHECKS_PASS":
        raise PreflightError("Combined independent verification did not pass")
    if verification.get("candidate_package_sha256") != ARTIFACTS[3].expected_sha256:
        raise PreflightError("Verification report describes a different package")
    if verification.get("camera_verified") is not False:
        raise PreflightError("Verification report incorrectly claims camera validation")
    if integration.get("full_qemu") is not False:
        raise PreflightError("Integration report incorrectly claims full QEMU validation")

    fenestra_repo = root / "external/fenestra-z8"
    qemu_repo = root / "external/YCX81-z8-qemu"
    fenestra_head = git_value(fenestra_repo, "rev-parse", "HEAD")
    qemu_head = git_value(qemu_repo, "rev-parse", "HEAD")
    fenestra_dirty = bool(git_value(fenestra_repo, "status", "--porcelain"))
    qemu_dirty = bool(git_value(qemu_repo, "status", "--porcelain"))
    if fenestra_head != FENESTRA_COMMIT or fenestra_dirty:
        raise PreflightError("Fenestra source is not the clean reviewed commit")
    if qemu_head != QEMU_COMMIT or qemu_dirty:
        raise PreflightError("YCX81/z8-qemu source is not the clean reviewed commit")

    return {
        "status": "OFFLINE_DEVICE_TEST_PLAN_READY",
        "root": str(root),
        "identity": COMBINED_IDENTITY,
        "artifacts": artifacts,
        "upstreams": {
            "fenestra-z8": {
                "head": fenestra_head,
                "dirty": fenestra_dirty,
                "role": "camera-side overlay",
            },
            "YCX81/z8-qemu": {
                "head": qemu_head,
                "dirty": qemu_dirty,
                "role": "host-side verification only",
                "packaged_into_firmware": False,
            },
        },
        "verification": {
            "status": verification["status"],
            "candidate_package_sha256": verification["candidate_package_sha256"],
            "camera_verified": False,
            "full_qemu": False,
            "same_frame_h265_link_proven": verification.get(
                "same_frame_h265_link_proven", False
            ),
        },
        "device_write_authorized": False,
        "device_write_performed": False,
        "physical_camera_access_performed": False,
        "ready_for_user_device_authorization": True,
    }


def render_plan(report: dict[str, object]) -> str:
    artifacts = _require_mapping(report["artifacts"], "artifacts")
    stock311 = _require_mapping(artifacts["stock_c311"], "stock_c311")
    stock312 = _require_mapping(artifacts["stock_c312"], "stock_c312")
    base = _require_mapping(artifacts["fenestra_base"], "fenestra_base")
    combined = _require_mapping(artifacts["combined"], "combined")
    return f"""# Nikon Z8 Fenestra r31 与 04.16.g1 实机测试、停止与恢复方案

状态：离线预检通过；尚未连接、写入或刷入任何相机。此文件不是设备写入授权。

## 固定产物

| 用途 | 文件 | 大小 | SHA-256 |
|---|---|---:|---|
| 原厂 C 3.11 恢复输入 | `{stock311['path']}` | {stock311['bytes']} | `{stock311['sha256']}` |
| 原厂 C 3.12 恢复输入 | `{stock312['path']}` | {stock312['bytes']} | `{stock312['sha256']}` |
| 第一阶段底座 `04.16.p0` | `{base['path']}` | {base['bytes']} | `{base['sha256']}` |
| 第二阶段组合 `{COMBINED_IDENTITY}` | `{combined['path']}` | {combined['bytes']} | `{combined['sha256']}` |

组合包的静态/包级验证状态为 `STATIC_AND_PACKAGE_CHECKS_PASS`，但
`camera_verified=false`、`full_qemu=false`，同帧 H.265 传递仍未证明。

## 不可跳过的准备

1. 记录当前机身版本、照片/视频设置和活动存储卡状态；另存全部卡内素材。
2. 准备两张可由读卡器读取的 ExFAT 卡：
   - 测试卡：空卡，仅放当前阶段的升级文件和必要的 `FENESTRA/`；
   - 恢复卡：只放原厂恢复包，测试期间不写入、不拔插。
3. 确认电源充足；升级过程中不得断电、拔卡或操作相机。
4. 将 **照片拍摄菜单 → 图像区域** 设为 **FX**。官方恢复流程要求在刷回
   原厂包前恢复 FX；自定义裁切比例留在卡内，不能让恢复阶段继续生效。
5. 根目录或 `FENESTRA/` 下准备空文件 `SAFE.FLAG`。扩展在安全旁路中
   0 字节休眠，C64 与 USB PTP 返回原厂路径。
6. 本阶段不要在卡上放未批准的猫叫样本。先用原厂 A–E 快门声完成底座和
   组合包启动验收，再测试自定义 WAV。

## 第一阶段：只验证 YCX81 r31 底座

目标是把上游 Fenestra `04.16.p0` 与 NikoZ8S 的卡内 WAV、Gyro 分开。

1. 将 `{base['path']}` 改名为相机要求的根目录升级文件名，放入测试卡根目录。
2. 在测试卡根目录建立空 `FENESTRA/` 文件夹。
3. 按相机原厂步骤进入 **设定菜单 → 固件版本 → 更新**。
4. 更新完成后立即删除卡根目录的升级 `.bin`，保留 `FENESTRA/` 与相机生成的
   `*.CFG` / `SC*.REC` 文件。
5. 冷启动两次，确认：固件版本页、`Z8 扩展设置`、照片取景、视频取景、
   设置持久化均正常。
6. 让原厂 A–E 快门声各触发一次；关闭 Gyro 场景仍使用原厂录像路径。
7. 分别执行最小功能冒烟：
   - 单张 JPEG 与 NEF；
   - H.265 4K 30p 10 秒；
   - S&Q 一档慢动作、一档快动作；
   - 竖屏录像 OSD 与直方图；
   - Live Photo 配对保存与回放；
   - C64 槽位保存、重启恢复；
   - 3D LUT 关闭/开启取景预览，记录帧率变化。
8. 拔卡启动、移除 `FENESTRA/` 启动、放置 `SAFE.FLAG` 启动，确认三种方式
   都进入安全旁路。随后恢复测试卡上的 `FENESTRA/`。

底座任一项失败即停止，不进入第二阶段。

## 第二阶段：验证 `{COMBINED_IDENTITY}`

1. 删除测试卡上的底座升级文件，确认 `FENESTRA/` 与所需 `SAFE.FLAG` 状态。
2. 将 `{combined['path']}` 放入测试卡根目录并按原厂步骤更新。
3. 完成后删除升级 `.bin`。确认固件版本仍显示 `C 4.16`；内部候选身份由
   报告约束为 `{COMBINED_IDENTITY}`。
4. 先重复第一阶段的冷启动、A–E 快门声、照片、H.265 和 S&Q 冒烟。
5. 卡内 WAV：
   - 建立 `CUSTOM_SOUND/`；
   - 先放一个已校验的 48 kHz、双声道、16-bit PCM 测试 WAV，时长不超过 1.5 秒；
   - 确认菜单出现自定义文件，外层类型显示 `CUS`；
   - 验证单拍、CL 低速连拍、CH 高速连拍和停止后恢复原厂 A–E；
   - 技术链通过后再测试自然长度猫叫候选，主观音色另行批准。
6. Gyro A/B：
   - 使用底座阶段和组合包阶段的同一 FX 16:9 H.265 4K 30p 设置；
   - 固定焦距、曝光、白平衡和运动轨迹；
   - 每个阶段分别录 e-VR 关、e-VR 开；
   - 逐帧检查边缘、中心目标、AF 框、丢帧、停止和发热。
7. 最后做 24p、60p、120p、长焦和一个 N-RAW 场景；只有 4K 30p 对照通过后
   才扩大范围。

## 必须立即停止的条件

- 升级器拒绝包、版本身份异常、反复启动、黑屏、卡死、异响或异常发热；
- `FENESTRA/` 无法挂载、设置持续损坏、`SAFE.FLAG` 无法强制旁路；
- JPEG/NEF 损坏、录像中断、文件不可解码、绿帧、冻结区域、异常裁切；
- AF 框与画面错位、Gyro 方向反了、画面边缘撕裂或画面明显漂移；
- Live Photo 配对损坏、`PAIRQ.BIN` 无法恢复、C64 槽位丢失；
- 自定义 WAV 导致快门延迟、连拍停住或原厂 A–E 无法恢复。

出现上述情况时先断电，再拔测试卡或插入含 `SAFE.FLAG` 的卡。不要在同一
状态下连续重试。若机身仍能进入菜单，恢复图像区域 FX 后使用已验证的原厂
恢复包；若不能稳定启动，保留固件、卡内容和日志现场，停止后续操作。

## 恢复步骤

1. 关机，取出测试卡并保留现场，不格式化。
2. 使用恢复卡和原厂恢复包；执行前确认 **图像区域 = FX**、电量充足。
3. 若失败来自扩展，先尝试无卡启动或 `SAFE.FLAG` 安全旁路，确认原厂路径
   能否恢复；安全旁路只停用扩展，不卸载固件。
4. 原厂包恢复成功后，确认固件版本页、照片/视频取景和一张测试照片。
5. 只有恢复成功后，才分析测试卡中的 `*.CFG`、`SC*.REC`、媒体与日志。

## 每次测试必须保存的证据

```json
{{
  "date_time": null,
  "operator": null,
  "camera_model": "Nikon Z8",
  "stage": "base|combined",
  "installed_version_page": null,
  "package_sha256": null,
  "card": "A|B",
  "image_area_before_test": "FX|other",
  "battery_or_power": null,
  "safe_bypass_result": "not-tested|no-card|no-folder|SAFE.FLAG",
  "tests": [],
  "failures": [],
  "rollback_required": false,
  "rollback_result": null,
  "camera_verified": false
}}
```

任何截图、视频或设置文件都不得包含机身序列号、私钥或无关个人媒体。
"""


def evidence_template(report: dict[str, object]) -> dict[str, object]:
    artifacts = _require_mapping(report["artifacts"], "artifacts")
    return {
        "date_time": None,
        "operator": None,
        "camera_model": "Nikon Z8",
        "stage": None,
        "installed_version_page": None,
        "package_sha256": None,
        "expected_packages": {
            "base": artifacts["fenestra_base"]["sha256"],
            "combined": artifacts["combined"]["sha256"],
        },
        "card": None,
        "image_area_before_test": None,
        "battery_or_power": None,
        "safe_bypass_result": None,
        "tests": [],
        "failures": [],
        "rollback_required": False,
        "rollback_result": None,
        "camera_verified": False,
        "full_qemu": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(r"D:/NIK"))
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    report = inspect(root)
    if args.write:
        output = (args.output_dir or root / "work/z8-fenestra-r31").resolve()
        output.mkdir(parents=True, exist_ok=True)
        (output / "DEVICE-TEST-PLAN.md").write_text(
            render_plan(report), encoding="utf-8", newline="\n"
        )
        (output / "DEVICE-TEST-PREFLIGHT.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        (output / "DEVICE-TEST-EVIDENCE-TEMPLATE.json").write_text(
            json.dumps(evidence_template(report), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (PreflightError, OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(f"ERROR: {error}")
