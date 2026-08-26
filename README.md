# 桌宠式英语助手

这是从原型 `英语助手` 拆出来的持续迭代工作区。

## 版本状态

- `v2.0` 已于 2026-07-10 封档：剪贴板速读、短句解释、段落解释、按需完整翻译、缓存与错误恢复均已完成。
- `v3.0` 已于 2026-07-10 封档：文章概览、原文、逐段翻译、难点分析和文章面板交互均已完成。
- `v3.1` 已于 2026-07-11 真机验收并封档：桌宠状态机、休眠与唤醒均已完成，外观仍可独立重画。
- v3.2-B 多语言短文本已验收并以 `v3.2-b` 封档。
- `v3.2` 已于 2026-07-14 完成 F01–F12 真机验收并封档：五语言设置、速读、段落按需完整翻译、多语言文章、双语难点、缓存与错误恢复均已完成。
- `v3.2.2` Windows EXE 用户版已于 2026-07-18 完成自动化与 Windows 人工验收并封档。
- `v3.2.3` 已由 Windows 端完成最新版本上传：在 API 调用前忽略高置信敏感串、路径与非自然机器文本，并停止在日志中记录翻译正文。
- `v3.2.4` 已发布：速读、解释、段落和完整翻译结果支持鼠标悬停暂停，移开后 3 秒关闭；未悬停继续使用原有自适应时长。
- `v3.3-A` 已于 2026-07-20 完成 Mac 交互验收：新增右键“截图翻译”、跨屏框选、Esc/右键取消、截图预览和重新截图；并合并 Windows 端发现的空状态双击演示结果修复。本阶段不运行 OCR，也不调用翻译 API。
- `v3.3-B` Mac 本地 OCR 已通过真机验收：截图后使用 macOS Vision 离线识别，结果可编辑；不安装模型库。
- `v3.3` 已完成并发布：macOS 可用 `Control + Option + O` 全局框选，使用 Vision 本地 OCR；识别后按速读、详解、文章与风险隔离四条路径分流。速读自动翻译，详解和长文必须由用户确认后调用；复用现有多语言 API、缓存和进行中任务。V4 速读采用结构化 JSON 输出，右键可在 Flash / Pro 两档模型间切换。
- `v3.3.1` 已完成并发布：新增运行期历史粘贴板、持久化“启动翻译”开关、暂停记录、搜索/预览/复制/手动翻译/删除/清空，以及 macOS `Control + Option + K`、Windows `Ctrl + Alt + K` 全局入口。macOS 关闭“启动翻译”后，截图 OCR 会直接复制识别文字并写入历史，不调用翻译 API；没有 API key 也可使用这两项本地功能。
- v2 完整记录：`docs/releases/v2.0.md`
- v3.0 完整记录：`docs/releases/v3.0.md`
- v3.1 完整记录：`docs/releases/v3.1.md`
- v3.2 完整记录：`docs/releases/v3.2.md`
- v3.2.2 构建记录：`docs/releases/v3.2.2.md`
- v3.2.3 补丁记录：`docs/releases/v3.2.3.md`
- v3.2.4 交互补丁记录：`docs/releases/v3.2.4.md`
- v3.3-A 截图交互记录：`docs/releases/v3.3-a.md`
- v3.3-B 本地 OCR 记录：`docs/releases/v3.3-b.md`
- v3.3-C 三层分流框架：`docs/releases/v3.3-c.md`
- v3.3 发布说明：`docs/releases/v3.3.md`
- v3.3.1 发布说明：`docs/releases/v3.3.1.md`
- v3.3.1 历史剪贴板计划：`docs/v3.3.1-clipboard-history-plan.md`
- v3 功能边界：`docs/v3-spec.md`
- v3 实际进度：`docs/v3-progress.md`
- v3.1 状态机：`docs/v3.1-state-spec.md`
- v3.2 多语言：`docs/v3.2-spec.md`
- v3.2 逐项真机验收：`docs/v3.2-acceptance-checklist.md`
- v3.2 最终收口验收：`docs/v3.2-final-acceptance.md`
- v3.3 多语言 OCR 原创验收页：`docs/ocr-multilingual-acceptance-suite.html`
- v3.3 多语言 OCR 验收清单：`docs/ocr-multilingual-acceptance-checklist.md`
- 翻译、多语言与 Chat 路线：`docs/product-direction.md`

当前目标不是重做一个很大的聊天助手。V3.3 已完成“截图 → 本地 OCR → 速读 / 详解 / 文章 / 风险隔离”的完整链路。V3.3.1 在此基础上加入本机历史粘贴板和 OCR 识别复制，让用户主动选择过去复制或识别的文字，再放回剪贴板用于其他应用或会话；不会代替用户自动发送。

## 当前定位

一个常驻桌面的语言辅助工具：

