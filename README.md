# AI 情报工作台

当前为阶段 7。每天北京时间 08:00 计划运行采集、GitHub 热门、标注、事件归并并发布 [今日总览](https://fengj2075-boop.github.io/ai-intel-workspace/)。

## 架构和运行顺序

[每日工作流](.github/workflows/daily.yml) 按 UTC 00:00 调度，也支持手动执行。Python 3.12 先读取官方 RSS/Atom，再用 GitHub REST 更新项目和 Star 快照。两部分独立失败。标注脚本把缺摘要的前五名项目和待处理新闻放在同一预算里，校验后调用归并模块。数据检查和密钥扫描通过才允许机器人提交。Pages 只接收静态页面和五个公开 JSON，随后核对线上运行编号、尝试次数和成功时间。网页按北京时间显示。阶段 6 已取消，收录入口只作占位，不接收数据。

|文件|含义|
|---|---|
|data/sources.csv|官方订阅源的 ID、类型、地址、启用状态和来源可信度|
|data/items.json|原标题、链接、双语标题与摘要、分类评分、标注依据和重试状态|
|data/events.json|按条目 ID 分组、首发来源、时间、状态和选题标记|
|data/run_log.json|按 UTC 日期追加的来源结果、失败诊断和部分额度记录，一次运行会写多行|
|data/run_history.json|按 run_id 和 attempt 追加的调度、起止时间、步骤、模型请求次数和成败。只统计日常工作流。|
|data/status.json|最近运行的五步结果、运行编号、尝试次数和最近成功时间|
|data/repos.csv|主动关注的公开仓库和标签|
|data/github_queries.csv|发现热门项目的可编辑主题查询|
|data/github_hot.json|排名、仓库信息、版本、增长及前五名摘要|
|data/stars_history.csv|按 UTC 日期和仓库去重的 Star 实测值|

### 在 GitHub 添加来源

1. 打开 [来源表](data/sources.csv)，选 main 分支，点铅笔编辑。复制同类型的一行，保持表头和列顺序，含逗号的字段用双引号包起来。
2. 分配唯一且稳定的 id，频道以 yt- 开头，博客以 blog- 开头。填写 name、kind、公开主页 url、官方订阅 feed_url、source_type 和 enabled。note 只能写公开信息。先填 false。
3. YouTube 使用核实过的 UC 开头的频道 ID，对照现有行填写固定订阅源。博客只允许 scripts/collect.py 中 BLOGS 列出的官方域名。新域名需先核实官方地址并按仓库规则确认。验证能解析后再设为 true。
4. 同步修改 web/dashboard.js 的 sources 名称表和统计卡来源总数（当前 13），否则页面无法正确统计新增或停用的来源。用分支提交并检查差异，按 AGENTS.md 扫描后合入 main。下一轮检查来源日志。关注 GitHub 项目请用 repos.csv。

### 状态、故障和免费额度

打开看板右栏「来源运行状态」及「运行详情」。在 Actions 的 Daily AI intelligence 中按运行编号查同一轮日志。状态表示最终结果，重试前的错误仍会留在历史日志中。

- 标注步骤有成功也有最终失败时显示「部分失败」并发出警告，合格结果继续提交。重试后全部合格或无待处理且归并成功时显示正常。全部失败、归并失败或步骤异常记失败。未进入本轮预算的排队条目不计失败。
- 频道 503 或 XML 错误先看具体来源，自动退避后仍失败会记日志。429 当轮不再请求该受限接口。检查 URL、来源配置和下轮结果，避免密集重跑。
- 标注 400 检查 JSON 结构和 Content-Type。401/403 检查 Actions 密钥是否配置，勿贴密钥。429 等免费额度恢复。输出字段不合格查脱敏诊断及 retry_count。JSON 归零、扫描失败、推送权限与 Pages 故障见下方阶段 3。
- 项目仅使用免费服务。每天正常一轮 Gemini 最多 6 次是代码上限，服务商可用量以实际项目为准。没有额度就保留待处理状态，不开通付费。GitHub 搜索与普通接口分开看剩余额度，403/429 时跳过受限请求。公开仓库使用标准运行器，不依赖收费服务。

## 阶段 7 质量抽查与收尾

在 Python 3.12 虚拟环境中从仓库根目录执行。以下命令不采集、不调用模型、不部署。

```sh
python scripts/sample_audit.py
python scripts/sample_audit.py --score 2026-12-25
python scripts/weekly_digest.py
python scripts/project_stats.py
python -m pytest -q -s tests/test_pipeline.py
```

- 文件名按北京时间取日。评分日期换成实际抽查日。三个 CSV 都在 docs/，用 UTF-8 打开，保留表头和列顺序，保存为 CSV。文件默认被 Git 忽略，勿提交私人备注。同日文件存在时不会覆盖，若要重新生成请先移走原文件。
- audit_ 日期表随机取 30 条已标注新闻。对照原文检查事实、分类和评分，填写正确、基本正确或错误。摘要有原文没有的事实就在是否编造栏填是，否则填否。translation_ 日期表另取 20 条不重复新闻，检查中英文标题和摘要是否一致，填是或否。数量不足会显示实取数。
- merge_audit_ 日期表中，历史拒绝提议按组去重，每个组仅一行。任意两条应合并而未合并时填是，备注写清涉及的成员。另列至多 10 对同 UTC 发布日、不同事件、标题包含相同公司名的对照。匹配原标题及两种模型标题，谷歌和英伟达分别与 Google 和 NVIDIA 归一。只查标题，不用来源名、摘要或产品名推断。两类分别计分。可用 --prior-events 传入旧事件 JSON，只为已退回 pending 的历史独立条目证明它曾经单独成组，匹配它时仅看原标题，并在表内注明。历史候选仅来自已存的 74 条回放，结果不能外推到全部提议。
- 正确率和基本正确率分别计算两种互斥选项的占比。编造率、翻译一致率、漏合并率各算对应栏中「是」的比例。每项只用该栏已填答案作分母，空表不报百分比，非法选项会报错。抽查表仅抽 labeled，填写前后均留本地，公开提交只包含汇总结果。
- 周简报 digest_ 日期.md 按运行时刻向前 7×24 小时筛选已标注新闻，取评分至少 4 的条目与窗口内含至少两个不同来源的事件的并集。一个事件只列一次，保留各报道的双语摘要和链接。只生成草稿，不自动发布。
- 项目指标仅使用 data/。日志去重日期包含本地测试和手动运行，不代表连续上线天数。定时成功率按 run_history.json 中 schedule 的成功尝试数除以其总尝试数。历史六次由 GitHub Actions 运行信息和作业日志补录，旧运行以 GitHub 结论为准。新运行的时间从记录起点到最终状态落盘，计数包括重试和请求错误。未执行的标注为 0。缺失计数则不报告累计总数。本地操作和其他工作流不计入。若运行器中断或无推送权限，仓库可能缺记录，须与 Actions 复核。
- 集成回归在 pytest 临时目录运行，使用留存响应和模拟正文，阻断 Python 外部连接。若本机已有 Node.js，同步用内置模块运行每日看板脚本，未安装则提示跳过 JS 检查。无需浏览器或额外依赖。详情见[核验记录](docs/verification.md)。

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
3. 查看 [运行记录](data/run_log.json) 和 [五步状态](data/status.json)。部分订阅源失败仅警告，collect 为 partial。GitHub 独立记录，失败不阻断其他步骤。全部订阅源失败、标注整步失败或归并失败、提交或部署失败会标红，仍尽力保存和发布有效数据。最近成功更新时间指最近一次发布并通过线上核对的版本，页面显示北京时间。
4. Validate data 检测无效 JSON 或条目异常清空时回退条目和事件，保留可读日志，跳过部署并标红。Scan and commit data 失败时先检查密钥扫描及 contents 写权限。敏感内容不得推送。推送权限不足时以 Actions 日志为准。
5. Pages 来源设为 GitHub Actions。同一工作流将 web/index.html 作为首页，仅上传网页与公开 JSON，不发布待标注片段。若 Deploy Pages 或 Verify live 失败，检查 Pages 来源、github-pages 环境和 [线上状态](https://fengj2075-boop.github.io/ai-intel-workspace/data/status.json)。线上时间戳、运行编号及尝试次数须与本轮一致，持续不符则标红。仓库保留上次成功时间。
6. github-actions[bot] 先提交数据，线上核对后再写回最终状态。各次提交前均扫描密钥，差异为空则跳过。提交信息为 `data: daily update YYYY-MM-DD`（UTC）。新日志和新状态也算变化。排错后可重新手动运行，不要依赖机器人提交触发其他工作流。

先读 [仓库规则](AGENTS.md)、[设计方案](docs/design.md) 和 [终版原型](docs/prototype.png)。

## 目录

- `scripts/` 放采集、连通性探测和提交前检查。运行时只用 Python 3.12 标准库。
- `data/sources.csv` 启用 8 个 YouTube 频道和 5 个官方博客。保留阶段 0 的 GitHub 仓库示例并禁用。
- `tests/fixtures/` 只存公开响应中的必要字段、统计和错误类别，不存正文、请求头、密钥或完整报错。
- `web/status.html` 兼容旧链接，跳到首页右栏的来源运行状态。`prompts/label_v4.md` 保存当前标注规则。保留 v1、v2、v3 用于历史对照。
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
- 请求指定 responseMimeType 为 application/json，responseSchema 限定字段、编号和分数，本地核对标注条数。校验失败即使重试成功也会在 run_log.json 留下最多 500 字的脱敏诊断，仅显示结构、允许的字段名和短数字，隐藏自由文本。
- label_v4 面向普通读者，标题上限为中文 16 字、英文 8 词，摘要上限为中文 50 字（GitHub 40 字）、英文 25 词。事件使用首发条目的短标题。禁止跨条目推测产品类型或用途。每 20 条最多 2 条给 5 分，未满一批最多 1 条。超额部分拒收并重试，不修改评分。可信度与来源档案不符也拒收。标题、摘要、分类和评分等只准保留校验通过的原始字段，禁止手工补写。成功记录 labeled_by 模型名和 prompt_version。
- 成功立即清除简介。每批最终失败才累计一次，仍为 pending 时保留片段供下次运行使用，无需 .cache。模型失败保持 pending，次数和原因如实保存。首次处理时已超过 14 天且从未尝试过的输入按过期规则处理。打开 [运行状态](https://fengj2075-boop.github.io/ai-intel-workspace/#status) 展开运行详情查看失败列表。仅人工决定后续处理。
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


## v4 标注与运行预算

标注使用 [label_v4](prompts/label_v4.md)。要求标题有具体主体和动作，摘要优先用日常说法。校验会拒绝指定的空泛标题和没有短解释的行话。自动规则无法保证语义正确，仍需对照原文抽查。整库重标未通过时保留此前合格的 v3 模型结果，不把它们改标为 v4。没有合格旧版的新闻继续排队，原始输入无法恢复的条目保持失败。

完整手动运行可以在 Actions 设置 gemini_limit 为 2 至 6，含失败请求和重试，至少为归并预留 1 次。设为 2 时最多执行一批标注和一次归并。定时运行默认仍是 6。发布模式跳过全部模型调用。核验历史时按 run_id 和 attempt 查找 data/run_history.json，对照同一次作业 Label and merge events 打印的 requests 总数。历史在部署核验后写回仓库，不属于 Pages 的五个公开数据文件。
