"""Собирает fixtures/ из настоящего HYPOTHESES.md (оригинал только читается).

Запуск:  python3 -I make_fixtures.py <путь к HYPOTHESES.md>
  fixtures/HYPOTHESES.copy.md    -- побайтная копия оригинала (исправная);
  fixtures/HYPOTHESES.marked.md  -- копия + строки «**Связи:**» (исправная, пример разметки);
  fixtures/bad_<проверка>.md     -- размеченная копия с одной порчей; <проверка> -- имя проверки,
                                    которая обязана сработать (его читает selftest.sh).
Каждая правка обязана найти своё место ровно указанное число раз, иначе -- ошибка (код 2).
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'fixtures')

MARKUP = {  # номер гипотезы -> строка разметки (одна на гипотезу)
    4: 'часть 1: опирается H1; часть 3: дата публикации: архив, вики',
    5: 'часть 1: опирается H24; часть 2: опирается H24; часть 3: исключает H5.2',
    6: 'дата публикации: подпись, вики, архив',
    8: 'дата публикации: подпись, вики, архив',
    9: 'дата публикации: подпись, вики, архив',
    11: 'часть 1: опирается H24; часть 3: дата публикации: вики',
    13: 'часть 1: опирается H24; часть 2: опирается H24',
    16: 'часть 1: опирается H24; часть 2: опирается H21; часть 6: исключает H22',
    24: 'опирается H1',
    25: 'опирается H24',
    26: 'опирается H3',
}


def span(text, n):
    m = re.search(r'(?m)^## H%d\. ' % n, text)
    if not m:
        raise SystemExit(f'нет гипотезы H{n}')
    end = re.compile(r'(?m)^(## H\d+\. |# |---\s*$)')
    e = end.search(text, m.end())
    return m.start(), (e.start() if e else len(text))


def edit(text, n, old, new, count=1):
    a, b = span(text, n)
    sec = text[a:b]
    got = sec.count(old)
    if got != count:
        raise SystemExit(f'H{n}: «{old}» найдено {got} раз, ожидалось {count}')
    return text[:a] + sec.replace(old, new) + text[b:]


def add_markup(text, n, line):
    a, b = span(text, n)
    sec = text[a:b]
    m = re.search(r'(?m)^\*\*Статус:\*\*[^\n]*\n', sec)
    if not m:
        raise SystemExit(f'H{n}: нет строки статуса')
    sec = sec[:m.end()] + '\n**Связи:** ' + line + '\n' + sec[m.end():]
    return text[:a] + sec + text[b:]


def main():
    raw = open(sys.argv[1], encoding='utf-8').read()
    os.makedirs(OUT, exist_ok=True)
    marked = raw
    for n, line in MARKUP.items():
        marked = add_markup(marked, n, line)
    bad = {
        # (а) у H24 оба довода [код] заменены на [архив]
        'a_strong': lambda t: edit(t, 24, '| `[код]` |', '| `[архив]` |', 2),
        # (б) у H7 удалён [LINK|…]
        'b_link': lambda t: re.sub(r'(?m)^(## H7\..*?\n\n\*\*Статус:\*\* `\[\?\]`) `\[LINK\|[^\n]*', r'\1', t, flags=re.S),
        # (в) H24 стал [?], а на него опираются [ОК]-части H5, H11, H13, H16 и H25
        'c_weak_base': lambda t: edit(t, 24, '**Статус:** `[ОК]`', '**Статус:** `[?]`'),
        # (г) H1 опирается на H24, а H24 -- на H1
        'd_cycle': lambda t: add_markup(t, 1, 'опирается H24'),
        # (д) часть 6 H16 («каждая головоломка подписана») стала [ОК], а она исключает H22 [ОК]
        'e_exclusive': lambda t: edit(t, 16, 'головоломка подписана | `[?]`', 'головоломка подписана | `[ОК]`'),
        # (е) H8 (дата начала серии 2013) стала [ОК], а дата опирается на подпись, Википедию и архив
        'f_pubdate_sig': lambda t: edit(t, 8, '**Статус:** `[?]`', '**Статус:** `[ОК]`'),
        # (ж) H25 ссылается на несуществующую H99
        'g_dangling': lambda t: edit(t, 25, '**Связи:** опирается H24', '**Связи:** опирается H24, H99'),
        # (з) у H9 опора даты «ист», а довода [ист] в «Виде» нет
        'h_markup': lambda t: edit(t, 9, 'дата публикации: подпись, вики, архив', 'дата публикации: подпись, вики, архив, ист'),
        # (и) номер H10 заменён на H11 -- повтор
        'i_numbering': lambda t: t.replace('\n## H10. ', '\n## H11. ', 1),
        # (к) у H7 удалена строка статуса
        'k_status': lambda t: re.sub(r'(?m)(## H7\.[^\n]*\n\n)\*\*Статус:\*\*[^\n]*\n', r'\1', t),
        # (к) статус части 1 H12 записан латиницей `[OK]` -- не распознаётся
        'k_status_part': lambda t: edit(t, 12, '| `[ОК]` | `[код]`', '| `[OK]` | `[код]`'),
        # (д) часть 3 H5 («хвост -- часть подписанного текста») стала [ОК], а она исключает H5.2 [ОК]
        'e_exclusive_part': lambda t: edit(t, 5, '| `[NO]` |', '| `[ОК]` |'),
        # (л) из заголовка H25 убрано «2012 года» -- гипотеза выпала из тем
        'l_topic': lambda t: t.replace('## H25. Первая серия 2012 года длилась', '## H25. Первая серия длилась', 1),
        # тема картинок: у H26 довод [мат] заменён на [ист]
        'images_kod_mat': lambda t: edit(t, 26, '| `[мат]` |', '| `[ист]` |'),
        # тема подписей: у H21 все доводы [код] заменены на [мат]
        'pgp_kod': lambda t: edit(t, 21, '| `[код]` |', '| `[мат]` |', 4),
        # тема Википедии: у части 1 H13 довод [код] заменён на [мат]
        'wiki_kod_ist': lambda t: edit(t, 13, '`[ОК]` как слова владельца ключа | `[код]` | подпись ключом',
                                       '`[ОК]` как слова владельца ключа | `[мат]` | подпись ключом'),
        # генератор: непонятная разметка должна остановить проверку, а не пропуститься
        'generator': lambda t: edit(t, 6, 'дата публикации: подпись, вики, архив', 'дата публикации: слухи'),
    }
    files = {'HYPOTHESES.copy.md': raw, 'HYPOTHESES.marked.md': marked}
    for name, f in bad.items():
        t = f(marked)
        if t == marked:
            raise SystemExit(f'{name}: порча ничего не изменила')
        files[f'bad_{name}.md'] = t
    for name, t in files.items():
        with open(os.path.join(OUT, name), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(t)
    print(f'fixtures: {len(files)} файлов')


if __name__ == '__main__':
    main()
