# 05 API 接口规范（v1）

## 1. 通用约定

| 项 | 约定 |
| --- | --- |
| 基址 | 同源，`/api/v1`；页面与接口由同一 Flask 提供 |
| 传输 | JSON，`Content-Type: application/json; charset=utf-8`（上传接口为 `multipart/form-data`） |
| 编码 | UTF-8 |
| 运行模式 | 本地自部署，无账号/Token；所有接口直接可用（服务请勿直接暴露公网） |
| 时间 | ISO8601 UTC，如 `2026-12-19T08:30:00Z` |
| 分页 | 请求 `page`（默认 1）、`size`（默认 20，最大 100）；响应含 `page/size/total/pages` |
| 排序 | `sort=field` 或 `sort=-field`（默认按各接口说明） |
| 幂等 | PUT 全量更新、PATCH 局部更新；渲染创建非幂等 |
| 追踪 | 响应头 `X-Request-Id`，错误 `details.request_id` 同值 |
| 版本 | 不兼容变更升 `/api/v2`；新增字段视为兼容 |

## 2. 统一响应信封

### 成功

```json
{
  "code": 0,
  "message": "ok",
  "data": { },
  "request_id": "b1b1c0e5f0a24a8f"
}
```

### 失败

```json
{
  "code": 40003,
  "message": "字段 duration 必须大于 0",
  "details": { "field": "duration" },
  "request_id": "b1b1c0e5f0a24a8f"
}
```

HTTP 状态码与业务码同时表达：`4xxxx` 对应 4xx，`5xxxx` 对应 5xx。前端以 `code` 做分支，以 `message` 直接提示。

### 分页数据

```json
{
  "code": 0,
  "message": "ok",
  "data": { "items": [], "page": 1, "size": 20, "total": 0, "pages": 0 },
  "request_id": "..."
}
```

## 3. 错误码表（唯一权威）

| code | HTTP | 含义 | 前端处理 |
| --- | --- | --- | --- |
| 0 | 200/201 | 成功 | — |
| 40001 | 400 | 参数校验失败 | 高亮字段 |
| 40002 | 400 | 请求体不是合法 JSON | 提示重试 |
| 40003 | 400 | 字段缺失/格式错误 | 提示具体字段 |
| 40004 | 400 | 乐谱结构非法 | 定位到编辑器提示 |
| 40005 | 400 | 文件类型不支持 | 提示允许格式 |
| 40006 | 413 | 文件超出大小限制 | 提示上限 |
| 40301 | 403 | 权限不足（如修改模板曲） | 提示无权限 |
| 40401 | 404 | 资源不存在 | 空态 |
| 40901 | 409 | 乐器已被禁用 | 提示更换乐器 |
| 40902 | 409 | 版本冲突（乐观锁） | 提示重新加载 |
| 40903 | 409 | 用户名/邮箱已存在（保留） | 表单错误 |
| 40904 | 409 | 超出资源数量上限 | 提示清理 |
| 42201 | 422 | 乐谱超出渲染限制（时长/音符数） | 提示具体限制 |
| 42901 | 429 | 配额已用尽（保留，当前不启用） | 显示剩余提示 |
| 42902 | 429 | 渲染任务过多 | 提示稍后 |
| 42903 | 429 | 请求过于频繁 | 倒计时 |
| 50000 | 500 | 服务器内部错误 | 通用错误 + request_id |
| 50001 | 500 | 数据库错误 | 通用错误 |
| 50002 | 500 | 渲染失败 | 显示原因、可重试 |
| 50003 | 500 | 音频编码失败 | 提示换格式 |
| 50201 | 502 | AI 服务不可用/超时 | 提示降级或重试；解析失败时 `details.raw` 附带模型原文 |
| 50202 | 502 | AI 返回内容无法解析 | 提示重试 |

