# 只读状态 API

> 给其他插件（厨房、醉酒等）调用的公开接口与契约。回到主页：[README.md](../README.md)

---

## 给其他插件的公开 API

> 生理真值只在这里，表达交给下游插件。下面**十五个**接口都是 `@API(public=True)`，
> 别的插件用 `api.call("<插件ID>.drunk_snapshot", ...)` 调用。
> 16.1~16.7 是给功能性下游（厨房、醉酒）的；16.8~16.11 是 v1.5.0 新增、给日程与情绪类
> 插件（日程与情绪类）的「体感出口（含睡眠债）+ 三个写入通道（情绪 / 运动 / 室内外）」。
> 16.12~16.14 是 v1.5.0 新增的药品用药联动（学生插件吃药管线，见 `request_medication`）。
> 16.15 是 v1.5.1 新增的消息唤醒接口（学生插件睡眠中收到目标私聊时调用）。

### 16.1 `drunk_snapshot()` — 只读

一次拿到醉酒相关的全部状态，纯读、不推进仿真、不落盘。

```json
{
  "ok": true, "version": 1,
  "world_t": 104050.0, "wall_t": 1794704598.0, "clock_offset_h": 22.05,
  "bac": 0.35, "chyme_alcohol": 6.98,
  "glucose": 5.3, "energy": 71.02, "hunger": 62.46, "thirst": 20.12,
  "sleeping": true, "sleep_stage": "deep", "sleep_debt": 3.2,
  "passed_out": false, "passed_out_at": 0.0, "sluggish": 0.45,
  "drinks": 5, "last_drink_items": "白酒",
  "last_meal_items": "米饭 + 汤", "last_meal_t": 103150.0
}
```

- `sluggish`（0~1）是**推导值**：血乙醇越高越迟钝，仅作单调映射，不是独立生理量。
- `passed_out` / `passed_out_at` 目前**恒为 false / 0.0**——身体没有断片模型，字段位留给以后。
- 身体未就绪时返回 `{"ok": false, "error": "身体尚未就绪"}`。

### 16.2 `log_drink(items, portion=1.0, note="", request_id="")` — 写入

把一次饮酒/饮水记进身体。复用与 `body_eat` 工具**同一条消化管线**，不另算营养。

```json
{
  "ok": true, "version": 1, "request_id": "abc",
  "accepted": ["Baijiu38"], "unknown": [],
  "portion": 0.5, "volume_ml": 25.0, "kcal": 52.5,
  "bac_before": 0.21, "bac_after": 0.21, "glucose_delta": 0.0, "fallback": false
}
```

- `portion` 夹紧在 0.05~3.0：半杯 = 0.5（体积、酒精、热量一起减半）。
- **认不出的词不报错**，列进 `unknown`，`ok` 仍为 `true`，此时按白水记（`fallback: true`）。
- `request_id` 幂等：同一 id 重复提交只生效一次，第二次返回 `duplicate: true`。
- **注意**：`bac_after` 在记账当下通常仍是旧值——酒精先进胃（`chyme_alcohol` 上升），要等胃排空才入血。判断"她醉没醉"请轮询 `drunk_snapshot`，别只看这次调用的返回值。

### 16.3 `get_clock()` — 只读

```json
{ "ok": true, "version": 1, "world_t": 104050.0, "wall_t": 1794704598.0, "offset_h": 22.05, "speed": 1.0 }
```

用来判断「她的夜里」是不是「你的夜里」，避免半夜说「正在晒太阳」。

### 16.4 `list_foods()` — 只读

返回 311 条食物/饮品词表。**两套字段名同时给**，兼容已对接的两个插件：

- `items`：`key / label / group / volume_ml / kcal / alcohol_g / selectable`
- `foods`：同上，另加 `default_portion`（如 `"一碗 200 g 熟"`）
- `aliases`：473 条别名映射（单词映射到单个 key 时给字符串，映射到多个 key 时给数组）

### 16.5 `log_meal(items, kind="meal", portion=1.0, note="", request_id="")` — 写入

外部插件代记一顿吃喝。`items` 三种写法都收：

```python
[{"key": "Tomato", "amount_g": 180}, {"label": "牛肉", "amount_g": 90}]   # 带克数
["Tomato", "Rice"]                                                        # 只给词
"番茄,米饭"                                                                # 逗号串
```

**克数换算**：按该食物 `portion` 字符串里的基准换算——「一碗 200 g 熟」→ 200 g 为 1 份，
传 100 g 就记半份；抠不出克数的（如「1 个」）退回 `volume_ml` 近似，并在返回里标 `estimated: true`。

**复合菜名**：整句菜名（「西红柿鸡蛋面」「黑椒烤肉饭」）会先按关键词认，认不全的送 utils 模型
拆成食材（模型失败回落关键词结果），带克数时克数只挂第一样子料、其余按一份估算（`estimated: true`）。
单一食材（「西红柿」「牛奶」）与库里已有精确词条的菜名（「番茄炒蛋」）不调模型。

