# NikoZ8S

NikoZ8S 是一个面向 Nikon Z8 的个人、离线、可复现固件研究项目。项目同时维护
官方 C 3.12 的 Gyro-only 线，以及基于 C 3.11 的 Fenestra / 单点 AF /
动态区域 AF S/M/L / 卡内 WAV / Gyro 综合线。猫叫音色的选择与嵌入已按用户
要求暂停。

> Nikon、Z8 及相关商标归其权利人所有。本项目与 Nikon 无隶属、赞助或背书关系。
> 仓库不提供 Nikon 固件、解码后的完整组件、修改后固件或刷机工具。

## 当前范围

- 声音研究以官方 Z8 C 3.12 为基线；Gyro 同时维护两条线：官方 C 3.12
  上的独立 Gyro-only 实验包，以及官方 C 3.11 / 04.52 打包链上的组合候选。
  两条线的地址、包结构和验收证据不得混用。
- 静态分析声音请求、消息分派、PCM 描述符和播放状态机。
- 卡内 WAV 仍作为独立技术层维护，使用中性测试音验证格式、导入、缓存和
  播放链；猫叫内容不进入当前范围。
- 选择器已经生成 600 字节的候选 AArch64 实现，使用固件已有的绝对播放
  截止时间控制连拍节奏；固件输入、资源表和 15 个精确补丁窗口记录在
  [选择器接口](docs/selector-interface.md) 与
  [C 3.12 静态清单](reports/c0312-layout.json)。
