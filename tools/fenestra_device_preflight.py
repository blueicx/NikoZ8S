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
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


FENESTRA_COMMIT = "a2bd99b4fb63e370a127e4b5fc690d20d4239420"
QEMU_COMMIT = "34f6977ecfac3ceb642caff4dc927b695c2854a5"
AF_COMMIT = "b1abf5553aa2d175ad3d76609f8cd19e3aa5c63b"
COMBINED_IDENTITY = "04.16.g1"
AF_IDENTITY = "04.16.a1"
DYNAMIC_IDENTITY = "04.16.d1"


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
    ArtifactSpec(
        "combined_af",
        "work/z8-fenestra-r31/output-niko-r31-af-cardwav-gyro-final-wrapper/Z_8_0416.bin",
        "Fenestra r31 with relocated AF, card-WAV and Gyro",
        99_099_821,
        "8594d09c710f33df956c1af7ca205c6d2dfa996c6f754e4b83b22c25aa33a3df",
    ),
    ArtifactSpec(
        "dynamic_af",
        "work/z8-fenestra-r31/"
        "output-niko-r31-dynaf-cardwav-gyro/Z_8_0416.bin",
        "Pure EL1 dynamic-area AF S/M/L candidate",
        99_099_821,
        "81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029",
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
    af_dir = (
        root
        / "work/z8-fenestra-r31/output-niko-r31-af-cardwav-gyro-final-wrapper"
    )
    dynamic_dir = (
        root / "work/z8-fenestra-r31/output-niko-r31-dynaf-cardwav-gyro"
    )
    base_dir = root / "work/z8-fenestra-r31/from-stock"

    base_manifest = load_json(base_dir / "manifest.json")
    combined_manifest = load_json(combined_dir / "manifest.json")
    verification = load_json(combined_dir / "verification.json")
    integration = load_json(combined_dir / "ycx81-integration.json")
    af_manifest = load_json(af_dir / "manifest.json")
    af_verification = load_json(af_dir / "verification.json")
    af_integration = load_json(af_dir / "ycx81-af-integration.json")
    dynamic_manifest = load_json(dynamic_dir / "manifest.json")
    dynamic_verification = load_json(dynamic_dir / "verification.json")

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
    if af_manifest.get("identity") != AF_IDENTITY:
        raise PreflightError(f"AF manifest identity is not {AF_IDENTITY}")
    if af_manifest.get("output_sha256") != ARTIFACTS[4].expected_sha256:
        raise PreflightError("AF manifest does not match the candidate package")
    if af_verification.get("status") != "STATIC_AND_PACKAGE_CHECKS_PASS":
        raise PreflightError("AF candidate verification did not pass")
    if af_integration.get("card_wav_validation", {}).get("arm_tests") != 27:
        raise PreflightError("AF card-WAV ARM integration receipt is missing")
    if af_integration.get("card_wav_validation", {}).get("staged_tests") != 13:
        raise PreflightError("AF card-WAV staged regression receipt is missing")
    if dynamic_manifest.get("identity") != DYNAMIC_IDENTITY:
        raise PreflightError("Dynamic AF manifest identity is not 04.16.d1")
    dynamic_spec = next(spec for spec in ARTIFACTS if spec.key == "dynamic_af")
    if dynamic_manifest.get("output_sha256") != dynamic_spec.expected_sha256:
        raise PreflightError("Dynamic AF manifest does not match the candidate")
    if dynamic_verification.get("status") != "STATIC_AND_PACKAGE_CHECKS_PASS":
        raise PreflightError("Dynamic AF package verification did not pass")
    if dynamic_verification.get("dynamic_area_camera_effect_proven") is not False:
        raise PreflightError("Dynamic AF verification overstates camera evidence")

    fenestra_repo = root / "external/fenestra-z8"
    qemu_repo = root / "external/YCX81-z8-qemu"
    af_repo = root / "external/z8-single-point-subject-detection"
    fenestra_head = git_value(fenestra_repo, "rev-parse", "HEAD")
    qemu_head = git_value(qemu_repo, "rev-parse", "HEAD")
    af_head = git_value(af_repo, "rev-parse", "HEAD")
    fenestra_dirty = bool(git_value(fenestra_repo, "status", "--porcelain"))
    qemu_dirty = bool(git_value(qemu_repo, "status", "--porcelain"))
    af_dirty = bool(git_value(af_repo, "status", "--porcelain"))
    if fenestra_head != FENESTRA_COMMIT or fenestra_dirty:
        raise PreflightError("Fenestra source is not the clean reviewed commit")
    if qemu_head != QEMU_COMMIT or qemu_dirty:
        raise PreflightError("YCX81/z8-qemu source is not the clean reviewed commit")
    if af_head != AF_COMMIT or af_dirty:
        raise PreflightError("single-point AF source is not the clean reviewed commit")
    qemu_binary = shutil.which("qemu-system-aarch64")

    return {
        "status": "OFFLINE_DEVICE_TEST_PLAN_READY",
        "classification": "OFFLINE_PREFLIGHT_PASS_DEVICE_SAFETY_UNPROVEN",
        "root": str(root),
        "identity": COMBINED_IDENTITY,
        "af_identity": AF_IDENTITY,
        "dynamic_af_identity": DYNAMIC_IDENTITY,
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
            "South-Bridge/z8-single-point-subject-detection": {
                "head": af_head,
                "dirty": af_dirty,
                "role": "relocated camera-side single-point AF recipe",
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
        "af_verification": {
            "status": af_verification["status"],
            "candidate_package_sha256": af_verification["candidate_package_sha256"],
            "card_wav_arm_tests": af_integration["card_wav_validation"]["arm_tests"],
            "card_wav_staged_tests": af_integration["card_wav_validation"]["staged_tests"],
            "camera_verified": False,
            "full_qemu": False,
        },
        "dynamic_af_verification": {
            "status": dynamic_verification["status"],
            "candidate_package_sha256": dynamic_verification[
                "candidate_package_sha256"
            ],
            "candidate_main_sha256": dynamic_verification[
                "candidate_main_sha256"
            ],
            "hook_site": dynamic_verification["hook_site"],
            "hook_cave": dynamic_verification["hook_cave"],
            "camera_verified": False,
            "full_qemu": False,
            "dynamic_area_camera_effect_proven": False,
        },
        "pre_device_qualification": {
            "package_identity_and_integrity": "PASS",
            "bounded_instruction_and_io_tests": "PASS",
            "whole_guest_qemu": "NOT_RUN",
            "qemu_system_aarch64_found": bool(qemu_binary),
            "firmware_updater_acceptance": "NOT_TESTED",
            "physical_boot": "NOT_TESTED",
            "physical_feature_acceptance": "NOT_TESTED",
            "recovery_after_boot_loop_proven": False,
            "qualification_level": "STATIC_AND_PACKAGE_ONLY",
            "risk_acceptance_required": True,
        },
        "recovery_capabilities": {
            "stock_update_if_firmware_menu_reachable": True,
            "safe_flag_bypasses_card_configured_extensions": True,
            "safe_flag_reverts_patched_firmware": False,
            "confirmed_usb_recovery_after_application_boot_failure": False,
            "confirmed_button_recovery_after_application_boot_failure": False,
            "nikon_service_required_if_updater_unreachable": True,
        },
        "device_write_recommended": False,
        "device_write_blockers": [
            "whole-guest QEMU has not been run",
            "Nikon updater acceptance has not been tested",
            "physical boot has not been tested",
            "recovery after application boot failure is not proven",
        ],
        "device_write_authorized": False,
        "device_write_performed": False,
        "physical_camera_access_performed": False,
        "ready_for_user_device_authorization": True,
    }


def render_plan(report: dict[str, object]) -> str:
    artifacts = _require_mapping(report["artifacts"], "artifacts")
    qualification = _require_mapping(
        report["pre_device_qualification"], "pre_device_qualification"
    )
    recovery = _require_mapping(
        report["recovery_capabilities"], "recovery_capabilities"
    )
    stock311 = _require_mapping(artifacts["stock_c311"], "stock_c311")
    stock312 = _require_mapping(artifacts["stock_c312"], "stock_c312")
    base = _require_mapping(artifacts["fenestra_base"], "fenestra_base")
    combined = _require_mapping(artifacts["combined"], "combined")
    combined_af = _require_mapping(artifacts["combined_af"], "combined_af")
    dynamic_af = _require_mapping(artifacts["dynamic_af"], "dynamic_af")
    return f"""# Nikon Z8 Fenestra r31、04.16.g1、04.16.a1、04.16.d1 上机前测试、首次安全启动与恢复方案

状态：离线预检通过；尚未连接、写入或刷入任何相机。此文件不是设备写入授权。

离线检查、包校验和指令级仿真只能证明候选文件按照当前模型正确组装。它们
不能证明 Nikon 更新器会接受该文件、应用初始化不会崩溃，或真实硬件功能安全。
当前资格等级：`{qualification['qualification_level']}`。

## 固定产物

| 用途 | 文件 | 大小 | SHA-256 |
|---|---|---:|---|
| 原厂 C 3.11 恢复输入 | `{stock311['path']}` | {stock311['bytes']} | `{stock311['sha256']}` |
| 原厂 C 3.12 恢复输入 | `{stock312['path']}` | {stock312['bytes']} | `{stock312['sha256']}` |
| 第一阶段底座 `04.16.p0` | `{base['path']}` | {base['bytes']} | `{base['sha256']}` |
| 第二阶段 g1 回归 `{COMBINED_IDENTITY}` | `{combined['path']}` | {combined['bytes']} | `{combined['sha256']}` |
| 第三阶段 a1 最终 `04.16.a1` | `{combined_af['path']}` | {combined_af['bytes']} | `{combined_af['sha256']}` |
| 第四阶段 d1 动态区域 AF | `{dynamic_af['path']}` | {dynamic_af['bytes']} | `{dynamic_af['sha256']}` |

组合包的静态/包级验证状态为 `STATIC_AND_PACKAGE_CHECKS_PASS`，但
`camera_verified=false`、`full_qemu=false`，同帧 H.265 传递仍未证明。

## 上机前测试资格

| 检查层 | 当前结果 | 能证明 | 不能证明 |
|---|---|---|---|
| 固件身份、包结构、CRC、回读 | `{qualification['package_identity_and_integrity']}` | 输入、封装、模块边界和声明补丁一致 | 相机接受更新或能启动 |
| 静态 AArch64、Unicorn、ARM/I/O 集成 | `{qualification['bounded_instruction_and_io_tests']}` | 已覆盖的指令、分支、字段和 I/O 路径按模型工作 | 真实调度、真实存储卡、真实编码器 |
| 整机 QEMU 启动与菜单 | `{qualification['whole_guest_qemu']}` | 若运行并通过，可增加应用层启动、菜单和持久化证据 | Boot ROM、刷写器、真实传感器和电源故障 |
| Nikon 更新器接收 | `{qualification['firmware_updater_acceptance']}` | 只有实机更新器能给出此证据 | — |
| 实体启动与功能 | `{qualification['physical_boot']}` | 只有实体 Z8 能给出此证据 | — |

当前主机发现 `qemu-system-aarch64`：
`{str(qualification['qemu_system_aarch64_found']).lower()}`。上游 QEMU
明确要求 Linux、WSL2 或 macOS，原生 Windows 不受支持。整机 QEMU 尚未运行，
不得把 `full_qemu=false` 提升为通过。

## 首选：上机前整机 QEMU 门

在可用的 Linux、WSL2 或 macOS 环境中，按同一锁定提交构建 QEMU 后，依次：

1. 启动原厂 C 3.11 MAIN，作为基线；
2. 启动未叠加的 Fenestra `04.16.p0`；
3. 启动 `04.16.g1`；
4. 最后启动 `04.16.a1`；
5. 每一级保存新输出目录、日志、截图和 QEMU 快照；
6. 检查版本页、菜单、安全旁路、照片/视频入口、卡状态和异常 MMIO；
7. 任一级出现 panic、未知寄存器、启动循环或菜单损坏即停止。

仓库已将该顺序做成可重复门禁：
`NikoZ8S/tools/run_qemu_preflash_gate.py`。Windows 可先执行
`--prepare-only` 提取并核对仅用于仿真的 `MAIN`；完整运行需要在已经按固定
提交 `{QEMU_COMMIT}` 构建好 QEMU 的 Linux、WSL2 或 macOS 环境中执行。
每个自定义级同时检查空白卡、`SAFE.FLAG` 和活动扩展卡，并要求
`z8_unk=0`、`z9_unk=0`、`panics=0`。说明见
`NikoZ8S/docs/qemu-preflash-gate.md`。

QEMU 通过仍然不会消除实机刷写风险。若无法运行这一门，只能选择明确接受
`STATIC_AND_PACKAGE_ONLY` 的剩余风险。

## 不可跳过的准备

1. 记录当前机身版本、镜头、电池、照片/视频设置和两张卡状态；备份全部
   素材，并通过机内菜单导出设置。
2. 在现有正常机身上用相机格式化测试卡；刷机前测试卡根目录只放当前唯一的
   `Z_8_####.bin`。不要放第二个固件文件，初装卡不要放 `FENESTRA/`。
3. 另备两张只用于恢复的卡：一张放官方 C 3.11，一张放官方 C 3.12；每张卡
   只保留一个根目录固件文件，测试期间不混用。
4. 第一次上机使用无电子触点镜头或官方兼容机身盖；至少移除第三方镜头和
   第三方转接环。使用满电、状态良好的原厂 EN-EL15 系列电池或 Z8 兼容
   AC 适配器，升级中不得断线、断电、拔卡或按键操作。
5. Nikon 官方说明 Z8 不能通过普通 USB 连接执行固件升级。不要把 USB 工具
   当作应用层无法启动后的恢复后路。
6. 将 **照片拍摄菜单 → 图像区域** 设为 **FX**。官方恢复流程要求在刷回
   原厂包前恢复 FX；自定义裁切比例不能在恢复阶段继续生效。
7. 刷机前临时恢复一个可控的原厂设置状态。只有在整机稳定后再恢复个人设置。
8. 本阶段不要在卡上放猫叫或其他音色候选。先用原厂 A–E 快门声完成底座和
   组合包启动验收，再测试中性 WAV 格式探针。

## `SAFE.FLAG` 的真实边界

`SAFE.FLAG` 位于卡根目录或 `FENESTRA/` 时，可让依赖卡上配置的扩展进入
安全旁路。它不是卸载固件：已经合入 AArch64 镜像的 AF、Gyro、文本桥和
其他无条件补丁仍然存在。因此：

- `SAFE.FLAG` 可以用于排除“卡配置/插件触发”的问题；
- 它不能证明或修复固件应用初始化崩溃；
- 它不能替代原厂固件恢复；
- 若固件尚未启动到读取卡片的阶段，`SAFE.FLAG` 不会被读取。

## 第零阶段：确认官方 C 3.11 基线

若相机当前不是官方 C 3.11，先用 `{stock311['path']}` 的未修改官方包执行
一次标准更新，确认相机重启、版本页和照片/视频取景正常。若相机拒绝官方
C 3.11、无法启动或不稳定，立即停止，不进入任何自定义固件阶段。

这一步验证该机身接受目标版本和已准备的官方恢复路径。它不验证自定义包，
但可以排除“更新介质或版本切换本身”这一独立风险。

## 第一阶段：只验证 YCX81 r31 底座

目标是把上游 Fenestra `04.16.p0` 与 NikoZ8S 的卡内 WAV、Gyro 分开。

1. 将 `{base['path']}` 改名为相机要求的根目录升级文件名，放入测试卡根目录。
2. **初装卡不要建立 `FENESTRA/`，也不要放入 `SAFE.FLAG`。** 这样第一次
   启动优先验证镜像本身，减少卡配置触发故障的变量。
3. 只插主卡槽中的测试卡，副卡槽留空；按官方步骤进入
   **设定菜单 → 固件版本 → 更新**。
4. 升级完成后按屏幕提示关机；确认写卡灯熄灭后再用读卡器删除根目录升级
   `.bin`。
5. 无 `FENESTRA/` 安全启动一次，确认版本页、照片取景和视频取景正常；
   再冷启动一次确认可重复。
6. 基础启动通过后，才在测试卡建立空 `FENESTRA/`，再次冷启动，确认
   `Z8 扩展设置`、照片取景、视频取景和设置持久化正常。
7. 让原厂 A–E 快门声各触发一次；关闭 Gyro 场景仍使用原厂录像路径。
8. 分别执行最小功能冒烟：
   - 单张 JPEG 与 NEF；
   - H.265 4K 30p 10 秒；
   - S&Q 一档慢动作、一档快动作；
   - 竖屏录像 OSD 与直方图；
   - Live Photo 配对保存与回放；
   - C64 槽位保存、重启恢复；
   - 3D LUT 关闭/开启取景预览，记录帧率变化。
9. 拔卡启动、移除 `FENESTRA/` 启动、放置 `SAFE.FLAG` 启动，确认三种方式
   都进入安全旁路。随后恢复测试卡上的 `FENESTRA/`。

底座任一项失败即停止，不进入第二阶段。

## 第二阶段：验证 g1 `{COMBINED_IDENTITY}`

1. 删除测试卡上的底座升级文件，并先把 `FENESTRA/` 移出卡根目录。
2. 将 `{combined['path']}` 放入测试卡根目录并按原厂步骤更新。
3. 完成后删除升级 `.bin`。先在无 `FENESTRA/` 状态安全启动，确认固件版本
   仍显示 `C 4.16`；内部候选身份由报告约束为 `{COMBINED_IDENTITY}`。
4. 基础启动通过后才恢复 `FENESTRA/`，再重复第一阶段的冷启动、A–E
   快门声、照片、H.265 和 S&Q 冒烟。
5. 卡内 WAV：
   - 建立 `CUSTOM_SOUND/`；
   - 先放一个已校验的 48 kHz、双声道、16-bit PCM 测试 WAV，时长不超过 1.5 秒；
   - 确认菜单出现自定义文件，外层类型显示 `CUS`；
   - 验证单拍、CL 低速连拍、CH 高速连拍和停止后恢复原厂 A–E；
   - 猫叫或其他自定义音色候选不在本次测试范围内。
6. Gyro A/B：
   - 使用底座阶段和组合包阶段的同一 FX 16:9 H.265 4K 30p 设置；
   - 固定焦距、曝光、白平衡和运动轨迹；
   - 每个阶段分别录 e-VR 关、e-VR 开；
   - 逐帧检查边缘、中心目标、AF 框、丢帧、停止和发热。
7. 最后做 24p、60p、120p、长焦和一个 N-RAW 场景；只有 4K 30p 对照通过后
   才扩大范围。

## 第三阶段：验证 a1 `04.16.a1`

1. 删除测试卡上的 g1 升级文件，将 `FENESTRA/` 和 `CUSTOM_SOUND/` 移出卡根目录，
   再将 `{combined_af['path']}` 放入根目录更新。
2. 更新后删除升级 `.bin`。先在无 `FENESTRA/` 状态安全启动，确认版本仍显示
   `C 4.16`，内部候选身份为 `04.16.a1`。
3. 基础启动通过后才恢复 `FENESTRA/` 与 `CUSTOM_SOUND/`，再次冷启动。
4. 重复 A–E 快门声、照片、H.265 和 S&Q 冒烟。
5. 进入照片拍摄菜单 **A「对焦」→「a 活动拍摄对象侦测选项」**，确认单点
   模式可勾选、勾选后立即刷新、重启后保留。
6. 切到单点 AF，确认原生 AF 小框与拍摄对象识别框同时存在；移出主体后
   识别框应消失，AF 小框保留。
7. 回归 Fenestra 功能：Live Photo、3D LUT、C64、竖屏录像、S&Q 和
   USB PTP；任何菜单文字错乱、卡内 WAV 标签丢失或 Q3 视频相关异常都停止。
8. 对比 g1 与 a1 的同场景 H.265 录像，确认 AF/Q3 合并没有引入停止、
   绿帧、冻结、裁切或明显帧率回归。

## 第四阶段：验证 d1 `04.16.d1`

1. 删除 a1 升级文件，将 `FENESTRA/` 和 `CUSTOM_SOUND/` 移出卡根目录，再将
   `{dynamic_af['path']}` 放入根目录更新。
2. 更新后删除升级 `.bin`。先在无 `FENESTRA/` 状态安全启动两次，确认照片与
   视频取景正常。
3. 恢复 `FENESTRA/` 和中性 WAV 探针，重复单点 AF、C1、照片、H.265 和 S&Q
   回归。
4. 分别选择动态区域 AF S、M、L，让人员主体进入和离开画面：
   - 原生动态 AF 框和辅助点必须保留；
   - 识别框必须随主体出现和消失；
   - 单点 AF 双框、C1 原生识别框必须继续正常；
   - S/M 使用眼部级框，L 若显示面部级框则记录为上游未解决问题，不擅自判定
     失败。
5. 执行 AF-ON 按下/释放、半按快门、单拍和连拍，确认无卡死、红框、对焦漂移
   或辅助点消失。
6. 切换照片/视频、菜单、回放和待机唤醒，确认动态 AF 补丁没有影响原生 AF
   与 Fenestra/Q3 路径。
7. d1 只新增六个模式门和 `0x40380470` 显示追加钩子；若基础启动、单点 AF 或
   原生动态框任一回归，立即回退到已通过的 a1 阶段。

## 必须立即停止的条件

- 升级器拒绝包、版本身份异常、反复启动、黑屏、卡死、异响或异常发热；
- `FENESTRA/` 无法挂载、设置持续损坏、`SAFE.FLAG` 无法强制旁路；
- JPEG/NEF 损坏、录像中断、文件不可解码、绿帧、冻结区域、异常裁切；
- AF 框与画面错位、Gyro 方向反了、画面边缘撕裂或画面明显漂移；
- Live Photo 配对损坏、`PAIRQ.BIN` 无法恢复、C64 槽位丢失；
- 自定义 WAV 导致快门延迟、连拍停住或原厂 A–E 无法恢复。

出现上述情况时先断电，再拔测试卡。不要在同一状态下连续重试。只有在相机
仍能启动并读取卡时，才尝试无 `FENESTRA/`、无卡或 `SAFE.FLAG` 安全旁路。
若菜单仍可进入，恢复图像区域 FX 后使用已验证的原厂恢复包；若不能稳定
启动，保留固件、卡内容和日志现场，停止后续操作。

## 恢复能力分级

### A. 相机仍能进入固件版本/更新菜单

这是最强的软件恢复场景。关机、取出测试卡并保留现场；在单独格式化过的恢复
卡根目录只放官方 C 3.12 或官方 C 3.11，插入主卡槽，使用满电原厂电池，
通过官方更新菜单恢复。原厂包成功后确认版本页、取景和一张测试照片。

### B. 相机能启动，但功能异常、黑屏页或配置循环

1. 关机并等待写卡结束；
2. 使用无卡、空卡或带 `SAFE.FLAG` 的卡尝试进入原厂路径；
3. 对已知的裁切配置循环，可记录后尝试切到视频模式进入菜单，将图像区域
   或相关自定义设置恢复为 FX/默认值；
4. 若菜单稳定，通过官方更新菜单恢复原厂固件；
5. 任一操作后仍不稳定就停止，不连续重刷。

### C. 相机无法进入菜单或更新器

当前没有经过独立验证的 Z8 用户侧 USB、按键组合或服务模式恢复路径。应用层
无法启动时，USB 工具也没有已运行固件可供调用。停止反复上电，保留卡、固件
哈希和故障视频，联系 Nikon 授权服务。公开事故记录显示可能需要主板级维修。

### D. 项目专属旁路

- `{str(recovery['safe_flag_bypasses_card_configured_extensions']).lower()}`：
  `SAFE.FLAG` 可旁路依赖卡配置的扩展；
- `{str(recovery['safe_flag_reverts_patched_firmware']).lower()}`：它不是
  固件回滚；
- `{str(recovery['confirmed_usb_recovery_after_application_boot_failure']).lower()}`：
  尚无已确认的应用层启动失败 USB 恢复；
- `{str(recovery['confirmed_button_recovery_after_application_boot_failure']).lower()}`：
  尚无已确认的按键组合恢复；
- `{str(recovery['nikon_service_required_if_updater_unreachable']).lower()}`：
  若应用层和更新器都不可达，需要 Nikon 服务。

## 每次测试必须保存的证据

```json
{{
  "date_time": null,
  "operator": null,
  "camera_model": "Nikon Z8",
  "stage": "base|g1|a1",
  "installed_version_page": null,
  "package_sha256": null,
  "card": "A|B",
  "image_area_before_test": "FX|other",
  "battery_or_power": null,
  "first_boot_without_fenestra": false,
  "boot_to_menu": false,
  "firmware_update_menu_reachable": false,
  "safe_bypass_result": "not-tested|no-card|no-folder|SAFE.FLAG",
  "risk_acceptance": {{
    "accepted_by_user": false,
    "whole_guest_qemu_waived": false,
    "reason": null,
    "recorded_at": null
  }},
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
            "g1": artifacts["combined"]["sha256"],
            "a1": artifacts["combined_af"]["sha256"],
            "d1": artifacts["dynamic_af"]["sha256"],
        },
        "card": None,
        "image_area_before_test": None,
        "battery_or_power": None,
        "first_boot_without_fenestra": False,
        "boot_to_menu": False,
        "firmware_update_menu_reachable": False,
        "safe_bypass_result": None,
        "risk_acceptance": {
            "accepted_by_user": False,
            "whole_guest_qemu_waived": False,
            "reason": None,
            "recorded_at": None,
        },
        "tests": [],
        "failures": [],
        "rollback_required": False,
        "rollback_result": None,
        "camera_verified": False,
        "full_qemu": False,
        "qualification_level": "STATIC_AND_PACKAGE_ONLY",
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