返回回执（厨房据此说话）：

```json
{
  "ok": true, "version": 1, "kind": "meal",
  "accepted": [{"key": "Tomato", "label": "西红柿", "amount_g": 180.0, "ratio": 1.2, "estimated": false}],
  "rejected": [{"label": "龙肝", "reason": "unknown_food"}],
  "totals": {"kcal": 292.4, "volume_ml": 380.0, "carb_g": 62.0, "protein_g": 6.6, "fat_g": 0.0,
             "alcohol_g": 0.0, "caffeine_mg": 0.0, "water_ml": 0.0, "na_mmol": 0.0},
  "delta": {"glucose_mmol": 0.0, "bac_g_l": 0.0},
  "state": {"hunger": 20.0, "thirst": 20.0, "energy": 80.0, "health": 100.0,
            "gastric_volume_ml": 380.0, "glucose": 5.0}
}
```

注意：按克数记账时**不做「补到七分饱」**——厨房报的是实际重量，再补就会让半碗凭空变大。

### 16.6 `get_state()` — 只读

```json
{"ok": true, "version": 1, "sim_day": 1, "clock": "08:00", "clock_offset_seconds": 28800.0,
 "world_t": 0.0, "hunger": 20.0, "thirst": 20.0, "energy": 80.0, "health": 100.0,
 "glucose": 5.0, "bac": 0.0, "gastric_volume_ml": 380.0,
 "last_meal_items": "西红柿 + 米饭", "last_meal_ts": 0.0, "drinks": 0,
 "sleeping": false, "stress": 20.0, "depression": 2.0,
 "euphoria": 4.8, "dysphoria": 0.0, "mood_valence": 0.0, "mood_tone": 3.2}
```

> **v1.3.0 起**回传三个情绪字段：`euphoria`（欣快 0~100）、`dysphoria`（烦躁 0~100）、
> `mood_valence`（瞬时情绪效价 -100~+100）。三者与 `depression`（长期心境）不同：
> 前两者是当场感受，`mood_valence` 写入后自然衰减。
>
> **v1.3.1 起**另有 `mood_tone`（心境底色 −60~+40）：由身体状态（精力、昨夜睡眠、
> 睡眠债、疼痛、应激累积、经前负荷、口渴饥饿）驱动的慢变量，时间常数 4 小时。
> 它解释"两次对话之间情绪不是一条 0 直线"——写入接口不设它的绝对值；
> **v1.5.5 起** `apply_emotion` 支持 `tone_delta` 写入增量，写入后仍按 4 小时向生理底色回落。
> 同时 `mood_valence` 的衰减时间常数由 6 分钟放宽到 **20 分钟**（一句话的影响该覆盖几轮对话）。

> **v1.4.0 起**追加 18 个只读字段（原有字段的语义与量纲不变）：
>
> | 分组 | 字段 | 单位 / 取值 |
> |---|---|---|
> | 血液 | `blood_vol` / `hb` / `hct` | mL / g·L⁻¹ / % |
> | 血液 | `anemia` | `none` / `mild` / `moderate` / `severe` |
> | 血液 | `platelet` / `iron_store` | 10⁹·L⁻¹ / mg |
> | 免疫 | `wbc` / `neut` / `lymph` | 10⁹·L⁻¹ |
> | 免疫 | `crp` / `infection` / `infection_site` | mg·L⁻¹ / 0~1 / 文本 |
> | 免疫 | `fever_drive` | ℃（致热驱动，不是体温） |
> | 营养 | `diet_score` / `diet_flags` | 0~100 / 逗号分隔的标记 |
> | 身体 | `weight_kg` / `bmi` | kg / —（派生值，不反馈生理） |
> | 习惯 | `habits` | 字符串数组，如 `["regular_sleep","healthy_diet"]` |
>
> 用它们做判断时的注意点：
> - `fever_drive` 是加到调定点上的偏移量，**体温请看 `temp`**（get_state 不直接回传 temp，
>   需要体温请用 `webui_now` 或 `webui_blood`）。
> - `habits` 是判定结果，不代表生理状态本身；且习惯判定按设计**零副作用**，
>   外部读它做任何事都不会反过来改动身体。
> - `weight_kg` / `bmi` 由累计能量盈亏派生，只用于"超重/肥胖"判定。

### 16.7 `adjust_mood(...)` — 写入

身体**没有长期 `mood` 字段**，情绪分三个层次，各自的时间尺度不同：

| 层次 | 字段 | 写入参数 | 持续多久 |
|---|---|---|---|
| 长期心境 | `depression` | `depression_delta` / `depression_add` | 几天（由应激累积） |
| 心境底色 | `mood_tone`（v1.3.1） | `tone_delta`（v1.5.5 起，增量写入，默认不改） | 4 小时（主要由身体状态驱动） |
| 当场压力 | `stress` | `stress_delta` / `stress_add` / `mood_delta` | 约 15 分钟 |
| 当场情绪 | `mood_valence` | **`valence`（v1.3.0 新增）** | 约 20 分钟自衰减（v1.3.1 由 6 分钟放宽） |

