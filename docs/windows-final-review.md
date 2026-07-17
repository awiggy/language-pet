# Windows v3.2.1 源码包复审说明

> 这是 v3.2.1 源码交付的历史记录。普通用户版从 v3.2.2 起改用 PyInstaller EXE，构建与使用见 `windows-exe-user-guide.md`。

本包以 macOS 主版本为唯一来源，合并 Windows 真机启动修复后生成。请在 Windows 复审通过后再推送 GitHub。

## 本轮合并

- 首次安装继续使用 `run_pet_windows.bat`。
- 日常启动使用 `LanguagePet.pyw`，不显示控制台窗口。
- 启动器使用自身所在目录定位项目，不包含绝对路径。
- 虚拟环境、主程序或 API key 配置缺失时写入 `%TEMP%\english-pet-v2.log`。
- `subprocess.Popen` 启动失败时也会记录日志。
- 剪贴板仅包含 Windows、UNC、file URI、macOS 或 Linux 路径时静默忽略，不调用 API。
- 多行剪贴板只有在每一行都是路径时才忽略；普通句子中出现路径仍可翻译。

## Mac 侧自动验证

- Python 单元测试：17 项通过。
- `git diff --check`：通过。
- 测试不调用真实翻译 API。

## Windows 复审清单

1. 删除旧测试目录，重新解压本包，避免旧文件混入。
2. 复制 `.env.example` 为 `.env` 并填写测试 key。
3. 双击 `run_pet_windows.bat`，确认环境创建和首次启动正常。
4. 退出后双击 `LanguagePet.pyw`，确认无 CMD 窗口且桌宠持续常驻。
5. 分别复制以下内容，确认桌宠保持待机且不出现翻译气泡：
   - `C:\Users\reader\Documents\article.txt`
   - `"D:\项目及待办\英语助手"`
   - `\\server\share\folder\file.pdf`
   - `file:///C:/Profiles/reader/article.txt`
6. 复制普通英文句子，确认仍然正常翻译。
7. 复制包含路径的完整句子，确认不会把整句误判成路径。
8. 临时移走 `.env` 且清除系统环境变量，确认首次配置窗口出现。
9. 恢复配置，确认右键退出和再次启动正常。
10. 上传前再次确认 `.env`、`.venv/`、日志、PID 和 `MEMORY.md` 未进入 Git。
