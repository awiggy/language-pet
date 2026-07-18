# Language Pet Windows 用户说明

## 使用方法

1. 完整解压收到的 ZIP，不要只把 `LanguagePet.exe` 单独复制出来。
2. 双击 `LanguagePet.exe`。
3. 第一次启动会要求输入你自己的 DeepSeek API key。
4. 配置成功后，复制支持语言的文字即可翻译。

程序已经包含 Python、PySide6 和剪贴板依赖，普通用户不需要安装 Python，也不需要运行终端。

## API key 与隐私

- 发布包不包含开发者或其他人的 API key。
- 你输入的 key 保存在当前 Windows 用户的 `%APPDATA%\LanguagePet\config.env`。
- key 不会写入 EXE，也不会自动上传到 GitHub。
- 如需更换 key，退出桌宠后删除上述 `config.env`，再次启动即可重新输入。

## 启动失败与日志

正常情况下，启动失败会直接弹窗并显示日志位置。固定日志文件位于：

```text
%LOCALAPPDATA%\LanguagePet\english-pet-v2.log
```

可以把这个日志文件发给开发者排查，但发送前仍建议确认其中没有粘贴过的私人文字。

## Windows 安全提示

当前个人构建版本没有商业代码签名，Windows SmartScreen 可能显示“无法识别的应用”。只应运行你信任来源提供、且校验值一致的压缩包。正式公开分发前建议购买代码签名证书。

## 卸载

1. 右键桌宠并退出。
2. 删除整个 LanguagePet 文件夹。
3. 如需同时删除配置和日志，再删除：
   - `%APPDATA%\LanguagePet`
   - `%LOCALAPPDATA%\LanguagePet`