```python
adjust_mood(stress_delta=5, reason="厨房：做好了饭")          # 厨房式
adjust_mood(stress_add=3, depression_add=-2, label="暧昧")  # 醉酒式
adjust_mood(mood_delta=4)                                   # 映射为 stress -2
adjust_mood(valence=-45, reason="这一句里她在抱怨")          # v1.3.0：当场情绪
```

- `stress_delta` / `depression_delta` 每项夹在 ±20，最终值限制在 0~100；
- `mood_delta` 按「心情好 = 压力降一半」保守映射，不直接写心情；
- **`valence` 夹在 ±100，且是累加的** —— 一轮对话里多个分句各判一次不会互相覆盖；
  引擎按约 20 分钟的时间常数让它自然衰减回 0（v1.3.1 由 6 分钟放宽），不会赖着不走；
- 正面 `valence` 降压力、抬欣快；负面 `valence` 升压力、抬烦躁；
- 返回值回显 `mood_valence` / `euphoria` / `dysphoria` / `mood_tone` 当前值，便于写入后闭环核对；
- 传 `label` 或 `reason` 都会回显，便于审计。

### 16.8 `body_sensation()` — 只读（v1.5.0）

一次拿到「她此刻什么感觉」：八项体感 + 是否生病 + 是否生理期。纯读，不推进仿真、不落盘。

```json
{
  "ok": true, "version": 1, "sim_day": 3, "clock": "10:30",
  "world_t": 187800.0, "wall_t": 1794800000.0,
  "sleeping": false, "sleep_stage": "awake",
  "sleep": {"sleeping": false, "stage": "awake", "debt_h": 3.0, "debt_penalty": 12.0,
            "last_sleep_hours": 6.5, "quality": 71.0, "forced_sleep": false},

  "energy": 62.0, "satiety": 78.0, "hydration": 64.0, "stress": 41.0,
  "pain": 6.0, "mood": -8.0, "euphoria": 12.0, "dysphoria": 9.0,

  "words": {"energy": "有点乏", "satiety": "不太饿", "hydration": "不渴",
            "stress": "轻松", "pain": "轻微不适", "mood": "情绪平稳",
            "euphoria": "心情不错", "dysphoria": "没什么不快"},

  "raw": {"energy": 62.0, "hunger": 22.0, "thirst": 36.0, "stress": 41.0, "pain": 6.0,
          "mood_tone": -8.0, "mood_valence": 15.0, "depression": 6.0,
          "euphoria": 12.0, "dysphoria": 9.0, "health": 96.0},

  "ill": {"sick": false, "sickness": 0.0, "infection": 0.0, "infection_type": "",
          "infection_site": "", "fever_drive": 0.0, "crp": 1.2, "wbc": 6.4,
          "hospital": false, "critical": false},

  "period": {"on_period": false, "menarche_done": true, "phase": "luteal",
             "uterus_phase": "secretory", "day": 21.0, "flow": 0.0, "pms": 0.18,
             "cycle_length": 28.0},

  "text": "现在是上午。有点乏。", "brief": "乏 · 胃里还有东西"
}
```

**八项的方向**：全部统一成「值高 = 这一项更强」。

| 字段 | 含义 | 方向 |
|---|---|---|
| `energy` | 精力 | 高 = 充沛 |
| `satiety` | 饱腹 | 高 = 吃饱了（= 100 − `raw.hunger`） |
| `hydration` | 水分 | 高 = 不缺水（= 100 − `raw.thirst`） |
| `stress` | 压力 | 高 = 紧绷 |
| `pain` | 疼痛 | 高 = 疼 |
| `mood` | 心境 | **−60~+40**，0 附近 = 平常（这是唯一一个带负值的量） |
| `euphoria` | 欣快 | 高 = 兴奋 |
| `dysphoria` | 烦躁 | 高 = 烦躁 |

**睡眠**（`sleep` 对象，v1.5.0 补齐）：

| 字段 | 含义 |
|---|---|
| `sleeping` / `stage` | 此刻是否睡着 / 分期（`awake` `light` `deep` `rem`） |
| `debt_h` | **睡眠债（小时）** —— 欠了多少小时的觉，长期熬夜累积、慢慢还 |
| `debt_penalty` | 这笔债折算成的精力扣分（每小时 ≈ −4，上限 −25）。运动否决与「有效精力」用的就是它，对接方不必自己再算 |
| `last_sleep_hours` | 最近一次**完整**睡眠的时长（小时），午睡不计 |
| `quality` | 最近一觉的质量评分 0~100（0 = 还没有可评的整觉） |
| `forced_sleep` | 是否处于「连续清醒过久、强制入睡」 |

> 为什么要单独给 `debt_h`：顶层只有 `sleeping` 时，外部只能知道「她此刻睡着了没」，
> 不知道她**睡够没有**。要判断「今天该不该让她早点睡」「她是不是已经连熬三夜」，
> 必须看睡眠债。它与 `energy` 不是一回事：`energy` 是当下 ATP，
> 睡眠债是历史欠账，两者会同时很差但成因不同。

