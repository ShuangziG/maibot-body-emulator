# -*- coding: utf-8 -*-
"""药品与药代动力学（v1.5.0 新增）。

自造声明
--------
LIFE.apk 元数据里没有任何药物相关字段（drug / medicine 命中 0），因此本模块是
**自造系统**。定量依据见 REFERENCES.md [R72]~[R77]；除标注文献的半衰期外，
效应强度（Emax/EC50/清除速率）均为工程标定值，方向与临床一致。

建模范围（按需求确定：常见药、一室室、不铺全套 PK）
----------------------------------------------------
1. 药品目录只收**常见药**，与本模型"最多只有简单感染症状"的范围对齐：
   解热镇痛（对乙酰氨基酚、布洛芬、复方感冒药）、抗病毒（奥司他韦）、
   抗生素（阿莫西林）、胃肠对症（蒙脱石散）。
2. 药代动力学用**一室室 + 一阶吸收**：每剂先进胃肠道隔室（drug_gut），
   按吸收半衰期转入血浆隔室（drug_plasma），再按消除半衰期衰减。
   这是药代动力学最基础的房室模型（一室模型、一级动力学），
   血药浓度-时间曲线的形态（快升、峰值、拖尾）与实测一致 [R74][R75][R76]。
3. 疗效分两条线，互不越界（这是本次需求的硬规则）：
   * 对症（解热镇痛/胃肠）：只压症状（退热、缓解不适），不改变病程 ——
     退热药不缩短感冒病程，与 [R74] 的机制描述一致；
   * 对因（抗病毒/抗生素）：只加速**对应类型**感染的清除 ——
     抗病毒药只对 viral 生效、抗生素只对 bacterial 生效 [R72][R73][R76]，
     错服（例如病毒性感冒吃阿莫西林）无疗效也无额外伤害（常规剂量下）。
4. 剂量只用"相对剂量 = 1 剂"：本模型没有 mg/kg 体重的深度建模，
   血药浓度用无量纲相对量表达，够支撑"起效-峰值-衰减"的时序观感。
5. 医院与自购：去医院诊断必定正确、开的药必定对症、医保后费用很低、
   不多开（疗程按病情给足即止）；自己找药按「久病成医」熟练度掷骰子，
   失败会买错药（不对症、无疗效）。

久病成医（长期特质）
--------------------
med_proficiency 0~100，初始 75（即自购找对药的概率 75%）：
  * 自己找对一次 +1.0；
  * 自己找错、或去医院开药 +0.5；
  * 熟练度上限 100，但自购成功率封顶 95%（%）—— 隔壁药店也可能没货、
    症状也可能不典型，满熟练度不等于百发百中。
"""
from .state import clamp

__all__ = ["DrugDef", "DRUGS", "CLASS_NAMES", "PHARMA_FIELDS", "LN2",
           "resolve", "dose", "step", "registry_audit",
           "correct_drugs_for", "wrong_drug_for", "self_med_success_rate",
           "self_med_attempt", "proficiency_gain"]


LN2 = 0.6931471805599453


class DrugDef:
    """一种常见药的目录条目。

    ka_half/ke_half：吸收/消除半衰期（小时）—— 有文献的取文献（见各条目）；
    ec50：效应达一半时的血浆相对浓度（无量纲，工程标定）；
    emax_fever：退热幅度上限（℃，工程标定 —— 对乙酰氨基酚单剂退热 1~1.5 ℃ 量级 [R74]）；
    emax_sick：生病不适（sickness）缓解上限（0-1 相对值，工程标定）；
    kill_half：浓度满格时的额外清除半衰期（小时，工程标定，
               方向依据 [R72]（奥司他韦缩短约 1 天病程）与 [R73]（抗生素早期治疗））。
    """

    __slots__ = ("did", "name", "aliases", "cls", "ka_half", "ke_half",
                 "ec50", "emax_fever", "emax_sick", "kill_half", "note")

    def __init__(self, did, name, aliases, cls, ka_half, ke_half,
                 ec50=0.35, emax_fever=0.0, emax_sick=0.0, kill_half=0.0, note=""):
        self.did = did
        self.name = name
        self.aliases = tuple(aliases)
        self.cls = cls                 # antipyretic / antiviral / antibiotic / gi
        self.ka_half = float(ka_half)  # 吸收半衰期 h
        self.ke_half = float(ke_half)  # 消除半衰期 h
        self.ec50 = float(ec50)
        self.emax_fever = float(emax_fever)
        self.emax_sick = float(emax_sick)
        self.kill_half = float(kill_half)
        self.note = note


