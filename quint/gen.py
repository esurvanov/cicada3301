"""Генератор данных для модели Quint из HYPOTHESES.md.

Запуск:  python3 -I gen.py <путь к HYPOTHESES.md> [<выходной .qnt>]   (по умолчанию data.qnt рядом с gen.py)

Читает файл только как текст (UTF-8), ничего не исполняет. Вывод детерминирован: те же байты на входе --
те же байты на выходе. В .qnt не попадает ни одной строки из входного файла: только числа, флаги и
значения из закрытых словарей (статусы, виды доводов, имена тем), поэтому текст гипотез не может
изменить модель.

Разметка связей (необязательная, одна строка на гипотезу, внутри её раздела):
  **Связи:** [часть N:] опирается H1, H4.2; [часть N:] исключает H22; [часть N:] дата публикации: подпись, вики
  - «опирается» / «исключает» -- список ссылок H<номер> или H<номер>.<часть>;
  - «дата публикации: ...» -- утверждение о дате публикации и на что эта дата опирается:
    подпись (время подписи PGP), код, мат, ист, вики, архив, гум;
  - «часть N:» -- к какой строке таблицы частей относится (с 1); без неё у разделённой гипотезы --
    ко всем частям. Ошибка в разметке -- код выхода 2 (молча не пропускается).
"""
import hashlib
import os
import re
import sys

KIND = {'код': 'Kod', 'мат': 'Mat', 'ист': 'Ist', 'вики': 'Viki', 'архив': 'Arhiv', 'гум': 'Gum'}
KIND_RE = re.compile(r'`\[(код|мат|ист|вики|архив|гум)\]`')
STATUS_ORDER = (('[ОК]', 'Ok'), ('[NO]', 'No'), ('[?]', 'Unk'))  # тот же порядок, что в audit_hypotheses.py
LINK_RE = re.compile(r'\[LINK\\?\|')
REF_RE = re.compile(r'H(\d+)(?:\.(\d+))?$')
# темы: по заголовку гипотезы; «wiki» -- по разделу «# ...wikipedia...»
TOPICS = (
    ('images', re.compile(r'картин|\.jpg|OutGuess|[Пп]ервый шаг|2012 год', re.I)),
    ('pgp', re.compile(r'подпис|ключ|PGP|GnuPG|\.asc', re.I)),
)


class MarkupError(Exception):
    pass


def cells(line):
    parts = re.split(r'(?<!\\)\|', line.strip())
    return [c.strip() for c in parts[1:-1]]


def tables(body):
    out, cur = [], []
    for line in body.split('\n') + ['']:
        if line.startswith('|'):
            cur.append(line)
        elif cur:
            if len(cur) >= 2 and re.fullmatch(r'[\s|:-]+', cur[1]):
                out.append((cells(cur[0]), cur[2:]))
            cur = []
    return out


def status_of(text):
    for tag, name in STATUS_ORDER:
        if '`' + tag + '`' in text:
            return name
    return 'Missing'


def kinds_of(text):
    return sorted({KIND[k] for k in KIND_RE.findall(text)})


def parse_refs(s, where):
    refs = []
    for tok in re.split(r'[,\s]+', s.strip()):
        if not tok:
            continue
        m = REF_RE.match(tok)
        if not m:
            raise MarkupError(f'{where}: ссылка «{tok}» не в виде H<номер> или H<номер>.<часть>')
        refs.append((int(m.group(1)), int(m.group(2) or 0)))
    if not refs:
        raise MarkupError(f'{where}: пустой список ссылок')
    return refs


def parse_markup(line, where):
    clauses = []
    for raw in line.split(';'):
        cl = raw.strip()
        if not cl:
            continue
        part = None
        m = re.match(r'часть\s+(\d+)\s*:\s*(.*)$', cl)
        if m:
            part, cl = int(m.group(1)), m.group(2)
        if m := re.match(r'опирается\s+(.+)$', cl):
            clauses.append((part, 'relies', parse_refs(m.group(1), where)))
        elif m := re.match(r'исключает\s+(.+)$', cl):
            clauses.append((part, 'excludes', parse_refs(m.group(1), where)))
        elif m := re.match(r'дата публикации\s*(?::\s*(.*))?$', cl):
            toks = [t for t in re.split(r'[,\s]+', m.group(1) or '') if t]
            bad = [t for t in toks if t != 'подпись' and t not in KIND]
            if bad:
                raise MarkupError(f'{where}: неизвестная опора даты: {", ".join(bad)}')
            clauses.append((part, 'pubdate', toks))
        else:
            raise MarkupError(f'{where}: непонятная часть разметки «{cl}»')
    return clauses