- `words` 是同一批数值的中文分档词，可以直接塞进叙述模板；空串表示该维度没有词表。
- `raw` 保留**原始语义**：`hunger` / `thirst` 是「值越高越糟」。要自己算方向时用它。
- `mood` 取的是 `mood_tone`（**心境底色**，τ≈4 小时），不是 `mood_valence`
  （瞬时情绪，约 20 分钟衰减回 0）。两者都在 `raw` 里——
  「这一句话让她开心」看 `mood_valence`，「她今天心情不错」看 `mood_tone`。
- **是否生病看 `ill.sick`，别拿 `raw.health` 当判据**：health 是长期综合健康，
  一场普通感冒期间它照样是 100。`sick` 的判据是三条取或：
  `infection ≥ 0.05`（感染曲线起来了）、`sickness ≥ 0.25`（生病行为明显）、住院中。
- **是否生理期看 `period.on_period`**（对应状态里的 `menstruating`）。
  `phase` 是周期相位（follicular / ovulation / luteal），`uterus_phase` 是子宫相位
  （proliferative / secretory / menstrual），两套并列、不要当成一个。
  `flow` 是当前经血量 0~1，`pms` 是经前综合征强度 0~1。
  `menarche_done=false` 表示这具身体还没初潮，此时 `period` 各项没有意义。
- `text` / `brief` 是插件自己的两句话（`describe()` 与 `brief()`），已按「只报异常」去噪，
  可以直接说给用户听，但**别把它当作完整状态**——正常项在里面被省略了。

### 16.9 `apply_emotion(...)` — 写入（v1.5.0，预留通道）

把一段情绪状态写进身体。**按增量生效**，写完照常自然衰减。

```python
apply_emotion(valence=30, stress_delta=5, label="月考排名下滑", source="calendar-plugin")
apply_emotion(valence=-45, intensity=1.5, reason="被约谈")     # 力度 1.5 倍
apply_emotion(emotion={"valence": 20, "arousal": 70})          # 字典通道
```

| 参数 | 范围 | 作用 |
|---|---|---|
| `valence` | −100~+100 | 瞬时情绪效价（正 = 愉悦），**乘以 intensity 后累加**进 `mood_valence` |
| `intensity` | 0~2（默认 1） | 力度系数，表达「同向但更轻 / 更重」 |
| `stress_delta` | ±20 | 压力增量，直接加到 `stress` |
| `depression_delta` | ±20 | 长期心境增量，直接加到 `depression` |
| `tone_delta` | ±16（默认 0） | 心境底色 `mood_tone` 增量（v1.5.5 起），目标范围 −60~+40，写入后按 4 小时自然回落 |
| `label` / `reason` / `source` | 字符串 | 回显，便于审计是哪个事件写的 |
| `request_id` | 字符串 | 幂等键：同一条消息重试只生效一次，第二次返回 `duplicate: true` |
| `emotion` | dict | **预留通道**，见下 |

返回：

```json
{"ok": true, "version": 1, "request_id": "e-1",
 "applied": {"valence": 30.0, "stress_delta": 5.0, "depression_delta": 0.0, "tone_delta": 0.0},
 "state": {"mood_valence": 30.0, "stress": 25.0, "depression": 2.0,
           "euphoria": 6.1, "dysphoria": 1.4, "mood_tone": -3.2},
 "label": "月考排名下滑", "reason": "", "source": "calendar-plugin",
 "ignored": []}
```

**为什么是增量而不是绝对值**：身体的情绪自己会走（`mood_valence` τ≈20 分钟、
`stress` 约 15 分钟回基线）。写「直接设为 8 分」的接口，第二天一定和引擎打架；
写增量则「她因为这件事高兴了一点」与「然后照常褪去」两条逻辑都成立。

**「预留」的含义**：`emotion` 是字典通道，认得出的键（`valence` / `intensity` /
`stress_delta` / `depression_delta` / `tone_delta` / `label` / `reason` / `source`）并入同名参数；
**认不出的键原样列进 `ignored`**，不报错、也不猜它的意思。以后你的情绪模型加维度时，
先把整包发过来——`ignored` 就是不生效的那几维，这边接住之前不会假装接住了。

- `NaN` / `inf` 一律按 0 处理（否则 `min/max` 钳位会把它变成 +100，一句话顶满情绪）。
- 累加而不是覆盖：一轮对话里多个分句各判一次不会互相覆盖。
- 情绪三层各有时间尺度：`depression`（几天）> `mood_tone`（4 小时，主要由身体状态驱动，
  也可增量写入）> `stress`（15 分钟）> `mood_valence`（20 分钟，自衰减）。

### 16.10 `log_exercise(kind, minutes, ...)` — 写入（v1.5.0）

外部插件报告一次运动。复用日程运动用的**同一条入口** `engine.request_exercise`，
不另造运动模型。

