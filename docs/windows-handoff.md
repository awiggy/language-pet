# Windows 转移与上传说明

这份说明对应 Language Pet v3.2。当前交付的是源码包，不是 Windows 安装程序；首次在 Windows 上运行时会自动创建项目虚拟环境并安装依赖。

## 1. 从 Mac 转移

建议把 `language-pet-v3.2-windows-source.zip` 复制到 Windows，再解压到一个普通文件夹，例如：

```text
C:\Users\你的用户名\Documents\LanguagePet
```

不要把 Mac 上的 `.venv`、`.env`、`__pycache__` 或日志复制过去。压缩包已经排除了真实 `.env` 和虚拟环境。

## 2. Windows 首次准备

1. 安装 Python 3.11 或更新版本，安装时勾选 **Add Python to PATH**。
2. 解压源码包。
3. API key 可以在桌宠首次启动时通过图形界面输入。开发调试时也可以在项目根目录复制配置模板：

```powershell
Copy-Item .env.example .env
```

4. 如果选择 `.env` 方式，用记事本打开 `.env`，只填写自己的 key：

```text
DEEPSEEK_API_KEY=你的真实key
```

真实 key 不要放进 GitHub、截图或压缩包之外的公开文件。

## 3. 启动桌宠

**首次安装：** 双击项目根目录的 `run_pet_windows.bat`。第一次会：

- 创建 `.venv`；
- 安装 `PySide6` 和 `pyperclip`；
- 缺少 key 时显示首次配置窗口；
- 启动 `src\qt_desk_pet.py`。

**日常启动：** 双击 `LanguagePet.pyw`。无控制台窗口，桌宠直接出现在右下角。

> `LanguagePet.pyw` 会检查虚拟环境和主程序。缺少 key 时，应用会弹出首次配置窗口。启动失败时，原因会写入 `%LOCALAPPDATA%\LanguagePet\english-pet-v2.log`。

启动后复制支持的文字即可触发翻译。右键桌宠可以修改 Primary、Secondary 和界面语言，也可以退出。

复制 Windows、macOS 或 Linux 文件路径时，桌宠会静默忽略，不调用翻译 API。

如果不想双击，也可以在 PowerShell 执行：

```powershell
.\.venv\Scripts\pythonw.exe src\qt_desk_pet.py
```

## 4. 先做本地演示

如果不想立刻启动常驻桌宠，可以先验证 API：

```powershell
.\.venv\Scripts\python.exe src\demo_cli.py --mode quick --text "Tools should reduce friction, not add another task."
```

## 5. Windows 验收顺序

1. 启动后能看到紫色待机桌宠和启动提示。
2. 在记事本中复制一句英文，确认出现翻译气泡。
3. 重复复制同一句，确认不会产生异常重复请求。
4. 右键切换 Primary / Secondary，重新复制后确认语言方向改变。
5. 双击桌宠或使用文章入口，确认文章窗口能打开并切换四个页签。
6. 断网测试一次，确认进入灰色失败状态而不是崩溃。
7. 右键退出，再次启动确认没有旧进程阻塞。

日志和 Qt 单实例锁默认写入 `%LOCALAPPDATA%\LanguagePet`，不会写入项目目录，也不会进入 Git。锁会在进程异常终止或系统重启后由 Qt 自动识别并恢复。

## 6. 构建普通用户版 EXE

源码包只用于开发和复审。向普通用户分发时，在 64 位 Windows 和 Python 3.12 环境中双击：

```text
build_windows_exe.bat
```

构建完成后发送 `dist\language-pet-v3.2.2-windows-x64.zip`。不要单独发送 `LanguagePet.exe`，也不要把真实 `.env` 或 API key 打进发布包。

该发布包包含 Python、PySide6、pyperclip 和应用代码。用户完整解压后双击 `LanguagePet.exe` 即可。

## 7. 上传 GitHub 前检查

在 Windows 项目根目录执行：

```powershell
git status
git add .
git diff --cached --check
```

确认暂存区里没有：

- `.env`；
- API key；
- `.venv`；
- 日志、PID 文件；
- 包含真实 key 的截图。

然后再提交并推送。这个版本推荐标记为 `v3.2`，Windows 适配只是交付方式变化，不改变功能版本。