## 5. 乐器

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/instruments` | 支持 `family`、`q`、`enabled_only=1`；返回数组 |
| GET | `/api/v1/instruments/families` | 分类及计数 |
| GET | `/api/v1/instruments/{instrument_id}` | 详情（含参数摘要、音域） |
| GET | `/api/v1/instruments/drum-kit` | 鼓组键位表 |
| GET | `/api/v1/instruments/{instrument_id}/preview.wav` | 试听，`note=C4&duration=2&velocity=96`，返回 `audio/wav` |

乐器对象：

```json
{
  "id": "keys_piano_grand", "name": "三角钢琴", "family": "keys",
  "family_name": "键盘", "engine": "additive",
  "range": { "low": "A0", "high": "C8" },
  "default_gain_db": -3.0, "enabled": true,
  "description": "加法合成 + 不谐和泛音 + 击槌噪声"
}
```

分类枚举：`keys` 键盘、`pluck` 拨弦、`bowed` 弓弦、`brass` 铜管、`woodwind` 木管、`percussion` 打击、`synth` 合成、`drum` 鼓组。

`preview.wav` 限制：`duration` 0.2–4s，`note` 需在音域内，否则 `40003`。响应 `Cache-Control: no-store`。

## 6. 项目（每个乐曲即一个项目）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/projects` | `q`、`page`、`size`、`sort`（默认 `-updated_at`） |
| POST | `/api/v1/projects` | 新建，body 可含 `title`、`template_id`、`tempo`(30-240)、`bars`(1-128) |
| GET | `/api/v1/projects/{id}` | 含完整 `score` |
| PUT | `/api/v1/projects/{id}` | 保存（乐观锁 + 版本快照） |
| DELETE | `/api/v1/projects/{id}` | 级联删除版本与渲染文件 |
| POST | `/api/v1/projects/{id}/duplicate` | 复制为“标题 (副本)” |
| GET | `/api/v1/projects/{id}/versions` | 版本列表（不含 score） |
| POST | `/api/v1/projects/{id}/versions/{version}/restore` | 回滚，生成新版本号 |
| GET | `/api/v1/projects/{id}/export` | `format=json|midi`，`midi` 返回 `audio/midi` |
| POST | `/api/v1/projects/import` | multipart `file`（JSON 乐谱或 `.mid` MIDI，≤2MB；MIDI 按音符/音色/速度/拍号/鼓组原样还原） |

### 6.1 列表项

```json
{ "id": 18, "title": "夜曲草稿", "tempo": 96, "bars": 16, "track_count": 4,
  "duration_sec": 40.0, "instrument_ids": ["keys_piano_grand","bowed_violin"],
  "version": 7, "is_template": false,
  "created_at": "2026-12-18T10:00:00Z", "updated_at": "2026-12-19T07:20:00Z" }
```

### 6.2 新建

`POST /api/v1/projects`

```json
{ "title": "未命名乐曲", "template_id": 3 }
```

缺省创建 1 轨钢琴、16 小节、96 BPM、4/4 的空乐谱。返回 `201` + 详情。

### 6.3 保存

`PUT /api/v1/projects/{id}`

```json
{ "version": 7, "title": "夜曲草稿", "note": "调整第二段和声", "score": { "schema": "score/v1", "...": "见文档 06 §5" } }
```

- 服务端重算 `tempo/bars/track_count/duration_sec/instrument_ids`。
- 成功 `data = { "version": 8, "updated_at": "..." }`。
- `40902` 版本冲突（附 `details.current_version`）；`40901` 使用禁用乐器；`42201` 超限。

### 6.4 删除

`DELETE /api/v1/projects/{id}` → `204`；模板曲（`is_template=1`）返回 `40301`。

## 7. 渲染（导出 / 试听）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/renders` | 导出渲染，body：`project_id`、`format`(wav/mp3)、`sample_rate`(44100/48000)、`include_metronome` |
| POST | `/api/v1/renders/preview` | 服务端试听渲染（编辑器已改用浏览器实时合成，此接口保留给脚本/兼容用途），body：`score` 内联 + `max_seconds`≤60 |
| GET | `/api/v1/renders` | `project_id`、`kind`、`status`、分页 |
| GET | `/api/v1/renders/{job_id}` | 单任务状态（轮询） |
| GET | `/api/v1/renders/{job_id}/download` | 附件下载 |
| DELETE | `/api/v1/renders/{job_id}` | 删除记录与文件 |

创建成功 `202`：

```json
{ "code": 0, "message": "ok", "data": {
  "job_id": "9f3c2a...", "status": "pending", "progress": 0, "kind": "export"
}, "request_id": "..." }
```

轮询：

```json
{ "job_id": "9f3c2a...", "status": "running", "progress": 45,
  "kind": "export", "format": "mp3",
  "duration_sec": 0, "file_size": 0, "error": null,
  "url": null, "created_at": "..." }
```

完成后：`status=done`、`url="/files/renders/9f3c2a....mp3"`、`duration_sec`、`file_size`。

限额：时长 > `max_render_seconds` → `42201`；同用户 `pending/running` ≥2 → `42902`；乐器禁用 → `40901`。