```python
log_exercise(kind="去操场跑步", minutes=30, source="calendar-plugin")
log_exercise(kind="瑜伽拉伸", minutes=20)
```

- `kind` 是运动名（自由文本），按关键词认**程式**：
  `cardio`（跑步/骑车/游泳/球类/跳绳…）、`strength`（力量/撸铁/深蹲/卧推…）、
  `yoga`（瑜伽/拉伸/普拉提…）。认不出时程式为空串，引擎按中等强度处理。
- 程式决定强度：`cardio → mid`、`strength → high`、`yoga → low`，
  并决定间歇结构（跑多久 / 歇多久）与运动后 `DOMS` 的强度。
- **强度不接受外部指定**：日程插件给不出配速与间歇结构，硬收一个 `"high"` 只是假装知道。
  这是已知限制。
- `minutes` 夹在 **5 分钟 ~ 引擎上限**（`exercise.max_minutes`，默认 45）之间。

返回：

```json
{"ok": true, "version": 1, "request_id": "", "accepted": true,
 "kind": "去操场跑步", "style": "cardio", "minutes": 30.0, "refused": "",
 "source": "calendar-plugin", "note": "",
 "state": {"exercising": true, "exercise_intent": "mid", "energy": 80.0,
           "pain": 0.0, "thirst": 20.0}}
```

**`accepted: false` 不是错误**，是身体对日程投的反对票，原因在 `refused` 里，
原样返回。会被否决的情形：正在睡 / 正在疼（按程式分档）/ 肌肉酸痛未恢复 /
室外体感过于极端 / 严重缺水 / 精力不足（含睡眠债扣分）/ 昨晚睡得太少 /
运动功能已在配置中关闭 / 正在住院。

### 16.11 `report_environment(indoor, location="", ...)` — 写入（v1.5.0）

外部插件报告「她此刻在室内还是室外」。日程插件按课表知道下一节是体育课还是自习，
比身体从地点名里认关键词（操场 / 教室 / 宿舍）准得多。

```python
report_environment(indoor=False, location="操场", source="calendar-plugin")
report_environment(indoor="室内")      # 字符串也收
```

- `indoor`：`True` = 室内。宽松收 `1/0`、`"true"/"false"`、`"室内"/"室外"`；
  **认不出的写法返回 `ok: false`，不默认成室内**悄悄写进去。
- 写进去之后立刻生效：风冷只在室外算，室外极端天气与大风还会否决运动。
- 联动侧另外记一条「对方声明」，**保鲜期 30 分钟**：期间天气循环每半小时那次
  关键词猜测不会把它覆盖回去；过期后自动退回猜测 —— 免得对方掉线后她永远停在「在操场」。
- `location` 会同时写进联动的地点线索（影响室内外判断与天气城市之外的场景描述）。

```json
{"ok": true, "version": 1, "request_id": "env-1",
 "indoor": false, "changed": true, "location": "操场", "source": "calendar-plugin",
 "env": {"indoor": false, "temp_c": 18.0, "feels_c": 16.4, "humidity": 62.0,
         "load": 0.21, "wind_ms": 3.2},
 "declared_ttl_s": 1800.0}
```

### 16.12 `request_medication(severity, scene="school", note="", request_id="")` — 写入（v1.5.0）

生病申请用药的入口（学生插件吃药联动的接口一）。**开不开、开什么药由身体决定**；
开出后身体会自动回调学生插件的 `set_medication` 下医嘱 —— 决定不通过返回值生效。

```python
request_medication(severity=0.42, scene="school", note="有点发烧，去医务室拿了药",
                   source="maibot-student-life", request_id="w88347...:ask")
```

- **没病不开药**：身体判定没有活动性感染时返回 `accepted: false`（诊断必定正确）。
- **不多开**：已有在执行的医嘱时返回 `accepted: false`。
- **两条路线**（`[pharma] self_med_ratio` 控制比例，默认 0.5）：
  - `route: "hospital"` —— 诊断正确、对症、疗程按病情给足（病毒 3~5 天 / 细菌 5~7 天）、
    医保后自付很低；熟练度 +0.5；
  - `route: "self"` —— 按「久病成医」熟练度掷骰子（min(熟练度, 95%)），
    找对 +1%、找错 +0.5%；**找错时买到的药不对症、无疗效**（照样会下医嘱、照样会被吃掉）。
- 返回 `{"ok": true, "accepted": true, "route": "hospital", "correct": true, "drugs": [...],
  "until": "2026-12-20", "course_days": 4, "cost_yuan": 12.5, "prescribed": true, ...}`；
  `prescribed` 表示学生插件医嘱是否下达成功（对方不在线时为 `false`，本侧记账不受影响）。

### 16.13 `log_medication(items, stopped=False, note="", request_id="")` — 写入（v1.5.0）

她吃了一剂药（接口三）。每剂进药代动力学：先进胃肠道隔室、按吸收半衰期入血浆、
按消除半衰期衰减；对症退热、对因清除由此起效。

