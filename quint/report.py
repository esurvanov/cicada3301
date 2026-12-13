"""Печать итогов одного модуля проверок по трассе ITF, которую пишет `quint run --out-itf`.

Запуск:  python3 -I report.py <файл.itf.json> <код выхода quint run>
Печатает по строке на проверку: «имя — ОК» или «имя — НАРУШЕНО» и под ней каждое нарушение.
Код выхода: 0 -- нарушений нет; 1 -- есть нарушения; 2 -- трасса не читается или противоречит коду quint.
"""
import json
import sys


def val(x):
    if isinstance(x, dict):
        if '#bigint' in x:
            return int(x['#bigint'])
        if '#set' in x:
            return [val(e) for e in x['#set']]
        return {k: val(v) for k, v in x.items()}
    if isinstance(x, list):
        return [val(e) for e in x]
    return x


def ref(h, part):
    return f'H{h}' + (f'.{part}' if part else '')


def main():
    path, qcode = sys.argv[1], int(sys.argv[2])
    try:
        itf = json.load(open(path, encoding='utf-8'))
        res = val(itf['states'][0]['res'])
    except (OSError, ValueError, KeyError, IndexError) as e:
        print(f'  ОШИБКА: трасса {path} не читается ({e.__class__.__name__}); код quint run {qcode}')
        return 2
    if not res:
        print('  ОШИБКА: в модуле нет ни одной проверки')
        return 2
    bad = 0
    for r in res:
        viol = sorted(r['viol'], key=lambda v: (v['h'], v['part'], v['other'], v['otherPart']))
        if not viol:
            print(f'{r["name"]} — ОК')
            continue
        bad += 1
        print(f'{r["name"]} — НАРУШЕНО')
        for v in viol:
            where = ref(v['h'], v['part']) if v['h'] else 'весь файл'
            if v['other']:
                where += ' -> ' + ref(v['other'], v['otherPart'])
            print(f'    {where}: {r["about"]}')
    if (bad > 0) != (qcode != 0):
        print(f'  ОШИБКА: код quint run {qcode} не согласуется с итогом трассы (нарушенных проверок {bad})')
        return 2
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
