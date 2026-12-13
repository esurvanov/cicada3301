"""Механический аудит HYPOTHESES.md и файлов репы — всё, что проверяется конечным списком признаков.

Запуск (из корня репы):
  python3 -I tools-local/audit_hypotheses.py            быстрые проверки (начало сессии, pre-commit)
  python3 -I tools-local/audit_hypotheses.py --full     плюс прогон скриптов проверки tools-local/verify_*.sh
  python3 -I tools-local/audit_hypotheses.py --brief    только сводка и ошибки (для начала сессии)

Код выхода 1 — есть ошибки (коммит блокируется). Предупреждения код выхода не меняют.

Проверки:
  1. номера гипотез H1…HN идут подряд, без повторов;
  2. у каждой гипотезы есть строка «**Статус:**» с [ОК], [NO], [?] или «разделено» (тогда — таблица частей со статусами);
  3. [ОК]/[NO] опираются хотя бы на один довод [код], [мат] или [ист];
  4. у [?] есть [LINK|…] — что сделать для проверки (иначе предупреждение);
  5. пути repos/…, tools-local/…, sources/… существуют; у «файл:строка» строка не больше длины файла;
  6. эмодзи нет в .md файлах репы и в скриптах tools-local;
  7. каждый снимок в sources/ описан в sources/README.md, и его SHA-256 совпадает с записанным;
  8. дата последнего аудита по смыслу («Аудит по смыслу: ГГГГ-ММ-ДД» в HYPOTHESES.md) — не старше 7 дней (иначе предупреждение);
  9. Quint: quint/check.sh не находит противоречий и укладывается в бюджет времени (без --full — только проверки
     над данными, с --full — и автоматы порядка работы);
 10. (--full) скрипты tools-local/verify_*.sh и verify_all_sigs.py завершаются без ошибки и дают ожидаемые числа.
"""
import datetime
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(ROOT, 'HYPOTHESES.md')
EMOJI = re.compile('[' + chr(0x2600) + '-' + chr(0x27BF) + chr(0x1F000) + '-' + chr(0x1FAFF) + chr(0xFE0F) + ']')
STRONG = ('`[код]`', '`[мат]`', '`[ист]`')
AUDIT_MAX_DAYS = 7
EXPECT = {  # скрипт: (подстрока, минимальное число вхождений в выводе)
    'verify_pgp.sh': ('GOODSIG', 24),
    'verify_h1.sh': ('GOODSIG', 5),
    'verify_all_sigs.py': ('верных ключом 7A35090F: 285', 1),
    'verify_step1.sh': ('http://i.imgur.com/m9sYK.jpg', 1),
}

errors, warns = [], []


def err(msg):
    errors.append(msg)


def warn(msg):
    warns.append(msg)


def sections(text):
    parts = re.split(r'(?m)^## (H\d+)\. ', text)
    out = []
    for i in range(1, len(parts), 2):
        body = parts[i + 1]
        body = re.split(r'(?m)^(?:# |---\s*$)', body)[0]
        out.append((parts[i], body))
    return out


def check_paths(hid, body):
    for chunk in re.findall(r'`([^`]+)`', body):
        cands = []
        if re.match(r'(repos|tools-local|sources)/', chunk):
            cands.append(chunk.split('|')[0].rstrip(']'))
        else:
            cands += re.findall(r'(?:repos|tools-local|sources)/[^\s`;,\]|]+', chunk)
        for c in cands:
            if '<' in c or '…' in c or '*' in c:
                continue
            m = re.match(r'^(.*?)(?::(\d+)(?:-(\d+))?)?$', c.strip())
            path, l1, l2 = m.group(1), m.group(2), m.group(3)
            full = os.path.join(ROOT, path)
            if not os.path.exists(full):
                err(f'{hid}: путь не существует: {path}')
                continue
            if l1 and os.path.isfile(full):
                n = sum(1 for _ in open(full, 'rb'))
                if int(l2 or l1) > n:
                    err(f'{hid}: {path} — строка {l2 or l1}, а в файле {n} строк')


