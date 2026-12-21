# AI 情报工作台:项目设计方案(自动化版)

2026年12月21日 · @jia f

## 项目概述

这是一个零预算、尽量自动化的网页版 AI 情报工作台:每天自动汇总 YouTube 频道、AI 公司官方博客和 GitHub 上的最新 AI 信息,生成中英对照摘要,在网页看板里按事件浏览。界面以终版原型图为准。

用途有三个:自己追踪前沿动态、给内容创作找选题、作为求职作品展示。

我的假设是:你刚毕业、预算为零、不一定会写代码、信息每天更新一次就够,而且涉及账号或条款风险的平台暂不接入。哪条不对,告诉我我来调。

设计上守五条原则:

- **所有环节都免费。** 要付费的接口、有封号风险的抓取一律不用。
- **只接官方渠道,每天自动运行。** YouTube 频道订阅源、公司官方博客订阅源、GitHub 官方接口,你每天不需要收集。
- **名单由你自己增删。** 频道、博客和仓库放在“来源档案”表里,不写死在代码里。
- **以事件为中心。** 同一件事的多条内容归并成一个事件,标出首发来源和时间。
- **每条解读都带原文链接和中英对照。** 摘要用自己的话写,不整段搬运原文。

三周后的成功标准:网页看板连续使用 7 天以上,自动任务连续运行 14 天以上,发出 2 期周简报,至少 10 位真实读者,并留下一次“AI 标注准确率”的前后对比。

## 来源与接入方式

第一版只接三类来源,都免费、走官方渠道。X、Instagram、Facebook、TikTok 的自动抓取因账号和条款风险暂不接入。以下信息核对于 2026 年 12 月,平台规则变化很快,动手前请再确认一次。

