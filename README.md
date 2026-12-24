# AI 情报工作台

当前为阶段 5。每天北京时间 08:00 计划运行采集、GitHub 热门、标注、事件归并并发布 [今日总览](https://fengj2075-boop.github.io/ai-intel-workspace/)。

## 阶段 5 今日总览

前端使用原生 HTML、CSS、JavaScript，无构建步骤。Pages 首页读取同站 data/ 下的 items、events、github_hot、run_log、status 五个 JSON 文件。支持中英文与双语切换、搜索当日事件、查看原文和切换热门/新兴项目。语言偏好保存在浏览器本地，存储不可用时仍可切换。收录链接仅展示占位提示。

今日新条目按 fetched_at、今日新事件按 first_seen_at 判断，日期均以北京时间为准。待核实统计全部未确认事件。来源正常数取 13 个订阅源各自最近的运行记录，同日取最后一条。右栏运行详情列出五步结果、来源明细和待人工处理的条目。来源名称和 ID 对照表维护在 web/dashboard.js 中，变更订阅名单时需同步更新。

本地预览时从仓库根目录执行以下命令，仅将网页和公开数据暂存到 .cache/preview，不会采集数据或调用 Gemini。打开 [本机预览](http://127.0.0.1:8080/)，用 Ctrl+C 停止。

```powershell
python -m scripts.daily preview
python -m http.server 8080 --bind 127.0.0.1 --directory .cache/preview
```

本机 Chrome 截图见 [桌面](docs/screens/desktop.png) 和 [手机](docs/screens/mobile.png)。截图工具不参与部署。

## 阶段 4 GitHub 热门

- 编辑 [关注名单](data/repos.csv) 中的 repo（owner/repo）和 tag，或编辑 [搜索条件](data/github_queries.csv) 的 query。仅使用官方 REST。每条搜索取近 30 天推送、公开且未归档的 Star 前 5 个仓库，合并名单并去重。标签来自名单与命中的查询。latest_release 是最新正式版本的标签，无版本或查询失败时为 null。
- 在 Python 3.12 环境执行 `python scripts/github_hot.py`，再执行一次 `python scripts/label.py`。本机 GitHub 请求匿名，Actions 仅在 GitHub 步骤使用内置 GITHUB_TOKEN。无需个人令牌。403 或 429 时跳过本轮同类后续请求。run_log 中 github:search-* 的 error 字段兼作额度诊断，search_remaining 与 core_remaining 分开，判断成败以 status 为准。
- [快照](data/stars_history.csv) 按 UTC 日期和仓库名去重，保留当天首次记录。增长用当前 Star 总数减去 6 到 8 天前最接近一周的真实快照，依次选 7、6、8 天前。窗口内无记录则为 null，不估算或插值。先排有增长数据的仓库，再排缺少历史的项目，同分看 Star 总数和最近更新时间。新兴只筛选创建不足 90 天的项目。
- [热门数据](data/github_hot.json) 前五名缺少摘要或描述变更时，与新闻共用最多 4 批、每批最多 20 条，不新增 Gemini 预算。其余新闻留待下轮。只对超长或重复描述的条目使用共享重试，合格条目照常保存。结构损坏或编号错乱仍按批处理。未确认、未标为选题且仍在近 7 天范围的单条事件每天重新参加归并。

## 阶段 3 定时更新与排错

1. 打开 [Daily AI intelligence](https://github.com/fengj2075-boop/ai-intel-workspace/actions/workflows/daily.yml)，点 Run workflow，选择 main 并确认。定时表达式为 `0 0 * * *`（UTC），实际启动可能延迟。手动和定时共用并发组，同一时间只运行一轮。
2. 点击某次运行，再打开 daily 作业。Collect feeds 按来源打印结果，Label and merge events 显示请求数、标注结果和归并数量。标注入口内部执行 merge_events，共用一轮 Gemini 预算。仅此步骤读取 Actions Secret `GEMINI_API_KEY`。不要将密钥写入命令、日志或工作流文件。
3. 查看 [运行记录](data/run_log.json) 和 [五步状态](data/status.json)。部分订阅源失败仅警告，collect 为 partial。GitHub 独立记录，失败不阻断其他步骤。全部订阅源失败、标注或归并失败、提交或部署失败会标红，仍尽力保存和发布有效数据。最近成功更新时间指最近一次发布并通过线上核对的版本，页面显示北京时间。
4. Validate data 检测无效 JSON 或条目异常清空时回退条目和事件，保留可读日志，跳过部署并标红。Scan and commit data 失败时先检查密钥扫描及 contents 写权限。敏感内容不得推送。推送权限不足时以 Actions 日志为准。
5. Pages 来源设为 GitHub Actions。同一工作流将 web/index.html 作为首页，仅上传网页与公开 JSON，不发布待标注片段。若 Deploy Pages 或 Verify live 失败，检查 Pages 来源、github-pages 环境和 [线上状态](https://fengj2075-boop.github.io/ai-intel-workspace/data/status.json)。线上时间戳、运行编号及尝试次数须与本轮一致，持续不符则标红。仓库保留上次成功时间。
6. github-actions[bot] 先提交数据，线上核对后再写回最终状态。各次提交前均扫描密钥，差异为空则跳过。提交信息为 `data: daily update YYYY-MM-DD`（UTC）。新日志和新状态也算变化。排错后可重新手动运行，不要依赖机器人提交触发其他工作流。

先读 [仓库规则](AGENTS.md)、[设计方案](docs/design.md) 和 [终版原型](docs/prototype.png)。

## 目录

- `scripts/` 放采集、连通性探测和提交前检查。运行时只用 Python 3.12 标准库。
- `data/sources.csv` 启用 8 个 YouTube 频道和 5 个官方博客。保留阶段 0 的 GitHub 仓库示例并禁用。
- `tests/fixtures/` 只存公开响应中的必要字段、统计和错误类别，不存正文、请求头、密钥或完整报错。
- `web/status.html` 兼容旧链接，跳到首页右栏的来源运行状态。`prompts/label_v3.md` 保存当前标注规则。保留 v1、v2 用于历史对照。
- `.github/workflows/phase0.yml` 使用标准 Linux 运行器。只在工作流文件推入 main 或手动触发时执行。仓库内容只读，不使用 Gemini 密钥。

## 离线检查

本地和 Actions 固定使用 **Python 3.12.x**，补丁版本可不同。仓库根目录的 `.python-version` 指定 3.12。只用 pytest 做离线测试，探测脚本只用标准库。Windows 下先用已安装的 Python 3.12 解释器创建虚拟环境。

```powershell
python --version
# 只有上面显示 Python 3.12.x 才继续，否则换成 3.12 解释器的完整路径
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

在 Python 3.12 虚拟环境中执行以下命令。文本文件按 `.gitattributes` 统一为 LF，PNG 保留原始二进制数据。

```sh
python -m pip install -r requirements.txt
python -m pytest -q
git check-ignore .env .cache/example
python scripts/check_secrets.py
```

测试不联网。提交前在暂存后再执行一次检查。发现可疑内容就停止提交，检查器不打印命中的值。正则无法覆盖全部敏感信息，还需人工检查暂存内容。

## 阶段 1 采集

在已激活的 Python 3.12 环境下，从仓库根目录执行以下命令。无需登录、密钥或缓存。

```sh
python scripts/collect.py
```

来源表中只有 enabled 为 true 且 kind 为 youtube 或 blog 的行会被请求。频道 ID 已从公开频道页一次性解析，日常只读固定订阅源。要停用某一来源，把 enabled 改为 false。博客域名仅限当前名单，添加新域名须先核对官方出处并更新允许列表。

- 首次和日常运行都以启动时的 UTC 时间为准，只考虑最近 168 小时内发布的条目，包含时间边界，不接收未来时间。Atom 使用 published，RSS 使用 pubDate，缺失发布时间时不拿更新时间替代。
- 每个来源按发布时间从新到旧取最多 10 个不同链接，再与已有数据去重后追加。复跑不会补入相同订阅源的第 11 条。已经入库的历史记录不因超过 7 天而自动删除。
- 规范化链接时去掉片段和常见跟踪参数，保留视频 ID，按规范化 URL 的 UTF-8 字节计算 SHA-256。YouTube 在校验前将订阅源和条目中的 22 位频道 ID 补齐 UC 前缀，使用来源表中的 source_id 关联。
- 新条目标为 pending。简介去除 HTML、链接和邮件地址后最多保留 300 个字符；无简介时只用标题。脚本不读取字幕或文章正文。标注阶段应在成功时立即清空 pending_excerpt，采集器也会在保存时清理已标注条目的残留片段。
- `data/run_log.json` 按 UTC 日期和来源追加，同日运行多次保留多条。控制台 new 是新增数，skipped 是字段缺失或不合规则的条目数，重复项不计入这两个数字。再次运行只在来源有更新时新增。
- 每个 GET 请求超时 20 秒。YouTube 频道间隔 2.5 秒。网络故障、XML 解析失败和可重试的服务器错误最多尝试 3 次，分别等待 5 秒和 20 秒。有 Retry-After 的 HTTP 错误本轮跳过，HTTP 429 不重试。部分来源失败退出码为 0，全部失败为 1。避免多个进程同时写入同一目录。
- 每次提交前复核变更并执行 `python scripts/check_secrets.py`。真实采集与离线测试分开，`python -m pytest -q -s tests/test_collect.py::test_broken_feed` 可在临时目录复现损坏地址和正常源并存的情况。

## 阶段 2 标注与事件归并

使用 Python 3.12，先激活虚拟环境。已有环境变量 GEMINI_API_KEY 时只运行 `python scripts/label.py`。本机可从已忽略的 .env 加载单行变量，在 PowerShell 运行以下命令。请只使用未关联付费结算的免费项目。

```powershell
$env:GEMINI_API_KEY = ([IO.File]::ReadAllText((Join-Path $PWD '.env')).Trim() -split '=',2)[1]
try { python scripts/label.py } finally { Remove-Item Env:GEMINI_API_KEY }
```

- 使用 gemini-3.1-flash-lite，每轮合计最多 6 次请求。按发布时间倒序，最多 4 次常规标注，每次最多 20 条，共最多 80 条。另有 1 次常规归并。标注和归并共用 1 次额外重试，用于 JSON 或字段校验失败、HTTP 503。额度用完后留待下一轮。HTTP 429 停止本轮所有请求。
- 请求指定 responseMimeType 为 application/json，responseSchema 限定字段、编号、分数和标注条数。校验失败即使重试成功也会在 run_log.json 留下最多 500 字的脱敏诊断，仅显示结构、允许的字段名和短数字，隐藏自由文本。
- label_v3 面向普通读者，标题上限为中文 16 字、英文 8 词，摘要上限为中文 50 字（GitHub 40 字）、英文 25 词。事件使用首发条目的短标题。禁止跨条目推测产品类型或用途。每 20 条最多 2 条给 5 分，未满一批最多 1 条。若模型超额，按发布时间保留最新的最高分，其余回落到 4 分并输出调整数。
- 成功立即清除简介。每批最终失败才累计一次，仍为 pending 时保留片段供下次运行使用，无需 .cache。累计五次或发布超过 14 天即转 failed 并按版权规则删除片段。打开 [运行状态](https://fengj2075-boop.github.io/ai-intel-workspace/#status) 展开运行详情查看失败列表。仅人工决定后续处理。
- 归并近 7 天的已标注条目，按最早发布时间确定首发。先从条目英文标题或原标题提取产品、模型、公司、数字与专名候选，英文摘要只辅助模型理解，不算实体证据。模型输出 confidence 和 shared_entities，仅保留 high、组内首尾相隔不超过 72 小时且至少两个不同实体能在每条标题中核实的同一事件。单独共享主题不足以合并，未通过的条目各自成事件。保留已确认、选题和跨出窗口的事件。模型失败保留原事件文件。
- 离线回归命令为 `python -m pytest tests/test_merge_events.py -q`。74 条回放候选保存在 `tests/fixtures/merge-candidates-74.json`，编号对应提交 89f5142 中 items.json 按发布时间升序稳定排列后的序号（从 1 开始），不同于每日 7 天窗口内的编号。运行时只在作业输出中记录候选编号、置信度、已核实实体数和判定，不改变 events.json 字段。看板按 source_id 去重计数。
- run_log.json 用 label 和 merge 标识任务，new_count 记录成功标注数或新增事件 ID 数。merge-offline 为本次离线修正记录。下次运行自动重新选取 pending，按发布时间排序，积压时可能顺延。

## 阶段 0 手动摸底

使用有可用 TLS 证书库的 Python 3.12。每个指定目标请求一次，样例会覆盖同名 JSON，非零退出码表示至少有一项失败或跳过。时间用 UTC。阶段 1 日常采集不需要执行这些命令。

```sh
python scripts/probe.py yt-openai yt-openai-feed blog-openai blog-openai-feed repo-openai deepmind
python scripts/probe.py github release
```

GitHub 的两次请求均不带认证。剩余额度为零时，等待响应给出的重置时间。订阅源样例列出条目直接子字段的名称，去掉 XML 命名空间。首次 DeepMind 解析失败保留在 deepmind-first.json。

### Gemini 单次验证

先在 AI Studio 确认当前项目和模型仍有免费额度。每次运行先发一次模型列表请求，只有确认目标模型支持 generateContent 才发一次生成请求。可用 `python scripts/probe.py models` 单独检查列表。密钥只通过 x-goog-api-key 请求头发送，生成请求明确指定 application/json。请求内容仅为 `Reply only OK`。未配置环境变量时跳过。失败不自动重试。用量与剩余配额分别记录，空配额字段表示响应未提供相应信息。

已设置进程环境变量 `GEMINI_API_KEY` 时执行 `python scripts/probe.py gemini`。如仅在本机根目录 .env 中保存了单行配置，可在新的 PowerShell 会话执行以下命令。不要打印环境变量或上传 .env。

```powershell
$env:GEMINI_API_KEY = ([IO.File]::ReadAllText((Join-Path $PWD '.env')).Trim() -split '=',2)[1]
try { python scripts/probe.py gemini } finally { Remove-Item Env:GEMINI_API_KEY }
```

## 运行器验收

打开 [Phase 0 smoke](https://github.com/fengj2075-boop/ai-intel-workspace/actions/workflows/phase0.yml)，查看对应提交的 Verify runner 和 Offline tests 步骤。工作流验证 Python 3.12、离线样例和密钥检查，不向外部数据源或 Gemini 发出探测请求。

## 仅发布已验证数据

在 Actions → Daily AI intelligence → Run workflow 中选择 main，勾选「仅发布已验证数据」（deploy_only）。这会跳过订阅源、GitHub 采集和 Gemini，核验已提交的标题、摘要、事件成员和状态后沿用原有扫描、部署和线上核对。采集、标注和 GitHub 状态沿用上轮结果，更新时间为本次发布成功时间。定时任务及未勾选时仍执行完整流程。

本地可运行 `python -c "from scripts.daily import DATA, snapshot; snapshot(DATA)"` 检查发布数据。