# ---------------------------------------------------------------------------
# 常见药目录（收"最常见"的那几个，不铺全谱）
# 半衰期均为成人常用量下的文献值：
#   对乙酰氨基酚 t½ 2~3 h [R74]；布洛芬 t½ ≈2 h [R75]；
#   奥司他韦活性代谢物 t½ 6~10 h [R76]；阿莫西林 t½ ≈1~1.5 h [R77]；
#   蒙脱石散不入血（消化道局部起效），ke_half 是"药效停留时长"的伪半衰期。
# ---------------------------------------------------------------------------
DRUGS: dict[str, DrugDef] = {
    "paracetamol": DrugDef(
        "paracetamol", "对乙酰氨基酚",
        ("扑热息痛", "泰诺林", "必理通", "对乙酰氨基酚", "散利痛"),
        "antipyretic", ka_half=0.15, ke_half=2.5,
        ec50=0.30, emax_fever=1.1, emax_sick=0.35,
        note="解热镇痛，只压症状不改变病程 [R74]"),
    "ibuprofen": DrugDef(
        "ibuprofen", "布洛芬",
        ("芬必得", "美林", "布洛芬"),
        "antipyretic", ka_half=0.40, ke_half=2.0,
        ec50=0.30, emax_fever=1.2, emax_sick=0.35,
        note="解热镇痛抗炎，只压症状 [R75]"),
    "cold_compound": DrugDef(
        "cold_compound", "复方感冒药",
        ("感冒灵", "999感冒灵", "氨咖黄敏", "维C银翘片", "白加黑", "新康泰克", "复方感冒药"),
        "antipyretic", ka_half=0.45, ke_half=3.0,
        ec50=0.40, emax_fever=0.8, emax_sick=0.30,
        note="复方制剂，主成分仍是对乙酰氨基酚类，力度温和 [R74]"),
    "oseltamivir": DrugDef(
        "oseltamivir", "奥司他韦",
        ("达菲", "可威", "奥司他韦"),
        "antiviral", ka_half=0.50, ke_half=7.7,
        ec50=0.30, kill_half=16.0,
        note="神经氨酸酶抑制剂，只对病毒性感染有效 [R72][R76]"),
    "amoxicillin": DrugDef(
        "amoxicillin", "阿莫西林",
        ("阿莫仙", "阿莫西林", "弗莱莫星"),
        "antibiotic", ka_half=0.30, ke_half=1.3,
        ec50=0.25, kill_half=9.0,
        note="青霉素类抗生素，只对细菌性感染有效 [R73][R77]"),
    "montmorillonite": DrugDef(
        "montmorillonite", "蒙脱石散",
        ("思密达", "必奇", "蒙脱石散"),
        "gi", ka_half=0.20, ke_half=6.0,
        ec50=0.35, emax_sick=0.25,
        note="肠道吸附剂，只对胃肠道症状有效，不入血"),
}

# 分类 -> 名称，用于界面文案与"找错药"的反向挑选
CLASS_NAMES = {
    "antipyretic": "解热镇痛药",
    "antiviral": "抗病毒药",
    "antibiotic": "抗生素",
    "gi": "胃肠对症药",
}

# 字段注册表（registry_audit / WebUI 共用）
PHARMA_FIELDS = {
    "drug_gut": dict(unit="", note="胃肠道隔室：药名 → 相对剂量"),
    "drug_plasma": dict(unit="", note="血浆隔室：药名 → 相对浓度"),
    "drug_relief_fever": dict(unit="℃", note="当前退热幅度（症状缓解）"),
    "drug_relief_sick": dict(unit="0-1", note="当前不适缓解幅度"),
    "drug_kill": dict(unit="0-1", note="当前抗病原体清除强度（对症才 >0）"),
    "drug_clearance": dict(unit="0-1", note="药物清除系数：感染负荷的剩余比例（持久累积）"),
    "med_proficiency": dict(unit="0-100", note="久病成医熟练度（自购找对率，封顶 95%）"),
    "med_self_ok": dict(unit="次", note="自己找对药的累计次数"),
    "med_self_bad": dict(unit="次", note="自己找错药的累计次数"),
    "med_doctor": dict(unit="次", note="去医院开药的累计次数"),
    "med_order_route": dict(unit="", note="当前医嘱来源 hospital / self"),
    "med_order_until": dict(unit="仿真秒", note="当前医嘱到期时刻"),
    "med_course_days": dict(unit="天", note="当前医嘱疗程"),
    "med_last_dose_t": dict(unit="仿真秒", note="上一剂时刻"),
}


