# AI 情报工作台

当前为阶段 0，只验证运行环境、官方订阅源、GitHub REST API 和 Gemini。三个示例均停用，不代表正式名单。探测程序按参数点名验证示例，不入库、不自动标注、不定时运行。

先读 [仓库规则](AGENTS.md)、[设计方案](docs/design.md) 和 [终版原型](docs/prototype.png)。

## 目录

- `scripts/` 放连通性探测和提交前检查。运行时只用 Python 3 标准库。
- `data/sources.csv` 保存三个公开示例。GitHub 仓库没有订阅地址，留空。
- `tests/fixtures/` 只存公开响应中的必要字段、统计和错误类别，不存正文、请求头、密钥或完整报错。
- `web/` 和 `prompts/` 预留给后续阶段。
- `.github/workflows/phase0.yml` 验证标准 Linux 运行器。只在工作流文件推入 main 或手动触发时执行。无仓库写权限，不读取 Secrets。

## 离线检查

建议使用 Python 3.12。仅测试需要 pytest，环境已有时跳过安装。在仓库根目录执行。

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

先在 AI Studio 确认当前项目和模型仍有免费额度。只在需要验证时单独执行。请求内容仅为 `Reply only OK`。未配置环境变量时跳过。失败不自动重试。用量与剩余配额分别记录，空配额字段表示响应未提供相应信息。

已设置进程环境变量 `GEMINI_API_KEY` 时执行 `python scripts/probe.py gemini`。如仅在本机根目录 .env 中保存了单行配置，可在新的 PowerShell 会话执行以下命令。不要打印环境变量或上传 .env。

```powershell
$env:GEMINI_API_KEY = ([IO.File]::ReadAllText((Join-Path $PWD '.env')).Trim() -split '=',2)[1]
try { python scripts/probe.py gemini } finally { Remove-Item Env:GEMINI_API_KEY }
```

## 运行器验收

打开 [Phase 0 smoke](https://github.com/fengj2075-boop/ai-intel-workspace/actions/workflows/phase0.yml)，查看对应提交的 smoke 任务中 Verify runner 步骤。运行器成功只证明工作流可以执行，不证明云端可以访问订阅源或 Gemini。
