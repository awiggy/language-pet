# Language Pet for Windows

## 使用方法

1. 完整解压收到的 ZIP，不要只复制 `LanguagePet.exe`。
2. 双击 `LanguagePet.exe`。
3. 只使用历史粘贴板时不需要 API Key；右键桌宠打开“历史粘贴板”，或按 `Ctrl + Alt + K`。
4. 需要复制后自动翻译时，开启对应开关并按提示输入自己的 DeepSeek API Key。
5. 复制支持语言的文字即可自动翻译；需要更换 Key 时，右键桌宠选择“重新配置 API Key”。

程序已包含 Python、PySide6 和剪贴板依赖。普通用户无需安装 Python，也无需运行 BAT。

## API Key 与隐私

- 发布包不包含开发者或其他人的 API Key。
- 你的 Key 保存在当前 Windows 用户的 `%APPDATA%\LanguagePet\config.env`。
- Key 不会写入 EXE，也不会自动上传到 GitHub。
- 程序会在调用翻译 API 前忽略高置信的 key、token、路径和机器乱码，但这只是误触保护；请勿主动复制或分享真实密钥。

## 启动失败与日志

启动错误会弹窗提示。固定日志文件位于：

```text
%LOCALAPPDATA%\LanguagePet\english-pet-v2.log
```

程序日志不主动记录剪贴板原文或翻译正文。发送日志前仍请先检查其中是否含有不希望分享的信息。

普通测试者不需要自己阅读日志。双击发布包中的 `COPY-DIAGNOSTICS.bat`，程序会把系统信息与最近 160 行日志进行常见 key 和用户目录脱敏后复制到剪贴板；直接粘贴给测试负责人即可。

## V3.3.1 Windows 测试边界

V3.3.1 已支持运行期历史粘贴板、搜索、预览、重新复制、手动翻译、删除、清空与暂停记录；关闭“启动翻译”后可在没有 API Key 的情况下单独使用。历史只保存在本次运行内存中，退出即清空。

本地 OCR 后端当前使用 macOS Vision，Windows OCR 尚未实现；Windows 截图识别失败不属于这一轮测试范围。详细步骤见 `TESTING-WINDOWS.md`。

## Windows 安全提示

当前候选版本没有商业代码签名，Windows SmartScreen 可能显示“无法识别的应用”。只运行可信来源且 SHA-256 校验值一致的压缩包。

## 卸载

1. 右键桌宠并退出。
2. 删除整个 `LanguagePet` 文件夹。
3. 如需同时删除配置和日志，再删除 `%APPDATA%\LanguagePet` 与 `%LOCALAPPDATA%\LanguagePet`。
