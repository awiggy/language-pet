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
- `v3.2.4` 已通过 Mac 真机验收，等待 Windows 构建与同步：速读、解释、段落和完整翻译结果支持鼠标悬停暂停，移开后 3 秒关闭；未悬停继续使用原有自适应时长。
- v2 完整记录：`docs/releases/v2.0.md`
- v3.0 完整记录：`docs/releases/v3.0.md`
- v3.1 完整记录：`docs/releases/v3.1.md`
- v3.2 完整记录：`docs/releases/v3.2.md`
- v3.2.2 构建记录：`docs/releases/v3.2.2.md`
- v3.2.3 补丁记录：`docs/releases/v3.2.3.md`
- v3.2.4 交互补丁记录：`docs/releases/v3.2.4.md`
- v3 功能边界：`docs/v3-spec.md`
- v3 实际进度：`docs/v3-progress.md`
- v3.1 状态机：`docs/v3.1-state-spec.md`
- v3.2 多语言：`docs/v3.2-spec.md`
- v3.2 逐项真机验收：`docs/v3.2-acceptance-checklist.md`
- v3.2 最终收口验收：`docs/v3.2-final-acceptance.md`
- 翻译、多语言与 Chat 路线：`docs/product-direction.md`

当前目标不是重做一个很大的聊天助手。V3.2.4 先补齐速读气泡的阅读停留控制；下一功能版本再验证用户主动触发的截图 OCR 翻译。

## 当前定位

一个常驻桌面的语言辅助工具：

- 默认用于快速阅读：复制英文后快速返回中文翻译和要点。
- v3.2-A 新增双向表达：复制短中文后返回自然英文和一条表达提示。
- v3.2-B 新增第三语言：日文、韩文、法文可翻成右键菜单选择的中文或 English。
- 按需进入解释：需要学习时，再展开词义、短语、句子结构或例句。
- 不优先接入聊天软件，不做语音转文字，不做复杂多轮对话。

## 本地目录

- `docs/`：版本说明、验收记录和产品设计。
- `src/`：桌宠、翻译与文章模式代码。
- `assets/`：截图和演示素材。
- `.env.example`：API key 配置示例，不提交真实 key。

## 安全提醒

原型代码里出现过明文 DeepSeek API key。后续整理代码时，必须改成从环境变量读取：

`DEEPSEEK_API_KEY`

真实 key 不要写进代码、作品集、GitHub 或截图里。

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

## Windows 用户版 EXE

普通用户不应再接收源码包。Windows 构建人员使用 64 位 Python 3.12 双击 `build_windows_exe.bat`，脚本会在隔离环境中安装 PyInstaller，并生成：

```text
dist\LanguagePet\LanguagePet.exe
dist\language-pet-v3.2.4-windows-x64.zip
```

必须发送完整 ZIP，不能只发送单独的 EXE；Qt 和 Python 运行文件位于同一发布目录中。用户无需安装 Python，首次启动会通过图形界面配置自己的 DeepSeek API key。

详细用户说明见 `docs/windows-exe-user-guide.md`。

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
