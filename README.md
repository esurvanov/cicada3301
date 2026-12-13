# 🦗 Cicada 3301 — проверка фактов

Что о Cicada 3301 можно **проверить самому**, а что пока только пересказ.

```
📦 архивы сообщества  →  🔧 свои проверки (код)  →  🧩 гипотезы: ✅ ОК · ❌ NO · ❓ ?
```

## ✅ Проверено кодом

| Что | Итог | Как повторить |
|---|---|---|
| 🖼 Картинки 2012 года прячут сообщения, которые читает OutGuess | 4 подписанных + 1 без подписи | `sh tools-local/verify_h1.sh` |
| 🔑 Подписи Cicada (ключ `7A35090F`) в архивах, 2012–2017 | 24 из 26 верны; 2 — испорченные копии | `sh tools-local/verify_pgp.sh` |
| ❌ Хвост «3372 shvedogonmoi…» в сообщении 2017 года из Википедии | нет в подписанном тексте | `sh tools-local/verify_pgp.sh` |

Все гипотезы со статусами и доводами — [`HYPOTHESES.md`](HYPOTHESES.md).

## 📁 Что где

| Папка / файл | Что внутри |
|---|---|
| 🧩 [`HYPOTHESES.md`](HYPOTHESES.md) | гипотезы H1…: статус, доводы, где доказательство |
| 📄 [`sources/`](sources/) | снимки внешних страниц (Википедия) с версией и датой |
| 🔧 [`tools-local/`](tools-local/) | скрипты проверки |
| 📦 `repos/` | два архива сообщества — ссылки на чужие репозитории, не копии |
| 🛡 [`CLAUDE.md`](CLAUDE.md) | правила безопасности и меток для ИИ-помощника |

## 🏷 Метки

| Статус | | Довод | Даёт ✅? |
|---|---|---|---|
| `[ОК]` | подтверждено | `[код]` повторяется командой | да |
| `[NO]` | опровергнуто | `[мат]` вычисление | да |
| `[?]` | под вопросом | `[ист]` независимый источник: официальный, научный | да |
| `[LINK\|…]` | где доказательство | `[вики]` `[архив]` `[гум]` пересказ, толкование | нет |

## ⬇️ Скачать

```sh
git clone --recurse-submodules --shallow-submodules git@github.com:esurvanov/cicada3301.git
```

Архивы — ~3 ГБ. Без них: обычный `git clone`, затем по одному
`git submodule update --init --depth 1 repos/<имя>`.

## 🔧 Собрать OutGuess (для `verify_h1.sh`)

```sh
git clone --depth 1 --branch 0.4 https://github.com/resurrecting-open-source-projects/outguess.git tools-local/outguess-src
cd tools-local/outguess-src && ./autogen.sh && ./configure --with-generic-jconfig --prefix=$PWD/../outguess && make && make install
```

Нужны `autoconf`, `automake`, компилятор C. Для `verify_pgp.sh` — `gpg`.

## 🛡 Безопасность

⚠️ Всё в `repos/` написано посторонними людьми — **не запускать** оттуда скрипты и программы, не открывать HTML в браузере.
Скрипты проверки копируют файлы во временную папку и проверяют подписи в отдельном временном хранилище ключей —
ваши ключи не трогают.

## 🙏 Источники

- [cicada-solvers/The-Complete-Cicada3301-Archive](https://github.com/cicada-solvers/The-Complete-Cicada3301-Archive)
- [krisyotam/cicada3301](https://github.com/krisyotam/cicada3301)
- [OutGuess 0.4](https://github.com/resurrecting-open-source-projects/outguess)
