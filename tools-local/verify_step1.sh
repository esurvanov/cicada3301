#!/bin/sh
# Первый шаг головоломки Cicada 3301 (2012): картинка 1CcV1.jpg с текстом «Hello. We are looking for highly
# intelligent individuals…». Проверяет: размер картинки, текст, дописанный после конца JPEG, его расшифровку
# сдвигом символов на 4 (шифр Цезаря), что OutGuess извлекает из этой картинки, и что картинка-утка m9sYK.jpg
# OutGuess-сообщения не содержит.
# Запуск: sh tools-local/verify_step1.sh   (из корня репы). Картинки копируются во временную папку.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OG="$ROOT/tools-local/outguess/bin/outguess"
IMG="$ROOT/repos/krisyotam_cicada3301/puzzles/2012/images"
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
cp "$IMG/1CcV1.jpg" "$IMG/m9sYK.jpg" "$W/"

echo "1. Картинка 1CcV1.jpg, SHA-256: $(shasum -a 256 "$W/1CcV1.jpg" | cut -c1-16)…"
sips -g pixelWidth -g pixelHeight "$W/1CcV1.jpg" | tail -2 | tr -s ' ' | tr '\n' ' '; echo

echo "2. Текст после конца изображения (после маркера JPEG FFD9) и расшифровка сдвигом на 4:"
python3 -I - "$W/1CcV1.jpg" <<'EOF'
import sys
b = open(sys.argv[1], 'rb').read()
tail = b[b.rfind(b'\xff\xd9') + 2:].strip(b'\x00\r\n ').decode('ascii')
print('   текст:     ', tail)
enc = tail.split('"')[1]
print('   шифр:      ', enc)
print('   сдвиг -4:  ', ''.join(chr(ord(c) - 4) for c in enc))
EOF

echo "3. OutGuess из 1CcV1.jpg (первые 2 строки):"
( ulimit -t 30; "$OG" -r "$W/1CcV1.jpg" "$W/a.out" >/dev/null 2>&1 ) || true
head -2 "$W/a.out" | sed 's/^/   /'
echo "   подписано PGP: $(grep -c 'BEGIN PGP SIGNED' "$W/a.out" || true)"

echo "4. OutGuess из картинки-утки m9sYK.jpg:"
( ulimit -t 30; "$OG" -r "$W/m9sYK.jpg" "$W/b.out" >/dev/null 2>&1 ) || true
LC_ALL=C python3 -I - "$W/b.out" <<'EOF'
import sys
b = open(sys.argv[1], 'rb').read() if __import__('os').path.exists(sys.argv[1]) else b''
p = sum(32 <= c < 127 or c in (9, 10, 13) for c in b)
print(f'   {len(b)} байт, читаемых символов {p} — ' + ('похоже на текст' if b and p / len(b) > 0.9 else 'не текст (сообщения нет)'))
EOF
