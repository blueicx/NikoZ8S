# Gyro e-VR 研究边界

## 当前状态

本项目正在研究把
[WonderLantern Z30 的 Gyro 电子防抖设计](https://github.com/WonderLantern/wonder-lantern-z30/blob/main/docs/gyro-evr.md)
用于 Nikon Z8。当前已经生成并验证了两类**原厂 Gyro 仿射矩阵增强实验**：
官方 C 3.12 上的独立 Gyro-only 候选，以及官方 C 3.11 / 04.52 打包链上的
组合候选。两类候选都尚未实现 Z30 的完整独立陀螺仪前端。

这两个层级必须分开理解：

1. Z8 原厂路径已经把机内 Gyro 数据送入一个九字仿射矩阵。
2. 当前候选只把这个矩阵相对单位矩阵的修正量乘以 `1.125`；九个参数中
   任一是 NaN、Inf 或绝对值大于 64 时，整张矩阵原样交给原厂写入器。
3. Z30 文档描述的是用 ICM-42605 原始角速度、积分、零漂校准、镜头 VR
   协同、采样四边形和掉帧保护取代原厂运动估计；这些还没有完成 Z8 移植。

因此，当前候选可以作为低复杂度的增强实验，不能称为完整
“WonderLantern Gyro e-VR”移植。

本地解压的打包工具现已更新为 `4.52V6`，保留 `--gyro-evr`/GUI 第 ⑦ 项，可以在
C 3.11 基线上和上游四组功能、卡内 WAV 快门声及单点 AF 一起构建。

## C 3.12 最新固件候选

[Nikon 下载中心](https://downloadcenter.nikonimglib.com/en/download/fw/608.html)
在 2026-10-20 发布的 Z 8 C 3.12 仍是 2026-12-06 查询到的最新公开版本。
本项目在 2026-12-06 从这份官方包直接生成一个 Gyro-only 离线候选：

- 原厂包：99,051,117 字节，SHA-256
  `d662dd9dd5da937cb418162c238065e918dcefafd47b47537c3f934d39e83037`
- 原厂 EG：SHA-256
  `0a0a0afda5d11049bbbbab698c8db88223fda6ecf2d1231c68aa8f8f93b0a09a`
- 本地产物：
  `D:/NIK/work/z8-c0311-gyro/output-c312-gyro/Z_8_0312.bin`
- 候选包：99,051,117 字节，SHA-256
  `3d10b09eb7c6fd7b86dc3d7d376febdad5b40c0b6f6ebedfa2630f8f3e415d64`
- 候选 EG：SHA-256
  `bd124fc4429acae9556f1324330082bf961a53ff979459cd4241fccabdda8f32`

这个候选保留原厂包外层上下文、版本标记、五组件名称和四个非 EG 模块，
只修改 EG 中声明的三个代码窗口及 EG CRC。原来的最终几何写入调用仍为
`0x40e81818 -> 0x40c95588`，因此 328 字节矩阵增强钩子和
`0x409b0000` 代码洞穴继续适用；C 3.12 的装载终点控制字从
`0x1024d8c` 移到 `0x1024df4`，构建器已把装载终点扩展到
`0x409b1000`。

离线验证包括五组件重封装与 CRC、未选模块逐项哈希、包 SHA-1、补丁区间外
字节不变、47 个 C 3.12 AArch64 锚点、六个有符号 16 位 Gyro 字段的重排，
以及原钩子的 Unicorn 有限值、范围、参数保持和尾调用测试。两次独立构建
逐字节一致。仓库内证据见
[C 3.12 候选校验报告](../reports/c0312-gyro-candidate.json)；完整构建清单和
确定性重放记录保留在本地研究目录。

`XinmiaoZhao/NikonFirmwarePatch` 当前明确拒绝 C 3.12，因此这个最新固件
候选暂时不能带 RAW 预拍、卡内 WAV、单点 AF 或 04.52V3 的其他组合功能。
它也没有证明同一录像帧经过几何阶段后进入 Wave5 H.265，更没有真机效果或
升级器接受证据。

## C 3.11 / 04.52 基线

- 输入固件：Nikon Z8 官方 C 3.11
- 输入 SHA-256：
  `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`
- 打包工具：`Z8_4.52V3功能打包工具.zip`
- 打包工具 SHA-256：
  `e9650a8648e81ccd17a9e8051fc1539b7b9af3c48863b4af5692ae52a4094eae`
- 生成固件版本：`04.52`
- 主组件 SHA-256：
  `f85e0138e2f5e660ece8560de62e0d12cb795e0e14983e50f20b61dce906c46c`

## C 3.11 / 04.52 已实现的补丁

唯一内部几何写入调用：

- 调用点：`0x40e81818`
- 原厂目标：`0x40c95588`
- 补丁入口：`0x409b0000`
- 机械码大小：328 字节
- 机械码 SHA-256：
  `730f0f693f8e6dcdfa5a227660baaf56a11f529839039c8d576c156aa862768b`

补丁读取每次调用新建的九字浮点描述符，并计算：

```text
M' = I + 1.125 * (M - I)
```

写入前先检查九个值的浮点位型。只在全部为有限值且 `abs(value) <= 64.0`
时执行；否则跳过增强并把原描述符交给 `0x40c95588`。

随后尾调用原厂 `0x40c95588`。它不修改共享源矩阵，因此不会在 2x4
通道循环中累计放大。上游四个几何调用
`0x40e96258`、`0x40e96654`、`0x40e982dc`、`0x40e98364`
保持原厂。

Unicorn 测试不仅检查尾分支前的矩阵，还在 `0x40c95588` 放置临时返回桩，
实际执行尾分支并确认原厂写入器收到未改变的 `w0/w1/w2/x3` 参数和已增强
的九字描述符。

## C 3.11 / 04.52 离线组合候选

当前候选位于本地研究目录
`D:/NIK/work/z8-c0311-gyro/output-final-v5/`，不提交到公开仓库：

| 变体 | 已组合的上游功能 | 恒等标记 | 包 SHA-256 |
| --- | --- | --- | --- |
| `gyro-only` | 无 | `04.52.g0` | `c003ed5f811bc63ba9cea6413acba0a227236de50ffff60682115048bb3abb9a` |
| `gyro-video` | 视频录制 | `04.52.g1` | `0027d8769a3b2cf978b346c14c00f9b437679b70b6559d22cc03b3ae3ce4a674` |
| `gyro-full-stable` | 视频录制、Log 色彩、照片工具 | `04.52.g2` | `da3c58186a160f0ec2efa7665a4f7957aff80a33484016577a563dfb0c2a5ccd` |
| `gyro-meow-full` | 四组上游功能、单点 AF、卡内 WAV、Gyro | `04.52.z2` | `566a17b50c2796ccba638e08376ea47f899871e9f6cb565f034fcdfc027035b6` |

这些文件都保持五模块包结构、EG CRC16、版本与标签，并通过代码洞穴、
装载边界、上游组合等价和 AArch64 Unicorn 执行校验。`camera_verified`
仍为 `false`。

早期的 v4 矩阵增益候选没有 NaN/Inf/异常幅度回退，已由 v5 候选取代；
旧哈希只作为研究历史保留。

最大组合 `gyro-meow-full` 已通过确定性重放、五模块结构、EG CRC16、
Gyro 调用/洞穴、其他模块保持、卡内 WAV 27 项有界 ARM 集成测试和
13 项 staged 导入/DMA 回归。其 EG 长度因卡内 WAV 扩展为 81,856,415
字节，SHA-256 为
`5863a442c1710b06416e3b14406f19094182f6a078793e8bd153dfd04468707d`。

## C 3.11 静态证据

C 3.11 追踪脚本验证 10 个诊断标签和 366 条 AArch64 指令，确认：

- 72 字节 Gyro 结果对象的 `+0x50`、`+0x52`、`+0x54` 分别对应当前
  代码中的 `m_GyroLimit`、`m_GyroVal`、`m_GyroRatio` 路径。
- `0x40e7727c/0x40e772b8` 读取 `+0x50/+0x52`，形成变换的
  `+0xe0/+0xe8` 修正中间量。
- 模式 1 路径在 `0x40e78c10..0x40e78d08` 把该修正加入变换。
- `0x40e7ba5c -> 0x40e7661c` 生成变换，随后
  `0x40e7bb30..0x40e7bbd4` 生成九字仿射矩阵。
- 唯一几何写入调用位于 `0x40e81818`，因此补丁修改的是原厂
  Gyro 计算路径的末端描述符。

帧记录到 Wave5 的静态别名链也已核对：

```text
0x40d088e8 0x30-byte frame record
  -> 0x402f5a48 0x28-byte ring record
  -> 0x402f6608 record +8/+0x18 base words
  -> 0x40c33e34 side 0/1 registration
  -> 0x40c38bb4 tables 0xa02d30f58 / 0xa02d30fd8
  -> 0x40c3b8cc alias-pair load
  -> 0x40c3b904 request record
  -> 0x40c351a8 submission
  -> 0x40c59ab0/0x40c59ad0/0x40c59ae0 registers 0x148/0x14c/0x150
```

`audit_h265_route.py` 对这条链执行 70 条固定指令断言（帧记录 48、
别名表选择 12、表到请求 10）。分类仍为：

```text
GYRO_TO_GEOMETRY_STATIC_PASS_PIPELINE_TOPOLOGY_CONSISTENT_RUNTIME_H265_LINK_UNPROVEN
```

## 尚未证明

- 变换后的 `0x1518/0x151c` 几何阶段是否进入 Wave5 实际编码的同一帧。
- 帧记录环形队列的跨任务生产者是否始终与 Wave5 提交处于同一曝光序号。
- 六个人 16 位 Gyro 字段的轴、单位以及时间语义。
- H.265、N-RAW、ProRes RAW、8K 和不同帧率下的安全增益与裁切余量。
- 画面边缘撕裂、主体识别框对齐和卷帘快门行为。
- 真实 Z8 上的录像画面变化。

## 上游与模拟器边界

`z8-qemu` 当前公开模型明确针对 C 3.11，尚未声明可运行 C 3.12。它的模型
把几何配置阶段放在每帧主输出和 Wave5 源获取之前，并区分每帧 surface
epoch；但该模型不模拟 Nikon 的物理变换算术。模型中的顺序一致只能证明
C 3.11 拓扑相容，不能自动外推到 C 3.12，也不能证明真机同帧。

检查过的公开项目提交：

- WonderLantern Z30：
  `4a1cf2db97dbd764cacf6a391b78cc603cbf70ba`
- XinmiaoZhao NikonFirmwarePatch：
  `8ef50cbc30fce8a0633eed94e04a4a051d036e07`
- RdWing z8-qemu：
  `d50b07dbaeebae45b2cff936e5bfcd85251ac1fd`

Z30 从 `badbc8d` 到 `2ebe1b0` 的新增内容主要是内置模块自动启动时的
Thumb 寄存器保持、待机/启动竞态修复，以及卡加载器的 FAT32 8.3 回退。
后续 `c84fbb8` 修复竖拍、低电量、变焦、LUT 预览和焦点锁，`53fb37d`
继续修复 i-menu 页徽标。`4a1cf2d` 又加入了面向 Z30 C 1.20 的卡上
Mod SDK、Core API、Crash-Loop Guard、声明式菜单和 USB Mod 同步。这些改动
明确针对 Z30/Zfc/Z50 的常驻 Loader 与卡侧运行时，不是可写入 Z8 Pure EL1
包的通用二进制。它们没有改动本文引用的
[`docs/gyro-evr.md`](https://github.com/WonderLantern/wonder-lantern-z30/blob/4a1cf2db97dbd764cacf6a391b78cc603cbf70ba/docs/gyro-evr.md)
或 Z8 侧矩阵钩子，因此当前 Gyro 候选无需重建；下一次涉及 Gyro/IMU 路径的
上游变更仍需重新审查。

刷新后的静态审计见
[`c0311-h265-route.json`](../reports/c0311-h265-route.json)。它仍保持
`runtime_h265_link_unproven`，并明确区分指令/拓扑证据与录制像素验收。

## 下一步

在不刷机的前提下，优先补充真实 Z8 IMU 任务、原始角速度和 Wave5
提交完成的运行轨迹。C 3.12 最新固件候选需要单独的同帧证据；C 3.11 的
模型结果不能替代。只有取得对应版本的 buffer token 后，才能判断增强矩阵
是否进入目标编码帧；只有真机 A/B 录像才能验收画质和安全增益。
