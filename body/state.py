"""状态定义：一具身体的全部可观测变量。

字段原则（2026-11-05 修订）：
  只保留 APK 元数据里能找到对应物的生理量。此前的「作息/睡眠债/孤独/卫生/
  自信/性欲」等字段在 LIFE.apk 的 il2cpp 元数据里查无对应（monoscripts 中
  sleep 命中 0，circadian/rhythm/schedule 命中 0），属于自造剧情层，已移除。
  判据见 apk_report/字段对照表.md。
"""
from dataclasses import dataclass, field, asdict
import math


def clamp(x, lo, hi):
    return lo if x < lo else (hi if x > hi else x)


@dataclass
class BodyState:
    """身体状态：APK 可测指标 + 维持数值闭合所需的少量中间量。"""

    # ---- 时间（仿真时钟，非生理量）----
    t: float = 0.0            # 仿真秒
    hour: float = 0.0         # 当日小时 0-24
    circ: float = 0.5         # 昼夜相位 0..1（由 hour 导出，用于交感/皮质醇/体温的基线摆动）

    # 注：circ 不是 APK 词，但它只是 hour 的确定性函数，不构成额外建模。
    # APK 里与之对应的是 Melatonin / Alertness / Drowsiness 的时序参数。

    # ---- 心血管 ----
    hr: float = 70.0          # 心率 bpm            [APK: HR]
    sv: float = 82.0          # 每搏输出量 mL        [推导]
    co: float = 5.6           # 心输出量 L/min       [推导]
    svr: float = 1450.0       # 体循环阻力           [推导]
    map: float = 93.0         # 平均动脉压 mmHg      [APK: BP]
    sbp: float = 120.0        # 收缩压               [APK: BP]
    dbp: float = 80.0         # 舒张压               [APK: BP]
    pp: float = 40.0          # 脉压                 [推导]
    # 循环血量（v1.4.0 起由 blood.step 导出 = 血浆量 + 红细胞量）。
    # 旧值 5000 mL 对应"80 kg 男性"，与 42 L 总体水（≈60 kg 女性）不自洽；
    # 现改为 4000 mL（67 mL/kg，[R22]）。各处引用已按 BV_REF_ML 换算，
    # 基线行为不变，但"失血/贫血"从此有了真实的分母。
    blood_vol: float = 4000.0 # 循环血量 mL          [APK: Blood Volume]

    # ---- 呼吸 ----
    rr: float = 14.0          # 呼吸频率             [APK: RR]
    tidal: float = 500.0      # 潮气量 mL            [APK: TV]
    sao2: float = 98.0        # 血氧饱和度 %         [APK: SaO2]
    paco2: float = 40.0       # 动脉二氧化碳 mmHg    [APK: pCO2]

    # ---- 代谢 ----
    glucose: float = 5.0      # 血糖 mmol/L          [APK: BS]
    insulin: float = 0.3      # 胰岛素相对单位       [APK: Insulin]
    glycogen: float = 400.0   # 肝糖原 g             [APK: GS]
    # ---- 肌糖原（v1.4.3 新增）----
    # 之前只有肝糖原一个池，肌肉那 300~400 g 的储备完全缺席。二者生理角色不同：
    #   · 肝糖原分解成葡萄糖进血，负责**维持血糖**（禁食、夜间、运动初期）；
    #   · 肌糖原只在肌细胞内糖解，**缺葡萄糖-6-磷酸酶**，不能回补血糖
    #     （参考文献 [R62]，Hargreaves 2020），只供肌肉自己用。
    # 于是它有两条与肝糖原相反的性质：吃了饭由胰岛素驱动填充、运动时才消耗；
    # 而且无论它多满或多空，都不会直接改变血糖 —— 这正是本版新增它的原因：
    # 让「运动后为什么饿」和「为什么练完不低血糖」有了正确的账本。
    muscle_glycogen: float = 300.0   # 肌糖原 g（上限 MUSCLE_GLYCOGEN_MAX）
    atp: float = 1.0          # 细胞能量 0..1        [APK: ATP]
    lactate: float = 1.0      # 血乳酸 mmol/L        [APK: Lactic]

    # ---- 肾脏 ----
    gfr: float = 125.0        # 肾小球滤过率 mL/min   [APK: GFR / FF]
    urine_total: float = 0.0  # 累计尿量 mL          [APK: UO]
    bladder: float = 0.0      # 膀胱充盈 mL          [APK: Urinary Bladder]
    na: float = 140.0         # 血钠 mmol/L          [APK: Sodium]
    k: float = 4.2            # 血钾                 [APK: Potassium]
    osmol: float = 290.0      # 血浆渗透压           [APK: Plasma Osmolality]
    ph: float = 7.40          # 血液 pH              [APK: pH]
    # 动脉碳酸氢根：pH 不能独立写死。旧版 ph 恒 7.40 而 paco2 恒 65，
    # 按 Henderson-Hasselbalch 那对应 pH 7.25（失代偿性呼吸性酸中毒），
    # 两个自相矛盾的数同时钉死 —— WebUI 上同时显示「pCO2 65」和「pH 7.40」。
    # 现由 hco3 与 paco2 共同决定 pH，肾脏再缓慢调 hco3 做代偿。
    hco3: float = 24.0        # 动脉碳酸氢根 mmol/L
    # 肾脏对慢性高碳酸血症的代偿增量（基线 0，最高约 +10）。
    # 必须与乳酸缓冲分开记账：肾脏代偿是小时级，乳酸消耗是秒级，
    # 混进同一个时间常数会让两者互相拖累 —— 乳酸骤升时 HCO3 降不下来，
    # 而肾代偿又会被乳酸的快变化带偏。
    hco3_renal: float = 0.0   # 肾代偿增量 mmol/L

    # ---- 体液守恒量（真正的状态量，其余由此导出）----
    body_water: float = 42.0  # 总体水 L（TBW）
    na_mass: float = 5880.0   # 可交换钠总量 mmol

    # ---- 肝脏 / 胃肠 ----
    gut_full: float = 0.0     # 胃内容物 0..1        [APK: Stomach]
    # 结肠残渣 g：不可消化部分（纤维、部分蛋白/脂肪）累积到阈值触发排便。
    # 旧版没有任何排便通路，摄入 1239 kcal 固体食物后残渣凭空消失，
    # 事件种类只有 drink/meal/urination 三种。
    colon_residue: float = 0.0   # 结肠内残渣 g
    last_stool_t: float = 0.0    # 上次排便的仿真时刻
    gut_empty_t: float = 0.0
    bile: float = 1.0         # 胆汁                 [APK: Bile / Gall]

    # ---- 胃肠内容物（对应 APK: GastricVolume / AddContent / WaterAbsorption）----
    # 原版的食物不是「扣饥饿值」，而是作为内容物进胃、变食糜、由幽门按
    # 十二指肠/空肠/回肠的吸收类型吸收。这里用体积 + 逐项成分近似该过程。
    gastric_volume: float = 0.0   # 胃内体积 mL          [APK: GastricVolume]
    chyme_carb: float = 0.0       # 胃内待排空碳水 g
    # ---- 碳水升糖指数加权账本（2026-11-16 新增）----
    # 背景：食物表里每一项都有 gi 字段（葡萄糖=100），但引擎此前从未读取，
    # 于是白米饭（GI 73）和苹果（GI 36）在模型里以完全相同的速度入血。
    # 实测两者餐后曲线几乎重合、峰值都跑到 95 分钟，与生理明显不符。
    #
    # 处理方式：把胃/肠里的碳水按 GI 分成两本账 —— 慢速与快速，各自有
    # 不同的排空/吸收速率常数。chyme_carb 仍是总量（保持原有守恒与
    # 排空公式不变），这两本账只用来决定「被吸收的这部分里，有多少按快
    # 速率入血」。这样不破坏既有的胃排空、肠激素、糖原闭环。
    chyme_carb_slow: float = 0.0  # 胃内低 GI 碳水 g（GI < 55）
    chyme_carb_fast: float = 0.0  # 胃内高 GI 碳水 g（GI >= 55）
    chyme_protein: float = 0.0    # 蛋白 g
    chyme_fat: float = 0.0        # 脂肪 g
    chyme_water: float = 0.0      # 可自由水 mL          [APK: WaterAbsorption]
    chyme_na: float = 0.0         # 钠 mmol
    chyme_alcohol: float = 0.0    # 乙醇 g
    chyme_caffeine: float = 0.0   # 咖啡因 mg
    # ---- 小肠分段（APK: Duodenum / DuodenumVolume / Jejunum / Ileum）----
    # 依据 apk_report/il2cpp_strings.txt：Duodenum(5165) DuodenumVolume(5168)
    # Jejunum(9394) DuodenumGland(5167) JejunumGland(9395) 三处都在。
    # 旧实现把幽门排出的食糜直接倒进"待吸收入血"池，等于没有小肠 ——
    # 十二指肠的渗透压/酸负荷感受、空肠的吸收、回肠的刹车（PYY/GLP-1）
    # 全部缺失，饱腹只能靠胃体积一个量硬撑。
    duodenum_volume: float = 0.0   # 十二指肠内容物 mL     [APK: DuodenumVolume]
    duodenum_carb: float = 0.0     # 十二指肠内碳水 g
    duodenum_protein: float = 0.0  # 十二指肠内蛋白 g
    duodenum_fat: float = 0.0      # 十二指肠内脂肪 g
    jejunum_volume: float = 0.0    # 空肠内容物 mL          [APK: Jejunum]
    jejunum_carb: float = 0.0      # 空肠内待吸收碳水 g
    jejunum_protein: float = 0.0   # 空肠内待吸收蛋白 g
    jejunum_fat: float = 0.0       # 空肠内待吸收脂肪 g
    ileum_residue: float = 0.0     # 回肠末端残余 g（触发 PYY/GLP-1 刹车）

    # 已排空、正由肠壁吸收入血（一阶速率）
    gut_glucose: float = 0.0      # 待入血葡萄糖 mmol（高 GI 快池）
    gut_glucose_slow: float = 0.0 # 待入血葡萄糖 mmol（低 GI 慢池，2026-11-16）
    # 胃肠道内碳水的 GI 配比（0=全慢，1=全快），由胃 -> 十二指肠 -> 空肠逐级传递。
    # 这是「同一份碳水、不同的入血时间分布」的载体，见 engine._metabolic。
    duodenum_carb_fast_frac: float = 0.5
    jejunum_carb_fast_frac: float = 0.5
    # 胃肠道内碳水按克数加权的平均 GI（0 = 无碳水）。用于把「入血比例」
    # 按 GL 口径折算，见 engine._carb_to_blood_for_gi。
    gut_carb_gi_weighted: float = 0.0
    gut_carb_gi_mass: float = 0.0
    gut_amino: float = 0.0        # 待入血氨基酸（按蛋白 g 记）

    # ---- 胃肠激素（APK 腺体族：Gastrin/Secretin/CCK/GIP/PYY/GLP-1/Ghrelin）----
    # 相对浓度，1.0 ≈ 餐后生理峰值的一半。饥饿不再是"时间 + 血糖"两个量
    # 的合成，而是 ghrelin（促食欲）与 PYY/GLP-1/CCK/胃扩张（抑食欲）
    # 相互对抗的结果 —— 与 APK 的 CNS_Appetite / GetAppetite 结构一致。
    gastrin: float = 0.15        # 胃泌素（G 细胞，蛋白刺激）  [APK: GastrinGland]
    secretin: float = 0.10       # 促胰液素（S 细胞，酸刺激）  [APK: SecretinGland]
    cck: float = 0.10            # 缩胆囊素（I 细胞，脂肪/蛋白）[APK: CholecystokininGland]
    gip: float = 0.10            # 抑胃肽（K 细胞，碳水，促胰岛素）[APK: GIPGLand]
    pyy: float = 0.10            # 酪酪肽（回肠，饱腹刹车）    [APK: PYYGland]
    glp1: float = 0.10           # 胰高血糖素样肽-1（回肠，饱腹）[推导，APK 无单独串]
    ghrelin: float = 0.30        # 胃饥饿素（胃底，空腹升高）  [APK: Ghrelin]

    fat_reserve: float = 0.0      # 刚吸收、待氧化的脂肪 g（中间量）
    na_intake_24h: float = 120.0  # 膳食钠吸收速率 EMA（mmol/天，中间量）

    # ---- 嗜好品通路（APK 物质枚举含 Ethanol / Caffeine，指标含 BAC）----
    bac: float = 0.0              # 血乙醇 g/L（‰）      [APK: BAC]
    caffeine: float = 0.0         # 血浆咖啡因 mg        [APK: Caffeine]

    # ---- 内分泌轴 ----
    renin: float = 1.0        #                      [APK: Renin]
    ang2: float = 1.0         # 血管紧张素 II        [APK: Angiotensin / AGT]
    aldosterone: float = 1.0  #                      [APK: Aldosterone]
    cortisol: float = 0.5     #                      [APK: Cortisol / ACTH]
    acth: float = 0.5         #                      [APK: ACTH]
    adrenaline: float = 0.20  # 肾上腺素             [APK: Epinephrine]
    tsh: float = 1.0          #                      [APK: TSH / TRH]
    t3: float = 1.0           # 甲状腺激素           [APK: T3]
    adh: float = 1.0          # 抗利尿激素           [APK: Vasopressin]

    # ---- 受体占据（0..1）----
    r_alpha1: float = 0.10    # 血管 α1              [APK: Adrenoceptor]
    r_beta1: float = 0.15     # 心脏 β1              [APK: Adrenoceptor]
    r_m2: float = 0.20        # 迷走 M2              [APK: M Receptor]
    # 2026-11-21（v1.3.1）：r_insulin 自 v1.3.0 起恒为 0.30（引擎从不更新它），
    # 本版由 endocrine 的登记表按 Hill 统一计算，故默认值仍取静息占据 0.28 附近。
    r_insulin: float = 0.28   # 胰岛素受体           [APK: Insulin Receptor]
    # 糖皮质激素受体（GCR）。2026-11-18 新增。
    # 依据：LIFE.apk 元数据含 Glucocorticoid_receptor / GCR，而本插件此前
    # 只有 cortisol 配体、没有任何受体靶点，"激素影响情绪"缺最后一环。
    # 取值由 Hill 方程 n=2 算出，见 engine._endocrine。
    r_gcr: float = 0.28       # 0..1                 [APK: Glucocorticoid_receptor]

    # =====================================================================
    # 内分泌（v1.3.1）：按器官分科补齐的激素与受体
    # =====================================================================
    # 来源：LIFE.apk il2cpp 元数据（apk_report/il2cpp_strings.txt）。
    # HormoneType 枚举在 10132 行（肽类 / 类固醇 / Others 三组），
    # 其余单胺与脂类介质在 5847、947 行；受体枚举在 947/949 行。
    # 依据与逐条归属见 body/endocrine/organs/*.py 的模块头。
    #
    # 单位约定：除 ca（mmol/L）外全部是无量纲相对浓度，1.0 ≈ 常见生理水平。
    # 这些字段**不驱动任何既有体征**，只计算并导出（见 endocrine/__init__.py 纪律）。
    # 默认值必须与 organs 里声明的 rest 逐条相等 —— registry_audit() 会核对。

    # ---- 下丘脑 · 垂体（central）----
    crh: float = 0.30             # 促肾上腺皮质激素释放激素  [APK: CRH]
    trh: float = 0.50             # 促甲状腺激素释放激素      [APK: TRH]
    gnrh: float = 0.30            # 促性腺激素释放激素        [APK: GnRH]
    fsh: float = 0.40             # 卵泡刺激素                [APK: FSH]
    lh: float = 0.30              # 黄体生成素                [APK: LH]
    prolactin: float = 0.30       # 催乳素                    [APK: Prolactin]
    oxytocin: float = 0.10        # 催产素                    [APK: Oxytocin]

    # ---- 甲状腺（thyroid）----
    t4: float = 1.00              # 甲状腺素                  [APK: T4 / Thyroid Hormone]
    calcitonin: float = 0.20      # 降钙素                    [APK: Calcitonin]

    # ---- 甲状旁腺 · 钙磷（parathyroid）----
    pth: float = 0.60             # 甲状旁腺激素              [APK: PTH]
    ca: float = 2.35              # 血钙 mmol/L               [APK: Calcium]
    # ca 是本组新增的唯一非激素量。PTH 的全部意义就是把血钙拉回设定点，
    # 只算 PTH 而不给钙，这条轴就是空转的。它不驱动任何既有体征。

    # ---- 肾上腺（adrenal）----
    norepinephrine: float = 0.25  # 去甲肾上腺素              [APK: Norepinephrine]
    dhea: float = 0.30            # DHEA                      [APK: Androstenolone]
    androstenedione: float = 0.15 # 雄烯二酮                  [APK: Androstenolone 族]

    # ---- 胰岛（pancreas）----
    glucagon: float = 0.50        # 胰高血糖素                [APK: Glucagon]
    amylin: float = 0.30          # 淀粉素                    [APK: Amylin]
    somatostatin: float = 0.20    # 生长抑素（δ 细胞）        [APK: Somatostatin]

    # ---- 胃肠腺体（gut；其余 7 条在 engine._digest 推进）----
    neurotensin: float = 0.10     # 神经降压素                [APK: Neurotensin]
    histamine: float = 0.20       # 组胺（ECL 细胞）          [APK: Histamine]

    # ---- 肾脏（kidney）----
    ang1: float = 0.80            # 血管紧张素 I              [APK: Angiotensin I]
    calcitriol: float = 0.60      # 活性维生素 D              [APK: Calcitriol]

    # ---- 心脏（heart）----
    anp: float = 0.25             # 心房钠尿肽                [APK: ANP]

    # ---- 肝脏（liver）----
    angiotensinogen: float = 1.00 # 血管紧张素原              [APK: Angiotensinogen]

    # ---- 生殖腺（gonads；estrogen/progesterone 由 engine._menstrual 推进）----
    estradiol: float = 0.00       # 雌二醇 E2                 [APK: Estradiol]
    estrone: float = 0.00         # 雌酮 E1                   [APK: Estrone]
    estriol: float = 0.00         # 雌三醇 E3                 [APK: Estriol]
    testosterone: float = 0.06    # 睾酮                      [APK: Testosterone]
    androstadienone: float = 0.05 # 雄甾二烯酮                [APK: Androstadienone]

    # ---- 松果体（pineal）----
    melatonin: float = 0.20       # 褪黑素                    [APK: Melatonin]

    # ---- 皮肤（skin）----
    vitd25: float = 0.45          # 25-羟基维生素 D（推导量，见 organs/skin.py）

    # ---- 血管内皮 · 血小板（vascular）----
    prostacyclin: float = 0.20    # 前列环素 PGI2             [APK: Prostacyclin]
    thromboxane: float = 0.10     # 血栓素 A2                 [APK: ThromboxaneA2]
    bradykinin: float = 0.05      # 缓激肽                    [APK: Bradykinin]
    leukotriene: float = 0.05     # 半胱氨酰白三烯            [APK: LeukotrieneC4]

    # ---- 神经胺类与递质（neural）----
    dopamine: float = 0.30        # 多巴胺                    [APK: Dopamine]
    serotonin: float = 0.40       # 5-羟色胺                  [APK: Serotonin]
    adenosine: float = 0.40       # 腺苷（睡眠压力）          [APK: Adenosine]
    acetylcholine: float = 0.30   # 乙酰胆碱（副交感递质）    [APK: Acetylcholine]
    anandamide: float = 0.10      # 内源性大麻素              [APK: Anandamide]

    # ---- 受体占据（v1.3.1 新增，0..1）----
    # 默认 0：它们在每个内分泌步由登记表统一重算，首个仿真步即得真实值。
    # Kd 口径见 body/endocrine/base.py（Kd = 1.6 × 配体静息值，与 r_gcr 同一标尺）。
    # ---- 下丘脑-垂体靶受体 ----
    r_crh1: float = 0.0           # CRH1                      [APK: CRH1]
    r_trhr: float = 0.0           # TRHR                      [APK: TRHR]
    r_gnrhr: float = 0.0          # GnRHR                     [APK: GnRHR]
    # ---- 甲状腺 ----
    r_tshr: float = 0.0           # TSHR                      [APK: TSHR]
    r_tr: float = 0.0             # 甲状腺激素核受体          [APK: TR]
    # ---- 钙磷 ----
    r_pthr: float = 0.0           # PTHR                      [APK: PTHR]
    r_vdr: float = 0.0            # 维生素 D 受体             [APK: VDR]
    # ---- 肾上腺 ----
    r_mr: float = 0.0             # 盐皮质激素受体            [APK: MineralocorticoidReceptor]
    r_acthr: float = 0.0          # ACTH 受体                 [APK: ACTHReceptor]
    r_beta2: float = 0.0          # β2 肾上腺素能             [APK: Adrenoceptor(beta2)]
    r_alpha2: float = 0.0         # α2 肾上腺素能             [APK: Adrenoceptor(alpha2)]
    # ---- 胰岛 ----
    r_glucagon: float = 0.0       # 胰高血糖素受体            [APK: Glucagon Receptor]
    r_ss: float = 0.0             # 生长抑素受体              [APK: SS]
    # ---- 胃肠 ----
    r_cck1: float = 0.0           # CCK1                      [APK: CCK1]
    r_cck2: float = 0.0           # CCK2                      [APK: CCK2]
    r_secretin: float = 0.0       # 促胰液素受体              [APK: Secretin Receptor]
    r_glp1: float = 0.0           # GLP-1 受体（文献补）       [APK: 无独立串]
    r_h2: float = 0.0             # 组胺 H2                   [APK: H2]
    r_h1: float = 0.0             # 组胺 H1                   [APK: H1]
    r_npy: float = 0.0            # NPY 受体（未驱动）        [APK: NPY]
    # ---- 肾脏 ----
    r_at1: float = 0.0            # 血管紧张素 II 1 型受体    [APK: AGT Receptor]
    r_avpr2: float = 0.0          # 血管加压素 V2             [APK: Vasopressin 2 R]
    r_anp: float = 0.0            # 心房钠尿肽受体            [APK: ANPReceptor]
    # ---- 生殖腺 ----
    r_er: float = 0.0             # 雌激素受体                [APK: ER]
    r_pr: float = 0.0             # 孕激素受体                [APK: PR]
    r_lhr: float = 0.0            # LH 受体                   [APK: LHR]
    r_fshr: float = 0.0           # FSH 受体                  [APK: FSHR]
    # ---- 松果体 ----
    r_melatonin: float = 0.0      # 褪黑素受体                [APK: Melatonin Receptor]
    # ---- 神经胺类 ----
    r_d1: float = 0.0             # 多巴胺 D1                 [APK: D1]
    r_d2: float = 0.0             # 多巴胺 D2                 [APK: D2]
    r_5ht1a: float = 0.0          # 5-HT1A                    [APK: 5-HT1A]
    r_5ht2a: float = 0.0          # 5-HT2A                    [APK: 5-HT2A]
    r_5ht2c: float = 0.0          # 5-HT2C                    [APK: 5-HT2C]
    r_a1: float = 0.0             # 腺苷 A1（咖啡因拮抗）      [APK: A1]
    r_a2: float = 0.0             # 腺苷 A2（咖啡因拮抗）      [APK: A2]
    r_cb1: float = 0.0            # 大麻素 CB1                [APK: CB1]
    r_cb2: float = 0.0            # 大麻素 CB2                [APK: CB2]
    r_gaba: float = 0.0           # GABA A（未驱动）          [APK: GABA A]
    r_nmda: float = 0.0           # NMDA（未驱动）            [APK: NMDA Receptor]
    # ---- 血管内皮 · 血小板 ----
    r_ip: float = 0.0             # 前列环素受体 IP           [APK: IP]
    r_tp: float = 0.0             # 血栓素受体 TP             [APK: TP]
    r_b1: float = 0.0             # 缓激肽 B1                 [APK: B1]
    r_b2: float = 0.0             # 缓激肽 B2                 [APK: B2]
    r_cylslt1: float = 0.0        # 半胱氨酰白三烯受体 1      [APK: CYSLTR1]
    r_cylslt2: float = 0.0        # 半胱氨酰白三烯受体 2      [APK: CYSLTR2]

    # ---- 体温 ----
    # 睡眠驱动的体温慢项（0..1，2026-11-22 v1.3.1 新增）。
    # 与 sleep_depth 分家的原因见 engine._thermo：sleep_depth 是逐阶段跳变的方波，
    # 拿它乘「整夜降幅」会把慢变量变成锯齿；这个字段只表达「睡着了没有」。
    sleep_drive: float = 0.0  # 睡眠慢驱动 0..1
    temp: float = 36.8        #                      [APK: Thermometer]
    sweat: float = 0.0        #                      [APK: Sweat Gland]
    shiver: float = 0.0

    # ---- 体感层（0..100，APK 里以症状枚举存在）----
    energy: float = 80.0      # 由 ATP 导出          [推导]
    hunger: float = 20.0      #                      [APK: Hunger]
    thirst: float = 20.0      # 由渗透压导出         [推导]
    stress: float = 20.0      #                      [APK: Stress]
    pain: float = 0.0         #                      [APK: Pain]
    thermal: float = 50.0     # 50 = 舒适            [APK: Cold / Hot]
    depression: float = 2.0   # 累积应激导出         [APK: Depression]
    stress_load: float = 0.0  # 应激累积（抑郁的输入，中间量）

    # ---- 情绪双向轴（2026-11-18 新增）----
    # 依据：LIFE.apk 症状枚举里 Euphoria 与 Dysphoria 同时存在，
    # 而本插件此前只有 depression 单向 —— 结构上缺了"正性"那一半，
    # 因此做不出"开心到飞起"，只能做"低落"。
    #
    # mood_valence 是**外部可写**的瞬时情绪场：NLP/对话分析把一次发言判成
    # 正/负之后写进这里，引擎让它自行衰减回 0（情绪本来就该过去）。
    # 它只影响 stress 的目标值，不直接钉死 stress，避免覆盖内生调节。
    mood_valence: float = 0.0   # -100..100（正=愉悦，负=不快）
    # 心境底色（v1.3.1，2026-11-22 新增）：由身体状态（精力/睡眠/疼痛/经前/口渴饥饿）
    # 缓慢驱动，τ=4 小时。它解释"两次对话之间情绪不是 0"这件事，
    # 与瞬时情绪效价分开演进：后者 20 分钟就散，前者是底色。
    mood_tone: float = 0.0      # -60..+40
    euphoria: float = 0.0       # 欣快 0..100          [APK: Euphoria]
    dysphoria: float = 0.0      # 心境恶劣 0..100      [APK: Dysphoria]

    # ---- 室外环境（2026-11-14 新增）----
    # 由插件定时从 Open-Meteo 抓取，注入引擎。引擎不知道天气怎么来的，
    # 只知道「外面多冷多热、她现在在不在室外」。
    env_temp_c: float = 22.0        # 室外气温
    env_humidity: float = 50.0      # 室外相对湿度 %
    env_feels_c: float = 22.0       # 体感温度
    env_load: float = 0.0           # 室外冷热压迫 0~1
    env_indoor: bool = True         # 是否在室内（室内时压迫大幅衰减）
    env_wind_ms: float = 0.0        # 室外风速 m/s（室内为 0）
    env_updated_at: float = 0.0     # 上次更新时间
    # 室内环境（2026-11-14 预留接口，当前未接入数据源）
    # 现在室内统一按"中性、无冷热压迫"处理。将来若接入室内温湿度
    # （智能家居、手动配置、或按季节推算），把值写进这两个字段即可自动生效，
    # 引擎的 _thermo 已经会读它们，不需要再改引擎代码。
    env_indoor_temp_c: float | None = None    # None = 未知，按中性处理
    env_indoor_humidity: float | None = None  # None = 未知，按中性处理

    # ---- 睡眠（2026-11-08 新增；2026-11-14 加入四态睡眠周期）----
    # 旧版只有 external link_sleep 一个注入点，而部署配置里没有 [link] 段，
    # 于是永不为 0 —— 这具身体从来没有睡过觉：夜间照常饮水、起夜、交感不降。
    # 现改为引擎自持：按昼夜窗口入睡，睡眠深度 0..1，可被外部 link 覆盖。
    sleep_depth: float = 0.0      # 睡眠深度 0=清醒 1=深睡（由阶段派生）
    sleeping: bool = False        # 是否处于睡眠（sleep_depth > 0.5）
    sleep_debt: float = 0.0       # 睡眠债（小时），长期熬夜累积
    last_sleep_t: float = 0.0     # 上次入睡的仿真时刻（2026-11-16 修复：此前被 or 短路钉死）

    # ---- 睡眠周期（2026-11-14 新增，四态分期）----
    # 参考 Oura/PSG 的分期口径：一个 NREM-REM 周期约 90 分钟，
    # 整夜 4~6 个周期。旧实现只有单一连续深度，无法表达"入睡后先深睡、
    # 后半夜 REM 变多"这一真实结构，睡眠债也因此没有质量维度可扣。
    # 阶段取值：awake / light / deep / rem
    sleep_stage: str = "awake"    # 当前睡眠阶段
    stage_elapsed: float = 0.0    # 当前阶段已持续（仿真秒）
    stage_index: int = 0          # 本次睡眠内的第几个周期（0 起）
    cycle_pos: float = 0.0        # 当前周期内位置（0..1）
    # 整夜累计（入睡时清零，醒来结算）
    dur_light: float = 0.0        # 浅睡累计（仿真秒）
    dur_deep: float = 0.0         # 深睡累计
    dur_rem: float = 0.0          # REM 累计
    dur_awake: float = 0.0        # 睡眠中途清醒累计
    sleep_quality: float = 0.0    # 本次睡眠质量评分 0~100
    sleep_onset_t: float = 0.0    # 本次入睡时刻（用于总时长）
    last_sleep_hours: float = 0.0 # 最近一次完整睡眠的时长（小时），运动门槛用
    # ---- 强制睡眠 / 微睡眠（2026-11-14）----
    # 依据 [R6] Durmer & Dinges 2005: "Microsleeps, sleep attacks, and lapses
    # in cognition increase with sleep loss"。连续清醒过久会出现不可抗拒的
    # 睡眠发作，不是靠意志能扛住的。
    awake_hours: float = 0.0      # 距上次睡着的连续清醒时长
    forced_sleep: bool = False    # 是否处于强制睡眠（微睡眠）状态
    forced_sleep_at: float = 0.0  # 本次强制睡眠开始时刻
    microsleep_count: int = 0     # 累计微睡眠次数

    # ---- 夜间唤醒（2026-11-14 新增）----
    # 真实睡眠不是一整段连续的：夜里会因消息、口渴、憋尿而短暂醒来。
    # 唤醒源分开记，便于 WebUI 区分「被吵醒」和「生理性醒」。
    wake_count: int = 0           # 本次睡眠内清醒次数（所有来源合计）
    wake_by_message: int = 0      # 因消息被唤醒次数
    wake_by_thirst: int = 0       # 渴醒次数
    wake_by_bladder: int = 0      # 憋尿醒次数
    wake_pending: bool = False    # 处于「被唤醒后等待重新入睡」状态
    wake_since: float = 0.0       # 本次唤醒的仿真时刻
    last_wake_reason: str = ""    # 最近一次唤醒原因（展示用）

    # ---- 连续睡眠区间（2026-11-16 新增）----
    # 背景：旧实现用 dur_light/dur_deep/dur_rem 的整体累计作为「这一觉」的时长，
    # 但这两个量既不在每个夜晚开头清零，又会在中途醒来后继续往同一份账本里加，
    # 于是睡了三晚 8 小时会累计成 23.9 小时（实测），而「睡了 6 小时只算半小时」
    # 来自同一处口径混乱。真实口径应该按「连续睡眠区间（sleep bout）」记账：
    # 从睡着到醒来是一段 bout，中间被唤醒打断就分段。
    #
    # 另据 PSQI 的设计（Buysse 1989），睡眠质量按「回顾窗口内」的总体来评价，
    # 而不是只看某一觉，故同时保留近 7 日的 bout 历史。
    sleep_bout_start_t: float = 0.0   # 当前 bout 的入睡时刻（0 = 当前不在 bout 中）
    sleep_bout_end_t: float = 0.0     # 上一段 bout 结束时刻（判定间隙容忍用）
    sleep_bout_stage_sec: float = 0.0 # 当前 bout 内的分期累计时长（秒，不含清醒）
    sleep_bout_awake_sec: float = 0.0 # 当前 bout 内的清醒时长（秒）
    sleep_bout_light_sec: float = 0.0 # 当前 bout 浅睡（秒）
    sleep_bout_deep_sec: float = 0.0  # 当前 bout 深睡（秒）
    sleep_bout_rem_sec: float = 0.0   # 当前 bout REM（秒）
    sleep_bout_wakes: int = 0         # 当前 bout 内被唤醒次数
    # 2026-11-26：本段 bout 开始时 stage_index 的基线。
    # 周期序号现在按「夜」连续累加，所以「本段 bout 跑过几个周期」
    # = stage_index - 基线 + 1；直接用 stage_index+1 会把上一段的也算进来。
    sleep_bout_cycle_base: int = 0
    # 当前周期序号归属的夜（_night_key）。变了才把 stage_index 归零。
    stage_night_key: int = -999999999
    # 最近一次「合格」bout 的结构快照（2026-11-27 新增）。
    #
    # 为什么需要它：午睡结算会把 bout 账本清零（_reset_bout_ledger），
    # 而 _sleep_view() 在账本为 0 时回落到 dur_light/dur_deep/dur_rem ——
    # 那三个累计量只在「新一段 bout 入睡」时清零（engine.py 入睡分支），
    # 午睡分支从不碰它。于是午睡结束后面板「浅睡 / 深睡 / REM」显示的
    # 是午睡时长，直到当晚真正入睡才恢复。
    # 服务器存档实测（2026-11-27 d18）：dur_light=1560s、dur_deep=690s，
    # 面板显示 0.4h / 0.2h，正是 13:38-14:49 那场午睡。
    #
    # 快照存「秒」，与 bout 账本同单位；只在合格 bout 结算时写入，午睡不写。
    # _sleep_view() 的回落目标改为它，午睡就再也污染不了结构行。
    # 形如 {"light_s":.., "deep_s":.., "rem_s":.., "awake_s":..,
    #       "hours":.., "quality":.., "end_t":..}
    sleep_last_struct: dict = field(default_factory=dict)
    # 最近若干段「合格」的连续睡眠（只看 >= min_bout_hours 的 bout，午睡不计）。
    # 每项形如 {"end_t": 仿真秒, "hours": 连续睡眠小时, "quality": 0~100,
    #           "light_h":..., "deep_h":..., "rem_h":..., "efficiency":...}
    sleep_bouts: list = field(default_factory=list)
    # 最近若干「夜」——2026-11-26 新增的聚合层。
    #
    # 为什么需要它：bout 是「连续睡眠区间」，被中途醒来切断就会分成两段；
    # 但用户要的是「一整夜不管中途醒没醒都算一块」。两者不等价：
    # 23:10 睡到 02:00、醒 1 小时、03:00 再睡到 07:20，这是**一夜**，
    # 却是**两段 bout**。之前用 len(sleep_bouts) 当夜数，于是同一夜被
    # 数了两次（服务器实测 7 天报出 11 夜）。
    #
    # 分界取**正午 12:00**（见 engine._night_key）：以正午为界是睡眠医学
    # 划分「一夜」的常规做法 —— 凌晨 3 点入睡仍属于前半夜那一晚，而不是
    # 新的一夜。午夜 0 点分界会把 23:00-07:00 劈成两夜，不可用。
    #
    # 每项形如：
    #   {"key": 夜序号, "start_t": 最早入睡, "end_t": 最晚醒来,
    #    "hours": 累计睡眠小时, "bout_h": 累计在床小时,
    #    "quality": 按小时加权评分, "efficiency": 按小时加权效率,
    #    "light_h": ..., "deep_h": ..., "rem_h": ...,
    #    "wakes": 夜内被唤醒次数, "bouts": 合并了几段 bout,
    #    "cycles": 本夜累计的 NREM-REM 周期数}
    sleep_nights: list = field(default_factory=list)
    # 「夜归属」规则版本（2026-11-27）。
    #
    # 1（旧）：每段 bout 的夜 key 用**醒来时刻** + 当时的 clock_offset 现算；
    #         clock_offset 可变（sync_clock 同步、重启按墙钟重对齐），于是同一段
    #         bout 的归属会随时间改变。服务器实测出现 key=17 的夜跨度 33.6 小时，
    #         把 d17 夜和 d18 夜并成了一夜（hours=16.11、cycles=5）。
    # 2（新）：结算时按**入睡时刻**算一次并写进 bout["night_key"] 固化，之后只读。
    #
    # 存档里这个值 < 2 时，_restore() 会用 sleep_bouts 整体重建一次 nights。
    sleep_night_rule: int = 1
    # 2026-11-29（v1.4.1）：按夜留档，供「体征与睡眠统计」页的 7 夜图谱与周/月/年统计。
    #
    # 为什么另开一份：sleep_nights 只留 7 天（sleep_week_window_days），而且
    # 只有各期总时长、**没有分期时间轴** —— 画不出一夜的浅睡/深睡/REM 走势，
    # 也撑不到「年统计」。这里按同样口径另存一份长留档。
    #
    # 每项形如：
    #   {"kind": "night"|"nap", "key": 夜序号（nap 为 -1）,
    #    "start_t": 仿真秒, "end_t": 仿真秒,
    #    "bed_min": 就寝钟点(0~1439), "rise_min": 起床钟点,   # 仅 night
    #    "hours": 睡眠小时, "in_bed_h": 在床小时,
    #    "light_h":..., "deep_h":..., "rem_h":...,
    #    "wakes":..., "bouts":..., "cycles":...,
    #    "quality":..., "efficiency":...,
    #    "segments": [[stage, 绝对起(仿真秒), 绝对止], ...]}
    sleep_days: list = field(default_factory=list)
    # 留档口径版本：1 = 旧存档（没有 sleep_days），恢复时从 sleep_nights 回填一次。
    sleep_days_rule: int = 1
    # 仿真时间的现实锚点：sim_epoch + 仿真秒 = Unix 纪元秒（2026-11-29 v1.4.1）。
    # 统计要按**自然日**切分（周一起、月初、元旦），而引擎只有「仿真秒 + 钟点相位」，
    # 没有日历。这个锚点在第一次用到时取「当时墙钟 − 当时仿真秒」，之后随存档持久化，
    # 保证重启后历史记录仍落在同一天，不会因为重启把夜挪到别的日期上。
    sim_epoch: float = 0.0
    # 当前 bout 的分期分段（绝对仿真秒）。清醒不单独记段：段与段之间的空隙就是清醒。
    # 每项 {"stage": "light"|"deep"|"rem", "start_t": float, "end_t": float}
    sleep_bout_segments: list = field(default_factory=list)
    # 近 7 日汇总（7 日滑动聚合，PSQI 成分的周度类比，**不是 PSQI**）：总睡眠小时、平均睡眠效率、平均评分、合格夜数、
    # 被过滤掉（<4h 或午睡）的段数。由 _recompute_sleep_week() 计算。
    sleep_week_hours: float = 0.0
    sleep_week_quality: float = 0.0
    sleep_week_efficiency: float = 0.0
    sleep_week_nights: int = 0
    sleep_week_skipped: int = 0
    # 上一次 bout 结束的仿射时刻（用于 7 日窗口裁剪）
    sleep_week_updated_t: float = 0.0

    # ---- 月经周期（2026-11-14 新增，双相位机）----
    # 依据 LIFE.apk 元数据：MenstrualPhase(Follicular/Ovulation/Luteal) 与
    # UterusPhase(Proliferative/Secretory) 是两套并列的相位枚举，
    # 另有 Menstruation / FollicleMaturation / LutealMaturation / Proliferation。
    # 故这里也保留两条独立相位，而不是合成"周期第 N 天"。
    menarche_done: bool = False   # 是否已初潮（新身体需要先跑一轮）
    menstrual_day: float = 0.0    # 距上次行经开始的仿真天数
    menstrual_phase: str = ""     # follicular / ovulation / luteal
    uterus_phase: str = ""        # proliferative / secretory / menstrual
    menstruating: bool = False    # 是否正在行经
    estrogen: float = 0.0         # 雌激素相对浓度 [APK: EstrogenGland / Estradiol]
    progesterone: float = 0.0     # 孕激素相对浓度 [APK: ProgesteroneGland]
    follicle_maturing: bool = False   # 卵泡成熟中 [APK: FollicleMaturation]
    luteal_maturing: bool = False     # 黄体成熟中 [APK: LutealMaturation]
    menstrual_flow: float = 0.0   # 经血量 0..1（用于疼痛与体感）
    cycle_length: float = 28.0    # 个人周期长度（天），可被随机化
    # 前列腺素 E2/F2α 相对浓度。APK 元数据含 ProstaglandinF2 / ProstaglandinD2 /
    # Prostacyclin，是经期疼痛与子宫收缩的直接介质，也引起恶心、腹泻、
    # 血管扩张（面色苍白、发冷）。
    prostaglandin: float = 0.0
    # 内源性阿片（β-内啡肽）相对浓度。持续疼痛会触发内源性镇痛，
    # 这是"痛久了反而没那么难受"的生理基础。APK 元数据含 Peptide Hormones 族。
    endorphin: float = 0.1
    # 经期综合征（PMS/PMDD）强度 0..1，黄体后期升高，影响情绪与体感
    pms_load: float = 0.0

    # ---- 行为状态（维持数值闭合的脚手架，非 APK 功能）----
    exercising: bool = False
    # 日程驱动的运动（2026-11-14）
    exercise_intent: str = ""       # 日程希望的运动强度 "" / mid / high
    exercise_until: float = 0.0     # 本次运动窗口结束时刻
    exercise_on_phase: float = 900.0   # 跑多久（秒），默认 15 分钟
    exercise_off_phase: float = 300.0  # 歇多久（秒），默认 5 分钟
    exercise_cycle_t: float = 0.0   # 当前间歇相位计时
    exercise_refused: str = ""      # 上次拒绝运动的原因（展示用）
    _next_phase_change: float = 0.0 # 下一次换相位（跑<->歇）的时刻
    last_exercise_t: float = -99999.0  # 最近一次运动结束/进行中的时刻（乳酸清除用）
    exercise_start_t: float = 0.0   # 本次运动开始时刻（疲劳计算用）

    # ---- 延迟性肌肉酸痛 DOMS（2026-11-14 新增）----
    # 重要：DOMS 不是乳酸引起的。乳酸几小时内就清除，而 DOMS 峰值在运动后
    # 48-72 小时。机制是肌纤维微损伤 + 局部炎症（Hotfiel 2018）。
    # 依据文献：
    #   [R3] Cheung K, Hume P, Maxwell L. Delayed onset muscle soreness:
    #        treatment strategies and performance factors. Sports Med.
    #        2003;33(2):145-164. doi:10.2165/00007256-200333020-00005
    #   [R4] Hotfiel T, et al. Advances in DOMS: Part I. Sportverletz Sportschaden.
    #        2018;32(4):243-250. doi:10.1055/a-0753-1884
    #        → "peak soreness at 48-72 h post-exercise"
    #   [R5] Doma K, et al. The Repeated Bout Effect... J Strength Cond Res.
    #        2023;37(12):2504-2515. doi:10.1519/JSC.0000000000004628
    #        → 重复运动效应：一次运动后 DOMS 显著低于首次（SMD 0.51-1.23）
    doms: float = 0.0             # 当前 DOMS 强度 0~100
    doms_peak_at: float = 0.0     # 出现峰值的时刻（运动后 48-72h）
    doms_decay_at: float = 0.0    # 开始衰减的时刻（峰值后）
    doms_from_exercise: float = 0.0  # 本次触发 DOMS 的运动量（用于算峰值）
    exercise_habit: float = 0.0   # 运动习惯 0~1，越高越不易 DOMS（重复运动效应）
    last_meal_t: float = -6 * 3600.0
    last_drink_t: float = -2 * 3600.0
    last_urine_t: float = -3 * 3600.0
    meals: int = 0
    drinks: int = 0
    urinations: int = 0
    stools: int = 0
    last_meal_items: str = ""     # 最近一餐吃了什么（显示用）
    last_drink_items: str = ""    # 最近一次喝了什么（显示用）

    # ---- 健康 ----
    alive: bool = True          # 恒为 True：本建模不设死亡
    health: float = 100.0

    # ---- 濒死与急救（自定字段，非 APK 原生，见 README 依据表）----
    critical: bool = False          # 健康跌破阈值后的濒死状态
    critical_since: float = 0.0     # 进入濒死的仿真时刻
    hospital_until: float = 0.0     # 住院到哪个仿真时刻；<= t 表示不在院
    hospital_since: float = 0.0
    hospital_visits: int = 0
    hospital_reason: str = ""

    # ==================================================================
    # 血液系统（v1.4.0 新增，见 body/blood.py）
    # ==================================================================
    # 血浆量由总体水导出（body_water 是守恒量），红细胞量独立记账。
    # 两者分开的必要性：失血时红细胞是"永久损失"（要靠骨髓几周补回来），
    # 血浆是"可以先从组织间液借"—— 混成一个量就表达不出"失血早期
    # 血红蛋白不降、补液后反而被稀释"这个临床现象。
    plasma_vol: float = 2400.0       # mL，血浆量（导出）
    rbc_mass: float = 1600.0         # mL，红细胞容量（独立状态）
    hb: float = 136.0                # g/L，血红蛋白（由红细胞量导出）
    hct: float = 40.0                # %，红细胞压积
    cao2: float = 17.9               # mL/dL，动脉血氧含量
    do2: float = 1000.0              # mL/min，氧输送 = CO×CaO2×10
    o2_deficit: float = 0.0          # 0-1，氧输送缺口（组织缺氧信号）
    epo: float = 1.0                 # 促红素驱动信号 [R25]
    iron_store: float = 400.0        # mg，储存铁 [R26]
    fe_intake_24h: float = 0.0       # mg/天，膳食铁 EMA
    fe_absorb_frac: float = 0.12     # 当前铁吸收分数
    fe_bleed_pending: float = 0.0    # mg，待扣的失血铁
    retic_pct: float = 0.8           # %，网织红细胞
    platelet: float = 250.0          # ×10^9/L [R30]
    clot: float = 0.0                # 0-1，止血/凝血进程 [APK: PlateletClot]
    bleed_rate: float = 0.0          # mL/min，当前出血速率
    bleed_target_ml: float = 0.0     # mL，本次出血目标总量
    bleed_done_ml: float = 0.0       # mL，本次已出血量
    bleed_site: str = ""             # 出血部位（展示）
    menstrual_loss_ml: float = 0.0   # mL，本周期累计经血
    menstrual_target_ml: float = 35.0  # mL，本周期经血总量目标 [R27]
    blood_loss_24h: float = 0.0      # mL/天，失血速率 EMA
    anemia: str = "none"             # 贫血分级 none/mild/moderate/severe [R50]

    # ==================================================================
    # 免疫系统（v1.4.0 新增，见 body/immune.py）
    # ==================================================================
    # 三类白细胞分开记：不同病原的应答方向不同（细菌升中性粒、
    # 病毒升淋巴），合成一个 wbc 就表达不出这个区别 [R31]。
    wbc: float = 6.5                 # ×10^9/L
    neut: float = 3.6                # ×10^9/L 中性粒
    lymph: float = 2.0               # ×10^9/L 淋巴
    mono: float = 0.45               # ×10^9/L 单核
    il6: float = 1.5                 # pg/mL [R32]
    crp: float = 1.0                 # mg/L [R48]
    infection: float = 0.0           # 0-1，感染负荷
    infection_peak: float = 0.0      # 本次感染峰值
    infection_day: float = -1.0      # 本次感染已进展天数（-1 = 无感染）
    infection_type: str = ""         # viral / bacterial
    infection_site: str = ""         # 感染部位描述
    infection_count: int = 0         # 累计感染次数
    immunity_days: float = 0.0       # 感染后短期抵抗剩余天数
    immune_tone: float = 1.0         # 免疫张力（易感性主控量）
    fever_drive: float = 0.0         # ℃，致热驱动（叠加到体温调定点）
    sickness: float = 0.0            # 0-1，生病行为强度 [R34]
    infection_roll_day: float = -1.0 # 上次掷易感骰子的日序

    # ==================================================================
    # 药品与用药（v1.5.0 新增，见 body/pharma.py）
    # ==================================================================
    # 药代动力学：一室室 + 一阶吸收。隔室以药名（目录 id）为键、
    # 相对剂量为值（1 剂 = 1.0），没有 mg/kg 深度建模。
    drug_gut: dict = field(default_factory=dict)      # 胃肠道隔室（待吸收）
    drug_plasma: dict = field(default_factory=dict)   # 血浆隔室（起效中）
    drug_relief_fever: float = 0.0   # 当前退热幅度（℃，对症药的症状缓解）
    drug_relief_sick: float = 0.0    # 当前不适缓解幅度（0-1）
    drug_kill: float = 0.0           # 当前抗病原体清除强度（0-1，只对对症感染 >0）
    drug_clearance: float = 1.0      # 药物清除系数：感染负荷剩余比例（持久累积，1 = 无清除）
    # 久病成医（长期特质，随存档持久）：初始 75 = 自购找对率 75%；
    # 找对 +1、找错/医院 +0.5，上限 100，自购成功率另封顶 95%。
    med_proficiency: float = 75.0
    med_self_ok: int = 0             # 自己找对药的累计次数
    med_self_bad: int = 0            # 自己找错药的累计次数
    med_doctor: int = 0              # 去医院开药的累计次数
    med_order_route: str = ""        # 当前医嘱来源 hospital / self（空 = 无）
    med_order_until: float = 0.0     # 当前医嘱到期仿真时刻
    med_course_days: float = 0.0     # 当前医嘱疗程（天）
    med_last_dose_t: float = 0.0     # 上一剂时刻

    # ==================================================================
    # 膳食营养结构（v1.4.0 新增，见 body/nutrition.py）
    # ==================================================================
    # 当日账本：跨零点清零。评分的推荐量见 nutrition.RECOMMEND。
    nut_kcal: float = 0.0            # 今日摄入 kcal
    nut_protein_g: float = 0.0
    nut_fat_g: float = 0.0
    nut_carb_g: float = 0.0
    nut_fiber_g: float = 0.0         # 膳食纤维 [R38]
    nut_k_mg: float = 0.0
    nut_ca_mg: float = 0.0
    nut_fe_mg: float = 0.0
    nut_vc_mg: float = 0.0
    nut_na_mg: float = 0.0
    nut_junk_kcal: float = 0.0       # 来自垃圾食品的 kcal
    nut_day: float = -1.0            # 账本所属日序
    nut_meals_today: int = 0
    # 评分与派生
    diet_score: float = 50.0         # 0-100 膳食质量分 [R39]
    diet_flags: str = ""             # 缺乏/超标项（逗号分隔）
    protein_per_kg: float = 0.0      # g/kg
    fat_share: float = 0.0           # 脂肪供能比
    carb_share: float = 0.0          # 碳水供能比
    protein_share: float = 0.0       # 蛋白供能比
    junk_share: float = 0.0          # 垃圾食品供能占比
    junk_streak: float = 0.0         # 连续高垃圾食品天数
    energy_need_kcal: float = 1800.0 # 估算需求
    energy_balance_kcal: float = 0.0 # 累计能量盈亏
    weight_kg: float = 55.0          # 派生体重（盈亏/7700 kg）
    bmi: float = 21.0                # 派生 BMI（中国标准）

    # ==================================================================
    # 生活习惯判定（v1.4.0 新增，见 body/habits.py）
    # ==================================================================
    # 纯判定层：这里的字段只是"判定结果与判定所需的计数器"，
    # 没有任何一项会反过来影响生理量 —— 用户要求习惯零副作用。
    habits_active: str = ""          # 命中的习惯 id（逗号分隔）
    habits_count: int = 0
    relax_minutes_today: float = 0.0 # 今日放松状态累计分钟
    relax_segment_max_min: float = 0.0  # 今日最长一段连续放松
    relax_seg_cur: float = 0.0       # 当前放松段时长（内部）
    awake_minutes_today: float = 0.0
    water_ml_today: float = 0.0      # 今日饮水累计
    ex_minutes_today: float = 0.0    # 今日运动累计
    ex_week_cardio_min: float = 0.0  # 本周有氧分钟（7 日滑窗）
    ex_week_strength_min: float = 0.0
    ex_week_yoga_min: float = 0.0
    ex_week_strength_sessions: float = 0.0
    late_night_days: float = 0.0     # 本周 23:00 后仍清醒的天数
    late_night_mark: float = -1.0    # 上一次记晚睡的日序
    # 最近若干次入睡时刻（小时，0~24），供"规律睡眠"算标准差 [R44]。
    sleep_onsets: list = field(default_factory=list)
    habit_day: float = -1.0          # 计数器所属日序
    # 水合基线（7 日 EMA）：判断"脱水"要跟自己的常态比，而不是跟一个
    # 写死的 42 L 比 —— 本模型的稳态总体水本来就在 40~41 L，写死 42 会让
    # 正常人天天被判脱水。
    body_water_ref: float = 0.0
    # 运动程式（v1.4.0）：cardio 有氧 / strength 力量 / yoga 瑜伽拉伸。
    # 本模型只有中/高两档运动强度（见 engine 的 EX_* 常数），瑜伽按
    # 较短时长记在中档 —— 这是近似口径，文档里如实标注。
    exercise_style: str = ""

    def snapshot(self):
        return asdict(self)


DEFAULT_STATE = BodyState()