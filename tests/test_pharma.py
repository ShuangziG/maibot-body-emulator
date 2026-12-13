# -*- coding: utf-8 -*-
"""药品与药代动力学（v1.5.0，body/pharma.py）的回归测试。

直接运行：python tests/test_pharma.py
或 pytest -q tests/test_pharma.py
"""
import io
import os
import sys
import random

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from body.state import BodyState
from body import pharma

ok = True


def check(name, cond, detail=""):
    global ok
    print(("  PASS " if cond else "  FAIL ") + name + (("  " + detail) if detail else ""))
    if not cond:
        ok = False


print("=== 1. 药名解析：目录名 / 别名 / 包含 / 认不出 ===")
resolved, unknown = pharma.resolve(["对乙酰氨基酚", "芬必得", "999感冒灵", "阿莫西林胶囊", "板蓝根"])
check("别名与包含", resolved == ["paracetamol", "ibuprofen", "cold_compound", "amoxicillin"],
      str(resolved))
check("认不出进 unknown", unknown == ["板蓝根"], str(unknown))
resolved2, _ = pharma.resolve("扑热息痛，蒙脱石散")
check("逗号字符串解析", resolved2 == ["paracetamol", "montmorillonite"], str(resolved2))

print()
print("=== 2. 药代动力学：吸收 -> 峰值 -> 消除 ===")
s = BodyState()
pharma.dose(s, "paracetamol", 1.0)
peak = 0.0
plasma_series = []
for _ in range(6 * 3600):  # 6 小时
    pharma.step(s, 1.0)
    c = float(s.drug_plasma.get("paracetamol", 0.0))
    plasma_series.append(c)
    peak = max(peak, c)
tmax = max(range(len(plasma_series)), key=lambda i: plasma_series[i])
check("峰值出现且在 2 小时内", peak > 0.3 and tmax < 2 * 3600,
      "peak=%.2f tmax=%.2fh" % (peak, tmax / 3600.0))
# 再推进 18 小时（合计 24 h ≈ 9.6 个消除半衰期）
for _ in range(18 * 3600):
    pharma.step(s, 1.0)
check("24 小时后基本消除干净",
      float(s.drug_plasma.get("paracetamol", 0.0)) < 0.02,
      str(s.drug_plasma.get("paracetamol")))
# 再走 48 小时：低于清理阈值的隔室应被删掉
for _ in range(48 * 3600):
    pharma.step(s, 1.0)
check("隔室清理后字典不含残留", "paracetamol" not in s.drug_plasma)

print()
print("=== 3. 对症退热：压症状、压的是本步致热驱动 ===")
s = BodyState()
s.fever_drive = 1.5
s.sickness = 0.8
pharma.dose(s, "paracetamol", 1.0)
for _ in range(1800):  # 30 分钟后达到显著血药浓度
    pharma.step(s, 1.0)
check("退热缓解 >0.3 ℃", s.drug_relief_fever > 0.3, str(s.drug_relief_fever))
check("致热驱动被压低", s.fever_drive < 1.5, str(s.fever_drive))
check("不适同步缓解", s.sickness < 0.8, str(s.sickness))

print()
print("=== 4. 对因疗效硬规则：抗病毒只治病毒、抗生素只治细菌 ===")
for itype, drug, should_work in (("viral", "oseltamivir", True),
                                 ("bacterial", "oseltamivir", False),
                                 ("bacterial", "amoxicillin", True),
                                 ("viral", "amoxicillin", False)):
    ctrl = BodyState()
    ctrl.infection_type = itype
    ctrl.infection_site = "扁桃体（咽痛）" if itype == "bacterial" else "上呼吸道（鼻塞）"
    ctrl.infection = 0.8
    ctrl.infection_peak = 0.8
    ctrl.infection_day = 1.0
    test = BodyState()
    test.infection_type = itype
    test.infection_site = ctrl.infection_site
    test.infection = 0.8
    test.infection_peak = 0.8
    test.infection_day = 1.0
    pharma.dose(test, drug, 1.0)
    # 每隔 5 小时补一剂（模拟一日三餐后服药），免疫步 + 药步交替推进 2 天
    from body import immune
    rng = random.Random(7)
    next_dose = 0
    for i in range(48 * 3600):
        immune.step_infection(ctrl, 1.0)
        immune.step_infection(test, 1.0)
        pharma.step(ctrl, 1.0)
        pharma.step(test, 1.0)
        if i >= next_dose:
            pharma.dose(test, drug, 1.0)
            next_dose += 5 * 3600
    faster = test.infection < ctrl.infection
    check("%s %s: %s" % (itype, drug, "起效" if should_work else "不起效"),
          faster == should_work,
          "用药 %.3f vs 对照 %.3f" % (test.infection, ctrl.infection))
    check("%s %s: 清除系数走向一致" % (itype, drug),
          (test.drug_clearance < ctrl.drug_clearance) == should_work,
          "clearance %.3f vs %.3f" % (test.drug_clearance, ctrl.drug_clearance))

