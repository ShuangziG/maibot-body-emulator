# WebUI 页面说明（v1.5.0）

插件在宿主 WebUI 里提供 **4 个页面**。本文件逐页说明：放在哪、读哪些查询、有哪些区块、
每个区块里的每一项是什么、怎么交互、数据从哪来。

所有页面都是**只读快照**：只读插件内存里的 `BodyState`，不推进仿真、不发网络请求。
唯一会写入的是 `now` 页的四个干预按钮（喝水 / 安排一餐 / 开始运动 / 停止运动）。

---

## 0. 总览

| page id | 标题 | 位置 | 入口文件 | 查询（只读） | 动作（写入） |
|---|---|---|---|---|---|
| `now` | 麦麦此刻的身体 | 工作区（workspace） | `webui/now.html` | `now` / `history` / `events` | `intervene` |
| `timeline` | 体征与睡眠统计 | 侧边栏（sidebar） | `webui/timeline.html` | `history` / `events` / `sleep` | — |
| `organs` | 内脏与食物库 | 侧边栏（sidebar） | `webui/organs.html` | `organs` / `foods` / `waveforms` | — |
| `vitals` | 血液与生活习惯 | 侧边栏（sidebar） | `webui/vitals.html` | `blood` / `nutrition` | — |

四个页面都有共同的外壳：

- **顶栏**：品牌区（标题 + 版本 / 生成时间 / 皮肤），右侧是跨页跳转按钮与「刷新」。
- **错误条**：任一查询失败时显示「数据异常：<原因>」，不弹窗、不白屏。
- **页脚**：数据来源与口径说明（步长、时间流速、步进异常；或统计与参考区间的出处）。

页面由 `webui/_build.py` 拼装：`_style.css` + 各页 `_<page>_body.html` + `_<page>_extra.html`（该页专用样式）
+ `_<page>_js.html`。**改页面要改源片段再构建**，直接改 `*.html` 会在下次构建时被覆盖：

```bash
python -B webui/_build.py now       # 或 timeline / organs / vitals / all
```

宿主的查询有两条硬约束，页面按此实现：单次响应不超过 **20000 个 JSON 元素**；
同一时刻最多 **2 个 pending 请求**，所以四页都用串行队列依次发起查询。

### 0.1 四种皮肤 × 明暗（v1.5.0）

外观由 `[ui] style` 一项决定，四套皮肤各有亮、暗两版：

| `[ui] style` | 内部键 | 变量来源 | 观感 |
|---|---|---|---|
| `大字报`（默认） | `poster` | 自带 | 纸白 / 墨黑 / 红三色，巨型时钟，特粗分隔线；图表同色序列靠虚线区分 |
| `监护仪` | `monitor` | 自带 | 深色仪表盘，等宽数字，体征卡带正常带游标 |
| `暖纸手账` | `journal` | 自带 | 米色纸，圆角卡片，01–05 编号小节 |
| `旧版手环` | `band` | 宿主 `--maibot-*` | 1.4.x 的原样外观，完全跟随宿主主题 |

**明暗不单独配置**，跟随宿主：宿主切主题时给 `<html>` 加 `.dark` 并推 `maibot:context`，
插件把皮肤与明暗落到 `.lb-root` 的 `data-skin` / `data-theme` 上，CSS 两套变量各写一份。
换皮肤**不重排 DOM**，只换变量与图表配色，所以四个页面共用同一套结构。

下面六张是同一天、同一份数据的三套皮肤 × 明暗对照（点击看原尺寸）：

<table>
  <tr>
    <td align="center" width="50%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/webui-poster-light.png"><img src="images/webui-poster-light.png" width="440" alt="大字报 · 亮色"></a><br>
      <sub><b>大字报 · 亮色</b> · 纸白底、黑体巨钟、特粗分隔线，体征 2×4 网格，异常项标红</sub>
    </td>
    <td align="center" width="50%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/webui-poster-dark.png"><img src="images/webui-poster-dark.png" width="440" alt="大字报 · 暗色"></a><br>
      <sub><b>大字报 · 暗色</b> · 同一版式反相：黑底白字，红色仍只留给异常与图表</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/webui-monitor-light.png"><img src="images/webui-monitor-light.png" width="440" alt="监护仪 · 亮色"></a><br>
      <sub><b>监护仪 · 亮色</b> · 白底细线卡片、青色描边、等宽数字，像白天病房的监护屏</sub>
    </td>
    <td align="center" width="50%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/webui-monitor-dark.png"><img src="images/webui-monitor-dark.png" width="440" alt="监护仪 · 暗色"></a><br>
      <sub><b>监护仪 · 暗色</b> · 深色仪表盘，体征卡内画正常带与当前值游标</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/webui-journal-light.png"><img src="images/webui-journal-light.png" width="440" alt="暖纸手账 · 亮色"></a><br>
      <sub><b>暖纸手账 · 亮色</b> · 米色纸、圆角卡片、01–05 编号小节，体征三列平铺</sub>
    </td>
    <td align="center" width="50%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/webui-journal-dark.png"><img src="images/webui-journal-dark.png" width="440" alt="暖纸手账 · 暗色"></a><br>
      <sub><b>暖纸手账 · 暗色</b> · 深褐纸配同一套圆角卡片，夜间看不刺眼</sub>
    </td>
  </tr>
