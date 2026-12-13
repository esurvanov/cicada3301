// allmodules.qnt -- только для одного вызова quint typecheck по всем модулям сразу (check.sh).
// Моделирует: ничего своего; импортирует каждый модуль под своим именем.
// НЕ моделирует: проверок здесь нет -- они в checks/images/pgp/wiki/lifecycle.qnt.
module allmodules {
  import rules as R from "./rules"
  import data as D from "./data"
  import checks as C from "./checks"
  import images as I from "./images"
  import pgp as P from "./pgp"
  import wiki as W from "./wiki"
  import lifecycle as L from "./lifecycle"
}