print()
print("=== 5. 处方：医院必定对症、不多开 ===")
check("病毒 -> 奥司他韦", "oseltamivir" in pharma.correct_drugs_for("viral", "", 0.5))
check("细菌 -> 阿莫西林", "amoxicillin" in pharma.correct_drugs_for("bacterial", "", 0.5))
check("轻症不搭退热药", "paracetamol" not in pharma.correct_drugs_for("viral", "", 0.10))
check("较重症状搭退热药", "paracetamol" in pharma.correct_drugs_for("viral", "", 0.6))
check("胃肠部位搭蒙脱石散",
      "montmorillonite" in pharma.correct_drugs_for("viral", "胃肠道（恶心、腹泻）", 0.5))
check("找错: 病毒性买到阿莫西林", pharma.wrong_drug_for("viral") == "amoxicillin")
check("找错: 细菌性买到奥司他韦", pharma.wrong_drug_for("bacterial") == "oseltamivir")

print()
print("=== 6. 久病成医：熟练度与封顶 ===")
check("初始成功率 75%", pharma.self_med_success_rate(75.0) == 0.75)
check("熟练度 100 封顶 95%", pharma.self_med_success_rate(100.0) == 0.95)
check("熟练度 50 -> 50%", pharma.self_med_success_rate(50.0) == 0.50)
check("找对 +1", pharma.proficiency_gain(True) == 1.0)
check("找错/医院 +0.5", pharma.proficiency_gain(False) == 0.5)
rng_ok = random.Random(1)
hits = sum(1 for _ in range(10000) if pharma.self_med_attempt(75.0, rng_ok))
check("75% 大样本命中 73%~77%", 7300 <= hits <= 7700, str(hits))

print()
print("=== 7. 字段注册表与存档往返 ===")
check("registry_audit 无缺失", pharma.registry_audit() == [], str(pharma.registry_audit()))
snap = BodyState().snapshot()
known = set(BodyState.__dataclass_fields__.keys())
restored = BodyState(**{k: v for k, v in snap.items() if k in known})
check("snapshot -> BodyState 往返（dict 字段）",
      isinstance(restored.drug_gut, dict) and restored.med_proficiency == 75.0)

print()
print("=== 8. 引擎集成：步进不打架 ===")
from body import BodyEngine
eng = BodyEngine()
eng.pharma_enabled = True
pharma.dose(eng.s, "ibuprofen", 1.0)
eng.s.infection_type = "viral"
eng.s.infection_site = "鼻腔（流涕）"
eng.s.infection = 0.6
eng.s.infection_peak = 0.6
eng.s.infection_day = 1.0
for _ in range(3600):
    eng.step(1.0)
check("引擎步进 1 小时无异常", True)
check("布洛芬在引擎里起效", eng.s.drug_relief_fever > 0.0 or float(
    eng.s.drug_plasma.get("ibuprofen", 0.0)) > 0.0)
check("pharma_enabled 可关", (lambda: (setattr(eng, "pharma_enabled", False),
                                       pharma.dose(eng.s, "ibuprofen", 1.0),
                                       eng.step(1.0),
                                       float(eng.s.drug_gut.get("ibuprofen", 0.0)) > 0.0))())

print()
print("全部通过" if ok else "存在失败项")
sys.exit(0 if ok else 1)