- 默认用于快速阅读：复制英文后快速返回中文翻译和要点。
- v3.2-A 新增双向表达：复制短中文后返回自然英文和一条表达提示。
- v3.2-B 新增第三语言：日文、韩文、法文可翻成右键菜单选择的中文或 English。
- 按需进入解释：需要学习时，再展开词义、短语、句子结构或例句。
- 不优先接入聊天软件，不做语音转文字，不做复杂多轮对话。
- 右键桌宠可打开“历史粘贴板”；历史只存在于本次运行的内存中，退出即清空，最多 30 条。
- macOS 关闭“启动翻译”后使用截图入口，会通过系统 Vision OCR 识别文字，自动复制并以 `OCR` 来源写入历史；历史窗口不会抢占前台。

## V3.3.1 历史粘贴板与 OCR 复制

- macOS 按 `Control + Option + K`、Windows 按 `Ctrl + Alt + K`，或右键桌宠打开历史粘贴板。
- 最多保留本次运行中的 30 条文字，支持搜索、预览、重新复制、手动翻译、删除和清空；退出程序即清空，不写入磁盘或云端。
- “启动翻译”关闭时，普通复制只记录不翻译；开启后继续使用原有自动翻译流程。该开关会保存在本机。
- macOS 按 `Control + Option + O` 框选截图：关闭“启动翻译”时只运行本地 Vision OCR，识别文字直接进入系统剪贴板和历史，不调用 DeepSeek；开启时仍按速读、详解、文章与风险隔离分流。
- OCR 条目显示独立来源标记；项目符号间距和中英文混排字形会在本地规范化，方便再次复制使用。
- Windows 历史粘贴板已经可用；Windows 本地 OCR 后端尚未实现，截图 OCR 仍是 macOS 功能。

## 本地目录

- `docs/`：版本说明、验收记录和产品设计。
- `src/`：桌宠、翻译与文章模式代码。
- `assets/`：截图和演示素材。
- `.env.example`：API key 配置示例，不提交真实 key。

## 安全提醒

原型代码里出现过明文 DeepSeek API key。后续整理代码时，必须改成从环境变量读取：

`DEEPSEEK_API_KEY`

真实 key 不要写进代码、作品集、GitHub 或截图里。只使用历史粘贴板时无需配置 API key；首次明确启用或请求翻译时再配置。

## 当前可运行入口

目前已经有三个入口：

- `src/qt_desk_pet.py`：当前默认桌宠程序（透明、无边框、置顶）
- `src/desk_pet_v2.py`：旧版 Tk 稳定回退程序与共用翻译逻辑
- `src/demo_cli.py`：本地命令行 demo，适合验证 `quick / quick_zh_en / explain` 输出

如果当前环境还没准备好桌宠依赖或剪贴板联动，优先先跑 `demo_cli.py` 做联调演示会更稳。

## 本地依赖

当前项目已经确认需要：

- `pyperclip`：读取剪贴板

推荐使用项目自己的虚拟环境。

macOS：

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python src/qt_desk_pet.py
```

也可以直接双击项目根目录的 `run_pet.command`。

Windows 首次安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

也可以直接双击 `run_pet_windows.bat`；环境准备完成后，日常使用双击 `LanguagePet.pyw`，不会出现控制台窗口。

桌宠会在语言识别和 API 请求前自动忽略文件路径，以及高置信的 key、token、URL、邮箱、UUID、哈希、版本号和机器乱码。过滤用于降低误触风险，不应被当作密码保护工具；仍不要主动复制或分享真实密钥。

右键桌宠可在“翻译模型”中选择：

- `快速 · DeepSeek V4 Flash`：默认选项，适合日常速读。
- `高质量 · DeepSeek V4 Pro`：适合更重视复杂文本质量且可以接受更高调用成本时使用。

选择会保存在本机。切换模型不会自动调用 API，但会隔离当前内存缓存；请重新复制或截图来生成新结果。翻译进行中不能切换，以免两个模型的异步结果混在一起。

## Windows 用户版 EXE

普通用户不应再接收源码包。Windows 构建人员使用 64 位 Python 3.12 双击 `build_windows_exe.bat`，脚本会在隔离环境中安装 PyInstaller，并生成：

```text
dist\LanguagePet\LanguagePet.exe
dist\language-pet-v3.3-windows-x64.zip
```

必须发送完整 ZIP，不能只发送单独的 EXE；Qt 和 Python 运行文件位于同一发布目录中。用户无需安装 Python，首次启动会通过图形界面配置自己的 DeepSeek API key。

详细用户说明见 `docs/windows-exe-user-guide.md`。当前 Windows 构建可使用复制翻译、详解、文章、多语言与模型功能；截图 OCR 后端仍只支持 macOS。

## API key 配置方式

现在支持三种读取方式：

- 系统环境变量 `DEEPSEEK_API_KEY`
- 项目根目录下的 `.env`
- 首次启动图形界面保存的用户配置

macOS：

```bash
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

然后把 `.env` 里的占位值改成你自己的 key。