下载头：`Content-Disposition: attachment; filename="<曲名>_<yyyymmdd-HHMM>.<ext>"`（非 ASCII 用 `filename*=UTF-8''` 形式）。

## 8. 录音

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/recordings` | multipart：`file`（必填）、`title`、`duration_sec` |
| GET | `/api/v1/recordings` | 分页列表 |
| GET | `/api/v1/recordings/{id}` | 详情 |
| GET | `/api/v1/recordings/{id}/stream` | 受控流（支持 Range，供 `<audio>` 播放） |
| PATCH | `/api/v1/recordings/{id}` | 改标题 |
| DELETE | `/api/v1/recordings/{id}` | 删除文件与记录 |

允许：`webm/ogg/wav/mp3/m4a`，≤ `max_upload_mb`。服务端校验扩展名 + 魔数（`EBML`/`RIFF`/`OggS`/`ID3`/`ftyp`），不合法 `40005`。

## 9. AI 生成

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/ai/status` | Provider、是否可用、是否降级模式、风格与可用乐器 |
| POST | `/api/v1/ai/compose` | 自然语言生成完整乐谱，成功后自动创建项目并返回 `project_id` |
| POST | `/api/v1/ai/chat` | 对话式生成/改谱，`text/event-stream` 流式返回（必须先有项目） |
| GET | `/api/v1/ai/chat/history?project_id=` | 项目对话记录（按时间正序，最多 100 条） |
| POST | `/api/v1/ai/variation` | 对已有工程做变奏 |
| POST | `/api/v1/ai/harmonize` | 为旋律轨配和声/伴奏 |
| GET | `/api/v1/ai/history` | 本人生成记录（分页，prompt 截断 200 字） |

### 9.0 对话式改谱（SSE）

`POST /api/v1/ai/chat`

```json
{
  "project_id": 12,
  "messages": [{"role": "user", "content": "把第二轨改成断奏"}],
  "settings": {"style": "流行", "bars": 16, "instruments": ["keys_piano_grand"]}
}
```

- `project_id` **必填**：AI 只修改已有项目；不存在/不属于本人返回 4xx。
- 响应为 `text/event-stream`：`start` → 多个 `delta`（`{"text": "..."}`）→ `done`（`{"project_id", "title", "score", "warnings"}`）或 `error`（`{"message", "kind", "raw"}`）。
- 用户消息与 AI 完整回复会写入 `ai_chat_messages`，页面重新打开时通过 history 接口恢复。
- 上游若忽略 `stream=true` 返回整段 JSON，服务端会按 80 字符切片继续推送，前端仍有过程反馈。
- 客户端中断连接即视为取消，服务端释放并发占用。


### 9.1 状态

```json
{ "provider": "deepseek", "model": "deepseek-chat", "available": true,
  "degraded": false, "styles": ["流行", "摇滚"], "provider": "deepseek", "available": true,
  "styles": ["流行","古典","爵士","电子","国风","Lo-Fi","电影感","儿童"] }
```

### 9.2 作曲

`POST /api/v1/ai/compose`

```json
{
  "prompt": "轻快的夏日清晨，钢琴为主，弦乐铺底",
  "style": "流行", "key": "C", "mode": "major",
  "tempo": 104, "bars": 16,
  "instruments": ["keys_piano_grand", "bowed_strings_ensemble"],
  "structure": "intro-verse-chorus"
}
```

成功（同步返回，最长 90s）：

```json
{ "code": 0, "message": "ok", "data": {
  "score": { "schema": "score/v1", "settings": {...}, "tracks": [...] },
  "meta": { "provider": "deepseek", "model": "deepseek-chat",
            "latency_ms": 8123, "degraded": false, "notes": "16 小节，2 轨" }
}, "request_id": "..." }
```

失败：`50201` 上游不可用、`50202` 无法解析（已重试 2 次）。解析失败时响应体带 `details: {kind: "parse", raw: "<模型原始输出，最多 4000 字>"}`，前端在结果区展示原文并支持复制；完整原文写入日志。

### 9.3 变奏

`POST /api/v1/ai/variation` → `{ "project_id": 18, "scope": "melody", "strength": 0.6 }`
返回结构与作曲一致，前端选择"另存为新工程/覆盖"。

### 9.4 配和声

`POST /api/v1/ai/harmonize` → `{ "project_id": 18, "track_id": "trk_1", "style": "古典" }`
返回完整新乐谱（原轨保留，新增伴奏轨）。

