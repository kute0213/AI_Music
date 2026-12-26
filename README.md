# MonoStudio 黑白乐坊

一款可以放在自己电脑上运行的音乐制作软件：**Python + NumPy + FFmpeg** 负责合成与导出，**Flask** 同时提供网页界面和本地 API。内置 42 件程序化乐器、多轨钢琴卷帘、服务端渲染（WAV/MP3/MIDI）、麦克风录音，以及双通道 AI 作曲（在线模型 + 无 Key 本地生成）。

> **这是软件，不是平台**：没有账号、注册、登录、站点名称、操作日志或用户管理。所有项目、音频与设置都保存在本机 `data/`，启动即用。

## 核心概念

**每个乐曲都是一个项目（Project）。** 项目是唯一的作品单位，包含：

- 标题、速度、小节数、调性
- 多条乐器轨道与钢琴卷帘音符
- 自动保存的版本历史（可回滚）
- 该项目的试听 / 导出任务
- 项目来源标记（空白 / 模板 / 副本 / 导入 / AI）

打开项目进入编曲台；项目库按卡片展示全部项目与模板。

## 功能

| 模块 | 能力 |
| --- | --- |
| 乐器库 | 42 件乐器：键盘 / 拨弦 / 弓弦 / 铜管 / 木管 / 打击 / 合成 / 鼓组，默认用 SoundFont 采样发声，可试听、可禁用 |
| 编曲台 | 不限轨道数、不限音符数的钢琴卷帘，双击加音符、拖动/缩放/框选/力度、撤销重做、自动保存、版本冲突保护；预览由浏览器 Web Audio 实时合成（滚动调度 + 自然衰减包络 + 混响尾音），零等待，播放头自动跟随；每轨可调释音时长与延音踏板（脚踩板，钢琴族默认 4 秒余音） |
| 导出 | 异步渲染，进度轮询，WAV / MP3 / MIDI |
| 导入 | 项目库“导入乐谱”支持 `score/v1` JSON 与 `.mid` 文件；MIDI 的音符、音色、速度、拍号、鼓组原样还原 |
| 录音 | 服务端渲染录制 + 浏览器麦克风录音上传，录音库管理 |
| AI 作曲 | 自然语言生成项目素材、变奏、配和声；无 Key 自动本地规则生成 |
| 设置 | 渲染时长与上传上限、AI Provider/Key、乐器开关、渲染任务、缓存清理 |

## 技术栈

- 后端：Python 3.10+ / Flask 3 / SQLite / NumPy / SciPy
- 音频：**SoundFont 采样播放**（纯 Python 解析 .sf2，GM 预设映射到 42 件乐器）+ 内置程序化合成兜底 + FFmpeg 编码
- 前端：原生 HTML + CSS 令牌 + ES Module（无构建步骤）、Canvas 钢琴卷帘、MediaRecorder

## 目录结构

```
/workspace
├── app.py            # 唯一入口（页面 + API + 静态资源）
├── backend/          # config / pages / api / services / core / audio / ai / db / jobs / utils
├── frontend/         # pages（Jinja 模板） + static（css/js/assets）
├── data/             # 运行期数据：app.db、renders、recordings、uploads、logs
├── scripts/          # init_db、seed_demo、dev.sh、smoke_test、midi_to_score、rush_e.json
├── tests/            # unit + api
└── docs/             # 00–11 开发文档
```

完整目录与命名规则见 [docs/03-项目结构与路径规范](docs/03-项目结构与路径规范.md)。

## 快速开始

```bash
pip install -r requirements.txt
python app.py                    # http://localhost:8000（页面 + API）

# 或者一键开发脚本
bash scripts/dev.sh

python scripts/init_db.py        # 幂等建表 / 迁移 / 种子
python scripts/seed_demo.py      # 生成示例项目
pytest tests/ -q                 # 107 项单元 + 接口测试
python scripts/smoke_test.py --base http://127.0.0.1:8000 --render-bench
```

`scripts/rush_e.json` 是可导入的演示乐谱（E 大调 220 BPM / 32 小节 / 3 轨）：项目库点“导入乐谱”选择该文件即可。

### 把 MIDI 转成可导入的乐谱

想导入某首现成的 MIDI（例如自己手上的原版 .mid），两种方式都按 MIDI 原样还原（音符、音色、速度、拍号、鼓组；不量化时误差仅来自 MIDI 的整数 tick）：

- 软件内：项目库点“导入乐谱”，直接选 `.mid` 文件即可。
- 命令行：`python scripts/midi_to_score.py 你的文件.mid`，生成同目录同名 `.json`。

```bash
python scripts/midi_to_score.py 你的文件.mid -o scripts/song.json --title "曲名"
python scripts/midi_to_score.py 你的文件.mid --quantize 0.25   # 需要对齐网格时
```

脚本是纯标准库实现，第 10 通道自动识别为鼓组，GM 音色按内置 42 件乐器映射。

数据全部在 `data/`，删除该目录即可恢复初始状态。

### 音源（SoundFont）

乐器发声默认走 **SoundFont 采样**：在“设置 → 音源”点“下载音源”自动获取 GM SoundFont（约 6MB，存到 `data/soundfonts/default.sf2`），也可上传自己的 `.sf2`。未安装音源或关闭“使用采样音源”时自动回退到内置合成音色；`SF2_PATH` 环境变量可指定任意 sf2 文件。

