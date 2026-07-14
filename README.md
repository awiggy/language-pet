# 桌宠式英语助手

这是从原型 `英语助手` 拆出来的持续迭代工作区。

## 版本状态

- `v2.0` 已于 2026-07-10 封档：剪贴板速读、短句解释、段落解释、按需完整翻译、缓存与错误恢复均已完成。
- `v3.0` 已于 2026-07-10 封档：文章概览、原文、逐段翻译、难点分析和文章面板交互均已完成。
- `v3.1` 已于 2026-07-11 真机验收并封档：桌宠状态机、休眠与唤醒均已完成，外观仍可独立重画。
- v3.2-B 多语言短文本已验收并以 `v3.2-b` 封档。
- `v3.2` 已于 2026-07-14 完成 F01–F12 真机验收并封档：五语言设置、速读、段落按需完整翻译、多语言文章、双语难点、缓存与错误恢复均已完成。
- v2 完整记录：`docs/releases/v2.0.md`
- v3.0 完整记录：`docs/releases/v3.0.md`
- v3.1 完整记录：`docs/releases/v3.1.md`
- v3.2 完整记录：`docs/releases/v3.2.md`
- v3 功能边界：`docs/v3-spec.md`
- v3 实际进度：`docs/v3-progress.md`
- v3.1 状态机：`docs/v3.1-state-spec.md`
- v3.2 多语言：`docs/v3.2-spec.md`
- v3.2 逐项真机验收：`docs/v3.2-acceptance-checklist.md`
- v3.2 最终收口验收：`docs/v3.2-final-acceptance.md`
- 翻译、多语言与 Chat 路线：`docs/product-direction.md`
- 作品集交互概念演示：`../portfolio/projects/english-assistant-demo.html`

当前目标不是重做一个很大的聊天助手。V3.2 已完成多语言分层阅读闭环；下一阶段只验证围绕当前内容的一次性追问是否真的有使用价值。

## 当前定位

一个常驻桌面的语言辅助工具：

- 默认用于快速阅读：复制英文后快速返回中文翻译和要点。
- v3.2-A 新增双向表达：复制短中文后返回自然英文和一条表达提示。
- v3.2-B 新增第三语言：日文、韩文、法文可翻成右键菜单选择的中文或 English。
- 按需进入解释：需要学习时，再展开词义、短语、句子结构或例句。
- 不优先接入聊天软件，不做语音转文字，不做复杂多轮对话。

## 原型来源

原型文件位于共享盘：

`/Volumes/.claude/skill/项目及待办/英语助手`

已看到的主要文件：

- `float.html`
- `float_server.py`
- `pet/pet.html`
- `pet/pet_server.py`
- `pet/pet_tk.py`

原型中已经包含桌宠 UI、剪贴板轮询、DeepSeek API 调用、浮窗展示和错误提示。v2 会基于这些能力重新整理，而不是从零幻想。

## 本地目录

- `MEMORY.md`：项目记忆、待做清单、进度追踪。
- `docs/`：项目体检、v2 功能说明、后续设计记录。
- `src/`：后续放整理后的代码。
- `assets/`：后续放截图、桌宠形象、演示素材。
- `.env.example`：API key 配置示例，不提交真实 key。

## 安全提醒

原型代码里出现过明文 DeepSeek API key。后续整理代码时，必须改成从环境变量读取：

`DEEPSEEK_API_KEY`

真实 key 不要写进代码、作品集、GitHub 或截图里。

## 当前可运行入口

目前已经有两个入口：

- `src/qt_desk_pet.py`：当前默认桌宠程序（透明、无边框、置顶）
- `src/desk_pet_v2.py`：旧版 Tk 稳定回退程序与共用翻译逻辑
- `src/demo_cli.py`：本地命令行 demo，适合验证 `quick / quick_zh_en / explain` 输出

如果当前环境还没准备好桌宠依赖或剪贴板联动，优先先跑 `demo_cli.py` 做联调演示会更稳。

## 本地依赖

当前项目已经确认需要：

- `pyperclip`：读取剪贴板

推荐做法是使用项目自己的虚拟环境：

```bash
/Users/shuke/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

之后优先用 `.venv` 里的 Python 运行桌宠：

```bash
.venv/bin/python src/qt_desk_pet.py
```

也可以直接双击项目根目录的 `run_pet.command`。

## API key 配置方式

现在支持两种读取方式：

- 系统环境变量 `DEEPSEEK_API_KEY`
- 项目根目录下的 `.env`

最省事的本地做法是：

```bash
cp .env.example .env
```

然后把 `.env` 里的占位值改成你自己的 key。
