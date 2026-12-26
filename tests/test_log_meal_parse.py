# -*- coding: utf-8 -*-
"""log_meal 入口回归：_parse_meal_items 必须是普通实例方法，且调用点真的把 items 传进去。

背景（线上故障，2026-12-25 起每天三餐必崩）：
    plugin.py 里 _parse_meal_items 曾被加上 @staticmethod 却保留 (self, items)
    签名。宿主侧 log_meal 调 `self._parse_meal_items(items)` 时 items 被当成
    self 吃掉，运行时抛
    `missing 1 required positional argument: 'items'`，
    学生插件每餐结算递来的 log_meal 全部执行异常，身体当晚不再吃饭
    （12-26 18:17:44 晚饭档事件缺失即此因）。

这里不 import 插件包（会拉起 maibot_sdk，单测环境装不上），按
test_history_payload.py 的先例用 ast 直接审 plugin.py 源码：
1. 签名守卫：_parse_meal_items 不许再挂 @staticmethod，形参必须是 (self, items)；
2. 调用点守卫：log_meal 里必须存在 `self._parse_meal_items(...)` 且实参非空；
3. 功能重放：把该函数源码抽出来真实执行，覆盖三种 items 写法
   （逗号分隔字符串 / dict 列表 / 单个 dict）。
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin.py"


def _load_tree() -> ast.Module:
    return ast.parse(PLUGIN.read_text(encoding="utf-8"), filename=str(PLUGIN))


def _find_method(tree: ast.Module, class_name: str, func_name: str) -> ast.FunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == func_name:
                    return item
    raise AssertionError(f"{class_name}.{func_name} 未找到")


def _extract_function(func: ast.FunctionDef) -> callable:
    """把函数节点单独编译执行，返回可调用的裸函数（self 由调用方手动传）。"""
    module = ast.Module(body=[func], type_ignores=[])
    ast.fix_missing_locations(module)
    code = compile(module, "<extracted _parse_meal_items>", "exec")
    ns: dict = {}
    exec(code, ns)
    return ns[func.name]


class TestParseMealItemsSignature(unittest.TestCase):
    """签名与调用点守卫：staticmethod + self 的组合是本次线上故障的根因。"""

    def setUp(self):
        self.func = _find_method(_load_tree(), "LifeBodyPlugin", "_parse_meal_items")

    def test_not_staticmethod(self):
        decorators = self.func.decorator_list
        self.assertEqual(decorators, [],
                         "_parse_meal_items 不许挂 @staticmethod：保留 (self, items) 签名时"
                         "加装饰器会让调用点的 items 被 self 吃掉（12-25 线上事故）")

    def test_args_are_self_and_items(self):
        names = [a.arg for a in self.func.args.args]
        self.assertEqual(names, ["self", "items"],
                         f"签名应为 (self, items)，现在是 {names}")

    def test_no_extra_required_posargs(self):
        self.assertEqual(self.func.args.kwonlyargs, [])
        self.assertIsNone(self.func.args.vararg)

    def test_call_site_passes_items(self):
        """log_meal 里的调用必须是 self._parse_meal_items(某实参)。"""
        found = False
        for node in ast.walk(_find_method(_load_tree(), "LifeBodyPlugin", "log_meal")):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr == "_parse_meal_items":
                found = True
                self.assertGreaterEqual(len(node.args) + len(node.keywords), 1,
                                        "调用 _parse_meal_items 时必须传 items，"
                                        "否则签名再对也会在运行时缺参")
                self.assertTrue(
                    (len(node.args) == 1 and isinstance(node.args[0], ast.Name)
                     and node.args[0].id == "items"),
                    f"调用点实参应为 items 本体，现在是 {ast.dump(node.args[0]) if node.args else '无'}")
        self.assertTrue(found, "log_meal 里没有找到 _parse_meal_items 调用")


class TestParseMealItemsBehaviour(unittest.TestCase):
    """功能重放：从 plugin.py 抽出函数本体真实执行，锁住三种入参写法。"""

    @classmethod
    def setUpClass(cls):
        func = _find_method(_load_tree(), "LifeBodyPlugin", "_parse_meal_items")
        cls.raw_parse = staticmethod(_extract_function(func))
        cls.dummy_self = object()  # 函数体不使用 self，实例调用等价于手动传首个实参

    def parse(self, items):
        return self.raw_parse(self.dummy_self, items)

    def test_comma_string(self):
        got = self.parse("叉烧饭，米饭")
        self.assertEqual([x["token"] for x in got], ["叉烧饭", "米饭"])
        self.assertTrue(all(x["amount_g"] is None for x in got))

    def test_plain_string_single_token(self):
        got = self.parse("黄焖鸡米饭")
        self.assertEqual(got, [{"token": "黄焖鸡米饭", "amount_g": None}])

    def test_list_of_labels(self):
        got = self.parse(["Tomato", "Rice"])
        self.assertEqual([x["token"] for x in got], ["Tomato", "Rice"])

    def test_dict_list_with_grams(self):
        got = self.parse([{"key": "Tomato", "amount_g": 180}, {"label": "牛肉", "grams": 90}])
        self.assertEqual(got, [
            {"token": "Tomato", "amount_g": 180.0},
            {"token": "牛肉", "amount_g": 90.0},
        ])

    def test_single_dict(self):
        got = self.parse({"key": "Tomato", "amount_g": 180})
        self.assertEqual(got, [{"token": "Tomato", "amount_g": 180.0}])

    def test_invalid_input_returns_empty(self):
        self.assertEqual(self.parse(None), [])
        self.assertEqual(self.parse(42), [])


if __name__ == "__main__":
    unittest.main()