</table>

*图 0-1 … 图 0-6 · 三套皮肤 × 亮 / 暗。四页共用同一套皮肤变量；「旧版手环」不吃这些变量、
直接沿用宿主配色，故不单独截图。*

---

## 1. `now` — 麦麦此刻的身体

<img src="images/webui-now.png" width="900" alt="麦麦此刻的身体">

*图 1 · `now` 页：身体时钟与四个干预按钮、核心体征、睡眠结构与夜间分期图、月经周期、引擎自述、胃里的东西、体感条、事件流、近 24 小时三张曲线。*

**定位**：一眼看清「她现在怎么样」，并允许对生活行为做最小干预。
**刷新**：进入页面拉一次；点「刷新实况」重拉；不自动轮询（轮询由宿主页面生命周期决定）。

### 查询与动作

| 名称 | API | 参数 | 用途 |
|---|---|---|---|
| `now` | `webui_now` | — | 一次性拿到体征、体感、睡眠、月经、胃内容物、今日计数、自述与 brief |
| `history` | `webui_history` | `hours` 1–72（默认 24） | 近 24 小时采样序列，喂三张曲线 |
| `events` | `webui_events` | `limit` 1–400、`kind`（可选） | 「最近发生的事」事件流 |
| `intervene` | `webui_intervene` | `kind`：`drink` / `eat` / `snack` / `exercise_on` / `exercise_off` | 干预按钮；宿主先弹「确认对麦麦的身体做这次干预？」 |

### 区块

**① 身体时钟**

- 大时钟（仿真时刻）、相位（如「下午」）、运行状态（运行中 / 暂停）、第 N 天。
- 今日计数四项：**今日进食**（次）、**今日饮水**（次）、**今日排尿**（次）、**累计尿量**（L）。
- 四个干预按钮：**给她喝水**（`drink`）、**安排一餐**（`eat`）、**开始运动**（`exercise_on`）、
  **停止运动**（`exercise_off`）。点击后走宿主确认，成功即重拉 `now`。

**② 核心体征**（网格，随数据自动铺排）

心率（bpm）、血压（收缩/舒张 + MAP 判读）、血氧（%）、血糖（mmol/L）、体温（℃）、呼吸（次/分）、
血容量与血红蛋白等——每张卡都带数值、单位与分档词，颜色按正常/偏高/异常三档。

**③ 睡眠结构**

- **最近一夜**：合并后的整夜（同一夜中途醒来会被并成一夜，这是 v1.4.0 起的独立口径）。
- **整夜构成**：浅睡 / 深睡 / REM / 清醒 的时长拼条。
- **当前周期**：若在睡，显示当前睡眠周期序号。
- **分期条 + 夜间分期图**（canvas）：按小时铺开的分期带，图例含清醒 / REM / 浅睡 / 深睡 / 心率。
- **浅睡 / 深睡 / 快速眼动**三个时长，**睡眠质量**（分）、**睡眠债**（小时），以及一句备注
  （例如「昨夜 7.2 小时，深睡占比偏低」）。

**④ 月经周期**（该功能关闭时整块不出现）

- **周期环**（canvas 圆环）+ **周期日**、**子宫相位**（增殖期 / 分泌期 / 行经期）、
  雌二醇（`E2`）、孕激素（`P4`）、**疼痛** 0–100。

**⑤ 她自己会怎么说**

- `speech`：引擎直接生成的中文自述（第一人称），就是注入规划侧那段话的来源。
- `brief`：等宽字体的缩写串（HR / BP / Glu …），给监控与排错用。

**⑥ 胃里的东西**

- **胃内容物**（mL）+ 进度条、**最近一餐**、**最近饮品**、**血乙醇**（g/L）、**咖啡因**（mg），
  以及一句胃排空阶段的说明（如「差不多消化完了」）。