## 10. 本地设置

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/settings/info` | 版本、磁盘占用、AI 可用状态 |
| GET | `/api/v1/settings` | 全量设置（API Key 掩码 `****abcd`） |
| PUT | `/api/v1/settings` | 批量更新白名单键 |
| POST | `/api/v1/settings/test-ai` | 发一条最小请求，返回 `{ok, latency_ms, message}`；请求体可带 `ai_provider/ai_base_url/ai_model/ai_api_key/ai_timeout_sec` 临时覆盖（不落库） |
| GET | `/api/v1/settings/instruments` | 乐器启用状态 + 排序 |
| PATCH | `/api/v1/settings/instruments/{id}` | `{ "enabled": false, "sort_order": 10 }` |
| GET | `/api/v1/settings/renders` | 渲染任务列表 `status`、分页 |
| POST | `/api/v1/settings/renders/{id}/retry` | 重试失败任务（重置 attempts） |
| DELETE | `/api/v1/settings/renders/{id}` | 清理任务与文件 |
| POST | `/api/v1/settings/maintenance/cleanup` | `{"scope":"previews|orphans|tmp"}` |
| GET | `/api/v1/settings/soundfont` | 音源状态：`installed/enabled/file/size_mb/presets/samples/download` |
| POST | `/api/v1/settings/soundfont/download` | 后台下载 GM SoundFont（可传 `url`），状态轮询上一条 |
| POST | `/api/v1/settings/soundfont/upload` | multipart 上传 `.sf2`，字段名 `file` |
| DELETE | `/api/v1/settings/soundfont` | 删除已安装音源 |

可写键：`ai_provider`、`ai_base_url`、`ai_model`、`ai_api_key`、`ai_timeout_sec`、
`ai_auto_fallback`、`use_soundfont`、`max_upload_mb`、`max_render_seconds`。不存在站点名称、公告、配额等平台字段。

`GET /settings/info` 示例：

```json
{ "version": "1.0.0",
  "storage": { "renders_bytes": 91234567, "recordings_bytes": 12345, "db_bytes": 456789 },
  "ai": { "provider": "deepseek", "available": true } }
```

## 11. 系统

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/system/health` | `{status, name, version, db, ffmpeg, ai, uptime_sec}` |
| GET | `/api/v1/system/config` | `{app_name, version, max_upload_mb, max_render_seconds}` |

```json
{ "status": "ok", "version": "1.0.0",
  "db": "ok", "ffmpeg": "6.1.1", "ai": { "provider": "deepseek", "available": true },
  "uptime_sec": 3600 }
```

## 12. 受控文件流

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/files/renders/{file_name}` | 仅 `done` 状态的渲染文件；`file_name` 必须匹配 `^[a-f0-9]{32}\.(wav|mp3)$`，否则 404 |
| GET | `/api/v1/recordings/{id}/stream` | 本地访问，支持 Range |

**禁止**直接暴露 `data/` 静态目录。

## 13. 请求示例

```bash
# 健康检查
curl -s http://localhost:8000/api/v1/system/health

# 新建项目
curl -s -X POST http://localhost:8000/api/v1/projects \
  -H 'Content-Type: application/json' -d '{"title":"我的乐曲"}'

# 保存乐谱
curl -s -X PUT http://localhost:8000/api/v1/projects/1 \
  -H 'Content-Type: application/json' \
  -d '{"version":1,"score":{"schema":"score/v1","settings":{"tempo":96,"time_signature":[4,4],"bars":8},"tracks":[]}}'

# AI 作曲（无 Key 时自动本地生成）
curl -s -X POST http://localhost:8000/api/v1/ai/compose \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"轻快的钢琴小品","style":"流行","bars":8}'

# 渲染
curl -s -X POST http://localhost:8000/api/v1/renders \
  -H 'Content-Type: application/json' \
  -d '{"project_id":1,"format":"mp3","sample_rate":44100}'

# 轮询
curl -s http://localhost:8000/api/v1/renders/<job_id>
```

## 14. 变更记录

| 版本 | 变更 |
| --- | --- |
| v1.0 | 首次定义：账户、乐器、曲目、渲染、录音、AI、管理、系统、文件流共 9 组 |
| v2.0 | 移除账户体系（注册/登录/Token/用户管理），改为本地单用户；接口组调整为 7 组；`/admin` 改为本地设置 |
| v3.0 | 软件化：设置接口改为 `/api/v1/settings`；移除概览与操作日志；移除 AI 配额；项目创建支持 `tempo/bars` |
