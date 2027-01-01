# -*- coding: utf-8 -*-
"""apply_emotion 的 tone_delta（心境底色增量）回归测试。

plugin.py 依赖 maibot_sdk，按 test_log_meal_parse.py 的先例用 ast 抽出
`LifeBodyPlugin.apply_emotion` 真实执行；引擎演化部分直接 import 纯离线
`body.engine.BodyEngine` 验证增量会自然回落、并带动 euphoria/dysphoria。
"""
from __future__ import annotations

import ast
import asyncio
import math
import sys
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from body.engine import BodyEngine  # noqa: E402
from body.state import BodyState  # noqa: E402


def _load_apply_emotion():
    tree = ast.parse((ROOT / "plugin.py").read_text(encoding="utf-8"),
                     filename=str(ROOT / "plugin.py"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "LifeBodyPlugin":
            for item in node.body:
                if isinstance(item, ast.AsyncFunctionDef) and item.name == "apply_emotion":
                    module = ast.Module(body=[item], type_ignores=[])
                    ast.fix_missing_locations(module)
                    ns: dict[str, Any] = {
                        "math": math, "Any": Any,
                        "API": lambda **_kw: (lambda fn: fn),
                    }
                    exec(compile(module, "<apply_emotion>", "exec"), ns)
                    return item, ns["apply_emotion"]
    raise AssertionError("未找到 LifeBodyPlugin.apply_emotion")


_FUNC_NODE, _RAW_FN = _load_apply_emotion()


def _make_self(s: BodyState | None = None):
    s = s or BodyState()
    return SimpleNamespace(_ready=True, _engine=object(), _s=s, _emotion_seen=deque())


def _call(self_obj, **kwargs):
    return asyncio.run(_RAW_FN(self_obj, **kwargs))


def test_signature_keeps_legacy_positional_order():
    args = _FUNC_NODE.args
    names = [a.arg for a in args.args]
    legacy = ["self", "valence", "intensity", "stress_delta", "depression_delta",
              "label", "reason", "source", "request_id", "emotion"]
    assert names[:len(legacy)] == legacy
    assert "tone_delta" in names[len(legacy):]


def test_default_call_leaves_mood_tone_unchanged():
    fake = _make_self()
    before = fake._s.mood_tone
    got = _call(fake, valence=10.0, reason="legacy")
    assert got["ok"] is True
    assert got["applied"]["tone_delta"] == 0.0
    assert fake._s.mood_tone == before


def test_tone_delta_applies_and_clamps_to_16_and_range():
    fake = _make_self()
    base = fake._s.mood_tone
    got = _call(fake, tone_delta=-12.0, reason="考试失利")
    assert got["applied"]["tone_delta"] == -12.0
    assert fake._s.mood_tone == pytest.approx(base - 12.0)

    # 单次限幅 ±16，不一次打穿
    _call(fake, tone_delta=-50.0)
    assert fake._s.mood_tone == pytest.approx(max(-60.0, base - 28.0))
    # 范围上限 -60~+40
    fake._s.mood_tone = 38.0
    _call(fake, tone_delta=16.0)
    assert fake._s.mood_tone == 40.0
    fake._s.mood_tone = -58.0
    _call(fake, tone_delta=-16.0)
    assert fake._s.mood_tone == -60.0


def test_tone_delta_via_emotion_dict_and_ignored_keys():
    fake = _make_self()
    base = fake._s.mood_tone
    got = _call(fake, emotion={"tone_delta": -8.0, "mood_tone": -50.0}, reason="人际")
    assert fake._s.mood_tone == pytest.approx(base - 8.0)
    assert got["applied"]["tone_delta"] == -8.0
    assert "mood_tone" in got["ignored"]
    assert "tone_delta" not in got["ignored"]


def test_tone_delta_idempotent_by_request_id():
    fake = _make_self()
    base = fake._s.mood_tone
    _call(fake, tone_delta=-6.0, request_id="r1")
    second = _call(fake, tone_delta=-6.0, request_id="r1")
    assert second.get("duplicate") is True
    assert fake._s.mood_tone == pytest.approx(base - 6.0)


def test_mood_tone_offset_decays_and_drives_euphoria_dysphoria():
    # 负底色：分两轮写入合计 -24 后 dysphoria 被推高，一小时后绝对偏移回落但仍低于对照
    eng_neg = BodyEngine(seed_state=BodyState(), enable_behaviour=False)
    eng_ref = BodyEngine(seed_state=BodyState(), enable_behaviour=False)
    fake = _make_self(eng_neg.s)
    _call(fake, tone_delta=-12.0, request_id="e1")
    _call(fake, tone_delta=-12.0, request_id="e2")
    assert eng_neg.s.mood_tone == pytest.approx(-24.0)
    tone_right_after = eng_neg.s.mood_tone

    for _ in range(60):
        eng_neg.step(60.0)
        eng_ref.step(60.0)
    after_1h_tone = eng_neg.s.mood_tone
    assert after_1h_tone < eng_ref.s.mood_tone - 10.0  # 一小时后仍明显低于对照
    assert after_1h_tone > tone_right_after + 2.0        # 相比刚写入已向生理底色回收
    assert eng_neg.s.dysphoria > 25.0

    # 正底色 + 少量一时正情绪：euphoria 能突破 40 的注入阈值
    eng_pos = BodyEngine(seed_state=BodyState(), enable_behaviour=False)
    fake_pos = _make_self(eng_pos.s)
    _call(fake_pos, tone_delta=12.0, valence=14.0, reason="被老师夸了")
    for _ in range(10):
        eng_pos.step(60.0)
    assert eng_pos.s.euphoria > 40.0
