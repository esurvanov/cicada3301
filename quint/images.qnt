// images.qnt -- изолированная тема «картинки и первый шаг 2012 года»: только гипотезы с темой "images" из data.qnt.
// Моделирует: правило темы -- решённое утверждение о картинках опирается на [код] или [мат].
//   Тема гипотезы назначается генератором по её заголовку или разделу (см. gen.py, TOPICS).
// НЕ моделирует: гипотезы других тем, связи между темами (их видит checks.qnt), смысл доводов.
module images {
  import rules.* from "./rules"
  import data.* from "./data"

  pure val subj: Set[Claim] = inTopic(claims, hyps, "images")
  pure val results: List[Result] = [
    { name: "images_kod_mat", about: "Картинки: [ОК]/[NO] без [код] или [мат] -- что лежит в файле, устанавливает только команда или вычисление, не [ист]", viol: ruleTopicKinds(subj, Set(Kod, Mat)) },
    { name: "images_nonempty", about: "тема «картинки и первый шаг 2012 года» пуста: ни одна гипотеза не попала в тему, правило темы ничего не проверяет", viol: if (subj == Set()) Set({ h: 0, part: 0, other: 0, otherPart: 0 }) else Set() },
  ]

  var res: List[Result]
  action init = res' = results
  action step = res' = res
  val allClean = results.foldl(true, (ok, r) => ok and r.viol == Set())
}