def parse(text):
    order, hyps, claims = [], [], []
    pieces = re.split(r'(?m)^(# .*|## H(\d+)\. (.*))$', text)
    section = ''
    i = 1
    while i < len(pieces):
        head, num, title, body = pieces[i], pieces[i + 1], pieces[i + 2], pieces[i + 3]
        i += 4
        if num is None:
            section = head
            continue
        n = int(num)
        body = re.split(r'(?m)^---\s*$', body)[0]
        order.append(n)
        where = f'H{n}'
        mk_lines = re.findall(r'(?m)^\*\*Связи:\*\*(.*)$', body)
        if len(mk_lines) > 1:
            raise MarkupError(f'{where}: строк «**Связи:**» больше одной')
        markup = parse_markup(mk_lines[0], where) if mk_lines else []
        plain = re.sub(r'(?m)^\*\*Связи:\*\*.*$', '', body)
        sm = re.search(r'\*\*Статус:\*\*([^\n]*)', plain)
        sline = sm.group(1) if sm else ''
        split = 'разделено' in sline
        tbls = tables(plain)
        link = bool(LINK_RE.search(plain))
        if split:
            ptab = next(((h, rows) for h, rows in tbls if 'Статус' in h), None)
            parts = []
            if ptab:
                h, rows = ptab
                si, ki = h.index('Статус'), (h.index('Вид') if 'Вид' in h else None)
                for k, row in enumerate(rows, 1):
                    c = cells(row)
                    cell = c[si] if si < len(c) else ''
                    st = status_of(cell)
                    if st == 'Missing' and cell not in ('—', '-', ''):
                        st = 'Bad'  # в клетке что-то есть, но это не статус и не прочерк
                    parts.append({'part': k, 'status': st,
                                  'kinds': kinds_of(c[ki]) if ki is not None and ki < len(c) else [],
                                  'link': bool(LINK_RE.search(row))})
            has_status = bool(sm)
        else:
            kinds = set()
            for h, rows in tbls:
                if 'Вид' in h:
                    ki = h.index('Вид')
                    for row in rows:
                        c = cells(row)
                        if ki < len(c):
                            kinds.update(kinds_of(c[ki]))
            st = status_of(sline)
            parts = [{'part': 0, 'status': st, 'kinds': sorted(kinds), 'link': link}]
            has_status = bool(sm) and st != 'Missing'
        for p in parts:
            p.update(relies=set(), excludes=set(), pubdate=False, sig=False, dkinds=set())
        for part, verb, val in markup:
            if part is None:
                targets = parts
            elif split and 1 <= part <= len(parts):
                targets = [parts[part - 1]]
            else:
                raise MarkupError(f'{where}: «часть {part}» -- такой части нет')
            for p in targets:
                if verb == 'pubdate':
                    p['pubdate'] = True
                    p['sig'] = p['sig'] or 'подпись' in val
                    p['dkinds'].update(KIND[t] for t in val if t in KIND)
                else:
                    p[verb].update(val)
        mentions = sorted({int(x) for x in re.findall(r'(?<![\w.])H(\d+)\b', plain)} - {n})
        topics = sorted({name for name, rx in TOPICS if rx.search(title)}
                        | ({'wiki'} if 'wikipedia' in section.lower() else set()))
        hyps.append({'h': n, 'split': split, 'has_status': has_status, 'link': link,
                     'mentions': mentions, 'topics': topics})
        for p in parts:
            claims.append(dict(p, h=n))
    return order, hyps, claims


def qset(items):
    return 'Set(' + ', '.join(items) + ')'


def qbool(b):
    return 'true' if b else 'false'


def qref(r):
    return '{ h: %d, part: %d }' % r


def render(order, hyps, claims, src_name, digest):
    out = ['// СГЕНЕРИРОВАНО gen.py -- не править руками; пересоздать: python3 -I gen.py <HYPOTHESES.md>',
           f'// источник: {src_name}, SHA-256 {digest}',
           '// Моделирует: номера, статусы, виды доводов, LINK, упоминания и разметку связей каждой гипотезы.',
           '// НЕ моделирует: текст гипотез и доводов (в модель не копируется ни одна строка из файла).',
           'module data {',
           '  import rules.* from "./rules"',
           '  pure val order: List[int] = [' + ', '.join(map(str, order)) + ']',
           '  pure val hyps: Set[Hyp] = Set(']
    hl = []
    for x in sorted(hyps, key=lambda x: x['h']):
        hl.append('    { h: %d, split: %s, hasStatus: %s, link: %s, mentions: %s, topics: %s }' % (
            x['h'], qbool(x['split']), qbool(x['has_status']), qbool(x['link']),
            qset(map(str, x['mentions'])), qset('"%s"' % t for t in x['topics'])))
    out.append(',\n'.join(hl))
    out.append('  )')
    out.append('  pure val claims: Set[Claim] = Set(')
    cl = []
    for c in sorted(claims, key=lambda c: (c['h'], c['part'])):
        cl.append('    { h: %d, part: %d, status: %s, kinds: %s, link: %s, relies: %s, excludes: %s, '
                  'pubdate: %s, dateSig: %s, dateKinds: %s }' % (
                      c['h'], c['part'], c['status'], qset(c['kinds']), qbool(c['link']),
                      qset(qref(r) for r in sorted(c['relies'])), qset(qref(r) for r in sorted(c['excludes'])),
                      qbool(c['pubdate']), qbool(c['sig']), qset(sorted(c['dkinds']))))
    out.append(',\n'.join(cl))
    out.append('  )')
    out.append('}')
    return '\n'.join(out) + '\n'


def main():
    if len(sys.argv) not in (2, 3):
        print('использование: python3 -I gen.py <HYPOTHESES.md> [<выход.qnt>]', file=sys.stderr)
        return 2
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) == 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.qnt')
    raw = open(src, 'rb').read()
    try:
        order, hyps, claims = parse(raw.decode('utf-8'))
    except MarkupError as e:
        print('ОШИБКА разметки: ' + str(e), file=sys.stderr)
        return 2
    if not order:
        print('ОШИБКА: в файле нет ни одной гипотезы «## H<N>. …»', file=sys.stderr)
        return 2
    text = render(order, hyps, claims, os.path.basename(src), hashlib.sha256(raw).hexdigest())
    with open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    print(f'gen.py: гипотез {len(order)}, утверждений (целиком или частей) {len(claims)} -> {os.path.basename(dst)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
