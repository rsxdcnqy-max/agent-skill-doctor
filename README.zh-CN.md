# agent-skill-doctor

**装上了，不等于能用。** 在信任一个 agent 技能之前，先检查它是否就绪、是否安全。

Agent 技能（一个带 `SKILL.md` 的文件夹，Codex、Claude Code、Muse 等工具都在用）
通常是从 GitHub 复制、或照着社交媒体帖子装进来的。复制过来的东西可能悄悄缺件或带风险：

- 需要你没有的 API Key，第一次用就报错；
- `SKILL.md` 引用的脚本根本没下载下来；
- 没有许可证，复用条款不清；
- 指示 agent 执行 `curl … | bash`、用 `sudo`，或者对你隐瞒事情。

`skill-doctor` 在**本地**扫描技能文件夹（不联网、零依赖，只用 Python 3.9+ 标准库），
给每个技能分级：

| 状态 | 含义 |
|---|---|
| `ready` | 没发现问题，也不需要凭据 |
| `needs-setup` | 本身没问题，但要先配 API Key / Token |
| `review` | 有警告，信任它之前值得人工看一眼 |
| `broken` | 有错误：按现状装着用不了（或不该运行） |

## 快速开始

```bash
git clone https://github.com/rsxdcnqy-max/agent-skill-doctor
cd agent-skill-doctor

python3 skill_doctor.py ~/.codex/skills
python3 skill_doctor.py 技能A路径 技能B路径 --check-env
python3 skill_doctor.py ~/skills --format md > report.md
```

## 检查内容

- **元数据** — frontmatter 是否存在、`name` 是否与文件夹一致、`description` 是否齐全
- **凭据** — 技能提到的环境变量（`*_API_KEY`、`*_TOKEN` 等），可选检查本机是否已设置
- **完整性** — `SKILL.md` 引用的本地文件是否真实存在
- **许可证** — 是否有许可证文件或 frontmatter 许可证字段
- **危险指令** — 管道装 shell、base64 解码执行、删家目录、`sudo`、`chmod 777`、
  「忽略之前的指令」「不要告诉用户」等模式（扫描 `SKILL.md` 与附带脚本）
- **清单** — 文件数、脚本数、总大小

它从不执行技能代码，也从不联网。检查结果是供人工复核的启发式提示，不是判决：
报告会标明每条发现出自哪个文件。

## 退出码

`0` 干净 · `1` 达到 `--fail-on` 级别的问题（默认 `error`）· `2` 没找到技能。
可作技能合集的 CI 门禁。

## 许可证

MIT，见 [LICENSE](LICENSE)。
