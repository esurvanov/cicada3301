"""Ограничитель Quint: оценка стоимости до запуска и физическое прерывание по времени и памяти.

Все вызовы quint в этой папке идут только через этот файл. Пределы — в budget.json рядом.

  python3 -I budget.py plan <HYPOTHESES.md>      оценка до запуска; код 3 — запуск запрещён
  python3 -I budget.py run <этап> -- quint ...   запуск одного вызова под таймером; код 3 — бюджет превышен
  python3 -I budget.py lint                       в check.sh и selftest.sh нет вызовов quint в обход ограничителя

Три слоя защиты от комбинаторного взрыва и долгой работы:
  1. Оценка заранее (plan): по числу гипотез, утверждений (гипотеза целиком или её часть), связей между
     гипотезами и глубине цепочек опоры считается прогноз времени каждого этапа; прогноз суммы больше
     total_seconds или превышение жёсткого предела — запуск не начинается.
  2. Жёсткие пределы параметров (run): quint verify разрешён только для модулей из verify_modules и не глубже
     verify_steps; quint run обязан иметь --max-steps и --max-samples в пределах; иначе вызов отклоняется.
  3. Физическое прерывание (run): каждый вызов — отдельная группа процессов с таймером этапа и общим сроком
     total_seconds от начала проверки; по истечении группа убивается (SIGTERM, через 3 с SIGKILL), сервер
     Apalache на своём порту — тоже; память ограничена (куча Node и JVM). Прерывание — это код 3, не «прошло».
"""
import json
import os
import re
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'budget.json'), encoding='utf-8'))
HARD = CFG['hard']
TOTAL = CFG['total_seconds']


def measure(path):
    """Размеры входа: гипотезы, утверждения, связи, глубина цепочек опоры (по строкам «**Связи:**»)."""
    text = open(path, encoding='utf-8').read()
    parts = re.split(r'(?m)^## H(\d+)\. ', text)
    hyps, claims, edges = 0, 0, {}
    for i in range(1, len(parts), 2):
        hid, body = int(parts[i]), re.split(r'(?m)^(?:# |---\s*$)', parts[i + 1])[0]
        hyps += 1
        st = re.search(r'\*\*Статус:\*\*([^\n]*)', body)
        split = bool(st and 'разделено' in st.group(1))
        n_parts = len(re.findall(r'(?m)^\|[^|\n]*\|\s*`\[(?:ОК|NO|\?)\]`', body)) if split else 0
        claims += max(1, n_parts)
        links = re.search(r'\*\*Связи:\*\*([^\n]*)', body)
        edges[hid] = sorted({int(x) for x in re.findall(r'H(\d+)', links.group(1))} - {hid}) if links else []
    n_edges = sum(len(v) for v in edges.values())
    max_out = max((len(v) for v in edges.values()), default=0)

    # Глубина цепочек опоры — только по части без кругов: круговую опору называет сама проверка Quint
    # (правило d_cycle), ограничитель не должен отклонять запуск раньше неё. Топологическая разборка:
    # стоимость линейна по числу гипотез и связей, сама оценка взорваться не может.
    chain = 0
    if hyps <= HARD['claims_per_file'] and n_edges <= HARD['links_total']:
        outs = {h: [x for x in v if x in edges] for h, v in edges.items()}
        left = {h: len(v) for h, v in outs.items()}          # сколько опор ещё не разобрано
        back = {h: [] for h in outs}
        for h, v in outs.items():
            for x in v:
                back[x].append(h)
        level = {h: 1 for h in outs}
        queue = [h for h, n in left.items() if n == 0]
        done = 0
        while queue:
            x = queue.pop()
            done += 1
            for h in back[x]:
                level[h] = max(level[h], level[x] + 1)
                left[h] -= 1
                if left[h] == 0:
                    queue.append(h)
        chain = max((level[h] for h, n in left.items() if n == 0), default=0)  # гипотезы в кругах не в счёт
    return {'hyps': hyps, 'claims': claims, 'links': n_edges, 'links_per_hyp': max_out, 'chain_depth': chain}


def predict(m):
    """Прогноз секунд по этапам: эталонный замер x закон роста. Законы нарочно с запасом (квадрат)."""
    ref = CFG['ref']
    k = max(1.0, m['claims'] / ref['claims'])
    out = {}
    for name, st in CFG['stages'].items():
        t = st['ref_seconds']
        if st['scale'] == 'claims2':          # проверка типов и правила над данными: с запасом квадратично
            t *= k * k
        elif st['scale'] == 'claims2_links':  # правила со связями: ещё и от числа связей
            t *= k * k * (1 + m['links'] / max(1, ref['claims']))
        out[name] = t                          # 'const' — не зависит от данных (автомат)
    return out


def plan(path):
    m = measure(path)
    bad = []
    for key, lim in (('claims', 'claims_per_file'), ('links', 'links_total'),
                     ('links_per_hyp', 'links_per_hyp'), ('chain_depth', 'chain_depth')):
        if m[key] > HARD[lim]:
            bad.append(f'{key} = {m[key]} больше предела {HARD[lim]}')
    for f in sorted(os.listdir(HERE)):
        if f.endswith('.qnt') and f != 'data.qnt':
            n = sum(1 for _ in open(os.path.join(HERE, f), encoding='utf-8'))
            if n > HARD['qnt_lines']:
                bad.append(f'{f}: {n} строк больше предела {HARD["qnt_lines"]} — разделить модуль')
    pred = predict(m)
    total = sum(pred.values())
    for name, t in pred.items():
        if t > CFG['stages'][name]['timeout']:
            bad.append(f'этап {name}: прогноз {t:.0f} с больше его таймера {CFG["stages"][name]["timeout"]} с')
    if total > TOTAL:
        bad.append(f'прогноз суммы {total:.0f} с больше бюджета {TOTAL} с')
    print(f'бюджет Quint: гипотез {m["hyps"]}, утверждений {m["claims"]}, связей {m["links"]}, '
          f'глубина цепочки {m["chain_depth"]}; прогноз {total:.0f} с из {TOTAL} с')
    if bad:
        print('БЮДЖЕТ ПРЕВЫШЕН ДО ЗАПУСКА — Quint не запускается:')
        for b in bad:
            print('  - ' + b)
        print('  что делать: разделить файл гипотез или модуль на темы, убрать лишние связи, уменьшить глубину автомата')
        return 3
    return 0


