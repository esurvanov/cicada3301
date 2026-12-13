// wiki.qnt -- изолированная тема «утверждения статьи Википедии»: только гипотезы с темой "wiki" из data.qnt.
// Моделирует: правило темы -- решённое утверждение статьи Википедии опирается на [код] или [ист].
//   Тема гипотезы назначается генератором по её заголовку или разделу (см. gen.py, TOPICS).
// НЕ моделирует: гипотезы других тем, связи между темами (их видит checks.qnt), смысл доводов.
module wiki {
  import rules.* from "./rules"
  import data.* from "./data"

  pure val subj: Set[Claim] = inTopic(claims, hyps, "wiki")
  pure val results: List[Result] = [
    { name: "wiki_kod_ist", about: "Википедия: [ОК]/[NO] без [код] или [ист] -- утверждение статьи о событиях не подтверждается одним вычислением [мат]", viol: ruleTopicKinds(subj, Set(Kod, Ist)) },
    { name: "wiki_nonempty", about: "тема «утверждения статьи Википедии» пуста: ни одна гипотеза не попала в тему, правило темы ничего не проверяет", viol: if (subj == Set()) Set({ h: 0, part: 0, other: 0, otherPart: 0 }) else Set() },
  ]

  var res: List[Result]
  action init = res' = results
  action step = res' = res
  val allClean = results.foldl(true, (ok, r) => ok and r.viol == Set())
}
