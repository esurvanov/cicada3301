// rules.qnt -- общие типы и правила статусов гипотез (CLAUDE.md, разделы 2 и 2.1).
// Моделирует: гипотезу и её части как утверждения (Claim) со статусом, видами доводов,
//   наличием [LINK|...], явной разметкой связей (опирается / исключает / дата публикации);
//   правила (а)-(к) как чистые функции «данные -> множество нарушений».
// НЕ моделирует: смысл доводов (верна ли команда, независим ли источник), содержимое
//   архивов, существование путей и хешей (это делает tools-local/audit_hypotheses.py),
//   степень уверенности, текст гипотез. Перебора состояний нет: только чистые значения.
module rules {
  type Status = Ok | No | Unk | Missing | Bad  // [ОК] [NO] [?]; Missing -- «—» или нет строки; Bad -- не распознан
  type Kind = Kod | Mat | Ist | Viki | Arhiv | Gum
  type Ref = { h: int, part: int }             // part 0 -- гипотеза целиком
  type Claim = {
    h: int, part: int, status: Status, kinds: Set[Kind], link: bool,
    relies: Set[Ref], excludes: Set[Ref],
    pubdate: bool, dateSig: bool, dateKinds: Set[Kind]
  }
  type Hyp = { h: int, split: bool, hasStatus: bool, link: bool, mentions: Set[int], topics: Set[str] }
  type Viol = { h: int, part: int, other: int, otherPart: int }
  type Result = { name: str, about: str, viol: Set[Viol] }

  pure val STRONG: Set[Kind] = Set(Kod, Mat, Ist)
  pure def decided(c: Claim): bool = c.status == Ok or c.status == No
  pure def v(c: Claim): Viol = { h: c.h, part: c.part, other: 0, otherPart: 0 }
  pure def vt(c: Claim, t: Claim): Viol = { h: c.h, part: c.part, other: t.h, otherPart: t.part }
  pure def resolve(db: Set[Claim], r: Ref): Set[Claim] =
    db.filter(t => t.h == r.h and (r.part == 0 or t.part == r.part))
  pure def hypLink(hyps: Set[Hyp], n: int): bool = hyps.exists(x => x.h == n and x.link)

  // (а) [ОК]/[NO] без довода [код], [мат] или [ист] в столбце «Вид»
  pure def ruleStrong(subj: Set[Claim]): Set[Viol] =
    subj.filter(c => decided(c) and c.kinds.intersect(STRONG) == Set()).map(v)

  // (б) [?] без [LINK|...]: ни в своей строке, ни в теле гипотезы
  pure def ruleLink(subj: Set[Claim], hyps: Set[Hyp]): Set[Viol] =
    subj.filter(c => c.status == Unk and not(c.link) and not(hypLink(hyps, c.h))).map(v)

  // (в) [ОК] опирается на утверждение, у которого статус не [ОК]
  pure def ruleWeakBase(db: Set[Claim], subj: Set[Claim]): Set[Viol] =
    subj.filter(c => c.status == Ok).fold(Set(), (acc, c) =>
      acc.union(c.relies.fold(Set(), (a2, r) =>
        a2.union(resolve(db, r).filter(t => t.status != Ok).map(t => vt(c, t))))))

  // (г) циклическая опора: утверждение достижимо из самого себя по связям «опирается»
  pure def edges(db: Set[Claim]): Set[((int, int), (int, int))] =
    db.fold(Set(), (acc, c) => acc.union(c.relies.fold(Set(), (a2, r) =>
      a2.union(resolve(db, r).map(t => ((c.h, c.part), (t.h, t.part)))))))
  pure def closure(e: Set[((int, int), (int, int))]): Set[((int, int), (int, int))] =
    // путь без повторов не длиннее числа рёбер: size(e) шагов композиции хватает
    0.to(e.size()).fold(e, (r, _) => r.union(r.fold(Set(), (acc, p) =>
      acc.union(e.filter(q => q._1 == p._2).map(q => (p._1, q._2))))))
  pure def ruleCycle(db: Set[Claim], subj: Set[Claim]): Set[Viol] =
    val cl = closure(edges(db))
    subj.filter(c => cl.contains(((c.h, c.part), (c.h, c.part)))).map(v)

  // (д) два утверждения помечены как взаимоисключающие, и оба [ОК]
  pure def ruleExclusive(db: Set[Claim], subj: Set[Claim]): Set[Viol] =
    subj.filter(c => c.status == Ok).fold(Set(), (acc, c) =>
      acc.union(c.excludes.fold(Set(), (a2, r) =>
        a2.union(resolve(db, r).filter(t => t.status == Ok).map(t => vt(c, t))))))

  // (е) дата публикации [ОК]/[NO], а сильной опоры, кроме времени подписи PGP, нет
  pure def rulePubDate(subj: Set[Claim]): Set[Viol] =
    subj.filter(c => c.pubdate and decided(c) and c.dateKinds.intersect(STRONG) == Set()).map(v)

  // (ж) разметка или текст ссылаются на гипотезу/часть, которой нет
  pure def ruleDangling(db: Set[Claim], hyps: Set[Hyp]): Set[Viol] =
    val refs = db.fold(Set(), (acc, c) => acc.union(c.relies.union(c.excludes)
      .filter(r => resolve(db, r) == Set()).map(r => { h: c.h, part: c.part, other: r.h, otherPart: r.part })))
    val nums = hyps.map(x => x.h)
    refs.union(hyps.fold(Set(), (acc, x) => acc.union(x.mentions.exclude(nums)
      .map(m => { h: x.h, part: 0, other: m, otherPart: 0 }))))

