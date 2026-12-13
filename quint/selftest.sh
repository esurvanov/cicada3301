#!/bin/sh
# Самопроверка: check.sh проходит на исправных копиях и падает на каждой испорченной именно той
# проверкой, имя которой стоит в имени файла fixtures/bad_<проверка>.md. Плюс детерминизм gen.py.
# Запуск: sh selftest.sh      Код выхода 0 -- всё как ожидалось. Идёт с пониженным приоритетом (nice).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
FX="$HERE/fixtures"
fail=0; n=0
# Вся самопроверка делит один бюджет времени ограничителя (budget.json, total_seconds).
QUINT_BUDGET_START=$(date +%s); export QUINT_BUDGET_START
TMP="$HERE/.selftest.$$"; mkdir "$TMP" || exit 2
trap 'rm -rf "$TMP"' EXIT INT TERM

python3 -I "$HERE/gen.py" "$FX/HYPOTHESES.marked.md" "$TMP/a.qnt" > /dev/null &&
python3 -I "$HERE/gen.py" "$FX/HYPOTHESES.marked.md" "$TMP/b.qnt" > /dev/null &&
if cmp -s "$TMP/a.qnt" "$TMP/b.qnt"; then echo "gen.py детерминирован — ОК"
else echo "gen.py детерминирован — НАРУШЕНО"; fail=$((fail + 1)); fi

for good in HYPOTHESES.copy.md HYPOTHESES.marked.md; do
  n=$((n + 1))
  nice -n 10 sh "$HERE/check.sh" "$FX/$good" > "$TMP/out" 2>&1; code=$?
  if [ $code -eq 0 ]; then echo "$good: проходит (код 0) — ОК"
  else echo "$good: код $code, ожидался 0 — НАРУШЕНО"; grep -E 'НАРУШЕНО|ОШИБКА|    ' "$TMP/out" | head -10; fail=$((fail + 1)); fi
done

for f in "$FX"/bad_*.md; do
  n=$((n + 1))
  name=$(basename "$f" .md); want=${name#bad_}; want=${want%_part}
  QUICK=1 nice -n 10 sh "$HERE/check.sh" "$f" > "$TMP/out" 2>&1; code=$?
  if [ "$want" = generator ]; then pat='^генератор — ОШИБКА'; else pat="^$want — НАРУШЕНО"; fi
  also=$(grep -E ' — (НАРУШЕНО|ОШИБКА)$' "$TMP/out" | sed 's/ — .*//' | grep -vx "$want" | tr '\n' ' ')
  where=$(grep -A3 -E "$pat" "$TMP/out" | grep '^    ' | head -2 | sed 's/^ *//; s/:.*//' | tr '\n' ' ')
  if [ $code -ne 0 ] && grep -qE "$pat" "$TMP/out"; then
    echo "$name: падает (код $code) проверкой $want [$where] — ОК${also:+; ещё сработали: $also}"
  else
    echo "$name: код $code, проверка $want не сработала — НАРУШЕНО"; fail=$((fail + 1))
  fi
done
echo "Самопроверка: копий $n, не как ожидалось $fail"
[ $fail -eq 0 ]
