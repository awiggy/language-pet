# V3.3 Checkpoint Windows EXE 构建与验收清单

## 构建

1. 使用干净的 64 位 Windows 10 或 Windows 11。
2. 安装 64 位 Python 3.12，并确认 `py -3.12` 可用。
3. 从 Mac 提供的候选源码 ZIP 全新解压，不覆盖旧目录。
4. 双击 `build_windows_exe.bat`。
5. 确认生成：
   - `dist\LanguagePet\LanguagePet.exe`
   - `dist\language-pet-v3.3-checkpoint-windows-x64.zip`
6. 确认构建输出没有 `.env`、真实 key、Git 历史、日志或 PID。

## 普通用户场景

1. 把生成的 ZIP 解压到另一处新目录。
2. 不安装项目依赖，不运行任何 BAT，直接双击 `LanguagePet.exe`。
3. 首次启动应出现 DeepSeek API key 输入框；取消后应显示说明并正常退出。
4. 再次启动并输入测试 key，确认桌宠出现并持续常驻 30 秒。
5. 复制普通英文、中文、日文、韩文和法文短文本，确认翻译链路正常。
6. 复制 Windows 路径、UNC 路径和 file URI，确认不弹翻译气泡、不调用 API。
7. 验收段落完整翻译和文章四页功能。
8. 将鼠标停在速读和双击解释结果气泡上，确认气泡持续显示；移开后约 3 秒关闭。
9. 右键退出后重新启动，确认不受旧锁影响。
10. Windows OCR 尚无本地后端，本轮不验收截图识别；确认其失败不会导致主程序退出即可。

## 失败与日志

1. 临时把用户配置文件改名，确认重新出现首次配置窗口。
2. 输入无效 key，确认应用进入可见错误状态而不是消失。
3. 确认日志文件存在：`%LOCALAPPDATA%\LanguagePet\english-pet-v2.log`。
4. 双击 `COPY-DIAGNOSTICS.bat`，确认最近日志被复制到剪贴板且常见 key 形态、用户目录已脱敏。
5. 保留首次构建终端的完整输出；如果 PyInstaller 失败，不要只发送最后一行。

## 发布

1. 对最终 ZIP 执行 PowerShell：`Get-FileHash -Algorithm SHA256 文件名.zip`。
2. 将 SHA-256、Windows 版本、Python 构建版本和验收结果写入发布说明。
3. 二进制 ZIP 上传 GitHub Releases，源码分支只提交构建脚本、spec 和文档。
4. 未做商业代码签名前，明确说明可能出现 SmartScreen 提示。
