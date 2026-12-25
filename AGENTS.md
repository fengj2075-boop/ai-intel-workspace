# AI 情报工作台:仓库规则(Codex 开工前必读)

## 项目目标
每天自动汇总 YouTube 频道、AI 公司官方博客和 GitHub 上的最新 AI 信息,生成中英对照摘要并按事件归并,在静态网页看板里展示。设计见 docs/design.md,界面以 docs/prototype.png 为准。

## 硬性约束(违反即返工)
1. 全部免费:不使用任何付费服务或付费接口,不引入需要绑定银行卡的服务。
2. 只接官方渠道:YouTube 频道订阅源、公司官方博客订阅源、GitHub 官方 REST API。
3. 严禁接入或抓取 X、Instagram、Facebook、TikTok、Reddit、LinkedIn;严禁使用登录凭证、cookie、无头浏览器、代理池,或任何绕过限流的做法。
4. 密钥只放 GitHub Secrets(本机用 .env,且 .env 写进 .gitignore)。不得出现在代码、日志、提交记录和数据文件里。
5. 版权与肖像:只保存原文链接和 AI 用自己的话写的摘要,不保存整段原文(唯一例外:待标注条目的 pending_excerpt,不超过 300 字,标注成功后清空);界面不使用真人头像和公司 logo,来源图标用字母方块。
6. 摘要:标题中文最多 16 字、英文最多 8 词，摘要中文最多 50 字（GitHub 40 字）、英文最多 25 词;每条必须带原文链接。
7. 不扩大范围:设计文档里“不做”的事一律不做。需要新增依赖、改数据结构或改方案时,先在汇报里提问,不要自行决定。
8. 不编造:URL、接口字段、额度、限制,先实际请求或查官方文档;验证不了的写进汇报的“未验证”项。
9. 公开仓库隐私:仓库和网页都是公开的。data/、日志、公开 CSV 里不得出现私人备注、私人链接、密钥或请求头;日志里凡是密钥、令牌一律脱敏;提交前运行 scripts/check_secrets.py(自写的正则检查),命中就中止提交。

10. 标题、摘要、分类、评分、可信度等所有由流水线生成的内容字段，只能逐字采用通过校验的模型输出。任何情况下不得手写、改写、补写、自动降分或用默认值代填。事件标题仅复制通过校验的首发条目标题。模型失败的条目始终保持 pending，保留合法输入片段，如实记录原因和次数，不得伪造模型或提示词来源。只有成功才写 prompt_version 和 labeled_by（实际模型名）。原始输入无法恢复时按指挥官明确授权标记 failed。时间戳、标识、计数和状态由程序据实记录。

## 技术约定
- 每轮 Gemini 请求合计最多 6 次，包括最多 4 次常规标注（每批最多 20 条）、1 次常规归并，以及两项共用的 1 次重试（格式校验失败或 HTTP 503）。HTTP 429 立即停发。使用 JSON 结构化输出，校验失败时仅在运行记录保留脱敏后最多 500 字的诊断。
- 采集与处理用 Python 3;网页用原生 HTML、CSS、JavaScript,不引入需要构建的框架(要用先征得同意)。
- 依赖尽量少,写进 requirements.txt 并说明用途。
- 数据放 data/,JSON 或 CSV,UTF-8;时间统一存 UTC,显示时换算成北京时间。
- 每个来源独立运行、独立失败:一个来源失败不能让整个任务失败,失败原因写入运行记录。
- 同一链接不重复入库,以规范化后的链接(去掉 utm 等跟踪参数)为键。
- 重要逻辑写 pytest 测试;涉及网络的部分用保存的样例响应测试,测试里不调用真实接口。

## 数据结构
- 来源档案(data/sources.csv):id, name, kind(youtube|blog|github_repo), url, feed_url, source_type, enabled, note
- 条目(data/items.json):id, source_id, url, title, published_at, fetched_at, headline_zh, headline_en, summary_zh, summary_en, info_type, relevance, credibility, collect_method(auto|manual), status(pending|labeled|failed), prompt_version, labeled_by, summary_basis(title|description), pending_excerpt, retry_count, last_error, labeled_at
- 事件(data/events.json，双语标题取首发条目的 headline_zh 和 headline_en):event_id, title_zh, title_en, first_source_id, first_seen_at, item_ids, status(待核实|已确认), topic_candidate
- 运行记录(data/run_log.json):date, source_id, status(success|failed), new_count, error
- 工作流历史(data/run_history.json):run_id, attempt, trigger(schedule|workflow_dispatch), started_at, finished_at, steps, gemini_requests, success
- 固定标签:信息类型 = 新模型与产品发布 | 论文与技术观点 | 融资与人事变动 | 政策与行业争议 | 其他;来源类型 = 官方发布 | 本人发布 | 媒体转述 | 传闻待核实

## 完成的定义
- 代码已提交,本地运行成功并保留命令原始输出;
- 新增逻辑有测试且全部通过;
- README 更新了运行方法;
- 按下面的格式写汇报。

## 汇报格式(每个阶段结束必须按此输出)
1. 做了什么(不超过 5 条)
2. 怎么验证的(命令和关键输出,原样粘贴,不要概述)
3. 没做到或遗留的问题
4. 未验证的假设(接口额度、订阅源地址、行为差异等)
5. 需要用户做的事(账号、密钥、名单等,逐条列出)
6. 下一阶段开始前需要指挥官确认的问题