  // (з) разметка даты расходится с доводами: опора даты не из столбца «Вид»,
  //     «подпись» без довода [код], опора даты без пометки «дата публикации»
  pure def ruleMarkup(subj: Set[Claim]): Set[Viol] =
    subj.filter(c => not(c.dateKinds.subseteq(c.kinds)) or (c.dateSig and not(c.kinds.contains(Kod)))
      or (not(c.pubdate) and (c.dateSig or c.dateKinds != Set()))).map(v)

  // (и) номера гипотез идут подряд с 1, без повторов и пропусков
  pure def ruleNumbering(order: List[int]): Set[Viol] =
    0.to(order.length() - 1).filter(i => order[i] != i + 1)
      .map(i => { h: order[i], part: 0, other: i + 1, otherPart: 0 })

  // (к) нет статуса: нет строки «Статус», «разделено» без частей со статусом,
  //     или в клетке статуса части не [ОК]/[NO]/[?] и не «—»
  pure def ruleHasStatus(db: Set[Claim], hyps: Set[Hyp]): Set[Viol] =
    hyps.filter(x => not(x.hasStatus)
      or db.filter(c => c.h == x.h and c.status != Missing and c.status != Bad) == Set())
      .map(x => { h: x.h, part: 0, other: 0, otherPart: 0 })
      .union(db.filter(c => c.status == Bad).map(v))

  // тема: решённое утверждение темы должно иметь хотя бы один довод из need
  pure def ruleTopicKinds(subj: Set[Claim], need: Set[Kind]): Set[Viol] =
    subj.filter(c => decided(c) and c.kinds.intersect(need) == Set()).map(v)
  pure def inTopic(db: Set[Claim], hyps: Set[Hyp], t: str): Set[Claim] =
    db.filter(c => hyps.exists(x => x.h == c.h and x.topics.contains(t)))

  // ---- проверка самих правил на синтетических данных (quint test) ----
  pure def mk(h: int, p: int, s: Status, k: Set[Kind]): Claim = {
    h: h, part: p, status: s, kinds: k, link: false, relies: Set(), excludes: Set(),
    pubdate: false, dateSig: false, dateKinds: Set() }
  pure val c1 = mk(1, 0, Ok, Set(Kod))
  pure val c2 = mk(2, 0, Unk, Set(Viki))
  pure val h2 = { h: 2, split: false, hasStatus: true, link: false, mentions: Set(), topics: Set() }
  run strongTest = all {
    assert(ruleStrong(Set(mk(1, 0, Ok, Set(Viki, Arhiv, Gum)))) == Set(v(mk(1, 0, Ok, Set())))),
    assert(ruleStrong(Set(c1, mk(3, 0, No, Set(Ist)))) == Set()) }
  run linkTest = all {
    assert(ruleLink(Set(c2), Set(h2)) == Set(v(c2))),
    assert(ruleLink(Set(c2), Set({ ...h2, link: true })) == Set()) }
  run weakBaseTest = all {
    val a = { ...c1, relies: Set({ h: 2, part: 0 }) }
    assert(ruleWeakBase(Set(a, c2), Set(a, c2)) == Set(vt(a, c2))) }
  run cycleTest = all {
    val a = { ...c1, relies: Set({ h: 2, part: 0 }) }
    val b = { ...c2, relies: Set({ h: 3, part: 0 }) }
    val c = { ...mk(3, 0, Unk, Set()), relies: Set({ h: 1, part: 0 }) }
    all { assert(ruleCycle(Set(a, b, c), Set(a, b, c)).size() == 3),
          assert(ruleCycle(Set(a, b), Set(a, b)) == Set()) } }
  run exclusiveTest = all {
    val a = { ...c1, excludes: Set({ h: 4, part: 0 }) }
    assert(ruleExclusive(Set(a, mk(4, 0, Ok, Set(Kod))), Set(a)).size() == 1) }
  run pubDateTest = all {
    val a = { ...c1, pubdate: true, dateSig: true, dateKinds: Set(Viki) }
    all { assert(rulePubDate(Set(a)) == Set(v(a))),
          assert(rulePubDate(Set({ ...a, dateKinds: Set(Ist) })) == Set()) } }
  run danglingTest = assert(ruleDangling(Set({ ...c1, relies: Set({ h: 9, part: 0 }) }), Set()).size() == 1)
  run hasStatusTest = all {
    assert(ruleHasStatus(Set(mk(2, 1, Bad, Set()), mk(2, 2, Ok, Set(Kod))), Set(h2)) == Set(v(mk(2, 1, Bad, Set())))),
    assert(ruleHasStatus(Set(mk(2, 1, Missing, Set())), Set(h2)).size() == 1),
    assert(ruleHasStatus(Set(c2), Set(h2)) == Set()) }
  run markupTest = all {
    assert(ruleMarkup(Set({ ...c2, pubdate: true, dateSig: true })) == Set(v(c2))),
    assert(ruleMarkup(Set({ ...c2, pubdate: true, dateKinds: Set(Viki) })) == Set()),
    assert(ruleMarkup(Set({ ...c2, dateKinds: Set(Viki) })) == Set(v(c2))) }
  run topicKindsTest = all {
    assert(ruleTopicKinds(Set(mk(5, 0, Ok, Set(Mat))), Set(Kod)).size() == 1),
    assert(ruleTopicKinds(Set(mk(5, 0, Unk, Set())), Set(Kod)) == Set()) }
  run numberingTest = all {
    assert(ruleNumbering([1, 2, 4]) == Set({ h: 4, part: 0, other: 3, otherPart: 0 })),
    assert(ruleNumbering([1, 2, 3]) == Set()) }
}