**⑦ 体感**（0–100）

精力、饥饿、口渴、压力，四项横条；颜色随档位（低值未必是好事，例如饥饿越高越红）。

**⑧ 最近发生的事**

事件流列表（时间 + 文案 + 类型标色）：进食、饮水、排尿、运动、住院、告警等。

**⑨ 近 24 小时体征**（三张 canvas，每 60 仿真秒一个采样点）

| 图 | 曲线 |
|---|---|
| 心电/血压图 | 心率（bpm）、收缩压、舒张压 |
| 代谢图 | 血糖（左轴 mmol/L）、体温（右轴 ℃） |
| 情绪图 | 欣快、烦躁、压力、心境底色（右轴，τ=4h）、瞬时情绪效价（右轴 −100~+100） |

**页脚**：仿真步长、时间流速、步进异常（正常显示「无」）。

---

## 2. `timeline` — 体征与睡眠统计

<img src="images/webui-timeline.png" width="900" alt="体征与睡眠统计">

*图 2 · `timeline` 页：顶部计数卡、全天曲线、七档睡眠统计（周视图）、最近 7 夜逐夜图谱、事件流、采样回放。四个区块都可折叠。*

**定位**：翻历史。曲线看趋势，睡眠区看最近 7 夜与日/周/月/年统计。

### 查询

| 名称 | API | 参数 | 用途 |
|---|---|---|---|
| `history` | `webui_history` | `hours` 6 / 12 / 24 / 48 | 全天曲线与采样回放共用一份序列 |
| `events` | `webui_events` | `limit`、`kind` | 事件流 |
| `sleep` | `webui_sleep` | — | 最近 7 夜（含分期分段）+ 四档统计 + 构成 + 对比 |

### 区块

**① 计数卡行**（顶部，随数据自动铺排）：今日进食 / 饮水 / 排尿等计数。

**② 全天曲线**（可折叠，`data-key="charts"`）

- 时间窗下拉：**近 6 / 12 / 24 / 48 小时**（默认 12）。
- 图一：心率、收缩压、舒张压；图二：血糖（左轴）、胃内容物（右轴）。

**③ 睡眠统计**（页面主体，不可折叠）

- 标题右侧显示当前档的日期范围；四个标签页 **日 / 周 / 月 / 年**（默认「周」）。
- **统计卡**（每档四张）：总睡眠时长、平均就寝时间、平均起床时间、睡眠效率（或夜数）。
- **按天堆叠柱**（canvas）：深睡 / 浅睡 / REM / 清醒 / 零星小睡，配图例。
- **当夜分期图**（仅在「日」档出现）：那一夜的完整分期带 + 就寝起床与各期占比。
- **睡眠总览**：日均总睡眠、日均夜间睡眠、日均零星小睡。
- **分期构成圆环**（canvas）+ 参考区间判读（深睡 / 浅睡 / REM 占比、效率、日均时长是否落入区间）。
- **与上期对比**：本周 vs 上周、本月 vs 上月、今年 vs 去年，给出日均差。
- **页脚**：统计口径与参考值出处（AASM、Ohayon 等，见 REFERENCES）。

**④ 最近 7 夜**（可折叠）：每夜一行——缩略分期图、时长、就寝→起床、各期时长、效率、夜醒次数。
旧存档没有分期分段时，该行标注「无分期数据」。

**⑤ 事件流**（可折叠）：类型筛选 chips + 列表（时间、文案、类型）。

**⑥ 采样回放**（可折叠）：最近 40 个采样点的表（时刻 / 天 / 心率 / 血压 / 血糖 / 体温 / 精力 / 胃）。

**折叠**：四个可折叠区块的头像按钮切换展开，状态记在 `localStorage`（`lb:timeline:<key>`），
下次打开保持上次的样子；首次访问默认全展开。

---

## 3. `organs` — 内脏与食物库

<img src="images/webui-organs.png" width="900" alt="内脏与食物库">

*图 3 · `organs` 页：ECG/EEG 波形、按器官分组的 82 个生理字段（可逐组展开）、食物库与三餐候选池入口。*

**定位**：给她「做体检」。82 个生理字段按器官分组，外加食物库与三餐候选池。

### 查询

| 名称 | API | 用途 |
|---|---|---|
| `organs` | `webui_organs` | 心血管、呼吸、代谢、肾脏、消化道、内分泌、受体、体温、嗜好品共 82 字段，按器官分组返回 |
| `foods` | `webui_foods` | 311 种食物（23 项 FoodType + 288 项中式扩展 + 1 项画像）的成分表与三餐候选池 |
| `waveforms` | `webui_waveforms` | ECG 与 EEG 的实时合成波形 |