def main():
    full = '--full' in sys.argv
    brief = '--brief' in sys.argv
    text = open(H, encoding='utf-8').read()
    secs = sections(text)
    nums = [int(h[1:]) for h, _ in secs]
    if nums != list(range(1, len(nums) + 1)):
        err(f'номера гипотез не подряд: {nums}')
    stat = {'[ОК]': 0, '[NO]': 0, '[?]': 0, 'разделено': 0}
    todo = []
    for hid, body in secs:
        m = re.search(r'\*\*Статус:\*\*([^\n]*)', body)
        if not m:
            err(f'{hid}: нет строки «**Статус:**»')
            continue
        line = m.group(1)
        if 'разделено' in line:
            stat['разделено'] += 1
            if not re.search(r'\|\s*`\[(ОК|NO|\?)\]`\s*\|', body):
                err(f'{hid}: «разделено», но нет таблицы частей со статусами')
            kinds = re.findall(r'\|\s*`\[(ОК|NO)\]`\s*\|', body)
            if kinds and not any(s in body for s in STRONG):
                err(f'{hid}: есть части [ОК]/[NO] без довода [код]/[мат]/[ист]')
            if '`[?]`' in body:
                todo.append(hid)
            continue
        st = next((s for s in ('[ОК]', '[NO]', '[?]') if f'`{s}`' in line), None)
        if not st:
            err(f'{hid}: в строке статуса нет [ОК], [NO], [?] или «разделено»')
            continue
        stat[st] += 1
        if st in ('[ОК]', '[NO]') and not any(s in body for s in STRONG):
            err(f'{hid}: {st} без довода [код], [мат] или [ист]')
        if st == '[?]':
            todo.append(hid)
            if '[LINK|' not in body:
                warn(f'{hid}: [?] без [LINK|…] — не записано, что сделать для проверки')
        check_paths(hid, body)
    for hid, body in secs:
        if 'разделено' in (re.search(r'\*\*Статус:\*\*([^\n]*)', body) or [None, ''])[1]:
            check_paths(hid, body)

    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ('repos', '.git', 'outguess-src', 'outguess')]
        for f in files:
            if f.endswith(('.md', '.sh', '.py')):
                p = os.path.join(dirpath, f)
                if EMOJI.search(open(p, encoding='utf-8', errors='replace').read()):
                    err(f'эмодзи в файле {os.path.relpath(p, ROOT)}')

    src_readme = open(os.path.join(ROOT, 'sources', 'README.md'), encoding='utf-8').read()
    for f in sorted(os.listdir(os.path.join(ROOT, 'sources'))):
        if f == 'README.md':
            continue
        if f not in src_readme:
            err(f'sources/{f} не описан в sources/README.md')
            continue
        h = hashlib.sha256(open(os.path.join(ROOT, 'sources', f), 'rb').read()).hexdigest()
        rec = re.search(re.escape(f) + r'[^\n]*?SHA-256 `([0-9a-f]+)', src_readme)
        if not rec:
            err(f'sources/{f}: в sources/README.md не записан SHA-256')
        elif not h.startswith(rec.group(1)):
            err(f'sources/{f}: SHA-256 {h[:16]}… не совпадает с записанным {rec.group(1)}')

    m = re.search(r'Аудит по смыслу: (\d{4}-\d{2}-\d{2})', text)
    if not m:
        warn('в HYPOTHESES.md нет строки «Аудит по смыслу: ГГГГ-ММ-ДД» — аудит по смыслу не проводился')
    else:
        age = (datetime.date.today() - datetime.date.fromisoformat(m.group(1))).days
        if age > AUDIT_MAX_DAYS:
            warn(f'аудит по смыслу был {age} дн. назад ({m.group(1)}) — пора запустить помощника hypothesis-auditor')

    if full:
        for script, (needle, need) in EXPECT.items():
            p = os.path.join(ROOT, 'tools-local', script)
            try:
                r = subprocess.run((['python3', '-I', p] if script.endswith('.py') else ['sh', p]), cwd=ROOT, capture_output=True, text=True, timeout=300)
            except subprocess.TimeoutExpired:
                err(f'{script}: не завершился за 300 с')
                continue
            got = r.stdout.count(needle)
            if r.returncode != 0:
                err(f'{script}: код выхода {r.returncode}: {r.stderr.strip()[:200]}')
            elif got < need:
                err(f'{script}: «{needle}» {got} раз, ожидалось не меньше {need}')

    # Потолки бюджета Quint: пределы в quint/budget.json нельзя поднять выше этих значений (раздел 2.3 CLAUDE.md).
    import json
    ceil = {'total_seconds': 600, 'claims_per_file': 400, 'links_total': 600, 'links_per_hyp': 8, 'chain_depth': 8,
            'qnt_lines': 200, 'run_steps': 20, 'run_samples': 5000, 'verify_steps': 10}
    bj = json.load(open(os.path.join(ROOT, 'quint', 'budget.json'), encoding='utf-8'))
    if bj['total_seconds'] > ceil['total_seconds']:
        err(f'quint/budget.json: total_seconds {bj["total_seconds"]} больше потолка {ceil["total_seconds"]}')
    for k, v in ceil.items():
        if k != 'total_seconds' and bj['hard'].get(k, 10 ** 9) > v:
            err(f'quint/budget.json: предел {k} = {bj["hard"].get(k)} больше потолка {v}')
    if bj['hard'].get('verify_modules') != ['lifecycle']:
        err(f'quint/budget.json: полный перебор разрешён только для lifecycle, а записано {bj["hard"].get("verify_modules")}')
    for name, st in bj['stages'].items():
        if st['timeout'] > 240:
            err(f'quint/budget.json: таймер этапа {name} = {st["timeout"]} с больше потолка 240 с')

    # Quint: поиск противоречий в моделях (quint/check.sh) под ограничителем времени quint/budget.py.
    # --full — всё, включая автоматы порядка работы; иначе — только проверки над данными (QUICK=1).
    qenv = dict(os.environ)
    if not full:
        qenv['QUICK'] = '1'
    try:
        r = subprocess.run(['sh', os.path.join(ROOT, 'quint', 'check.sh'), H], cwd=ROOT, env=qenv,
                           capture_output=True, text=True, timeout=660)
        qcode, qout = r.returncode, r.stdout
    except subprocess.TimeoutExpired:
        qcode, qout = 3, 'не завершился за 660 с'
    if qcode != 0:
        what = {1: 'найдены противоречия', 2: 'ошибка генератора или инструмента', 3: 'бюджет времени превышен'}.get(qcode, f'код {qcode}')
        bad = [l for l in qout.splitlines() if 'НАРУШЕНО' in l or 'ОШИБКА' in l or 'БЮДЖЕТ' in l or l.startswith('  - ')]
        err(f'Quint: {what}: ' + '; '.join(bad[:6]))
    quint_note = ' Quint: ' + ('все модели' if full else 'проверки над данными') + (' — противоречий нет' if qcode == 0 else ' — см. ошибки')

    print(f'Гипотез: {len(secs)} — [ОК] {stat["[ОК]"]}, [NO] {stat["[NO]"]}, [?] {stat["[?]"]}, разделено {stat["разделено"]}'
          + (' (скрипты проверки прогнаны)' if full else '') + '.' + quint_note)
    if todo and not brief:
        print('Ждут проверки (есть [?]): ' + ', '.join(todo))
    for e in errors:
        print('ОШИБКА: ' + e)
    for w in warns:
        print('ВНИМАНИЕ: ' + w)
    if not errors and not warns:
        print('Аудит: замечаний нет')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
