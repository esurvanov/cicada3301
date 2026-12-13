// checks.qnt -- проверки всего файла HYPOTHESES.md целиком: правила (а)-(л) из rules.qnt над data.qnt.
// Моделирует: один снимок данных (константы из генератора) и одно состояние res = итог всех проверок;
//   переходов нет (step не меняет res), поэтому quint run проверяет ровно одно состояние, без перебора.
// НЕ моделирует: изменение гипотез во времени (это lifecycle.qnt) и правила отдельных тем (images/pgp/wiki.qnt).
module checks {
  import rules.* from "./rules"
  import data.* from "./data"

  pure val results: List[Result] = [
    { name: "a_strong", about: "(а) [ОК]/[NO] без довода [код]/[мат]/[ист] в столбце «Вид»", viol: ruleStrong(claims) },
    { name: "b_link", about: "(б) [?] без [LINK|…] -- не записано, что сделать для проверки", viol: ruleLink(claims, hyps) },
    { name: "c_weak_base", about: "(в) [ОК] опирается на утверждение со статусом не [ОК] (стрелка: кто -> на что)", viol: ruleWeakBase(claims, claims) },
    { name: "d_cycle", about: "(г) циклическая опора: утверждение через цепочку «опирается» опирается само на себя", viol: ruleCycle(claims, claims) },
    { name: "e_exclusive", about: "(д) оба [ОК], хотя помечены «исключает» (стрелка: кто -> кого)", viol: ruleExclusive(claims, claims) },
    { name: "f_pubdate_sig", about: "(е) дата публикации [ОК]/[NO], а опора -- только время подписи PGP (часы подписавшего) или слабые доводы", viol: rulePubDate(claims) },
    { name: "g_dangling", about: "(ж) ссылка на гипотезу или часть, которой нет (стрелка: где -> куда)", viol: ruleDangling(claims, hyps) },
    { name: "h_markup", about: "(з) разметка даты расходится со столбцом «Вид»: опора не из доводов, «подпись» без [код] или опора без «дата публикации»", viol: ruleMarkup(claims) },
    { name: "i_numbering", about: "(и) номера не подряд: на месте N стоит другой номер (стрелка: номер -> ожидаемый)", viol: ruleNumbering(order) },
    { name: "k_status", about: "(к) нет статуса: нет строки «Статус» с [ОК]/[NO]/[?], «разделено» без частей со статусом или нераспознанный статус части", viol: ruleHasStatus(claims, hyps) },
    { name: "l_topic", about: "(л) гипотеза не попала ни в одну тему -- тематические проверки её не видят", viol: hyps.filter(x => x.topics == Set()).map(x => { h: x.h, part: 0, other: 0, otherPart: 0 }) },
  ]

  var res: List[Result]
  action init = res' = results
  action step = res' = res
  val allClean = results.foldl(true, (ok, r) => ok and r.viol == Set())
}
