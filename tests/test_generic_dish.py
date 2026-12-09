# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, r'D:\Program Files\deepseek-harness\maibot\maibot-body-emulator')
import body.food as food

ok = True
def check(name, cond, detail=''):
    global ok
    print(('  PASS ' if cond else '  FAIL ') + name + (('  ' + detail) if detail else ''))
    if not cond: ok = False

print('=== 1. 泛称 -> 具体盖饭（不再只剩米饭）===')
for w in ['盖饭','盖浇饭','盖浇','浇饭']:
    k = food.parse_menu(w)
    check(f'{w} -> {k}', len(k)==1 and k[0] in food.GENERIC_POOLS['盖饭'])

print()
print('=== 2. 稳定性：同文本 10 次一致 ===')
check('吃盖饭 稳定', len({tuple(food.parse_menu('吃盖饭')) for _ in range(10)})==1)

print()
print('=== 3. 具体菜名不被泛称抢走 ===')
for w, expect in [('红烧肉盖饭',['RedBraisedPork','Rice']), ('黄焖鸡米饭',['BraisedChickenRice','Rice']),
                  ('煲仔饭',['ClaypotRice']), ('咖喱饭',['CurryRice'])]:
    got = food.parse_menu(w)
    check(f'{w} -> {got}', got==expect)

print()
print('=== 4. 不再触发 LLM 拆解（thin 分支）===')
for w in ['盖饭','盖浇饭']:
    resolved = food.parse_menu(w)
    thin = len(resolved)==1 and not food.is_plain_food(w)
    check(f'{w} thin={thin}', not thin)

print()
print('=== 5. 回归：既有高频用法不变 ===')
for w, expect in [('米饭',['Rice']), ('汤',['Soup']), ('香蕉',['Banana']),
                  ('奶茶',['MilkTea']), ('红烧肉',['RedBraisedPork']),
                  ('扬州炒饭',['YangzhouFriedRice']), ('麻辣烫',['Malatang'])]:
    got = food.parse_menu(w)
    check(f'{w} -> {got}', got==expect)

print()
print('=== 6. 外卖路径仍工作 ===')
check('吃外卖 非空', len(food.parse_menu('吃外卖'))>0, str(food.parse_menu('吃外卖')))

print()
print('=== 7. 一顿盖饭的量 ===')
keys = food.ensure_meal_size(food.parse_menu('吃盖饭'))
t = food.combo_totals(keys)
check(f'{food.combo_summary(keys)} {t["volume_ml"]:.0f}mL {t["kcal"]:.0f}kcal',
      t['kcal'] > 400 and 'Rice' not in keys, f'kcal={t["kcal"]:.0f}')

print()
print('结果:', 'ALL PASS' if ok else 'HAS FAILURE')
sys.exit(0 if ok else 1)