```python
log_medication(items=["退烧药"], stopped=False, note="饭后把退烧药吃了",
               source="maibot-student-life", request_id="w88347...:med")
```

- 药名收目录名 / 别名 / 包含（"阿莫西林胶囊" 认得出阿莫西林）；认不出列进 `unknown`，不报错。
- `stopped: true` 会清掉身体侧的当前医嘱记账（学生侧 `until` 到期自动停药后同步用）。
- **疗效硬规则**：抗病毒药只对病毒性感染有效、抗生素只对细菌性感染有效、
  解热镇痛只压症状不改变病程；错药无疗效也无额外伤害（不做毒性建模）。

### 16.14 `medication_snapshot()` — 只读（v1.5.0）

当前血药浓度（胃肠道 / 血浆隔室）、正在起效的疗效，以及「久病成医」特质面板。

```json
{
  "ok": true, "version": 1,
  "gut": [{"id": "paracetamol", "name": "对乙酰氨基酚", "class_name": "解热镇痛药", "amount": 0.31}],
  "plasma": [{"id": "paracetamol", "name": "对乙酰氨基酚", "amount": 0.72}],
  "effects": {"relief_fever": 0.81, "relief_sick": 0.26, "kill": 0.0, "clearance": 1.0},
  "trait": {"name": "久病成医", "proficiency": 76.5, "success_rate_pct": 76.5,
            "cap_pct": 95.0, "self_ok": 1, "self_bad": 0, "doctor": 1},
  "order": {"route": "hospital", "until": "2026-12-16", "course_days": 4.0}
}
```

- `trait.proficiency` 是**长期特质**，随存档持久：初始 75（找对率 75%），找对 +1、
  找错或医院开药 +0.5，上限 100；自购成功率另封顶 95%（`cap_pct`）。
- `effects.clearance` 是药物的持久清除系数（感染负荷剩余比例，1 = 没清掉），
  对症治疗期间持续下降，感染结束自动复位。

### 16.15 `wake_by_message(hold_minutes=0.0, label="")` — 写入（v1.5.1）

学生插件在睡眠中收到目标私聊消息时调用，用于立即唤醒身体；联动开启时宿主自己的消息拦截不会替学生侧唤醒，所以走这个公开接口。

```python
wake_by_message(hold_minutes=10.0, label="玩家私聊")
```

- `hold_minutes > 0` 时同时设置本次唤醒的保持分钟数（1~120），之后引擎沿用 `wake_pending` 窗口。
- 身体已醒且不在唤醒保持中时返回 `ok=true, changed=false`；保持中再次调用会重置保持起点并返回 `extended=true`。
- 强制睡眠且 `force_sleep_wakeable=false` 时返回 `ok=false`，不会强行叫醒。
- 成功唤醒会把 `sleeping` 置为 `false`、`sleep_stage` 置为 `awake`、`sleep_depth` 归零，并返回唤醒前后的阶段与 `wake_count`。

### 16.16 契约

1. **单位固定**：`bac` = g/L，`chyme_alcohol` = g，`volume_ml` = mL，`world_t` = 秒（float，单调递增）。
2. **幂等**：`log_drink` / `log_meal` / `apply_emotion` / `log_exercise` / `report_environment` /
   `request_medication` / `log_medication`
   的 `request_id` 重复提交只生效一次，
   第二次返回 `duplicate: true`，且**不再改动身体状态**。
3. **部分成功**：未知食材不抛错，`unknown` 列出，`ok` 仍为 `true`；
   `apply_emotion` 认不出的键列进 `ignored`，同样不报错。
4. **只读无副作用**：`drunk_snapshot` / `get_clock` / `list_foods` / `get_state` / `body_sensation`
   不触发仿真步进、不落盘。
5. **版本**：返回里带 `version`，以后加字段不改已有字段语义。
6. **频率**：只读接口建议 30~60 秒一次（调用方可缓存）；`log_drink` / `log_exercise` 是低频写。
7. **能力声明**：调用方 `_manifest.json` 必须声明 `api.call`，否则宿主抛 `[E_CAPABILITY_DENIED]`。
8. **写入一律是增量**：`adjust_mood` 与 `apply_emotion` 都不设绝对值 ——
   身体的情绪会自己衰减，写死一个数第二天必然和引擎打架。
9. **否决不是失败**：`log_exercise` 返回 `accepted: false` 表示身体拒绝了这次运动，
   `ok` 仍为 `true`、原因在 `refused` 里；只有参数错或身体未就绪时才 `ok: false`。
10. **外部声明有保鲜期**：`report_environment` 与拉取到的 `indoor` 都只算 30 分钟，
   过期后身体退回按地点关键词猜。这不是缺陷 —— 对方掉线后继续用旧值，等于让她永远停在操场。
11. **缺省不等于零**：拉取型字段（`indoor` / `sleep` / `current`）对方没给就是 `None` / 空，
   身体**不会**把它当成「室内」「醒着」「在活动」；调用方要按「没有信息」处理。

---

## 十七、外部日程插件联动的字段契约

