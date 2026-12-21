# AI 情报工作台

当前为阶段 0，只验证运行环境、官方订阅源、GitHub REST API 和 Gemini。三个示例均停用，不代表正式名单。探测程序按参数点名验证示例，不入库、不自动标注、不定时运行。

先读 [仓库规则](AGENTS.md)、[设计方案](docs/design.md) 和 [终版原型](docs/prototype.png)。

## 目录

- `scripts/` 放连通性探测和提交前检查。运行时只用 Python 3 标准库。
- `data/sources.csv` 保存三个公开示例。GitHub 仓库没有订阅地址，留空。
- `tests/fixtures/` 只存公开响应中的必要字段、统计和错误类别，不存正文、请求头、密钥或完整报错。
- `web/` 和 `prompts/` 预留给后续阶段。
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

## 手动摸底

使用有可用 TLS 证书库的 Python 3。每个指定目标请求一次，样例会覆盖同名 JSON，非零退出码表示至少有一项失败或跳过。时间用 UTC。运行前确认 CSV 仍为仓库示例。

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
