"""Все подписанные PGP-блоки во всех текстовых файлах обоих архивов: проверка ключом Cicada 7A35090F.

Запуск (из корня репы): python3 -I tools-local/verify_all_sigs.py [--list]
gpg работает в отдельном временном GNUPGHOME, ключ из архива сверяется по отпечатку. Время подписи — UTC,
это часы подписавшего, а не дата публикации.

Вывод: сводка (блоков, файлов, верных, неверных, чужой ключ, обрывков), моменты верных подписей по годам;
с --list — каждая строка «статус | время UTC | ключ | файл».
"""
import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPOS = os.path.join(ROOT, 'repos')
KEY = os.path.join(REPOS, 'krisyotam_cicada3301', 'pgp', 'key', 'cicada-3301-public-key.asc')
FPR = '6D854CD7933322A601C3286D181F01E57A35090F'
BLOCK = re.compile(rb'-----BEGIN PGP SIGNED MESSAGE-----.*?-----END PGP SIGNATURE-----', re.S)
SKIP_DIRS = {'.git'}
MAX = 5_000_000


def main():
    listing = '--list' in sys.argv
    tmp = tempfile.mkdtemp()
    env = dict(os.environ, GNUPGHOME=os.path.join(tmp, 'g'), LC_ALL='C', TZ='UTC')
    os.mkdir(env['GNUPGHOME'], 0o700)
    try:
        subprocess.run(['gpg', '--batch', '-q', '--import', KEY], env=env, capture_output=True)
        fp = subprocess.run(['gpg', '--batch', '--with-colons', '--fingerprint'], env=env, capture_output=True, text=True).stdout
        if f'fpr:::::::::{FPR}:' not in fp:
            print('ключ из архива не совпадает с отпечатком ' + FPR)
            return 1
        rows, files = [], set()
        for dp, dirs, fs in os.walk(REPOS):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in fs:
                p = os.path.join(dp, f)
                try:
                    if os.path.getsize(p) > MAX:
                        continue
                    b = open(p, 'rb').read()
                except OSError:
                    continue
                if b'BEGIN PGP SIGNED MESSAGE' not in b:
                    continue
                for m in BLOCK.finditer(b.replace(b'\r\n', b'\n')):
                    files.add(p)
                    mp = os.path.join(tmp, 'm.asc')
                    open(mp, 'wb').write(m.group(0) + b'\n')
                    r = subprocess.run(['gpg', '--batch', '--status-fd', '1', '--verify', mp], env=env,
                                       capture_output=True, timeout=30)
                    out = r.stdout.decode('latin1')
                    st = ('GOODSIG' if 'GOODSIG' in out else 'BADSIG' if 'BADSIG' in out
                          else 'NO_PUBKEY' if 'NO_PUBKEY' in out else 'BROKEN')
                    kid = (re.search(r'(?:GOODSIG|BADSIG|NO_PUBKEY|ERRSIG) ([0-9A-F]+)', out) or [None, '-'])[1]
                    ts = re.search(r'VALIDSIG \S+ \S+ (\d+)', out)
                    if not ts:
                        ts = re.search(r'ERRSIG \S+ \S+ \S+ \S+ (\d+)', out)
                    t = int(ts.group(1)) if ts else None
                    rows.append((st, t, kid, os.path.relpath(p, ROOT)))
        import datetime as d
        fmt = lambda t: d.datetime.fromtimestamp(t, d.timezone.utc).strftime('%Y-%m-%d %H:%M:%S') if t else '-'
        c = collections.Counter(r[0] for r in rows)
        good_moments = sorted({r[1] for r in rows if r[0] == 'GOODSIG' and r[1]})
        print(f'блоков: {len(rows)} в {len(files)} файлах; верных ключом 7A35090F: {c["GOODSIG"]}; '
              f'неверных: {c["BADSIG"]}; ключа нет: {c["NO_PUBKEY"]}; обрывков: {c["BROKEN"]}')
        print(f'различных моментов верной подписи: {len(good_moments)}')
        per = collections.Counter(fmt(t)[:4] for t in good_moments)
        print('по годам: ' + ', '.join(f'{y} — {n}' for y, n in sorted(per.items())))
        for st in ('BADSIG', 'NO_PUBKEY'):
            for r in sorted(x for x in rows if x[0] == st):
                print(f'{st} | {fmt(r[1])} | {r[2]} | {r[3]}')
        if listing:
            for r in sorted(rows, key=lambda x: (x[1] or 0, x[3])):
                print(f'{r[0]} | {fmt(r[1])} | {r[2]} | {r[3]}')
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
