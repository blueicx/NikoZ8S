# Dynamic-area AF Pure EL1 port implementation plan

> **面向 AI 代理的工作者：** 必需子技能：使用 executing-plans 在当前单 Agent
> 会话中逐任务实现。步骤使用复选框语法跟踪。

**目标：** 从 `04.16.a1` 生成一个保留单点 AF、加入动态区域 AF S/M/L 识别框的
`04.16.d1` 离线候选。

**架构：** 在现有 Pure EL1 镜像上增加六个四字节门控补丁，并把动态显示追加
片段重定位到已验证的零填充尾部。不引入 Fenestra `.wlm` 加载器。

**技术栈：** Python 3.12、Capstone、Unicorn、Nikon Z8 C 3.11 包工具链。

**规格：** `docs/superpowers/specs/2026-12-08-dynamic-area-af-port-design.md`

## 全局约束

- 只支持官方 Nikon Z8 C 3.11。
- 以当前 `04.16.a1` 包和 `ec213ffd44678e4f8125881f7def0eb81487bd29aa0dc009bb676998b658aa55` MAIN 为回归基线。
- 不采用 D7、种子注入钩子、模块遥测写和模块内单点 producer/state 补丁。
- 任何基线字节不符都停止构建。
- `camera_verified=false`、`full_qemu=false` 在整机 QEMU 和真机验收前保持不变。

## 审查重点

- 模式 2 的三个 publish gate 必须全部接受，否则候选不会产生。
- D4/D5 必须从 a1 的单点值 `0x305A` 变为动态值 `0x305E`。
- `R+0x324 == 0` 时必须保持原生 S/M/L 框和辅助点。
- 非零时必须临时写 `R+0x14=5` 并完整恢复。
- 钩子、列表构建器和共同尾部必须保持原始参数寄存器。

---

### 任务 1：建立动态 AF 补丁合同

**文件：**
- 创建：`tests/test_fenestra_dynamic_af.py`
- 创建：`tools/fenestra_dynamic_af.py`

- [x] 步骤 1：编写失败的补丁地址、旧值、新值和 cave 范围测试。
- [x] 步骤 2：运行测试，确认模块不存在导致失败。
- [x] 步骤 3：实现常量、分支编码和基线校验。
- [x] 步骤 4：运行测试并确认通过。

### 任务 2：实现并执行显示追加钩子

**文件：**
- 修改：`tests/test_fenestra_dynamic_af.py`
- 修改：`tools/fenestra_dynamic_af.py`

- [x] 步骤 1：编写 Unicorn 测试，覆盖零计数 S/M/L 映射。
- [x] 步骤 2：运行测试，确认钩子实现缺失导致失败。
- [x] 步骤 3：实现零计数映射和尾部跳转。
- [x] 步骤 4：运行测试并确认通过。
- [x] 步骤 5：编写非零计数测试，验证列表构建器参数、临时字段恢复和 kind 7。
- [x] 步骤 6：实现追加路径并运行完整测试。

### 任务 3：生成并验证 `04.16.d1`

**文件：**
- 创建：`tools/build_dynamic_af_profile.py`
- 创建：`reports/c0311-fenestra-r31-dynaf.json`

- [x] 步骤 1：验证 a1 输入包与 MAIN 哈希。
- [x] 步骤 2：应用 D1-D6 和重定位钩子。
- [x] 步骤 3：重算 EG CRC、Build ID、包 CRC 与回读。
- [x] 步骤 4：验证只改变声明的窗口和零填充尾部。
- [x] 步骤 5：运行全部测试与确定性重建。

### 任务 4：审查、文档与交接

**文件：**
- 修改：`README.md`
- 修改：`docs/fenestra-r31.md`
- 修改：`docs/delivery-matrix.md`
- 修改：`docs/z8-project-survey-2026-12-07.md`

- [x] 步骤 1：执行独立 diff 审查并修复关键或重要发现。
- [x] 步骤 2：运行完整测试。
- [ ] 步骤 3：提交并推送公开源码。
- [ ] 步骤 4：生成新的 source-only overlay 和交接记录。
