# src

这里后续放整理后的 v2 代码。

第一阶段建议从原型里的 `pet_tk.py` 迁移，而不是直接改共享盘原文件。

迁移时先做三件事：

1. 移除代码里的真实 API key。
2. 把 prompt 和 API 调用整理成单独函数。
3. 保留桌宠窗口和气泡交互，不急着重做外观。

当前已迁移的本地骨架：

- `desk_pet_v2.py`
- `demo_cli.py`

这一版已经做了：

- 环境变量读取 `DEEPSEEK_API_KEY`
- `quick / explain` 双模式骨架
- `quick_zh_en` 中文转英文速读
- `quick_ja_* / quick_ko_* / quick_fr_*` 第三语言转中文或英文
- 默认速读翻译
- 气泡里的“解释”按钮
- 本地命令行 demo 入口

## Demo 用法

可以先不用启动桌宠，直接做 API 结果演示：

```bash
python src/demo_cli.py --mode quick --text "Interestingly, spices even give personality to local cuisines."
python src/demo_cli.py --mode quick_zh_en --text "我想明天早点完成这件事。"
python src/demo_cli.py --mode explain --text "Interestingly, spices even give personality to local cuisines."
```

也可以通过标准输入传文本：

```bash
echo "Interestingly, spices even give personality to local cuisines." | python src/demo_cli.py --mode quick
```

## key 读取顺序

当前代码会按这个顺序找 key：

1. 系统环境变量 `DEEPSEEK_API_KEY`
2. 项目根目录 `.env` 文件中的 `DEEPSEEK_API_KEY`