def arg_int(args, flag):
    for i, a in enumerate(args):
        if a.startswith(flag + '='):
            return int(a.split('=', 1)[1])
        if a == flag and i + 1 < len(args):
            return int(args[i + 1])
    return None


def guard_params(cmd):
    """Слой 2: жёсткие пределы параметров вызова quint. Возвращает текст отказа или None."""
    if not cmd or os.path.basename(cmd[0]) != 'quint' or len(cmd) < 2:
        return 'через ограничитель запускается только quint'
    sub = cmd[1]
    files = [a for a in cmd[2:] if a.endswith('.qnt')]
    mod = os.path.basename(files[0])[:-4] if files else ''
    if sub == 'verify':
        if mod not in HARD['verify_modules']:
            return f'quint verify запрещён для модуля «{mod}»: полный перебор только для {HARD["verify_modules"]}'
        steps = arg_int(cmd, '--max-steps')
        if steps is None or steps > HARD['verify_steps']:
            return f'quint verify: --max-steps обязателен и не больше {HARD["verify_steps"]} (задано {steps})'
    elif sub == 'run':
        steps, samples = arg_int(cmd, '--max-steps'), arg_int(cmd, '--max-samples')
        if steps is None or samples is None:
            return 'quint run: --max-steps и --max-samples обязательны (значения по умолчанию слишком велики)'
        if steps > HARD['run_steps'] or samples > HARD['run_samples']:
            return f'quint run: шагов {steps} (предел {HARD["run_steps"]}), трасс {samples} (предел {HARD["run_samples"]})'
    elif sub not in ('typecheck', 'test', 'parse'):
        return f'команда quint {sub} не разрешена ограничителем'
    return None


def port_pids(port):
    r = subprocess.run(['lsof', '-ti', f'tcp:{port}', '-sTCP:LISTEN'], capture_output=True, text=True)
    return {int(x) for x in r.stdout.split()}


def run(stage, cmd):
    if stage not in CFG['stages']:
        print(f'БЮДЖЕТ: неизвестный этап «{stage}» — добавить в budget.json с таймером', file=sys.stderr)
        return 3
    refuse = guard_params(cmd)
    if refuse:
        print('БЮДЖЕТ: вызов отклонён — ' + refuse, file=sys.stderr)
        return 3
    start0 = float(os.environ.get('QUINT_BUDGET_START', time.time()))
    left = start0 + TOTAL - time.time()
    limit = min(CFG['stages'][stage]['timeout'], left)
    if limit <= 0:
        print(f'БЮДЖЕТ: общий срок {TOTAL} с исчерпан до этапа {stage}', file=sys.stderr)
        return 3
    env = dict(os.environ)
    env['NODE_OPTIONS'] = f'--max-old-space-size={CFG["memory_mb"]["node"]}'
    env['JVM_ARGS'] = f'-Xmx{CFG["memory_mb"]["jvm"]}m'
    port = CFG['apalache_port']
    before = set()
    if cmd[1] == 'verify':
        cmd = cmd + [f'--server-endpoint=localhost:{port}']
        before = port_pids(port)
    t0 = time.time()
    p = subprocess.Popen(['nice', '-n', '10'] + cmd, env=env, start_new_session=True)
    try:
        code = p.wait(timeout=limit)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
        for sig, pause in ((signal.SIGTERM, 3), (signal.SIGKILL, 2)):
            try:
                os.killpg(p.pid, sig)
            except ProcessLookupError:
                break
            try:
                p.wait(timeout=pause)
                break
            except subprocess.TimeoutExpired:
                continue
        code = 3
    if cmd[1] == 'verify':  # сервер Apalache, поднятый этим вызовом на нашем порту, — остановить
        for pid in port_pids(port) - before:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    dt = time.time() - t0
    log = os.environ.get('QUINT_BUDGET_LOG')
    if log:
        with open(log, 'a', encoding='utf-8') as f:
            f.write(f'{stage}\t{dt:.1f}\t{"TIMEOUT" if timed_out else code}\n')
    if timed_out:
        print(f'БЮДЖЕТ: этап {stage} прерван через {dt:.0f} с (таймер этапа {CFG["stages"][stage]["timeout"]} с, '
              f'общий срок {TOTAL} с) — это отказ, а не успех', file=sys.stderr)
    return code


def lint():
    bad = []
    for f in ('check.sh', 'selftest.sh'):
        for i, line in enumerate(open(os.path.join(HERE, f), encoding='utf-8'), 1):
            s = line.split('#', 1)[0]
            if re.search(r'(^|[\s;(|&])quint\s', s) and 'budget.py' not in s and '$Q ' not in s:
                bad.append(f'{f}:{i}: вызов quint в обход ограничителя')
    for b in bad:
        print('БЮДЖЕТ: ' + b)
    return 3 if bad else 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['plan'] and len(a) == 2:
        sys.exit(plan(a[1]))
    if a[:1] == ['run'] and '--' in a and a.index('--') == 2:
        sys.exit(run(a[1], a[3:]))
    if a == ['lint']:
        sys.exit(lint())
    print(__doc__)
    sys.exit(2)
