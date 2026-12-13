#!/bin/sh
# H1/H2: извлечь OutGuess-сообщения из картинок 2012 и проверить PGP-подписи ключом 7A35090F.
# Запуск: sh tools-local/verify_h1.sh   (из корня репы)
# Безопасность: картинки копируются во временную папку, outguess под ulimit, gpg в отдельном GNUPGHOME.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OG="$ROOT/tools-local/outguess/bin/outguess"
SRC="$ROOT/repos/krisyotam_cicada3301/puzzles/2012"
KEY="$ROOT/repos/krisyotam_cicada3301/pgp/key/cicada-3301-public-key.asc"
FPR=6D854CD7933322A601C3286D181F01E57A35090F

if [ ! -x "$OG" ]; then
  echo "Нет $OG. Собрать: git clone --depth 1 --branch 0.4 https://github.com/resurrecting-open-source-projects/outguess.git tools-local/outguess-src"
  echo "  cd tools-local/outguess-src && ./autogen.sh && ./configure --with-generic-jconfig --prefix=\$PWD/../outguess && make && make install"
  exit 1
fi

W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
mkdir -m 700 "$W/gnupg"; export GNUPGHOME="$W/gnupg" LC_ALL=C TZ=UTC
gpg --batch -q --import "$KEY" 2>/dev/null
gpg --batch --with-colons --fingerprint | grep -q "fpr:::::::::$FPR:" || { echo "ключ в архиве не совпадает с $FPR"; exit 1; }

printf '%-28s %-6s %-10s %s\n' "картинка" "байт" "архив" "подпись"
for f in cicada-original-4chan.jpg 1CcV1.jpg 8D7hN.jpg KXLOP.jpg NHYLD.jpg vjuNp.jpg; do
  cp "$SRC/images/$f" "$W/$f"
  ( ulimit -t 30; "$OG" -r "$W/$f" "$W/$f.out" >/dev/null 2>&1 ) || true
  ref="$SRC/assets/$f.out"; [ "$f" = cicada-original-4chan.jpg ] && ref="$SRC/assets/cicada.jpg.out"
  same=$(cmp -s "$W/$f.out" "$ref" && echo SAME || echo DIFF)
  sig=$(gpg --batch --status-fd 1 --verify "$W/$f.out" 2>/dev/null | grep -oE 'GOODSIG [0-9A-F]+|BADSIG' | head -1 || true)
  printf '%-28s %-6s %-10s %s\n' "$f" "$(wc -c < "$W/$f.out" | tr -d ' ')" "$same" "${sig:-нет подписи}"
done
