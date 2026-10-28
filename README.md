# NikoZ8S

NikoZ8S 是一个面向 Nikon Z8 的个人、离线、可复现固件研究项目。当前基线是
官方 **Z8 C 3.12** 固件；研究重点是理解机内快门声音播放链，并为自然长度的
自定义“喵喵喵”电子快门声建立可审查的补丁边界。

> Nikon、Z8 及相关商标归其权利人所有。本项目与 Nikon 无隶属、赞助或背书关系。
> 仓库不提供 Nikon 固件、解码后的完整组件、修改后固件或刷机工具。

## 当前范围

- 以官方 Z8 C 3.12 为唯一固件基线，旧版本地址必须重新验证。
- 静态分析声音请求、消息分派、PCM 描述符和播放状态机。
- 准备自然长度、48 kHz、双声道、s16le 的自定义快门声候选。
- RAW 预拍复用并跟踪
  [`XinmiaoZhao/NikonFirmwarePatch`](https://github.com/XinmiaoZhao/NikonFirmwarePatch)，
  不在本项目重复实现。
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
- [@simeonpilgrim](https://github.com/simeonpilgrim) —
  [nikon-firmware-tools](https://github.com/simeonpilgrim/nikon-firmware-tools)，
  固件包格式研究参考。

其他技术与算法参考包括 LibRaw LLC、Dave Coffin、Capstone、Clang/LLVM 和 QEMU
项目。各组件的版本、许可证与具体引用范围见 [CONTRIBUTORS.md](CONTRIBUTORS.md)。

## 状态

- 固件基线：Nikon Z8 C 3.12
- 当前阶段：离线静态研究
- 修改固件包：未生成
- 真机刷写：未执行
- 真机功能验收：未完成

## 许可

本仓库原创的研究文档和工具采用 **GPL-3.0-only**。Nikon 固件及其衍生数据不因
本仓库许可证而获得任何再许可；引用项目的代码、名称和材料继续适用其各自的
许可证与版权声明。
