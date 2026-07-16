# API 联调 Demo

时间：2026-07-08

用于联调的示例输入：

`Interestingly, spices even give personality to local cuisines.`

## Quick 模式返回

```text
1.中文翻译：有趣的是，香料甚至赋予了地方菜肴独特的个性。
2.要点：香料塑造地方菜特色。
```

## Explain 模式返回

```text
翻译：中文翻译：有趣的是，香料甚至赋予了地方菜肴独特的个性。

难点：难点词或短语：give personality to（赋予……个性）；cuisines（菜肴、烹饪风格）。

说明：简短解释：香料让不同地区的食物更有特色。

例句：Chili gives personality to Sichuan cuisine.
```

## 结论

- `quick` 模式适合继续阅读，返回很短。
- `explain` 模式已经能给出更像学习辅助的内容。
- 当前 prompt 还能再优化，避免出现“翻译：中文翻译：...”这种重复前缀。

## 2026-07-08 二次实测

在本地 `.env` 配置正确后，使用 `src/demo_cli.py` 再次完成真实调用。

### Quick 模式返回

```text
[quick]
1.有趣的是，香料甚至赋予了地方菜肴独特的个性。
2.香料塑造地方菜特色。
```

### Explain 模式返回

```text
[explain]
翻译：有趣的是，香料甚至为地方菜肴赋予了特色。

难点：spices（香料），give personality to（赋予……特色/个性），local cuisines（地方菜肴）。

一句简短解释：香料能突出地方菜的风味，使其独特。

例句：Chili gives personality to Sichuan cuisine.
```

### 二次实测结论

- `demo_cli.py` 已可真实调用 DeepSeek。
- `.env` 读取链路已经打通。
- explain 的重复前缀问题在这次实测中未再出现。