### 安装 FFmpeg（Windows）

导出 MP3/OGG 需要 FFmpeg（导出 WAV、MIDI 不需要）：

```powershell
winget install --id Gyan.FFmpeg -e     # 或 choco install ffmpeg -y
```

安装后**重启终端和本程序**，用 `ffmpeg -version` 验证。也可手动解压到 `C:\ffmpeg` 并把 `C:\ffmpeg\bin` 加入 PATH，或设置 `FFMPEG_BIN=C:\ffmpeg\bin\ffmpeg.exe`。设置页“本机数据”会显示 FFmpeg 状态。详见 [docs/11 部署与运维](docs/11-部署与运维手册.md)。

AI 创作有两种模式：
1. 不配置 Key：本地规则生成，开箱可用。
2. 在“设置 → 偏好”填写 Provider / Base URL / 模型 / API Key 后走在线模型。模型名按服务商当前文档填写（服务商会随时增删模型，本软件不内置、不覆盖模型名）；改完点“测试 AI”即可用表单当前值直接验证（无需先保存），失败时勾选“上游失败时自动本地降级”可先离线生成。

`/ai` 页先创建/选择项目才能对话（创建项目只需名称），左侧是对话、右侧是配置：描述需求后 AI 先说明改动、再输出完整乐谱（SSE 流式，乐谱 JSON 实时折叠显示），成功后写入当前项目并保留完整聊天记录。速度由 AI 根据风格与情绪决定。

模型返回的内容如果不是合法 JSON，AI 创作页会直接展示**模型原始输出**（可复制），同时写入日志；方便判断是答非所问、被服务商长度上限截断，还是模型不支持 JSON 输出。请求不发送 `max_tokens`，输出长度完全由服务商决定。

## 页面与接口

页面仍由 Flask 渲染，站内跳转走前端路由（`core/router.js`）：只替换 `<body>` 与页面脚本，不整页刷新，浏览器前进/后退与滚动位置都会保留；直接访问或刷新任意地址仍能正常渲染。

| 页面 | 路径 | 说明 |
| --- | --- | --- |
| 首页 | `/` | 最近项目与乐器速览 |
| 项目库 | `/library` | 全部项目、新建/导入/模板 |
| 编曲台 | `/studio?id=<id>` | 项目编辑、播放、导出 |
| AI 创作 | `/ai` | 先建项目再对话，流式输出、JSON 折叠、聊天记录持久化 |
| 录音 | `/recordings` | 上传、试听、删除 |
| 设置 | `/settings` | 偏好、乐器、渲染任务 |

接口统一前缀 `/api/v1`，项目接口为 `/projects`，设置接口为 `/settings`。

## 文档索引

| 编号 | 文档 |
| --- | --- |
| 00 | [文档索引与决策记录](docs/00-文档索引.md) |
| 01 | [需求规格说明书](docs/01-需求规格说明书.md) |
| 02 | [系统架构设计](docs/02-系统架构设计.md) |
| 03 | [项目结构与路径规范](docs/03-项目结构与路径规范.md) |
| 04 | [数据库设计](docs/04-数据库设计.md) |
| 05 | [API 接口规范](docs/05-API接口规范.md) |
| 06 | [音频引擎与乐器库](docs/06-音频引擎与乐器库.md) |
| 07 | [AI 生成模块](docs/07-AI生成模块.md) |
| 08 | [前端设计规范](docs/08-前端设计规范.md) |
| 09 | [开发规范与流程](docs/09-开发规范与流程.md) |
| 10 | [测试与验收方案](docs/10-测试与验收方案.md) |
| 11 | [部署与运维手册](docs/11-部署与运维手册.md) |

## 开发规范摘要

- 分层单向依赖：`api → services → audio/ai + db`。
- 接口统一信封 `{code, message, data, request_id}`，错误码唯一来源为 docs/05 §3。
- 每次变更必须走 [docs/09 §8 DoD 流程](docs/09-开发规范与流程.md)：自检 → 测试 → 冒烟 → 文档同步 → 更新 README。
- 前端只有黑白灰三阶，无渐变/阴影/圆角；用户内容一律转义渲染。

## 当前状态

| 阶段 | 状态 |
| --- | --- |
| 开发文档（00–11） | 已完成（v3 已同步软件化与项目概念） |
| 后端（音频引擎 / API / 任务 / 设置） | 已实现 |
| 前端（首页 / 项目库 / 编曲台 / AI / 录音 / 设置） | 已实现，导航已精简 |
| 测试与验收 | `pytest tests/ -q` 107 项通过；`scripts/smoke_test.py` 全流程通过 |

已知说明：

- 单音渲染为保留打击乐瞬态，峰值允许略高于 0 dBFS（≤1.6 线性），整轨混音在总线统一归一化到 -1 dBFS。
- 释音与延音踏板按真实乐器配置：钢琴族（三角/立式/电钢/钢片琴）可开踏板，余音默认 4 秒并可在检查器里改；其余乐器无踏板。导出会按全曲最大释音自动延长尾巴（上限 6 秒）。
- 服务端试听渲染上限 60 秒；正式导出受设置中的“单个项目最长时长”限制（默认 480 秒）。
- 本地软件无鉴权，请勿直接暴露到公网；如需公网访问，请在 Nginx 层加访问控制。

## 许可证

[MIT](LICENSE)