| 来源 | 接入方式 | 限制与注意 |
| --- | --- | --- |
| YouTube 频道 | 每个频道有公开订阅源,地址格式是 youtube.com/feeds/videos.xml?channel\_id=频道 ID([说明](https://www.ghacks.net/2022/08/01/how-to-subscribe-to-youtube-rss-feeds-without-third-party-services/)),不需要密钥和付费 | 每个订阅源只有最近 15 条视频([说明](https://docs.rs/crate/rustypipe/latest/source/src/client/channel_rss.rs));开发者论坛有人报告某些时段会临时返回 404([说明](https://discuss.ai.google.dev/t/youtube-rss-feed-endpoint-returns-404-errors/113379)) |
| AI 公司官方博客 | OpenAI 和 Google DeepMind 有官方订阅源,Hugging Face 博客也有([整理](https://feeder.co/knowledge-base/rss-content/ai-news-rss-feeds/));Anthropic 和 Meta AI 没有官方订阅源,可用一个开源项目每小时生成的订阅源([项目](https://github.com/Olshansk/rss-feeds)) | 订阅源地址来自搜索结果摘要,我没有逐个打开核对,动手前请逐个测试;社区生成的订阅源不是官方的,在来源档案里要标注 |
| GitHub | 用官方接口读取项目的 Star、Fork、更新时间和新版本发布;热门榜按 Star 数排序,每天存一次快照,自己计算增长 | 接口细节和请求额度我没有核实,以 GitHub 官方文档为准;趋势页是否有官方接口我没有核实,所以不做“Trending”页签 |
| 手动收录(可选) | 你在任何平台看到值得留的帖子,把链接和一句备注填进“收录”表单 | 只存链接和你的备注,不抓取、不登录;建议每天不超过 10 条 |

暂不接入的平台和原因:X 的官方接口按量付费,我在 X 开发者文档的价格页上没有看到免费档。Instagram 的官方接口只能读专业账号的数据([Meta 文档](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery)),Facebook 读取不属于你的主页要提交功能审核([Meta 文档](https://developers.facebook.com/documentation/development/features-reference/page-public-content-access))。TikTok 跨账号读取公开数据的官方接口只对获批的学术研究开放([TikTok](https://developers.tiktok.com/products/research-api))。开源抓取工具要用登录凭证,作者自己也提醒不要用个人账号([Scweet](https://pypi.org/project/Scweet/)),账号有被封的风险。Reddit 的新接口申请据第三方报道已于 2026 年 10 月 31 日关闭([Data365](https://data365.co/blog/reddit-api-pricing)),我没能在官网核实;LinkedIn 帮助中心明确禁止用机器人或未授权的自动化方式访问服务([LinkedIn 帮助中心](https://www.linkedin.com/help/linkedin/answer/a1341387))。以后评估好风险再考虑,界面上先不留入口。

结论:YouTube、官方博客和 GitHub 每天自动运行,你不需要收集;手动收录是可选补充,每天不到 10 分钟。

## 来源档案与数据结构

三张主表加一张运行记录撑起整个工作台。你编辑的(来源档案、收录页、事件确认页)放在 Google 表格里,程序生成的(条目、事件、运行记录)放在仓库的数据文件里,网页读取后者。

| 表 | 每行是什么 | 主要列 |
| --- | --- | --- |
| 来源档案 | 一个人物、公司、频道、博客或仓库 | 名称、订阅源或仓库链接、来源类型、是否启用 |
| 条目 | 一篇博客、一个视频、一次 GitHub 发布或一个手动链接 | 北京时间、来源、链接、作者(来自来源档案)、中文摘要、英文摘要、信息类型、相关度、收录方式(自动或手动) |
| 事件 | 同一件事 | 中英标题、首发来源、首发时间、关联条目数、状态(待核实或已确认)、是否可做选题 |
| 运行记录 | 一个来源某一天的一次运行 | 日期、来源、结果(成功或失败)、新增条数、错误信息 |

两组固定标签:

- **信息类型:** 新模型与产品发布、论文与技术观点、融资与人事变动、政策与行业争议。
- **来源类型:** 官方发布、本人发布、媒体转述、传闻(待核实)。

## 工作流程

每天由定时任务自动跑一遍,只有第 5 步必须由你亲自完成。

1. **收集(自动):** 读取 YouTube 频道和官方博客的订阅源、GitHub 接口,以及你在“收录”表单里提交的链接;链接已入库的跳过。
2. **入库(自动):** 从来源档案补全作者,时间换算成北京时间,写入条目数据文件。
3. **AI 标注(自动):** 把当天新条目打包,一次请求发给 Gemini 免费接口,输出中文摘要、英文摘要、信息类型、相关度和来源类型([限额说明](https://ai.google.dev/gemini-api/docs/rate-limits))。免费额度很小且常变,所以每天只调用一两次;额度用完时条目先入库,摘要次日补。
4. **归并事件(自动):** 让 AI 判断哪些条目说的是同一件事,生成事件,记录首发来源和首发时间;拿不准的标“待核实”。
5. **你把关:** 每天看一遍看板,在表格的“事件确认”页给值得留的事件打“收藏”和“可做选题”,并处理“待核实”的事件。程序不替你决定什么值得发。
6. **周简报:** 每周把收藏的事件交给 Claude 排版成中英对照简报,你核对后发布。
7. **运行记录与反馈回流:** 每个来源每天写一条运行记录,看板的“来源运行状态”据此显示;根据读者反馈改标签和相关度标准,并记录提示词的版本号。

## 网页看板设计

网页第一版只读,以终版原型图为准;数据来自仓库里的数据文件,所有编辑在表格里做。想让网页直接写入(比如在网页上点“收藏”)需要后端服务,超出免费范围,放到后续阶段。“收录链接”按钮只是打开收录表单。

&#91;image: AI 情报工作台今日总览终版原型图:顶部统计卡、今日事件、GitHub 热门和来源运行状态\]

终版原型图:今日总览。图中数据均为示例。

页面分为这几块:

- **顶部栏:** 搜索框、语言切换(中文、EN、双语)、“收录链接”按钮。
- **统计卡:** 今日新条目、今日新事件、来源正常数、待核实数。
- **今日事件(左栏):** 以事件为单位的卡片,显示中英标题、信息类型标签、来源类型标签、来源数、首发来源和北京时间、“查看原文”链接。
- **GitHub 热门(右栏):** 项目排名、仓库名、标签、Star 数、更新时间和一行 AI 摘要。
- **来源运行状态(右栏):** 每个来源的运行结果,失败或有待处理时用黄色或红色标出。
- **左侧导航:** 今日总览、信息流、事件、来源档案、GitHub 热门、运行状态。第一版只做“今日总览”,其余几页放到第二版。

不做的:真人头像和公司 logo(用字母图标代替)、“Trending”页签和 Star 增长率(趋势页接口未核实)、视频素材库、脚本大纲、实时提醒。

网页由 Claude 帮你写,放在 GitHub Pages 上,数据文件由 GitHub Actions 每天更新。公开仓库用标准运行器免费([GitHub 文档](https://docs.github.com/en/billing/concepts/product-billing/github-actions)),私有仓库的免费账号每月有 2,000 分钟额度([GitHub 文档](https://docs.github.com/en/billing/managing-billing-for-github-actions/about-billing-for-github-actions));公开仓库 60 天没有活动时定时任务会被自动停用,这是旧版文档里的说法([GitHub 文档](https://docs.github.com/en/enterprise-server@3.7/actions/learn-github-actions/usage-limits-billing-and-administration)),需要你核实。表格“发布到网络”的更新延迟和 Pages 的额度,也要你动手前实测或核实。

## 工具清单

六样工具全部免费;各工具的额度以官网为准,动手前再确认一次。

| 工具 | 用途 | 费用与限制 |
| --- | --- | --- |
| GitHub 仓库与 GitHub Actions | 每天定时运行采集和标注脚本,保存数据文件 | 公开仓库免费;私有仓库的免费账号每月 2,000 分钟([GitHub 文档](https://docs.github.com/en/billing/managing-billing-for-github-actions/about-billing-for-github-actions)) |
| GitHub Pages | 放网页看板 | 免费;额度我没有核实,以官网为准 |
| Google 表格与表单 | 来源档案、收录页、事件确认页;表单给“收录链接”按钮用 | 免费;“发布到网络”的更新延迟我没有核实,需要你实测 |
| Gemini 免费接口 | 每天批量生成中英摘要、标签和事件归并 | 免费档额度小且常变,以 AI Studio 里显示的为准([Google 文档](https://ai.google.dev/gemini-api/docs/rate-limits)) |
| Claude 免费对话 | 帮你写脚本和网页、调提示词、排版周简报 | 免费,有用量限制,用完等重置 |
| 简报发布 | 公开页面或表格分享链接 | 免费 |

脚本和网页都由 Claude 帮你写。你要做的一次性设置:建 GitHub 仓库、开启 Pages、把 Gemini 密钥放进仓库的加密变量(不写进代码)、建表格和表单。脚本跑不通时,先让 Claude 帮你排查;排查不出来,就退回每天手工贴链接、交给 Claude 标注、在表格里看的版本,项目照样成立。

## 三周计划

第一周先把仓库、表格和来源档案搭好并手动跑通一次流程,第二周让定时任务自动运行并做网页看板,第三周发第 2 期并复盘。

*Chart: 首期简报在第 7 天发出,网页看板在第 14 天可用,第 2 期在第 21 天收尾 (三周计划 · 8 个阶段,3 个里程碑)*

第 5 天前必须手动跑通一次完整的“收集、标注、归并”。定时任务最晚第 7 天开始每天运行,到 1 月 9 日能凑够连续 14 天的运行记录。网页看板做不出来时,继续用表格看板发简报,项目一样成立。

## 成功指标与证据清单

三周结束时你手里要有这八样东西。数字是你自己要达成的目标,不是预测;实际没达到就如实写,复盘里讲原因。

| 证据 | 目标 | 怎么留存 |
| --- | --- | --- |
| 网页看板与来源档案 | 网页连续使用 7 天以上;YouTube、官方博客、GitHub 三类来源各有来源 | 网页截图、来源档案表 |
| 自动运行记录 | 定时任务连续运行 14 天以上,失败的天数都有原因记录 | 运行记录数据 |
| 入库条目 | 至少 150 条 | 数据文件计数 |
| 事件归并 | 至少 20 个事件,每个都有首发来源和时间 | 事件数据 |
| 公开简报 | 至少 2 期,中英对照,公开链接 | 每期正文存档 |
| 真人读者与反馈 | 至少 10 位读者,5 条书面反馈 | 访问或转发记录、聊天截图 |
| AI 标注准确率 | 抽查 30 条,相关度标注与你的判断一致的比例;改进提示词后再抽查一次 | 抽查记录页、提示词版本 |
| 中英摘要质量 | 抽查 20 条,记录翻译或事实错误的条数;改进后再抽查 | 抽查记录页 |

“AI 标注准确率”和“中英摘要质量”带前后对比这两项最值得花时间做,它们直接证明你会评估和迭代 AI 的结果,而不只是会用。

## 风险与应对

最大的风险是自动任务悄悄失败、免费额度变化,以及网页只读带来的限制。

| 风险 | 应对 |
| --- | --- |
| 自动任务悄悄失败 | 每个来源每天写一条运行记录,看板的“来源运行状态”一眼可见;失败当天跳过并记录原因,次日重试 |
| Gemini 免费额度用完或规则变化 | 每天打包成一两次请求;额度用完时条目先入库,摘要次日补;动手前在 AI Studio 查实际额度 |
| 订阅源地址变动或临时失败 | YouTube 订阅源偶尔 404,官方博客地址也可能变;失败时跳过并写入运行记录,定期检查来源档案里的地址 |
| 定时任务被自动停用 | 公开仓库 60 天没有活动时会停用(旧版文档里的说法,需要核实);每周发简报时更新一次仓库 |
| 脚本或网页需要写代码 | 让 Claude 写并解释每一步;跑不通就退回手工贴链接和表格看板 |
| 网页只读 | 所有编辑在表格里做;需要网页写入时再考虑后端,放到后续阶段 |
| 表格发布到网络有延迟 | 动手前实测;页面上显示数据的最后更新时间 |
| 翻译或事实错误 | 每条附原文链接;定期抽查;高相关条目进简报前必须人工确认 |
| 传闻被当成事实 | 每条带来源类型标签;传闻标“待核实”,不进简报 |
| 违反平台条款 | X、Instagram、Facebook、TikTok、Reddit、LinkedIn 都不做自动抓取;不使用登录凭证,不绕过任何限流 |
| 版权与肖像 | 只存链接和你自己写的摘要,不整段存原文;不用真人头像和公司 logo |
| 范围越做越大 | 视频素材库、脚本大纲、实时提醒、社媒抓取和话题调研都不做,等有预算或评估好风险后再说 |

## 待你拍板的决定

下面五件事你定了,方案就能开工;每项都有默认建议,不同意直接改。

- [ ] 初始名单:你给 20 个以内的 YouTube 频道、AI 公司官方博客和 GitHub 仓库,我帮你整理成来源档案表,我不替你猜
- [ ] 手动收录:默认可选,每天不超过 10 分钟,不想做可以不做
- [ ] 读者:默认同学、校友和同行,目标 10 到 30 人
- [ ] 网页托管:默认 GitHub Pages,需要你注册一个 GitHub 账号
- [ ] 摘要长度:默认中文摘要不超过 60 字,英文摘要不超过 30 词

另外告诉我你每天能投入多久。搭建阶段按每天 1 到 2 小时算,三周的计划刚好;上线后每天看看板和做把关,我预计 10 到 20 分钟。

## 简历写法与面试讲述

简历上用两句话:第一句讲成果,第二句讲方法,后面附公开链接。数字只填你真实跑出来的。

```markdown
成果:零预算搭建面向 AI 前沿动态的中英对照情报网页,自动汇总 YouTube 频道、AI 公司官方博客和 GitHub 项目,入库 [N] 条、归并 [E] 个事件,每周发布简报,累计 [Y] 位真实读者。
方法:GitHub Actions 每天自动采集官方订阅源和接口,用 AI 生成中英摘要并标注来源类型和相关度;抽查 [M] 条验证准确率,经提示词迭代从 [A]% 提升到 [B]%。[链接]
```

面试里用这四段讲:

1. **问题:** AI 前沿信息分散在多个海外平台,我原来怎么获取,哪里低效。
2. **方法:** 预算为零、不碰账号风险时怎么取舍:只接官方渠道,为什么以事件而不是条目为中心,AI 负责什么,我把关什么。
3. **结果:** 真实数据、读者反馈和公开链接。
4. **复盘:** 一次平台限制、翻译错误或网页只读限制的例子,和你据此做的改进。

把预算限制和平台限制讲清楚是加分项:它说明你查过规则、做过取舍,而不是盲目拿工具拼凑。

## 来源

- [YouTube RSS 订阅源地址格式](https://www.ghacks.net/2022/08/01/how-to-subscribe-to-youtube-rss-feeds-without-third-party-services/):无需第三方服务的订阅方法
- [rustypipe 源码注释](https://docs.rs/crate/rustypipe/latest/source/src/client/channel_rss.rs):订阅源返回最近 15 条视频
- [开发者论坛上的 404 报告](https://discuss.ai.google.dev/t/youtube-rss-feed-endpoint-returns-404-errors/113379):订阅源偶尔临时失败,属于用户报告
- [Feeder:AI 新闻 RSS 订阅源](https://feeder.co/knowledge-base/rss-content/ai-news-rss-feeds/):OpenAI、DeepMind 有官方订阅源,Anthropic、Meta AI 没有(来自搜索结果摘要,未逐个打开核对)
- [Olshansk/rss-feeds](https://github.com/Olshansk/rss-feeds):开源项目,每小时为无订阅源的博客生成订阅源
- [Google Gemini API 限额](https://ai.google.dev/gemini-api/docs/rate-limits):免费档按每分钟请求数、每分钟词元数、每天请求数限制,具体数字以 AI Studio 为准
- [GitHub Actions 计费说明](https://docs.github.com/en/billing/managing-billing-for-github-actions/about-billing-for-github-actions):免费账号每月 2,000 分钟;公开仓库用标准运行器免费
- [Meta:Instagram Business Discovery](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery):只能读其他专业账号的数据
- [Meta:Page Public Content Access](https://developers.facebook.com/documentation/development/features-reference/page-public-content-access):读取其他主页的公开内容需提交审核
- [TikTok Research Tools](https://developers.tiktok.com/products/research-api):跨账号读取公开数据只对获批的学术研究开放
- [Scweet(PyPI)](https://pypi.org/project/Scweet/):X 开源抓取库,说明里提醒不要用个人账号
- [Data365:Reddit API 定价与审批](https://data365.co/blog/reddit-api-pricing):第三方转述,未能在 Reddit 官网核实
- [LinkedIn 帮助中心:禁用的软件与扩展](https://www.linkedin.com/help/linkedin/answer/a1341387):禁止未授权的自动化访问