- RAW 预拍复用并跟踪
  [`XinmiaoZhao/NikonFirmwarePatch`](https://github.com/XinmiaoZhao/NikonFirmwarePatch)，
  不在本项目重复实现。
- Gyro e-VR 研究以 WonderLantern Z30 的公开设计为参考。C 3.12 已有独立、
  保留原厂包身份的 Gyro-only 离线候选；C 3.11 / 04.52 打包链另有带上游功能
  的组合候选。两者都只增强原厂 Gyro 仿射矩阵，与完整的 Z30 ICM-42605
  纯陀螺前端仍有明确差距，详见
  [Gyro e-VR 研究边界](docs/gyro-evr.md)。
- YCX81 的 Fenestra r31 已作为独立的相机端上游组件接入本地离线构建流程；
  Gyro、卡内 WAV 与重定位单点 AF 已完成组合，详见
  [Fenestra r31 组合说明](docs/fenestra-r31.md)。
- 本地工具已升级为 `4.52V6`（目录仍沿用原始 `Z8_4.52V3功能打包工具`），
  并提供 YCX81 r31 的 g1、a1、d1 三条路线。这些路线固定打包 Fenestra
  全部相机端功能、四组 NFP、卡内 WAV 与 Gyro；QEMU 的设备模型、Wave5
  模型、虚拟卡和实验测试驱动仍留在电脑侧，不写进固件。
- C 3.12 Gyro-only、C 3.11 经典最大组合和 C 3.11 Fenestra 组合的基线、
  功能、哈希与适用场景见 [交付矩阵](docs/delivery-matrix.md)。
- 真机刷写、写卡和硬件调试均需单独授权与单独验收。

## 证据边界

当前仓库只描述静态固件断言和外部模型参考。以下结论彼此独立，不能互相替代：

1. 脚本能在指定组件上断言固定指令、表项和数据结构。
2. QEMU 或独立功能模型能够演示某个协议行为。
3. 修改后的固件能够被升级器接受并正常启动。
4. 功能在真实 Z8 上符合预期，且没有数据损失或硬件副作用。

在得到真实设备证据前，任何功能都只能标记为“候选”或“静态验证”。

## 安全边界

- 不上传或再分发 Nikon 官方固件、完整固件组件和提取出的专有数据。
- 不提交相机序列号、卡片内容、私钥、访问令牌或其他敏感信息。
- 不把组件 CRC、整包校验或模拟器启动成功描述为真机验收。
- 修改固件可能造成无法启动、数据丢失或永久损坏；所有上机步骤都必须使用
  用户自己的设备、备份和恢复条件单独评估。

## 贡献者与上游致谢

维护者：

- [@blueicx](https://github.com/blueicx) — NikoZ8S 维护者与 Nikon Z8 测试设备所有者。

本项目的思路建立在以下公开研究之上。他们是各自项目的作者或上游贡献者，
并不因此成为 NikoZ8S 当前仓库代码的共同作者，也不表示其为本项目背书：

- [@XinmiaoZhao](https://github.com/XinmiaoZhao) —
  [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)，
  RAW 预拍兼容目标与固件补丁流程参考。
- [@RdWing](https://github.com/RdWing) —
  [z8-qemu](https://github.com/RdWing/z8-qemu)，Z8 设备模型、音频传输模型与
  离线验证参考。
- [@WonderLantern](https://github.com/WonderLantern) —
  [z9-qemu](https://github.com/WonderLantern/z9-qemu) 与
  [z7-qemu](https://github.com/WonderLantern/z7-qemu)，相机模型、模拟器及协议研究。
- [@YCX81](https://github.com/YCX81) —
  [Fenestra for Z8](https://github.com/YCX81/fenestra-z8) 与
  [z8-qemu 分支](https://github.com/YCX81/z8-qemu)，Fenestra 相机端适配、
  原生 S&Q、实况照片与整机仿真验证。
- [@South-Bridge](https://github.com/South-Bridge) —
  Z8 单点 AF 拍摄对象侦测和卡内 WAV 快门声移植。
- [@simeonpilgrim](https://github.com/simeonpilgrim) —
  [nikon-firmware-tools](https://github.com/simeonpilgrim/nikon-firmware-tools)，
  固件包格式研究参考。

其他技术与算法参考包括 LibRaw LLC、Dave Coffin、Capstone、Clang/LLVM 和 QEMU
项目。各组件的版本、许可证与具体引用范围见 [CONTRIBUTORS.md](CONTRIBUTORS.md)。

## 状态

- 声音固件基线：Nikon Z8 C 3.12
- Gyro-only 固件基线：Nikon Z8 C 3.12
- Gyro / 04.52 组合固件基线：Nikon Z8 C 3.11
- 主组件 SHA-256：
  `0a0a0afda5d11049bbbbab698c8db88223fda6ecf2d1231c68aa8f8f93b0a09a`
- 当前阶段：离线静态研究与候选补丁生成；选择器、时长入口和资源表窗口已
  通过 Capstone/主机模型测试，并已对照实际 C 3.12 主组件审核；首轮合成
  音色经用户试听判定不像猫叫，已保留为失败样本并从候选中移除；三套
  可溯源的真实猫叫试听候选和一条 1.91 秒自然长度参考已生成，并已整理成
  可连续播放、带频谱与哈希的本地审核包
- 最终喵声音色：按用户要求暂停，不再作为剩余任务
- RAW 预拍组合：上游公开配方仍针对 C 3.11，C 3.12 合并被
  `blocked_by_upstream_base_mismatch` 阻止
- Gyro e-VR（C 3.12）：独立 Gyro-only 候选已生成，完整包 SHA-256 为
  `3d10b09eb7c6fd7b86dc3d7d376febdad5b40c0b6f6ebedfa2630f8f3e415d64`；
  原厂包版本与五个模块目录保持不变，只有 EG 的声明补丁窗口发生变化
- Gyro e-VR（C 3.11）：三个独立增强矩阵候选以及一个包含四组上游功能、
  卡内 WAV 和单点 AF 的最大组合已生成并通过离线校验
- Fenestra r31 g1：`04.16.g1` 候选保留为无 AF 基线，包含 Fenestra 原生功能、
  四组 NFP、卡内 WAV 和重定位 Gyro；完整包 SHA-256 为
  `761c97a82f5ae8b0f008a584b95802cfbd58e3766961cf9ccf57dcf6d5777d71`
- Fenestra r31 a1：`04.16.a1` 已加入 v36-lite 单点 AF；core 移到
  `0x401da000`、arena 移到 `0x401dac00`，文本、system dispatch、
  UI wait/poll 和 NFP Q3 均完成 bridge；完整包 SHA-256 为
  `8594d09c710f33df956c1af7ca205c6d2dfa996c6f754e4b83b22c25aa33a3df`
- Fenestra r31 d1：`04.16.d1` 在 a1 上加入动态区域 AF S/M/L 的 D1–D6
  模式门和 `0x40380470` 原生显示追加钩子；钩子重定位到 `0x401dca20`，
  不采用尚未定论的 D7、种子注入和模块遥测写。完整包 SHA-256 为
  `81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029`
- YCX81 打包入口：图形工具中的 g1/a1/d1 路线会检查
  `fenestra-z8` 与 `z8-qemu` 固定提交，调用离线构建器、独立验证器，
  写入来源记录并生成包含 sidecar 的 ZIP；动态区域 AF d1 路线使用独立
  `build_dynamic_af_profile.py` / `verify_dynamic_af_profile.py`，
  从固定 a1 输入生成，随后验证并回读固定包哈希。
- Fenestra 实机预检：原厂 C3.11/C3.12、r31 底座、`04.16.g1` 与
  `04.16.a1`、`04.16.d1`、验证报告和上游提交均已核对；四阶段测试、独立恢复卡、
  `SAFE.FLAG` 安全旁路、停止条件与原厂恢复方案已生成。没有访问、刷写或
  写入实体相机
- Z8 项目兼并复查：已核对 NijiN、Fenestra 插件分支、Negative Auto、
  GoldJohnKing、Rust builder、Nikon-Pill 与 QEMU 项目。动态区域 AF S/M/L
  已从 v4 `.wlm` 语义移植为 Pure EL1 d1 候选。2026-12-08 再次复查时，
  YCX81 的两个新提交只改英文文档/截图，WonderLantern 的新提交则是 Z30
  专用卡上 Mod SDK，不能直接写入 Z8 包；其余项目没有可直接无冲突叠加的
  新相机功能，详见
  [项目兼并矩阵](docs/z8-project-survey-2026-12-07.md)
- 上机前资格与恢复边界：当前文件只达到 `STATIC_AND_PACKAGE_ONLY`，
  整机 QEMU 未运行；`SAFE.FLAG` 不能撤销已合入固件的 AF/Gyro 补丁。首次
  实机启动必须先以无 `FENESTRA/` 状态验证镜像，恢复仅在更新器可达时有
  明确路径，详见[上机前测试与恢复](docs/preflash-and-recovery.md)
- 整机 QEMU 刷机前门禁：`tools/run_qemu_preflash_gate.py` 会从固定包提取
  仅供仿真的 `MAIN`，按原厂 C 3.11 → `p0` → `g1` → `a1` → `d1` 运行空白卡、
  `SAFE.FLAG` 和活动扩展卡三组检查；任何未知 MMIO、panic、启动或菜单
  失败都会停止。五个仿真 `MAIN` 的包身份与哈希已预检通过，但当前 Windows
  环境没有可用 Linux/WSL2，所以整机运行仍为 `NOT_RUN`，`full_qemu=false`；
  详见 [QEMU 门禁](docs/qemu-preflash-gate.md) 与
  [输入预检报告](reports/c0311-qemu-preflight-inputs.json)
- Fenestra 单点 AF：`04.16.a1` 已实现静态/包级合并。当前执行
  `27/27` 卡内 WAV ARM 集成、`13/13` staged I/O、33 个 AF hook、
  三路文本、共享 continuation 和 Gyro Unicorn 校验；尚未完成整机
  QEMU 与实体相机验收
- Fenestra 动态区域 AF：`04.16.d1` 通过六门控、零计数 S/M/L 映射、
  非零计数 kind 7 追加、列表构建器参数、临时 `R+0x14` 恢复、包回读、
  CRC 和确定性重建。它仍只属于静态候选；真实动态框、辅助点共存、L 档
  框粒度、持久化和 AF 稳定性均未在相机上验收
- Gyro 共同限制：同帧 H.265 传递与真机效果尚未验收
- 本地 `4.52V6` 工具保留经典 04.52 路线的 Gyro 第 ⑦ 项，并新增
  YCX81 d1 第四路线；包含四组上游功能、卡内 WAV 和
  单点 AF 的最大组合已通过确定性离线校验
- 修改固件包：仓库内不提供；本地 C 3.12 Gyro-only 与 C 3.11 / 04.52
  组合离线候选已生成
- 真机刷写：未执行
- 真机功能验收：未完成

## 本地验证

测试和反汇编使用 `capstone==5.0.6`。在当前开发环境可先设置本地包路径：

```powershell
$env:PYTHONPATH='D:\NIK\tools\python'
python -m unittest discover -s .\tests -v
python .\tools\validate_c0312_layout.py `
  'D:\NIK\work\z8-c0312-raw-pre\evidence\decoded\eg2070_031200.bi' `
  --json .\reports\c0312-layout.json `
  --disasm .\reports\c0312-selector.disasm.txt
python .\tools\audit_combined_loader.py `
  'D:\NIK\work\z8-c0312-raw-pre\evidence\decoded\eg2070_031200.bi' `
  --upstream-profile 'D:\NIK\external\NikonFirmwarePatch\resources\precapture.json' `
  --json .\reports\c0312-combined-loader.json
python .\tools\build_ycx81_profile.py --root 'D:\NIK' --check-only
python .\tools\build_ycx81_af_profile.py --root 'D:\NIK' --check-only
python .\tools\build_dynamic_af_profile.py --root 'D:\NIK' `
  --output 'D:\NIK\work\z8-fenestra-r31\<fresh-output>\Z_8_0416.bin'
python .\tools\verify_dynamic_af_profile.py --root 'D:\NIK' `
  --candidate 'D:\NIK\work\z8-fenestra-r31\<fresh-output>\Z_8_0416.bin'
python .\tools\fenestra_device_preflight.py --root 'D:\NIK' --write
python .\tools\analyze_fenestra_af_overlap.py --root 'D:\NIK' `
  --json .\reports\c0311-fenestra-af-conflicts.json
python .\tools\stage_fenestra_device_test.py --root 'D:\NIK' `
  --output 'D:\NIK\work\z8-fenestra-r31\device-staging-a1-safe-final'
```

校验器只读取用户提供的解码组件。它验证固件身份、空洞字节、入口分支、
资源 getter、装载终点补丁和生成代码完整性，并审计与本地上游配方的共享
窗口兼容性；它不生成可刷固件。

## 许可

本仓库原创的研究文档和工具采用 **GPL-3.0-only**。Nikon 固件及其衍生数据不因
本仓库许可证而获得任何再许可；引用项目的代码、名称和材料继续适用其各自的
许可证与版权声明。外部快门声录音的来源、许可证、哈希和审核状态见
[音频来源记录](docs/audio-sources.md)。