> 这一节是**本插件期待那个尚未发布的日程插件提供什么**。
> 反过来，「她此刻什么感觉」已经由 16.8 备好，对方直接调即可。
> 对方尚未实现这些接口；实现之后，本插件**不需要改动**就能接上。

### 17.1 生活状态：`get_life_state()` — 对方实现，本插件拉取

把「日程引擎」填 `student`（或留 `auto` 且没装麦生活/麦织）时，本插件每 5 分钟
（`link.interval_seconds`）调一次 `api.call("<插件ID>.get_life_state")`。

最小可用形状（字段名与本插件对麦生活的既有映射保持同名，双方省一层翻译）：

```json
{
  "ready": true,
  "enabled": true,
  "date": "2026-12-12",
  "queried_at": "2026-12-12T10:30:00+08:00",

  "sleep_phase": "awake",
  "current": {"kind": "class", "summary": "数学课",
              "location": "高三(2)班", "start": "08:00", "end": "08:45"},
  "next_plan": {"kind": "meal", "summary": "午饭", "start": "12:10", "end": "12:40"},
  "sleep_until": "",
  "indoor": true,

  "energy": 62,
  "mood": 15
}
```

| 字段 | 本插件怎么用 |
|---|---|
| `ready` / `enabled` | 任一为 `false` → 视为「没有信息」，保持上次注入值，两个周期后回落中性。**不会**把睡眠/活动归零。 |
| `sleep_phase` | 睡眠深度映射，取值 `awake` / `woken` / `falling_asleep` / `light_sleep` / `deep_sleep`。给不出就留空 —— **不要**为了填字段写 `awake`，那等于替身体宣布「她醒着」。 |
| `current.kind` | 活动强度。认这七个：`sleep` 0.0 / `rest` 0.05 / `break` 0.08 / `free` 0.10 / `meal` 0.10 / `class` 0.20 / `study` 0.25；认不出的按 0.0（静息）。`kind == "sleep"` 且没给 `sleep_phase` 时按浅睡处理。 |
| `current.summary` | 文本。三餐（`kind == "meal"`）与运动（关键词）都从这句话里认；**点名具体食物**（「食堂吃午饭：番茄炒蛋配米饭」）才能记到具体食材，写「吃饭」就只能按餐段配。 |
| `current.start` / `end` | 与 `date` 一起做三餐去重键；缺了也不会重复触发，但跨天去重会退化成按墙钟日期。 |
| `current.location` | 室内外判断（进而影响天气对体温/运动的修正）。 |
| `indoor`（**v1.5.0 新增，推荐给**） | 她此刻在不在室内。**真布尔**：`true` = 室内。也认 `env_indoor` / `is_indoor` / `current.indoor`，以及取反的 `outdoor` / `is_outdoor`。给了就压过地点关键词；保鲜期 30 分钟。**没给就留空，别为了填字段写 `true`** —— 那等于替身体宣布「她在屋里」，风冷与室外天气否决会跟着错。 |
| `next_plan` | 注入对话时补一句「日程上 12:10 的下一步是「午饭」」。 |
| `sleep_until` | 睡着时「醒来时刻」以它为准（ISO，带时区）。 |
| `queried_at` | 时钟对齐（`link.sync_clock`）用，带时区。 |
| `energy` / `mood` | **只作参考**，写进联动状态与对话提示，**不写进身体** —— 身体精力由 ATP 派生、心情有自己的驱动，直传会让两套模型互相覆盖。 |

本插件对这份数据只做三件事：写 `engine.link_sleep` / `engine.link_activity` /
`engine.link_wake_hour`，触发三餐，认运动。**不会**推进你的世界、不会写你的存档。

### 17.2 对方怎么把「吃了什么 / 做了什么运动」交过来

两条路，任选或都用：

1. **走 17.1 的 `current.summary`**：本插件自己解析（关键词认食物、认运动程式）。
   省事，但只能记住摘要里出现的词。
2. **直接写**：`log_meal(items=[{"label":"番茄炒蛋","amount_g":180}, ...], note="食堂")`
   与 `log_exercise(kind="去操场跑步", minutes=30)` —— 精确到克与分钟，且带 `request_id` 幂等。
   见 16.5 与 16.10。

### 17.3 反方向：把情绪写回身体

用 16.9 的 `apply_emotion`。**用增量**（这件事让她高兴了 +30），不要试图设绝对值；
认不出的维度照原样发过来，`ignored` 会告诉你是哪几维还没被接住。

---

## 睡眠结构：`webui_now` 的 `sleep` 对象

> 这一节是给前端与二次开发对接用的，不是上面那套给其他插件的公开 API。
> 字段由 `LifeBodyPlugin._sleep_view()` 产出，遵循「只加字段、不删字段」。

### 一张卡上有三套口径

睡眠卡片同时展示「结构行」「最近一夜」「夜间分期图」，三者**来源不同**，看数据时别把它们当成同一个数：

