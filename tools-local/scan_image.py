"""Статическая проверка JPEG на признаки опасного содержимого — только чтение байтов, без декодирования.

Запуск: python3 -I tools-local/scan_image.py <файл.jpg> [...]

Что проверяет:
  1. структура: маркеры JPEG по порядку, длина каждого сегмента не выходит за файл, есть SOI в начале и EOI;
  2. размеры из SOF: ширина × высота и число компонент в разумных пределах (огромные значения роняют декодеры);
  3. метаданные: APPn (EXIF, XMP, ICC, Photoshop), COM — что есть и какого размера;
  4. данные после конца изображения (после EOI) — длина и печатаемость;
  5. сигнатуры других форматов внутри файла (архивы, программы, PDF, HTML/скрипты) — признак «полиглота».
"""
import re
import sys

SIGS = {
    b'PK\x03\x04': 'ZIP-архив', b'Rar!': 'RAR-архив', b"7z\xbc\xaf'\x1c": '7z-архив', b'\x1f\x8b\x08': 'gzip',
    b'%PDF': 'PDF', b'MZ\x90\x00': 'программа Windows (PE)', b'\x7fELF': 'программа Linux (ELF)',
    b'\xca\xfe\xba\xbe': 'Mach-O/Java', b'\xcf\xfa\xed\xfe': 'программа macOS (Mach-O)',
    b'<script': 'HTML <script>', b'<html': 'HTML', b'<?php': 'PHP', b'<svg': 'SVG', b'javascript:': 'javascript:-ссылка',
    b'#!/': 'скрипт с #!', b'eval(': 'eval(', b'powershell': 'PowerShell', b'\x89PNG': 'PNG', b'GIF8': 'GIF',
}
NAMES = {0xC0: 'SOF0', 0xC1: 'SOF1', 0xC2: 'SOF2', 0xC4: 'DHT', 0xDB: 'DQT', 0xDD: 'DRI', 0xDA: 'SOS', 0xFE: 'COM',
         0xD8: 'SOI', 0xD9: 'EOI'}


def scan(path):
    b = open(path, 'rb').read()
    problems, notes = [], []
    print(f'== {path}\n   размер файла: {len(b)} байт')
    if b[:2] != b'\xff\xd8':
        problems.append('нет SOI (FFD8) в начале — это не JPEG')
        return problems
    i, segs, eoi = 2, [], None
    while i < len(b):
        if b[i] != 0xFF:
            problems.append(f'на смещении {i} ожидался маркер FF, найден {b[i]:02X}')
            break
        m = b[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m == 0xD9:
            eoi = i
            break
        if 0xD0 <= m <= 0xD7 or m == 0x01:
            i += 2
            continue
        if i + 4 > len(b):
            problems.append(f'сегмент {m:02X} обрезан на смещении {i}')
            break
        ln = int.from_bytes(b[i + 2:i + 4], 'big')
        if ln < 2 or i + 2 + ln > len(b):
            problems.append(f'сегмент {m:02X} на смещении {i}: длина {ln} выходит за файл')
            break
        body = b[i + 4:i + 2 + ln]
        name = NAMES.get(m, f'APP{m - 0xE0}' if 0xE0 <= m <= 0xEF else f'FF{m:02X}')
        segs.append((i, name, ln))
        if m in (0xC0, 0xC1, 0xC2):
            prec, h, w, nc = body[0], int.from_bytes(body[1:3], 'big'), int.from_bytes(body[3:5], 'big'), body[5]
            notes.append(f'SOF: {w} × {h}, компонент {nc}, точность {prec} бит')
            if not (0 < w <= 20000 and 0 < h <= 20000) or nc not in (1, 3, 4) or prec not in (8, 12):
                problems.append(f'SOF: подозрительные параметры {w}×{h}, компонент {nc}, точность {prec}')
        if 0xE0 <= m <= 0xEF:
            tag = body[:12].split(b'\x00')[0][:20]
            notes.append(f'{name}: «{tag.decode("latin1")}», {ln} байт')
        if m == 0xFE:
            notes.append(f'COM (комментарий), {ln} байт: {body[:120]!r}')
        if m == 0xDA:  # данные скана идут до следующего маркера, кроме FF00 и RSTn
            j = i + 2 + ln
            while j < len(b) - 1 and not (b[j] == 0xFF and b[j + 1] not in (0x00,) and not (0xD0 <= b[j + 1] <= 0xD7)):
                j += 1
            i = j
            continue
        i += 2 + ln
    print('   сегменты: ' + ', '.join(f'{n}({l})' for _, n, l in segs))
    for n in notes:
        print('   ' + n)
    if eoi is None:
        problems.append('нет EOI (FFD9) — изображение не закрыто')
    else:
        tail = b[eoi + 2:]
        if tail:
            pr = sum(32 <= c < 127 or c in (9, 10, 13) for c in tail)
            print(f'   после конца изображения (EOI на {eoi}): {len(tail)} байт, печатаемых {pr}: {tail[:200]!r}')
        else:
            print('   после конца изображения: ничего')
    low = b.lower()
    for sig, what in SIGS.items():
        for mm in re.finditer(re.escape(sig.lower()), low):
            problems.append(f'сигнатура «{what}» на смещении {mm.start()}')
    print('   проблем: ' + (str(len(problems)) if problems else '0'))
    for p in problems:
        print('     - ' + p)
    return problems


if __name__ == '__main__':
    bad = sum(bool(scan(p)) for p in sys.argv[1:])
    sys.exit(1 if bad else 0)