# ---------------------------------------------------------------------------
# 药名解析
# ---------------------------------------------------------------------------
def resolve(tokens) -> tuple[list[str], list[str]]:
    """把一串口语药名解析成 DRUGS 的 id 列表。

    字符串先按逗号/顿号切分；再精确匹配（目录名/别名），最后包含匹配
    （"对乙酰氨基酚片"里含目录名）。认不出的原样返回 unknown，不报错。
    """

    if isinstance(tokens, str):
        tokens = [tokens]
    flat: list[str] = []
    for token in tokens:
        text = str(token or "").strip()
        if not text:
            continue
        for piece in text.replace("，", ",").replace("、", ",").split(","):
            piece = piece.strip()
            if piece:
                flat.append(piece)
    resolved: list[str] = []
    unknown: list[str] = []
    for token in flat:
        hit = ""
        for did, d in DRUGS.items():
            if token == d.name or token in d.aliases:
                hit = did
                break
        if not hit:
            for did, d in DRUGS.items():
                if d.name in token or any(a in token for a in d.aliases):
                    hit = did
                    break
        if hit and hit not in resolved:
            resolved.append(hit)
        elif not hit:
            unknown.append(token[:40])
    return resolved, unknown


def dose(s, did: str, amount: float = 1.0) -> float:
    """服下一剂：进入胃肠道隔室。返回服药后的隔室剂量。"""

    d = DRUGS.get(did)
    if d is None or amount <= 0.0:
        return 0.0
    gut = dict(getattr(s, "drug_gut", None) or {})
    gut[did] = float(gut.get(did, 0.0)) + float(amount)
    s.drug_gut = gut
    s.med_last_dose_t = float(getattr(s, "t", 0.0) or 0.0)
    return gut[did]


# ---------------------------------------------------------------------------
# 药代动力学推进与疗效
# ---------------------------------------------------------------------------
def _effect(conc: float, d: DrugDef) -> float:
    """相对浓度 -> 效应强度 0..1（饱和式 Emax 映射）。"""
    return clamp(conc / (d.ec50 + conc), 0.0, 1.0)


def step(s, dt) -> None:
    """推进一整个药代动力学步（吸收 -> 消除 -> 疗效）。

    调用时机：engine.step 里放在 immune.step 之后、_thermo 之前 ——
    退热要压住本步免疫刚算出的致热驱动；抗病原体清除要在感染曲线
    重新展开之后叠上去（每步乘性衰减，累积效果就是"病程缩短"）。
    """

    if dt <= 0.0:
        return
    gut = dict(getattr(s, "drug_gut", None) or {})
    plasma = dict(getattr(s, "drug_plasma", None) or {})

    relief_fever = 0.0
    relief_sick = 0.0
    kill = 0.0
    kill_half = 0.0
    infect_type = str(getattr(s, "infection_type", "") or "")
    site = str(getattr(s, "infection_site", "") or "")
    infecting = clamp(float(getattr(s, "infection", 0.0) or 0.0), 0.0, 1.0) > 0.0
    no_infection = (not infecting
                    and float(getattr(s, "infection_day", -1.0) or -1.0) < 0.0)

    dids = set(gut) | set(plasma)
    for did in dids:
        d = DRUGS.get(did)
        if d is None:
            continue
        g = float(gut.get(did, 0.0))
        p = float(plasma.get(did, 0.0))
        # 一阶吸收：隔室间转移量 g*(1-e^{-ka*dt})；一阶消除：p*e^{-ke*dt}
        absorb = g * (1.0 - pow(2.718281828459045, -LN2 * dt / 3600.0 / d.ka_half))
        g = max(0.0, g - absorb)
        p = p * pow(2.718281828459045, -LN2 * dt / 3600.0 / d.ke_half) + absorb
        gut[did] = g
        plasma[did] = p
        eff = _effect(p, d)
        # ---- 疗效分线：对症 vs 对因，互不越界 ----
        if d.cls == "antipyretic":
            relief_fever += d.emax_fever * eff
            relief_sick += d.emax_sick * eff
        elif d.cls == "gi":
            # 只对胃肠道感染起效；其他部位吃了不白白缓解
            if infecting and "胃肠" in site:
                relief_sick += d.emax_sick * eff
        elif d.cls == "antiviral" and infect_type == "viral" and infecting:
            kill = max(kill, eff)
            kill_half = d.kill_half
        elif d.cls == "antibiotic" and infect_type == "bacterial" and infecting:
            kill = max(kill, eff)
            kill_half = d.kill_half
        # 分类错配（抗病毒×细菌 / 抗生素×病毒）：什么都不做 —— 错药无疗效，
        # 常规剂量下也没有额外伤害（不建毒性模型，见模块头注释）。

    # ---- 应用疗效 ----
    relief_fever = clamp(relief_fever, 0.0, 2.2)
    relief_sick = clamp(relief_sick, 0.0, 1.0)
    s.drug_relief_fever = relief_fever
    s.drug_relief_sick = relief_sick
    s.drug_kill = clamp(kill, 0.0, 1.0)
    if relief_fever > 0.0:
        s.fever_drive = clamp(float(getattr(s, "fever_drive", 0.0) or 0.0) - relief_fever,
                              0.0, 2.2)
    if relief_sick > 0.0:
        s.sickness = clamp(float(getattr(s, "sickness", 0.0) or 0.0) - relief_sick, 0.0, 1.0)

    # ---- 对因清除（持久系数，关键设计）----
    # 感染负荷每步都会被 immune.step_infection 从高斯曲线**重算**，直接对
    # s.infection 做乘性衰减会在下一步被覆盖。所以把"药物已清掉的比例"
    # 攒在持久系数 drug_clearance 里（0..1，1 = 没清掉任何东西）：有药且对症
    # 时按半衰期衰减，下一次免疫步给出高斯负荷后在这里乘上去 ——
    # 累积效果就是"病程缩短"。感染结束（自限到期或已无负荷）时系数复位 1。
    clearance = clamp(float(getattr(s, "drug_clearance", 1.0) or 1.0), 0.0, 1.0)
    if no_infection:
        clearance = 1.0
    elif kill > 0.0 and infecting:
        clearance *= pow(2.718281828459045,
                         -LN2 * dt / 3600.0 / (kill_half / max(0.05, kill)))
    clearance = clamp(clearance, 0.0, 1.0)
    s.drug_clearance = clearance
    if clearance < 1.0 and infecting:
        s.infection = clamp(float(getattr(s, "infection", 0.0) or 0.0) * clearance,
                            0.0, 1.0)

    # ---- 清理微量残留：隔室空了就从存档里删掉，免得字典越积越大 ----
    for store, keys in ((gut, list(gut)), (plasma, list(plasma))):
        for did in keys:
            if did in DRUGS and store[did] < 1.0e-4:
                store.pop(did, None)
            elif did not in DRUGS:
                store.pop(did, None)
    s.drug_gut = gut
    s.drug_plasma = plasma


