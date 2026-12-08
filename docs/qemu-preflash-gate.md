# Nikon Z8 整机 QEMU 刷机前门禁

`tools/run_qemu_preflash_gate.py` 把本地更新包转换成仅用于仿真的 `MAIN`
负载，然后按固定顺序驱动 YCX81 的统一 QEMU Lab：

1. 原厂 C 3.11；
2. Fenestra r31 `04.16.p0`；
3. NikoZ8S `04.16.g1`；
4. NikoZ8S `04.16.a1`；
5. NikoZ8S 动态区域 AF `04.16.d1`。

原厂级使用空白虚拟卡。每个自定义级依次使用：

- 无 `FENESTRA/` 的空白卡；
- 只含 `FENESTRA/SAFE.FLAG` 的旁路卡；
- 带活动扩展配置的 `nofenestra` 卡。

每次会话要求真实固件启动到 LCD 实时取景、打开并关闭原厂菜单，并保持：

```text
z8_unk = 0
z9_unk = 0
panics = 0
```

`safeflag` 会话还要求 `safe_bypass=1`、`bypass_reason=2`；活动卡会话要求
`safe_bypass=0` 且 `enabled_mask` 非零。任一级或任一卡模式失败，门禁停止，
结果记为该级 `FAIL`，不会继续把后续包描述为已验证。

## 先检查本地输入

这一步可以在 Windows 上执行。它只读取用户本地的 Nikon 更新包和固定源项目，
核对包与 `MAIN` 哈希，并在本地生成仿真负载；不启动 QEMU、不访问相机或卡：

```powershell
powershell -NoProfile -File D:\NIK\NikoZ8S\tools\run_qemu_preflash_gate.ps1 `
  -Root D:\NIK `
  -RunRoot D:\NIK\work\z8-fenestra-r31\qemu-gate `
  -PrepareOnly
```

预期本地仿真 `MAIN`：

| Stage | Bytes | SHA-256 |
|---|---:|---|
| stock C 3.11 | 81,807,709 | `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853` |
| p0 | 81,807,709 | `34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609` |
| g1 | 81,856,413 | `f51fa43c4e01ead88e54b48c53f2c70a43d7164b4de3ebafe8bbcea0d675ebdf` |
| a1 | 81,856,413 | `ec213ffd44678e4f8125881f7def0eb81487bd29aa0dc009bb676998b658aa55` |
| d1 | 81,856,413 | `51aff338259a8b72a942f3db63d88f91471d653fddab810931ed87d68a80ecb6` |

这些 `MAIN` 不是 Nikon 更新包，也不能刷入相机。

## 完整运行

YCX81 QEMU Lab 只支持 Linux、WSL2 或 macOS。先按
[上游构建说明](https://github.com/YCX81/z8-qemu/blob/34f6977ecfac3ceb642caff4dc927b695c2854a5/docs/build.md)
编译固定提交的 `qemu-system-aarch64`，并将运行目录放在 Linux 原生文件系统，
不要放在 Windows 挂载目录。然后在该 Linux 环境执行：

```bash
python3 /mnt/d/NIK/NikoZ8S/tools/run_qemu_preflash_gate.py \
  --root /mnt/d/NIK \
  --run-root "$HOME/.local/share/niko-z8s/qemu-gate" \
  --qemu "$HOME/.local/share/nikon-z8-qemu/work/build/qemu-system-aarch64"
```

Windows 上也可以在 WSL2 已就绪后使用同一包装脚本，不传 `-PrepareOnly`：

```powershell
powershell -NoProfile -File D:\NIK\NikoZ8S\tools\run_qemu_preflash_gate.ps1 `
  -Root D:\NIK `
  -Distribution Ubuntu `
  -LinuxQemuBinary '/home/<user>/.local/share/nikon-z8-qemu/work/build/qemu-system-aarch64'
```

结果写入：

```text
<run-root>/result.json
<run-root>/sessions/<stage>-<mode>-<time>/
  result.json
  status-initial.json
  status-menu.json
  status-final.json
  initial.png
  menu.png
  lab-stdout.log
  lab-stderr.log
  session-001/stderr.log
```

可以通过 `--stages stock g1` 做较小回归，但必须从原厂阶段开始；若明确接受
缺少前序依赖，可加 `--skip-prerequisite-check`。`--skip-menu` 只保留启动
与安全旁路检查，不会提升为完整门禁。

## 证据边界

整机 QEMU 通过仍不能证明：

- Nikon 更新器接受该包；
- 真实 Boot ROM、flash 写入或断电恢复路径安全；
- 物理传感器、ISP、Wave5 编码器和镜头行为一致；
- 同帧 Gyro-to-H.265 像素效果、AF 对焦或真实连拍时序；
- `SAFE.FLAG` 能撤销已经合入镜像的补丁。

因此成功结果只提升到
`WHOLE_GUEST_QEMU_PASS_PHYSICAL_CAMERA_UNPROVEN`。`camera_verified` 保持
`false`，`device_write_performed` 保持 `false`。
