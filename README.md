<h1 align="center">Novel Studio2<br><sub>小说写作智能体工作台</sub></h1>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-blue?logo=python" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-0.115.0-green?logo=fastapi" alt="FastAPI">
  <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License">
</p>

---

专为长篇小说写作设计的 AI 工作台。深度适配 DeepSeek V4.1 Flash（`deepseek-flash`），充分利用 **100 万 token 超长上下文**，让 AI 一次性"读完"你的整本书，告别上下文碎片化。也支持通过 **[OpenCode Go](https://opencode.ai/docs/console/go/) 订阅**接入（OpenAI 兼容端点，可使用其目录里的 `deepseek-v4.1-flash`、`kimi-k3`、`glm-5.4` 等模型，见下文「使用 OpenCode Go 订阅」）。

<p align="center">
  <img src="assets/Novel_Studio2_ScreenShot.png" width="800" alt="Novel Studio2 界面截图">
</p>

## 为什么选择 Novel Studio2

### 🧠 100 万 token 上下文，真正"读懂"长篇

传统 AI 写作工具受限于 8K-128K 上下文，写到后期"忘记"前期设定。Novel Studio2 专为 DeepSeek V4.1 Flash 的 1M 上下文窗口优化：

- **一次性注入全书内容** — 核心提示词 + 已写章节 + 角色卡片 + 剧情概述，全部塞进上下文
- **384K 最大输出** — 单次生成超长章节，无需拼接
- **剧情连贯** — AI 能"看到"第 1 章的伏笔，也能"记得"第 50 章的角色状态变化

### 🎯 结构化核心提示词

将传统"一大坨"提示词拆解为 5 个独立模块，精准控制 AI 创作方向：

| 模块 | 内容 | 用途 |
|------|------|------|
| 基础设定 | 世界观、背景、核心规则 | 让 AI 理解你的世界 |
| 角色卡片 | 每个角色独立卡片 | 防止角色"人设崩塌" |
| 剧情概述 | 已写章节梗概 | 保持剧情连贯 |
| 文风设定 | 叙述视角、语言风格 | 统一全书文风 |
| 续写方向 | 当前走向、冲突线索 | 引导剧情发展 |

### 📝 智能写作工作台

- **流式输出** — 实时查看 AI 生成内容，边写边看
- **手动编辑** — 随时介入修改，Ctrl+S 即时保存
- **AI 调整** — 输入修改意见，AI 针对性重写
- **一键定稿** — 满意后定稿，自动进入审计流程

### 🔍 多维度审计系统

写完自动审计，防止剧情穿帮：

- **资源追踪** — 财富、物品、人物状态、伏笔全记录
- **冲突检测** — 时间线、人物、物品、设定、数值、伏笔 6 类冲突自动识别
- **审计报告** — 可视化报告，冲突一键解决

### 📥 小说导入

已有小说？直接导入续写：

- 上传 TXT → AI 分析 → 自动拆分章节 → 生成结构化提示词
- 支持"第X章/节/回/卷"等多种格式
- 50MB 文件限制，正则拆分 100% 可靠

## 快速开始

### 方式一：便携版 zip（推荐普通用户）

无需 git，下载解压即用：

1. 从 [Releases](https://github.com/azazhsCN/Novel_Studio2/releases) 下载最新版 `Novel_Studio2_verX.X.XX_portable.zip`
2. 解压到任意目录（建议英文路径，如 `D:\Novel_Studio2`）
3. 安装 Python 3.10+：[python.org/downloads](https://www.python.org/downloads/)，安装时勾选 **Add python.exe to PATH**
4. 双击 `start.bat`：
   - 首次运行会自动安装依赖，并自动创建 `config.yaml` 后用记事本打开
   - 填入你的 API Key（`api_key` 一行），保存关闭后**再次双击 `start.bat`** 即可启动
5. 浏览器访问 http://127.0.0.1:8000，开始写作
6. 停止服务：双击 `stop.bat`

> 所有小说数据保存在本地 `data/` 目录。升级新版本时，解压后只需覆盖 `app/`、`run.py` 等文件，
> **不要覆盖 `config.yaml`**（否则需重新填 API Key），数据不受影响。
>
> 小提示：删除小说项目会先移入 `data/.trash/` 回收站，误删可手动恢复；章节文件覆盖前会自动保留 `.bak` 备份。

### 方式二：源码运行（开发者）

#### 安装

```bash
# 克隆项目
git clone https://github.com/azazhsCN/Novel_Studio2.git
cd Novel_Studio2

# 安装依赖
pip install -r requirements.txt
```

#### 配置

复制示例配置文件并编辑：

```bash
cp config.example.yaml config.yaml
```

编辑 `config.yaml`，填入你的 API 配置：

```yaml
api:
  provider: openai_compatible             # 使用 OpenCode Go 时改为 opencode_go，见下文
  base_url: "https://api.example.com/v1"  # 替换为你的 API 端点
  api_key: "your-api-key-here"            # 替换为你的 API Key
  model: "deepseek-flash"                 # 模型名称（DeepSeek-V4.1-Flash）
  max_tokens: 384000                       # 最大输出 token 数
  context_window: 1000000                  # 1M 上下文窗口
  temperature: 0.8                         # 温度参数
```

或通过环境变量覆盖 API Key（推荐，更安全）：

```bash
export NOVEL_API_KEY="your-api-key"
```

### 使用 OpenCode Go 订阅（可选）

除任意 OpenAI 兼容端点外，也可以直接用 [OpenCode Go](https://opencode.ai/docs/console/go/) 订阅作为后端。
在 [OpenCode Console](https://opencode.ai/console) 订阅 Go / Go Plus / Go Teams 并创建 API Key 后，把 `config.yaml` 的 `api` 段改成：

```yaml
api:
  provider: opencode_go
  base_url: "https://opencode.ai/inference/go/openai/v1"
  api_key: "oc_sk_..."                     # OpenCode Console 的个人 API Key（或服务账号 Key）
  model: "deepseek-v4.1-flash"             # Go 的模型 ID（注意不是 deepseek-flash）
  max_tokens: 384000                       # 不要超过所选模型的输出上限
  context_window: 1000000
  temperature: 0.8
  thinking: false                          # 仅 DeepSeek 系列模型会收到该字段
  reasoning_effort: ""                     # 可选 low/medium/high/max；留空=不发送
```

> `provider` 也可以不写：`base_url` 指向 `opencode.ai/inference/go` 时会自动识别为 Go 模式。
> 若写了 `provider: opencode_go` 但 `base_url` 留空，会自动套用官方端点 `https://opencode.ai/inference/go/openai/v1`。

模型目录是公开的，随时可以查最新列表（`id`、上下文/输出上限、能力）：

```bash
curl https://opencode.ai/inference/go/v1/models
```

常用模型（以 `GET .../v1/models` 返回为准，下表为 2026-12 抓取时的值）：

| 模型 ID | 名称 | 上下文上限 | 输出上限 |
|---|---|---:|---:|
| `deepseek-v4.1-flash` | DeepSeek V4.1 Flash 1214 | 1,000,000 | 384,000 |
| `deepseek-v4-pro` | DeepSeek V4 Pro | 1,000,000 | 384,000 |
| `kimi-k3` | Kimi K3 | 1,048,576 | 1,048,576 |
| `glm-5.4` | GLM-5.4 | 1,000,000 | 131,072 |
| `minimax-m4` | MiniMax M4 | 1,000,000 | 262,144 |
| `mimo-v2.6-pro` | MiMo-V2.6-Pro | 1,048,576 | 131,072 |

本项目使用 `recommended_api` 为 `chat-completions` 的模型最稳妥（上表均是）；模型目录里还有仅推荐 Responses / Messages API 的模型，本项目未实现这些原生协议，不保证可用。`model` 必须填 Go 的模型 ID（`deepseek-v4.1-flash`），填成旧的 `deepseek-flash` 会被服务端拒绝。

**已自动处理的兼容性细节**（依据 [OpenCode Go 文档](https://opencode.ai/docs/console/go/) 的客户端要求）：

- **会话标识**：每个 AI 请求都带稳定的 `x-opencode-session` 头（缺失会被网关直接拒绝：400 `MissingSessionID`）。一个小说项目 = 一个会话，其会话 ID 由 `novel_id` 派生的 UUIDv5 得到（重启不变、不含项目名明文）；同一项目的导入分析、规划、写作、续写、改稿、审计、补丁等请求共用它，便于网关路由与提示词缓存。
- **User-Agent**：`Novel-Studio2/<版本号>`（不再使用 `python-httpx/x.y.z` 这类 HTTP 库默认名）。
- **`thinking` 字段**：它是 DeepSeek 专有参数。Go 模式下只对 DeepSeek 系列模型发送 `api.thinking`；其它模型忽略它，改用可选的 `api.reasoning_effort`（默认不发，交给服务端默认值）。
- **用量显示**：Go 模式下侧边栏顶部显示 `OpenCode Go 用量：5 小时 xx% · 本周 xx% · 本月 xx%`（点击刷新）；数据来自 `GET https://opencode.ai/inference/go/v1/usage`，前端通过本项目新增的 `GET /api/opencode-go/usage` 读取。非 Go 配置下不显示。
- **可读的错误提示**：401（Key 无效/非 Go 订阅 Key）、403（无订阅或模型不在范围内）、429（5 小时/每周/每月额度用尽，附服务端建议等待秒数）、缺会话头等都会给出中文说明。

> OpenCode Go 的限额：5 小时窗口 = 月额度的 20%，每周 = 50%，每月随计费周期重置；各付费模型共用同一份额度。项目中「自动续写补篇幅」会多次调用模型，可能较快消耗额度，可在 `config.yaml` 的 `write.auto_continue` 关闭。

**非 DeepSeek 模型的推理开销（实测提示）**：在 Go 上，非 DeepSeek 模型（如 `glm-5.4`）默认会进行推理，reasoning tokens 计入输出并占用 `max_tokens`。如果 `max_tokens` 给小了，可能出现 `finish_reason=length` 但正文为空（全被推理用掉）；需要留足额度，或设置 `api.reasoning_effort: low` 降低推理开销。实测 `glm-5.4` 回答 3 个 token 时：默认约 169 个 reasoning tokens，`reasoning_effort: low` 时仅 1 个。DeepSeek 系列受 `thinking: false` 控制，实测 `reasoning_tokens=0`。

#### 启动

```bash
python run.py
# 或双击 start.bat（Windows）
```

访问 http://127.0.0.1:8000

## 功能一览

| 功能 | 说明 |
|------|------|
| 小说项目管理 | 创建/编辑/删除，独立目录存储 |
| 章节规划 | AI 生成规划，支持方向提示词，类型系统（普通/重点/转折） |
| 写作工作台 | 流式写作 + 手动编辑 + AI 调整 + 定稿 |
| 已写章节 | 列表、阅读、导出（单章/全书） |
| 核心提示词 | 5 模块独立编辑，AI 自动更新 |
| 审计系统 | 资源追踪 + 冲突检测 + 审计报告 |
| 文风样本 | 上传样本，写作时自动附加 |
| 统计仪表盘 | 章节数、字数、进度一目了然 |
| OpenCode Go 订阅 | OpenAI 兼容接入；自动携带会话标识与客户端 UA；侧边栏显示 5 小时/每周/每月用量 |

## 工作流程

```
创建项目 / 导入小说
    ↓
编辑核心提示词（5 个模块）
    ↓
生成章节规划（可自定义方向）
    ↓
逐章写作（流式生成 → 审核 → 修改 → 定稿）
    ↓
自动审计（资源追踪 + 冲突检测）
    ↓
导出全书（TXT 格式）
```

## 项目结构

```
Novel_Studio2/
├── app/
│   ├── main.py               # FastAPI 主应用
│   ├── api/                  # API 路由（35 个端点）
│   ├── core/                 # 核心逻辑（7 个模块）
│   ├── models/               # 数据模型（3 个）
│   └── templates/
│       └── index.html        # Web 前端（暗色主题 SPA）
├── data/                     # 小说数据（运行时生成）
├── config.yaml               # API 配置
├── requirements.txt          # Python 依赖
└── run.py                    # 启动脚本
```

## 技术栈

| 组件 | 技术 | 说明 |
|------|------|------|
| 后端 | Python FastAPI | 异步高性能 Web 框架 |
| 前端 | 单页 HTML/JS | 暗色主题，~1834 行 |
| 存储 | 本地文件系统 | JSON 元数据 + TXT 内容 |
| AI | DeepSeek V4.1 Flash（`deepseek-flash`） | 1M 上下文，384K 输出；亦可通过 OpenCode Go 订阅使用其模型目录 |
| 存储 | 原子写入 + 备份轮转 | temp+rename 防损坏，`.bak` 可回滚，删除进回收站 |

## 许可证

MIT

---

<p align="center">
  <sub>专为长篇小说创作者打造 · 充分利用 100 万 token 上下文</sub>
</p>
