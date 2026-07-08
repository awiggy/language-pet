# 英语助手 v2 续接卡片

更新时间：2026-07-08

## 现在在做什么

我们在把一个 Windows 桌宠英语翻译原型，整理成一个更适合作品集展示、也更适合继续迭代的 v2。

核心方向不是重做，而是升级：

- 保留复制后快速翻译的阅读体验
- 增加按需触发的解释模式
- 去掉明文 API key
- 把代码和文档整理成可持续迭代的状态

## 做到哪了

- 已建立本地工作区：`/Users/shuke/Documents/Codex/2026-07-07/n/work/english-pet-v2`
- 已迁移主代码到：`src/desk_pet_v2.py`
- 已改成从环境变量读取 `DEEPSEEK_API_KEY`
- 已补启动缺少 key 的友好提示
- 已分离 `QUICK_PROMPT` 和 `EXPLAIN_PROMPT`
- 已加输入长度限制和简单节流
- 已完成一次真实 DeepSeek API 联调
- 已确认 `quick / explain` 两种模式都能返回结果

## 当前小问题

`explain` 模式的结果格式还不够干净，会出现前缀重复，例如：

`翻译：中文翻译：...`

这说明 API 已经通了，问题主要在输出清洗或 prompt 约束上，不是架构问题。

## 下一步

优先顺序：

1. 修 explain 输出格式
2. 补一个本地可运行 demo 入口
3. 跑一次更接近实际使用的演示
4. 把新进度继续归档回 `MEMORY.md`

## 关键文件

- `MEMORY.md`：总进度和记忆
- `docs/demo-smoke.md`：API 联调结果
- `docs/v2-spec.md`：v2 功能定义
- `src/desk_pet_v2.py`：当前主代码

## 协作约定

- 不直接改共享盘原型
- 先在本地 v2 工作区推进
- 每完成一步都要更新进度归档
