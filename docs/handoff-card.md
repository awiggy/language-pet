# 英语桌宠续接卡片

更新时间：2026-07-10

## 当前阶段

- v2.0 已以 Git 标签 `v2.0` 封档。
- v3.0 文章模式已完成，并以 Git 标签 `v3.0` 封档。
- 当前主线进入 v3.1-A：状态机已建立；hover、loading、success 与拖动反馈已实现，正在做第二轮真机确认。

## 当前产品结构

- `<=80` 词：自动速读。
- `81–180` 词：双击进入段落解释，可按需查看完整翻译。
- `>180` 词：用户主动打开文章面板。
- 文章面板：概览、原文、逐段翻译、难点分析。

## 已确定的 v3.1 顺序

1. 先定义状态、优先级和切换规则。
2. 在当前圆形桌宠上实现最小动作，验证交互感受。
3. 状态行为稳定后，再讨论新形象、精灵图或外观重画。

先定状态的原因：外观需要准备哪些表情和动作帧，取决于状态机；提前重画会造成反复返工。

## v3.1 第一批候选状态

- 功能状态：`loading / success / error / reading`。
- 交互状态：`idle / hover / dragging / sleeping / waking`。
- 预期优先级：`error > loading > success > reading > dragging > hover > waking > sleeping > idle`。

## 下一步

- 真机确认切换到其他应用后，无需先点击桌宠也能触发 hover。
- 真机确认黄色 loading 的缓慢悬浮 / 呼吸是否清楚但不打扰。
- 真机确认绿色 success 延长到 1.6 秒后是否自然。
- 真机确认普通点击 / 双击不再闪出不一致的鼠标图标。
- 通过后进入 v3.1-B：sleeping / waking 和活动时间记录。
- reading 独立动画继续保留为待判断项。
- 后续产品路线已校正：v3.2 多语言、v3.3 当前内容追问实验、完整 Chat 仍为 v4 候选。

## 关键文件

- `MEMORY.md`：完整进度与决策。
- `docs/releases/v2.0.md`：v2 封档。
- `docs/releases/v3.0.md`：v3.0 封档。
- `docs/v3-progress.md`：v3 实际迭代记录。
- `docs/v3.1-state-spec.md`：状态优先级、转换表与分阶段实现。
- `docs/product-direction.md`：多语言、上下文追问、完整 Chat 与市场方向判断。
- `src/qt_desk_pet.py`：桌宠、气泡、文章面板与状态显示。
- `src/desk_pet_v2.py`：API、提示词、分段和结果格式化。

## 协作约定

- 每次任务结束更新 `MEMORY.md`。
- 不把真实 API key、复制文章或翻译内容写入 Git。
- 状态行为先于外观重画。