| 界面位置 | 字段 | 口径 |
|---|---|---|
| 浅睡 / 深睡 / REM / 总时长 | `light_h` `deep_h` `rem_h` `total_h` | **最近一次合格 bout**。午睡不计入，永远不会显示午睡时长。 |
| 最近一夜 / 整夜构成 | `last_night` | **按夜聚合**后的一整夜（同一晚的多段 bout 合并）。 |
| 夜间分期图 | `bouts` + `history` 采样 | 按 `last_night.start_t`/`end_t` 裁剪真实采样点。 |

### 字段

| 字段 | 类型 | 含义 |
|---|---|---|
| `total_h` `light_h` `deep_h` `rem_h` | float | 结构行时长（小时），口径为最近一次合格 bout |
| `light_pct` `deep_pct` `rem_pct` | float | 上述三段占 `total_h` 的百分比（0~100） |
| `quality` | float | 睡眠质量评分 0~100（PSQI 成分的 7 日类比，见 `docs/血糖与睡眠文献依据.md`） |
| `debt_h` | float | 睡眠债（小时） |
| `stage` / `stage_text` | str | 当前分期 `awake\|light\|deep\|rem` 及中文名 |
| `sleeping` | bool | 此刻是否睡着 |
| `bout_active` | bool | 当前是否处在「连续睡眠区间」中（已入睡且未结算） |
| `cycle_index` / `cycle_pos` | int / float | 本夜第几个 NREM-REM 周期、当前周期进度 0~1 |
| `last_sleep_hours` | float | 最近一次**合格** bout 的睡眠小时（午睡不写） |
| `counts_as_night` | bool | 当前口径下的时长是否已达合格夜门槛 |
| `min_bout_hours` | float | 合格夜门槛（默认 4.0） |
| `last_night` | obj | 最近一夜的聚合视图，见下 |
| `week_nights` | int | 近 7 日**合格夜数**（按夜计数，不按 bout 段数） |
| `week_hours` `week_quality` `week_efficiency` | float | 近 7 日汇总（时长 / 按小时加权评分 / 按小时加权效率） |
| `week_skipped` | int | 近 7 日被判为午睡而跳过的段数 |
| `bouts` | list | 最近 7 段合格 bout，元素含 `start_t` `end_t` `hours` `light_h` `deep_h` `rem_h` `quality` `efficiency` `wakes` `cycles` `night_key` |
| `depth` | float | 睡眠深度 0~1（0 = 清醒，1 = 熟睡） |
| `awake_h` | float | 当前 bout 内累计清醒小时（计入在床时间，不计入睡眠时长） |
| `wake_count` | int | 本 bout 被唤醒次数 |
| `wake_by_message` `wake_by_thirst` `wake_by_bladder` | int | 上述唤醒按原因分类的计数 |
| `wake_pending` | bool | 是否处于「已判定唤醒、等待生效」的过渡态 |
| `last_wake_reason` | str | 最近一次唤醒原因（中文短语） |
| `awake_hours` | float | 连续清醒小时数（强制睡眠判据用） |
| `forced_sleep` | bool | 是否处于强制睡眠（连续清醒过久，无视作息窗口） |
| `microsleep_count` | int | 微睡眠次数 |

### `sleep.last_night`

空的或异常的夜一律返回 `{}`，前端各字段按 `—` 显示，无需做 None 判断。

| 字段 | 含义 |
|---|---|
| `start_t` `end_t` | 这一夜的起止（仿真秒）。**分期图用它裁剪区间**，否则一次日间小睡会被当成「最近一段睡眠」画进图里 |
| `hours` | 整夜累计睡眠小时（各段 bout 之和） |
| `bout_h` | 整夜在床小时（含中途清醒） |
| `bouts` | 这一夜由几段 bout 合并而成 |
| `cycles` | 这一夜累计的 NREM-REM 周期数 |
| `wakes` | 夜内被唤醒次数 |
| `light_h` `deep_h` `rem_h` | 整夜分期构成 |
| `quality` `efficiency` | 按小时加权的评分与睡眠效率 |

### 夜归属与午睡判定

- **夜归属看入睡时刻**：同一 `night_key` 的 bout 合并为一夜。取入睡时刻而不是醒来时刻，是为了让「02:45 睡到 12:13」这种晚起仍归前一晚 —— 用醒来时刻会因为它越过正午分界而被劈成两夜。
- **`night_key` 在结算时固化**：写进 `bout["night_key"]`,之后只读不算。它**不随 `clock_offset` 漂移而改变**（`sync_clock` 同步、重启按墙钟重对齐都会改 `clock_offset`，早期版本因此出现过「两夜并一夜」）。
- **午睡判定**：`总时长 < min_bout_hours` **且** bout 起点不在夜间窗口（含前后 2 小时余量）→ 记午睡，只累加 `week_skipped`，不写 `sleep_bouts`、不写 `last_sleep_hours`、不结算睡眠债。
- **存档迁移**：`BodyState.sleep_night_rule < 2` 的旧存档，在 `_restore()` 时会按 `sleep_bouts` 用新规则整体重建一次 nights（幂等），并把标记置为 2。
