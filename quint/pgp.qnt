// pgp.qnt -- изолированная тема «подписи PGP и ключи»: только гипотезы с темой "pgp" из data.qnt.
// Моделирует: правило темы -- решённое утверждение о подписях и ключах опирается на [код].
//   Тема гипотезы назначается генератором по её заголовку или разделу (см. gen.py, TOPICS).
// НЕ моделирует: гипотезы других тем, связи между темами (их видит checks.qnt), смысл доводов.
module pgp {
  import rules.* from "./rules"
  import data.* from "./data"

  pure val subj: Set[Claim] = inTopic(claims, hyps, "pgp")
  pure val results: List[Result] = [
    { name: "pgp_kod", about: "Подписи PGP: [ОК]/[NO] без [код] -- верность подписи устанавливает только повторяемая команда (gpg --verify)", viol: ruleTopicKinds(subj, Set(Kod)) },
    { name: "pgp_nonempty", about: "тема «подписи PGP и ключи» пуста: ни одна гипотеза не попала в тему, правило темы ничего не проверяет", viol: if (subj == Set()) Set({ h: 0, part: 0, other: 0, otherPart: 0 }) else Set() },
  ]

  var res: List[Result]
  action init = res' = results
  action step = res' = res
  val allClean = results.foldl(true, (ok, r) => ok and r.viol == Set())
}
