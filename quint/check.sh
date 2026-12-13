#!/bin/sh
# Одна команда проверки: sh check.sh <путь к HYPOTHESES.md>
# 1) генератор -> data.qnt (во временной папке .work.<pid> внутри этой папки, удаляется в конце);
# 2) quint typecheck всех модулей одним вызовом (allmodules.qnt импортирует каждый); 3) quint test (rules, lifecycle);
# 4) quint run lifecycle (случайные трассы) и quint verify lifecycle (все трассы до 8 шагов, Apalache);
# 5) quint run checks / images / pgp / wiki -- одно состояние, без перебора; итоги печатает report.py.
# QUICK=1 -- пропустить test/run/verify lifecycle (они не зависят от данных); так selftest.sh гоняет
#   испорченные копии. Пропуск печатается строкой.
# Код выхода: 0 -- всё ОК; 1 -- есть нарушения; 2 -- ошибка генератора или инструмента; 3 -- бюджет превышен
#   (до запуска по оценке budget.py plan либо во время -- вызов прерван таймером). Пределы: budget.json.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
if [ $# -ne 1 ] || [ ! -f "$1" ]; then
  echo "использование: sh check.sh <путь к HYPOTHESES.md>" >&2
  exit 2
fi
SRC=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
WORK="$HERE/.work.$$"
rm -rf "$WORK"; mkdir "$WORK" || exit 2
trap 'rm -rf "$WORK"' EXIT INT TERM
MODULES="rules data checks images pgp wiki lifecycle"
for m in $MODULES allmodules; do [ "$m" = data ] || cp "$HERE/$m.qnt" "$WORK/" || exit 2; done
cd "$WORK" || exit 2

# Ограничитель: оценка до запуска, жёсткие пределы, таймеры. Все вызовы quint -- только через $Q.
: "${QUINT_BUDGET_START:=$(date +%s)}"; export QUINT_BUDGET_START
export QUINT_BUDGET_LOG="${QUINT_BUDGET_LOG:-$HERE/.timing.log}"
Q="python3 -I $HERE/budget.py run"
python3 -I "$HERE/budget.py" lint || exit 3
python3 -I "$HERE/budget.py" plan "$SRC" || exit 3

viol=0; err=0
line() { printf '%s — %s\n' "$1" "$2"; }

if python3 -I "$HERE/gen.py" "$SRC" "$WORK/data.qnt" > gen.out 2>&1; then
  line "генератор" "ОК ($(sed 's/^gen.py: //' gen.out))"
else
  line "генератор" "ОШИБКА"; sed 's/^/    /' gen.out; exit 2
fi

if $Q typecheck -- quint typecheck allmodules.qnt > tc.out 2>&1; then line "typecheck всех модулей ($MODULES)" "ОК"
else line "typecheck всех модулей ($MODULES)" "ОШИБКА"; sed 's/^/    /' tc.out | head -20; err=$((err + 1)); fi
[ $err -eq 0 ] || { echo "Итог: модули не проходят typecheck"; exit 2; }

LIFE=lifecycle; [ "${QUICK:-0}" = 1 ] && LIFE=
for m in rules $LIFE; do
  if $Q test_$m -- quint test "$m.qnt" --match='Test$' > t.out 2>&1; then line "test $m" "ОК ($(grep -c ' ok ' t.out) тестов)"
  else line "test $m" "НАРУШЕНО"; grep -E 'failed|Error|error' t.out | head -10 | sed 's/^/    /'; viol=$((viol + 1)); fi
done

if [ "${QUICK:-0}" = 1 ]; then
  line "test/run/verify lifecycle" "пропущено (QUICK=1)"
else
if $Q run_lifecycle -- quint run lifecycle.qnt --max-steps=12 --max-samples=3000 --seed=7 --invariant=invariants --verbosity=1 > r.out 2>&1; then
  line "run lifecycle (3000 трасс по 12 шагов)" "ОК"
elif grep -q 'violation' r.out; then
  line "run lifecycle" "НАРУШЕНО"; grep -E 'violation|State' r.out | head -10 | sed 's/^/    /'; viol=$((viol + 1))
else line "run lifecycle" "ОШИБКА"; tail -5 r.out | sed 's/^/    /'; err=$((err + 1)); fi

if $Q verify_lifecycle -- quint verify lifecycle.qnt --max-steps=8 --invariant=invariants > v.out 2>&1; then
  line "verify lifecycle (все трассы до 8 шагов)" "ОК"
elif grep -q 'violation' v.out; then
  line "verify lifecycle" "НАРУШЕНО"; grep -E 'violation|State' v.out | head -10 | sed 's/^/    /'; viol=$((viol + 1))
else line "verify lifecycle" "ОШИБКА"; tail -5 v.out | sed 's/^/    /'; err=$((err + 1)); fi
fi

for m in checks images pgp wiki; do
  echo "[$m]"
  $Q run_$m -- quint run "$m.qnt" --max-steps=0 --max-samples=1 --seed=1 --invariant=allClean \
    --out-itf="$m.itf.json" --verbosity=0 > run.out 2>&1
  q=$?
  python3 -I "$HERE/report.py" "$m.itf.json" "$q"
  case $? in 0) ;; 1) viol=$((viol + 1)) ;; *) err=$((err + 1)); sed 's/^/    /' run.out | head -10 ;; esac
done

echo "Итог: модулей с нарушениями $viol, ошибок инструмента $err"
[ $err -eq 0 ] || exit 2
[ $viol -eq 0 ] || exit 1
exit 0