# ---------------------------------------------------------------------------
# 开药：医院（必定对症、不多开）与自购（久病成医掷骰子）
# ---------------------------------------------------------------------------
def correct_drugs_for(infection_type: str, site: str = "", severity: float = 0.5) -> list[str]:
    """对症处方：先对因（病原体特异），必要时再对症。医院不多开：症状轻不搭退热药。"""

    drugs: list[str] = []
    itype = str(infection_type or "")
    if itype == "viral":
        drugs.append("oseltamivir")
    elif itype == "bacterial":
        drugs.append("amoxicillin")
    sev = clamp(float(severity or 0.0), 0.0, 1.0)
    if sev >= 0.25:
        drugs.append("paracetamol")
    if "胃肠" in str(site or ""):
        drugs.append("montmorillonite")
    return drugs


def wrong_drug_for(infection_type: str) -> str:
    """自购找错：给一个**不对症**的药（抗病毒×细菌 / 抗生素×病毒）。

    只从病原体特异的两类里挑错，保证"错得干净"—— 退热药谁吃了都多少能压症状，
    那种错不算错。
    """

    return "amoxicillin" if str(infection_type or "") == "viral" else "oseltamivir"


def self_med_success_rate(proficiency: float) -> float:
    """自购找对率（0..1）：熟练度直接当百分数用，但封顶 95%。"""
    return min(clamp(float(proficiency or 0.0), 0.0, 100.0), 95.0) / 100.0


def self_med_attempt(proficiency: float, rng) -> bool:
    """掷一次自购骰子。rng 缺失时按"成功"处理（测试与降级路径）。"""
    try:
        return rng.random() < self_med_success_rate(proficiency)
    except Exception:
        return True


def proficiency_gain(correct: bool) -> float:
    """熟练度增量：找对 +1.0；找错或医院开药 +0.5。"""
    return 1.0 if correct else 0.5


def registry_audit() -> list[str]:
    """自检：注册表里的字段是否都在 BodyState 上。"""
    import dataclasses
    from .state import BodyState
    have = {f.name for f in dataclasses.fields(BodyState)}
    return ["PHARMA_FIELDS." + n + " 不在 BodyState 字段里" for n in PHARMA_FIELDS if n not in have]