### 区块

**① 心电 / 脑电**：两路 canvas 波形（ECG、EEG），标注采样率与「仿真数据，非医学测量」。

**② 分组卡片**：顶部一排分组标签（全部 / 心血管 / 呼吸 / …），下面是按器官分组的字段卡。
每张卡默认只列关键字段，底部「展开全部 N 项」按钮看剩下的一一域名。

**③ 食物库**（`<details>`，点击展开）

- 搜索框：按中文名或 key 过滤（例如「米饭 / Rice / 主食」）。
- 「详表 / 简表」切换；分类标签（主食 / 蛋白 / 蔬果 / 饮品 …）。
- 表格列可排序，分页器控制每页条数；表头显示当前口径下的总数。

**④ 三餐候选池**（`<details>`）：早餐 / 午餐 / 晚餐 / 加餐各自的候选食材清单，
引擎按固定随机种子从池里选材，所以同样的存档会复现同样的三餐。

---

## 4. `vitals` — 血液与生活习惯

<img src="images/webui-vitals.png" width="900" alt="血液与生活习惯">

*图 4 · `vitals` 页：血液与免疫四组指标、膳食营养结构（质量分、供能比、警示标签）、16 项生活习惯判定。*

**定位**：血液、免疫、膳食结构与生活习惯四块，回答「她最近有没有在悄悄变差」。

### 查询

| 名称 | API | 用途 |
|---|---|---|
| `blood` | `webui_blood` | 血容量分账（血浆 / 红细胞）、血红蛋白与红细胞压积、铁与血小板、白细胞三分类、炎症指标 |
| `nutrition` | `webui_nutrition` | 供能比、纤维与四种微量营养素、膳食质量分、16 项生活习惯判定 |

### 区块

**① 疾病状态条**：正在生病 / 贫血 / 免疫张力偏低时给出提示与原因；正常时显示「一切正常」。

**② 血液与免疫**：分组卡片——血容量、红细胞、白细胞、凝血与炎症；每项带数值、参考区间与判读。

**③ 膳食营养结构**

- **质量分圆环**（conic-gradient，0–100）+ 三大供能比（蛋白 / 脂肪 / 碳水）与三条比例条。
- **警示标签**：纤维不足、铁偏低、钙不足等，按严重度上色。
- **分组卡**：供能、纤维、维生素与矿物质逐项数值与推荐量对照。

**④ 生活习惯**

- 左栏「正在符合（N）」：每项一张小卡，绿色边=正向习惯、红色边=负向习惯，附判定依据一句话。
- 右栏「未符合」：灰显列出其余项。
- 标 <code>代理</code> 的几项（冥想 / 松弛 / 工作狂 / 久坐）在本模型里没有对应动作，由作息与生理状态反推。

**页脚**：定量依据见 REFERENCES，阈值见 `body/habits.py` 与 `body/nutrition.py` 的模块头。

---

## 5. 页面 ↔ API 对照

| API | 版本 | 写入 | 服务的页面 |
|---|---|---|---|
| `webui_now` | 1 | 否 | now |
| `webui_history` | 1 | 否 | now、timeline |
| `webui_events` | 1 | 否 | now、timeline |
| `webui_sleep` | 1 | 否 | timeline |
| `webui_organs` | 1 | 否 | organs |
| `webui_foods` | 1 | 否 | organs |
| `webui_waveforms` | 1 | 否 | organs |
| `webui_blood` | 1 | 否 | vitals |
| `webui_nutrition` | 1 | 否 | vitals |
| `webui_intervene` | 1 | **是** | now（喝水 / 进食 / 运动） |

---

## 6. 约定与降级

- **只读优先**：除 `intervene` 外所有 API 都是只读快照，页面刷新不会改变身体状态。
- **缺字段降级**：任何一项取不到都显示「—」或整块隐藏（例如月经功能关闭时那块不渲染），
  不会让整页报错。
- **查询预算**：单次响应控制在 20000 元素以内（`webui_history` 会按预算降采样）；
  页面用串行队列发起查询，避免撞上宿主「最多 2 个 pending」的限制。
