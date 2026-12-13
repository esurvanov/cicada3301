#!/bin/sh
# Проверка всех подписанных сообщений архива ключом 7A35090F. Время — UTC (это часы подписавшего, не время публикации).
# Запуск: sh tools-local/verify_pgp.sh   (из корня репы). gpg — в отдельном временном GNUPGHOME.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
K="$ROOT/repos/krisyotam_cicada3301"
C="$ROOT/repos/cicada-solvers_The-Complete-Cicada3301-Archive/2013/additional docs/signed messages"
FPR=6D854CD7933322A601C3286D181F01E57A35090F
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
mkdir -m 700 "$W/g"; export GNUPGHOME="$W/g" LC_ALL=C TZ=UTC
gpg --batch -q --import "$K/pgp/key/cicada-3301-public-key.asc" 2>/dev/null
gpg --batch --with-colons --fingerprint | grep -q "fpr:::::::::$FPR:" || { echo "ключ не совпадает с $FPR"; exit 1; }
check() {
  tr -d '\r' < "$1" > "$W/m.asc"
  s=$(gpg --batch --status-fd 1 --verify "$W/m.asc" 2>/dev/null | grep -oE 'GOODSIG|BADSIG' | head -1 || true)
  t=$(gpg --batch --verify "$W/m.asc" 2>&1 | grep -oE 'made .*' | head -1 | sed 's/made //' || true)
  v=$(grep -m1 '^Version' "$W/m.asc" | cut -c10- || true)
  printf '%-52s %-8s %-28s %s\n' "$2" "${s:-—}" "$t" "$v"
}
for f in "$K"/pgp/messages/*; do check "$f" "pgp/messages/$(basename "$f")"; done
for f in "$C"/*.txt; do check "$f" "cicada-solvers 2013/$(basename "$f" | cut -c1-38)"; done
