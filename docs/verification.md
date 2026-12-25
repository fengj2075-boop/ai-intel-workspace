# 阶段 7 核验记录

2026-12-25，依据本地快照 858dccd、留存样例、历次运行记录和本次离线测试。这里的“已验证”只覆盖列出的版本和范围。阶段 6 已取消。

|问题|状态|依据与边界|
|---|---|---|
|Python 3.12 和 Actions 运行器是否可用|已验证|本地 pytest 全套通过，[早期运行证据](../tests/fixtures/actions.json) 和 [每日任务](https://github.com/fengj2075-boop/ai-intel-workspace/actions/runs/51475209684) 已成功。|
|13 个来源的地址、频道 ID 和解析是否可用|已验证|[运行记录](../data/run_log.json) 在 12 月 24 日列出 8 个频道及 5 个博客成功，频道 UC 前缀和 XML 字段另有离线测试。|
|DeepMind 首次 XML 异常的根因|仍未验证|[首次](../tests/fixtures/deepmind-first.json) HTTP 200 但解析失败，[复测](../tests/fixtures/deepmind.json) 解析到 100 项，无法从保留字段还原原因。|
|YouTube 503 服务端原因及退避能否长期降低错误率|仍未验证|12 月 23 日曾有失败，24 日成功。间隔、退避和 429 分支有测试，但没有长期对照。|
|阶段 0 Gemini 模型名、请求头和有效 JSON 请求|已验证|[模型列表](../tests/fixtures/models.json)、[400 对照](../tests/fixtures/gemini-400.json)、[成功样例](../tests/fixtures/gemini.json) 与 test_gemini_headers_and_order。旧报错表明请求体被当作查询参数解析。|
|v3 首次 HTTP 400 的精确原因及自动生成稳定性|仍未验证|简化结构后成功，但未保存首次错误详情。83 条中有 43 条由 Codex 补写，其余也有改写，无法据此证明下一轮的质量。|
|多条部分失败、全失败、重试恢复和归并失败的状态|已验证|test_label_state、test_dashboard_payload_and_status 和 test_offline_pipeline 覆盖本地执行、打包文件和 JS 显示。|
|本次状态变更在真实 Actions 和 Pages 的行为|仍未验证|本轮未推送、未触发、未部署。|
|校验、重试、过期及缓存丢失后能否继续处理|已验证|[离线标注测试](../tests/test_label.py) 覆盖超长逐条重试、缺字段、429、503、缓存丢失、过期及第五次失败。|
|旧金融版案例最后一次模型响应是否建议合并|仍未验证|旧记录只保留部分失败响应，无法还原最后一次提议。旧规则交并比可复算为 4/10。|
|新规则是否合并金融版并去重来源|已验证|[候选](../tests/fixtures/merge-candidates-74.json)、test_replay_five_model_proposals、[事件数据](../data/events.json) 及看板按 source_id 去重。|
|专名别称、小写词、同一事件不同表达是否仍有漏合并或误合并|仍未验证|原文标题的实体匹配有局限。10 对抽查来自 2 组历史拒绝记录，9 对来自 Lyria，1 对来自 GPT-Ada，不能代表全体。|
|是否有实际定时触发，是否能手动及仅发布|已验证|[定时运行](https://github.com/fengj2075-boop/ai-intel-workspace/actions/runs/51475209684) 北京时间 12 月 24 日 08:40，[手动执行](https://github.com/fengj2075-boop/ai-intel-workspace/actions/runs/51273889752)，[仅发布](https://github.com/fengj2075-boop/ai-intel-workspace/actions/runs/51499141699) 跳过采集和标注。|
|定时准点率、并发排队、线上故障恢复、长期运行器兼容性|仍未验证|有并发配置和本地故障测试，但未做线上并发及故障注入。一次部署成功不能证明未来组件兼容。|
|四个 GitHub 仓库及三条搜索、搜索和普通额度分别记录|已验证|[12 月 24 日记录](../data/run_log.json) 中四次仓库和三次搜索均成功，search_remaining 依次为 29、28、27。30 天活跃窗口和每主题 5 个为项目设置，见 github_hot.py。|
|GitHub 403、429 及 6 至 8 天快照选择逻辑|已验证|[离线测试](../tests/test_github_hot.py) 用模拟响应验证限流跳过、同日去重、缺值、负增长及 6、7、8 天选择。|
|真实跨周增长、真实限流时长及搜索条件的长期效果|仍未验证|[快照](../data/stars_history.csv) 只有 12 月 23 日、24 日。未主动触发服务端限流或验证搜索结果覆盖率。|
|Gemini 免费额度、长期免费可用性、累计请求数及完整定时成功率|仍未验证|Gemini 样例的 quota 为空，项目请求预算不等于服务商额度。日志没有完整触发类型和逐次调用数。|
|桌面及手机宽度布局、页面状态、线上文件一致性|已验证|[桌面](screens/desktop.png) 和 [移动视口](screens/mobile.png) 为既有 Windows Chrome 本地截图。上次上线后核对过 78 条新闻、75 个事件和 17 个项目。本轮仅在离线模拟 DOM 中测试日报。|
|实体手机、Safari、不同缩放和字体、远程截图、长期数据量下的性能|仍未验证|既有截图只覆盖本地视口，未执行远程截图、实机或大规模压力测试。|
|标注正确率、编造率、翻译一致率、漏合并率、GitHub 用途说明语义|仍未验证|待人工对照原文。当前样本来自改写后的成品，不能视为纯模型准确率或版本提升幅度。|
|连续使用 7 天、连续自动运行 14 天、两期简报发布和 10 名读者|仍未验证|[设计目标](design.md) 需要使用、发布与读者证据。现有日志仅含 3 个 UTC 日期，草稿不计发布。|
