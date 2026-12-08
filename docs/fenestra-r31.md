# YCX81 Fenestra r31 与 NikoZ8S 组合

## 结论

[`YCX81/z8-qemu`](https://github.com/YCX81/z8-qemu) 本身是 C 3.11 整机仿真与验证平台，
不应直接打进相机固件。它配套的
[`YCX81/fenestra-z8`](https://github.com/YCX81/fenestra-z8) 才包含相机端补丁和
离线构建器。本项目已从后者提交
`a2bd99b4fb63e370a127e4b5fc690d20d4239420` 的
`V71.7-r31 live-filmsim-nofenestra` 生成一个组合候选。

`z8-qemu` 固定检查到提交
`34f6977ecfac3ceb642caff4dc927b695c2854a5`。它是
`04.16` 相机包的上游仿真与验证参考，不是固件运行组件。

当前本地产物：

- 文件：
  `D:/NIK/work/z8-fenestra-r31/output-niko-r31-gyro-cardwav-final/Z_8_0416.bin`
- 显示/内部身份：`C 4.16` / `04.16.g1`
- 大小：99,099,821 字节
- SHA-256：
  `761c97a82f5ae8b0f008a584b95802cfbd58e3766961cf9ccf57dcf6d5777d71`
- EG SHA-256：
  `78509beeb7c0bc27b45a131b2cc32209852b8f49abb49233e655e183fca98314`
- Build ID：`0x6b10f7ba`

包含重定位单点 AF 的当前候选：

- 文件：
  `D:/NIK/work/z8-fenestra-r31/output-niko-r31-af-cardwav-gyro-final-wrapper/Z_8_0416.bin`
- 显示/内部身份：`C 4.16` / `04.16.a1`
- 大小：99,099,821 字节
- SHA-256：
  `8594d09c710f33df956c1af7ca205c6d2dfa996c6f754e4b83b22c25aa33a3df`
- 完整 sidecar ZIP SHA-256：
  `5f682a8f71a956dffb74a8f7126687a296f7a24468c3a047cec29e6cfb4f644c`

包含动态区域 AF S/M/L 的当前候选：

- 文件：
  `D:/NIK/work/z8-fenestra-r31/output-niko-r31-dynaf-cardwav-gyro/Z_8_0416.bin`
- 显示/内部身份：`C 4.16` / `04.16.d1`
- 大小：99,099,821 字节
- SHA-256：
  `81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029`
- MAIN SHA-256：
  `51aff338259a8b72a942f3db63d88f91471d653fddab810931ed87d68a80ecb6`

仓库内保存 g1、a1 和 d1 的脱敏校验报告，例如
[`c0311-fenestra-r31-gyro-cardwav.json`](../reports/c0311-fenestra-r31-gyro-cardwav.json)、
[`c0311-fenestra-r31-af-cardwav-gyro.json`](../reports/c0311-fenestra-r31-af-cardwav-gyro.json)
和
[`c0311-fenestra-r31-dynaf.json`](../reports/c0311-fenestra-r31-dynaf.json)，
不保存 Nikon 原厂固件、修改后的完整固件或 Fenestra 的预编译私有产物。

## 组合内容

Fenestra r31 底座包含：

- 上游 NikonFirmwarePatch v0.5.1 四组功能的重定位版本；
- Live Photo、FilmSim、三档 HDF 与 Zf 动态胶片颗粒；
- 照片菜单 3D LUT 和实时取景 LUT 预览；
- C64 自定义优化校准槽；
- 持久化竖屏录像；
- H.265、H.264、ProRes、N-RAW 双管线原生 S&Q；
- 只读 USB PTP 诊断；
- 简、繁、英、日四语菜单。

NikoZ8S 在这份底座上增加：

- 卡内 `CUSTOM_SOUND/*.wav` 快门声；
- 原厂 Gyro 仿射矩阵 `1.125` 倍增强；
- 将卡内 WAV 的标签钩子链接到 Fenestra 文本解析器
  `0x401ec470`，非 WAV 标签继续交给 Fenestra；
- 将 Gyro 钩子从被 Fenestra 占用的 `0x409b0000` 移到
  `0x409d9000`，位于 Fenestra 已声明的两个代码区之间。

## 打包工具入口

本地 `Z8_4.52V3功能打包工具/build_tool.pyw`（界面版本 `4.52V6`）已提供
四条明确分开的路线：

1. 经典 `04.52` 路线：四组 NFP、单点 AF、卡内 WAV 与 Gyro 可按现有规则组合；
2. YCX81 Fenestra r31 路线：固定输出 `04.16.g1` 候选，自动包含 Fenestra
   r31、四组 NFP、Live Photo、FilmSim/HDF/颗粒、3D LUT、C64、持久化竖屏
   录像及直方图修复、原生 S&Q、只读 USB PTP、卡内 WAV 与 Gyro。
3. YCX81 Fenestra r31 + AF 路线：输出 `04.16.a1`，在 g1 上重定位
   v36-lite 单点 AF core/arena 并桥接共享 hook。
4. YCX81 Fenestra r31 + 动态区域 AF 路线：输出 `04.16.d1`，在 a1 上加入
   D1–D6 模式门和原生显示追加钩子。

YCX81 g1 路线调用
[`tools/build_ycx81_profile.py`](../tools/build_ycx81_profile.py)，a1 路线调用
[`tools/build_ycx81_af_profile.py`](../tools/build_ycx81_af_profile.py)，d1
路线调用
[`tools/build_dynamic_af_profile.py`](../tools/build_dynamic_af_profile.py)
和
[`tools/verify_dynamic_af_profile.py`](../tools/verify_dynamic_af_profile.py)。
g1/a1 脚本都会先要求 `fenestra-z8` 和 `z8-qemu` 位于已审阅提交；a1 还要求
South-Bridge AF 源目录位于已审阅提交。随后脚本调用离线组合构建器与独立
验证器，生成 integration JSON、`功能摘要.md` 和完整 sidecar ZIP。如果上游
HEAD 发生变化，脚本默认停止；审阅差异后可显式允许该次构建。
d1 脚本要求原厂 C3.11、已审阅 a1 包、`build_dynamic_af_profile.py` 与
`verify_dynamic_af_profile.py` 同时存在；GUI 在生成后还会回读包并核对固定
SHA-256
`81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029`。

可以在 PowerShell 中先检查环境：

```powershell
python D:\NIK\NikoZ8S\tools\build_ycx81_profile.py `
  --root D:\NIK `
  --check-only

python D:\NIK\NikoZ8S\tools\build_ycx81_af_profile.py `
  --root D:\NIK `
  --check-only

python D:\NIK\NikoZ8S\tools\build_dynamic_af_profile.py `
  --root D:\NIK `
  --stock D:\NIK\work\z8-c0311-raw-pre\evidence\Z_8_0311.bin `
  --a1 D:\NIK\work\z8-fenestra-r31\output-niko-r31-af-cardwav-gyro-final-wrapper\Z_8_0416.bin `
  --output D:\NIK\work\z8-fenestra-r31\<fresh-d1>\Z_8_0416.bin

python D:\NIK\NikoZ8S\tools\verify_dynamic_af_profile.py `
  --root D:\NIK `
  --candidate D:\NIK\work\z8-fenestra-r31\<fresh-d1>\Z_8_0416.bin
```

也可以完全离线构建：

```powershell
python D:\NIK\NikoZ8S\tools\build_ycx81_profile.py `
  --root D:\NIK `
  --stock D:\NIK\work\z8-c0311-raw-pre\evidence\Z_8_0311.bin `
  --output D:\NIK\work\z8-fenestra-r31\output-niko-r31-profile
```

`z8-qemu` 中以下内容属于电脑侧模型，不会被写入升级包：Z8 guest 与 EXPEED
设备模型、Wave5 H.264/HEVC/RAW 模型、虚拟 CFexpress/NAND、卡热插拔、
MCU/IMU/镜头/USB/显示模型、Bayer 注入、网页 Lab、trace 插件和派生仿真
MAIN。工具只记录该项目的用途与提交，不把 QEMU 可执行文件冒充固件功能。

## 实机预检与恢复方案

图形工具在 YCX81 路线下另有一个“仅预检 / 生成实机测试与恢复方案”按钮。
对应脚本是
[`tools/fenestra_device_preflight.py`](../tools/fenestra_device_preflight.py)：

```powershell
python D:\NIK\NikoZ8S\tools\fenestra_device_preflight.py `
  --root D:\NIK `
  --write
```

预检会核对原厂 C 3.11、原厂 C 3.12、Fenestra r31 黄金底座、
`04.16.g1` 回归包、`04.16.a1` AF 包、`04.16.d1` 动态区域 AF 包、
独立验证报告及三个上游提交。通过后在
`work/z8-fenestra-r31/` 生成：

- `DEVICE-TEST-PLAN.md`
- `DEVICE-TEST-PREFLIGHT.json`
- `DEVICE-TEST-EVIDENCE-TEMPLATE.json`

脱敏的公开预检摘要见
[`c0311-fenestra-device-preflight.json`](../reports/c0311-fenestra-device-preflight.json)。

测试顺序固定为先验证未叠加的 Fenestra r31 底座，再验证 g1、a1 单点 AF，
最后验证 d1 动态区域 S/M/L。方案包含原厂回退文件、`FX` 图像区域门槛、无卡/无目录/
`SAFE.FLAG` 三种安全旁路、H.265/S&Q/Live Photo/C64/竖屏/WAV/AF/Gyro
冒烟项目、停止条件和证据字段。预检和生成方案都不访问相机、不写卡、不刷机；
`device_write_authorized` 与 `camera_verified` 保持为 `false`。

当前公开预检等级为 `STATIC_AND_PACKAGE_ONLY`：整机 QEMU、Nikon 更新器
接收和物理启动仍未验证。`SAFE.FLAG` 可以旁路依赖卡配置的 Fenestra
扩展，但不能撤销已合入固件的 AF、Gyro 或文本桥代码；如果应用初始化失败，
它甚至不会被读取。相机仍能进入更新菜单时，可以使用只含一个官方固件文件的
独立恢复卡；若更新菜单也不可达，当前没有已确认的 USB 或按键救砖路径。
完整说明见[上机前测试与恢复](preflash-and-recovery.md)。

整机门禁入口为
[`tools/run_qemu_preflash_gate.py`](../tools/run_qemu_preflash_gate.py)。
它在 Windows 上可只执行包解析和本地 `MAIN` 身份核对；完整运行要求固定
上游 QEMU 的 Linux、WSL2 或 macOS 环境，按原厂 C 3.11、p0、g1、a1、d1
顺序启动，并对自定义级检查空白卡、`SAFE.FLAG` 和活动扩展卡。具体命令与
证据目录见[整机 QEMU 刷机前门禁](qemu-preflash-gate.md)。

需要人工复制到存储卡前，可以先在本地生成三个互斥阶段目录和独立恢复目录：

```powershell
python D:\NIK\NikoZ8S\tools\stage_fenestra_device_test.py `
  --root D:\NIK `
  --output D:\NIK\work\z8-fenestra-r31\device-staging-a1-safe-final
```

脚本使用硬链接（跨卷时回退为复制）组织 `04.16.p0` 底座、`04.16.g1`
回归包、`04.16.a1` AF 包和 `04.16.d1` 动态区域 AF 包，以及互相独立的
C3.11 恢复卡、C3.12
恢复卡和 `SAFE.FLAG` 探针卡。每张恢复卡根目录只有一个固件文件。每个阶段
先以不存在精确名称 `FENESTRA/` 或
`CUSTOM_SOUND/` 的安全布局启动；g1/a1/d1 的中性测试音位于
`CUSTOM_SOUND.activate-later/Z8TEST.WAV`，只有裸镜像连续启动通过后才改名
激活。该音是 0.10 秒、48 kHz、双声道、16-bit PCM，只验证格式与播放链，
不是猫叫。脚本不枚举或写入任何相机或可移动卡。脱敏结果见
[`c0311-fenestra-device-stage.json`](../reports/c0311-fenestra-device-stage.json)。

## 单点 AF 的重定位与合并

现有 v36-lite 单点 AF 核和 arena 使用 `0x401a0000`、`0x401e4000` 等区域，
其分派与文本跨度同 Fenestra 的大量菜单、Live Photo 和 S&Q 代码重叠。当前
逐字节审计发现 8,013 个重叠改变字节；其中 12 个是 AF 原本会跳过的身份和
语言字符串，实际阻塞为 8,001 字节。阻塞主体是 core 1,117 字节、arena
6,866 字节，另有文本分派、system dispatch、两个 UI hook 和已知 Q3
重定位点。

`0x409d8000..0x409db000` 不是完整空区：其中已有 Fenestra 代码和运行时
数据，不能整段占用。最终候选使用 `0x401da000..0x401e2000` 的 32 KiB
零填充 `ext_menu` 尾部：core `0x401da000`、arena `0x401dac00`、三路
文本分派器 `0x401dca00`。core/arena 合计 9,152 字节，空间足够。

core/arena 之间没有交叉引用；它们各自整块平移到
`0x401da000` / `0x401dac00` 时，内部 65/432 个 PC 相对引用的位移保持
不变，代码字节可原样搬移。真正需要改的是指向旧 core/arena 的 33 个
hook、3 个入口补丁、文本链目标和消息表地址，并且 AF 与 Fenestra 的
hook continuation 必须建立真正的多路桥。

结构化审计见
[`c0311-fenestra-af-conflicts.json`](../reports/c0311-fenestra-af-conflicts.json)。
可直接重新生成：

```powershell
python D:\NIK\NikoZ8S\tools\analyze_fenestra_af_overlap.py `
  --root D:\NIK `
  --json D:\NIK\work\z8-fenestra-r31\af-fenestra-conflicts.json
```

`04.16.a1` 执行以下接线：

- 29 个非共享 AF hook 改指重定位后的 core；
- Fenestra system dispatch 保留外层，其原厂 continuation 调用点转向
  AF system veneer；
- Fenestra wait/poll 包装层保留，原生调用点转向 AF trampoline；
- 卡内 WAV 自定义标签保持原路径，非自定义 ID 进入三路分派：
  `0x0C40/0x0CB2` 到 AF，其余到 Fenestra `0x401EC470`；
- NFP Q3 原址恢复给 AF，Q3 hook 迁至 `0x40F3D814`；
- AF 消息 ID 从 `0x0C41` 重映射为 `0x0CB2`。

包级通过不等于单点 AF 真机成功。实体相机仍需验证菜单、单点 AF 识别框、
AF 小框共存、勾选刷新、重启持久化，以及 Fenestra/Q3 功能没有回归。

## 动态区域 AF S/M/L 的 Pure EL1 移植

South-Bridge 的动态区域 AF 原始实现是
`af_detect-dynmode-v10.wlm`，SHA-256 为
`3e16bfa60050d183f14b7912776cdf4cedfcabfcf06742ab477ff682ffd62d4b`。
它使用旧版 Fenestra v4 容器和内部 `WLMNAT1` 原生镜像，不能直接放入 r31
Pure EL1 包。

`04.16.d1` 只移植已经由上游真机验证所支持的部分：

- D1/D2/D3：三个 detection publish mask 接受 mode 2；
- D4/D5：AF-23 valid-type 和 detection request gate 接受 mode 2；
- D6：AF-14 flags merge；
- 将 `0x40380470` 的原生动态 handler 尾部改为 192 字节追加片段，放在
  `0x401dca20` 的零填充尾区。

追加片段在无 detection record 时保留原生 S/M/L 框和辅助点，并映射 subtype
1/2/3；有 record 时临时写 `R+0x14=5`，调用原厂 list builder
`0x403805bc(R, count, 7, out)`，恢复字段后追加 kind 7 并返回
`0x40380574`。

未纳入 d1 的项目：

- `0x40e2f7d8` 的 D7 forced seed write，必要性仍未确定；
- `0x40db0b74` 的模块专用 seed injection hook；
- Fenestra v4 模块写往私有遥测地址的调试记录；
- 模块内的 producer 和单点 state 补丁，因为 a1 已使用 v36-lite 版本。

`04.16.d1` 的包 SHA-256 为
`81f71eb89320ec8d296ddc3b822c2122d7b6fba85befc7794fe8b3c42beaf029`，
MAIN SHA-256 为
`51aff338259a8b72a942f3db63d88f91471d653fddab810931ed87d68a80ecb6`。
两次独立构建逐字节一致。动态 S/M/L 的真实识别框、辅助点共存、AF-ON
时序、L 档框粒度和持久化仍需 QEMU 与实体相机验收。

## 验证

- Fenestra 官方 CLI 从原厂 C 3.11 重建的 r31 黄金包 SHA-256 为
  `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5`。
- Fenestra 构建器的 8 项预编译/源码路径测试全部通过。
- 完整 Fenestra 底座通过其独立契约检查：loader 终点、Pool #6、
  NFP 重定位、64 字节通道、XM6 ELF 和关键 UI 分支均通过。
- 组合候选通过五模块重封装、CRC、非 EG 模块保持、28 个卡内 WAV
  替换窗口、标签链模拟，以及 Gyro 重定位的调用点、洞穴、
  NaN/Inf/幅度回退和尾调用测试。
- 原卡内 WAV ARM 集成测试 `27/27`、staged I/O 回归 `13/13` 通过。
- 两次独立构建逐字节一致。
- `04.16.a1` 另通过 33 个 AF hook 目标、三路文本 Unicorn 参数保持、
  Fenestra continuation、Q3、卡内 WAV 链、五模块回读、CRC 与 Gyro 检查；
  两组卡内 WAV 测试在最终目录再次执行并通过。

## 证据边界

这个候选没有刷机、写卡、连接实体相机或完成 C 3.11 整机 QEMU 录像。
“Fenestra 契约通过”和“组合包回读通过”不等于相机接受、录制像素正确或
S&Q/实况照片/防抖在真机稳定。必须先验证 Fenestra r31 底座，再验证
Gyro 和卡内 WAV 的交互。

`fenestra-z8` 的相机端适配采用 CC BY-NC-SA 4.0 并附摄影用途许可；
South-Bridge AF 配方采用 GPL-3.0；NikoZ8S 原创部分采用 GPL-3.0-only。
不同许可证不自动合并。当前做法是在本地作为独立上游组件调用，保留各自
许可证、署名和变更记录。