- **皮肤与明暗**：`[ui] style` 四套皮肤（大字报 / 监护仪 / 暖纸手账 / 旧版手环），
  明暗跟随宿主（`<html>.dark` 与 `maibot:context` 两种信号都认），对照图见 **§0.1**。
  三套新皮肤自带配色，旧版手环整套吃宿主 `--maibot-*`。根节点的 `color` / `background`
  用 `!important` 压住宿主 `.maibot-page`（两者同为单类选择器，否则暗色宿主下文字会被染成白字）。
  `webui/_skin_js.html` 在页面 js **之前**做四件事：给 `.lb-root` 与 `<html>` 挂 `data-skin` / `data-theme`；
  把页面 js 里写死的 canvas 十六进制色换成当前皮肤的 `--series-*`（大字报再按序列加虚线）；
  把顶栏 `#hdr-theme` 改写成「皮肤 · 风格 · 明暗」并用 `MutationObserver` 顶住页面回写；
  皮肤或明暗真的变了才派一次带 `__lbSynthetic` 的 `maibot:context` 触发重绘（它自己的监听会忽略该事件，不会自激）。
- **不联网**：页面内没有任何外链字体、图标或图片；所有图形都是内联 SVG 或 canvas。

---

相关文档：`配置指南.md`（配置项）、`更新报告_v1.5.0.md`（本版改动）、`../README.md`（功能与口径）。
---

## 7. 附：会话里的 `/body` 卡片

上面四个是 WebUI 页面；`/body` 在聊天里发出的是另一张图。它和页面读同一份 `BodyState`，
版式同样由 `[ui] style` 决定 —— v1.5.0 起四种。

### 7.1 旧版手环（`band`）

1.4.x 的版式，`style = "旧版手环"` 时**原样输出、一字未改**：左边六个体征格子，右上大钟与天气，
下面体感条、消化与睡眠，最底部月经周期。配色与尺寸仍在 `[card]` 段：`theme`（深色 / 浅色）、
`size`（标准 / 紧凑）、`show_weather`。

<img src="images/body-card-v2.png" width="460" alt="麦麦身体-健康手环卡片">

*图 5 · 会话里 `/body` 的旧版手环版式。三个进度环分别是健康（按分档变色）、
睡眠（紫色，满环 = 睡够 8 小时）、月经（四段相位）。*

### 7.2 三种新风格（`poster` / `monitor` / `journal`）

三套新风格是**独立渲染器**（`body/card_poster.py` / `card_monitor.py` / `card_journal.py`），
取值层共用 `body/card_common.py`：只读快照、缺字段降级、不引任何外部资源；
卡片 CSS 全部内联在文档里，所以脱离宿主也能渲染成图。

| `[ui] style` | 内部键 | 卡片尺寸（标准 / 紧凑，宽×高） | 版式 |
|---|---|---|---|
| `大字报` | `poster` | 900×1800 / 780×1570 | 纸白墨黑，超大时钟，体征「六项实时」逐行，异常红字 |
| `监护仪` | `monitor` | 900×1420 / 780×1240 | 深色仪表盘，ECG 示意波形，体征带正常带游标 |
| `暖纸手账` | `journal` | 900×1360 / 780×1190 | 米色纸，01–05 编号小节，体征分三列卡片 |

（旧版手环是 900×1200，紧凑 780×980。）

三套配色**固定**，`[card] theme` 只对旧版手环生效；`[card] size` 仍会切紧凑版
（新风格靠 CSS `zoom` 缩到 780 宽，版式不重排）。`[ui] style` 写错或留空一律按 `大字报`。

<table>
  <tr>
    <td align="center" width="33%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/body-card-poster.png"><img src="images/body-card-poster.png" width="300" alt="大字报卡片"></a><br>
      <sub><b>大字报</b> · 纸白墨黑，六项体征逐行，体感条带 0–100 游标</sub>
    </td>
    <td align="center" width="33%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/body-card-monitor.png"><img src="images/body-card-monitor.png" width="300" alt="监护仪卡片"></a><br>
      <sub><b>监护仪</b> · 深色仪表盘，ECG 示意 + 六项体征游标</sub>
    </td>
    <td align="center" width="33%">
      <a href="https://raw.githubusercontent.com/ShuangziG/maibot-body-emulator/main/docs/images/body-card-journal.png"><img src="images/body-card-journal.png" width="300" alt="暖纸手账卡片"></a><br>
      <sub><b>暖纸手账</b> · 米色纸、圆角卡片、编号小节</sub>
    </td>
  </tr>
</table>

*图 6–8 · 三种新风格的 `/body` 成品（大字报 / 监护仪 / 暖纸手账）。与网页版不同，
卡片是固定配色，不随宿主明暗切换。*

密级说明：卡片是**快照**，只读状态、不推进仿真；渲染失败会退回文字版 `describe()`。
