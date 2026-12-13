// lifecycle.qnt -- два маленьких автомата из CLAUDE.md:
//   2.1 жизненный цикл одной гипотезы: не встречена -> встречена -> записана [?] с [LINK|…]
//       -> доводы добавляются (не удаляются) -> [ОК]/[NO] только при доводе [код]/[мат]/[ист];
//       коммит -- только если механический аудит (правила (а) и (б) из rules.qnt) проходит;
//   2.2 поручение помощнику: контракт -> работа -> отчёт -> приёмка основной сессией
//       (повтор команд + скрытая порча данных) -> принято / возврат; два возврата подряд -> остановка.
// Границы: одна гипотеза, одно поручение, коммитов не больше MAX_COMMITS, возвратов не больше 2,
//   шагов -- сколько задано в quint run --max-steps (check.sh: 12).
// НЕ моделирует: несколько гипотез сразу, содержание доводов, время (7 дней аудита по смыслу),
//   параллельных помощников, сеть, git. Дата и часы не моделируются.
module lifecycle {
  import rules.* from "./rules"

  pure val MAX_COMMITS = 3
  type Phase = Unseen | Encountered | Recorded | Decided
  type DPhase = Idle | Contract | Working | Reported | Accepted | Escalated

  var phase: Phase
  var status: Status
  var kinds: Set[Kind]
  var everKinds: Set[Kind]      // все доводы, когда-либо записанные (для проверки «не удалять»)
  var link: bool
  var commits: int
  var commitAudit: bool          // последний коммит прошёл механический аудит
  var dphase: DPhase
  var returns: int              // возвратов подряд
  var rerun: bool               // основная сессия сама повторила команды из отчёта
  var hiddenOk: bool            // скрытая порча данных поймана работой помощника
  var acceptedBy: str

  // механический аудит одной гипотезы -- те же правила, что в checks.qnt
  def auditPasses: bool = {
    val c = { ...mk(1, 0, status, kinds), link: link }
    ruleStrong(Set(c)) == Set() and ruleLink(Set(c), Set()) == Set()
  }

  action init = all {
    phase' = Unseen, status' = Missing, kinds' = Set(), everKinds' = Set(), link' = false, commits' = 0, commitAudit' = true,
    dphase' = Idle, returns' = 0, rerun' = false, hiddenOk' = false, acceptedBy' = "",
  }
  action keepH = all { phase' = phase, status' = status, kinds' = kinds, everKinds' = everKinds, link' = link, commits' = commits, commitAudit' = commitAudit }
  action keepD = all { dphase' = dphase, returns' = returns, rerun' = rerun, hiddenOk' = hiddenOk, acceptedBy' = acceptedBy }

  // ---- 2.1 гипотеза ----
  action encounter = all { phase == Unseen, phase' = Encountered,
    status' = status, kinds' = kinds, everKinds' = everKinds, link' = link, commits' = commits, commitAudit' = commitAudit, keepD }
  action record = all { phase == Encountered, phase' = Recorded, status' = Unk, link' = true,
    kinds' = kinds, everKinds' = everKinds, commits' = commits, commitAudit' = commitAudit, keepD }
  action addEvidence(k: Kind): bool = all { phase == Recorded or phase == Decided,
    kinds' = kinds.union(Set(k)), everKinds' = everKinds.union(Set(k)),
    phase' = phase, status' = status, link' = link, commits' = commits, commitAudit' = commitAudit, keepD }
  action decide(s: Status): bool = all { phase == Recorded or phase == Decided, s == Ok or s == No,
    kinds.intersect(STRONG) != Set(), status' = s, phase' = Decided,
    kinds' = kinds, everKinds' = everKinds, link' = link, commits' = commits, commitAudit' = commitAudit, keepD }
  action reopen = all { phase == Decided, status' = Unk, link' = true, phase' = Recorded,
    kinds' = kinds, everKinds' = everKinds, commits' = commits, commitAudit' = commitAudit, keepD }
  action commit = all { phase != Encountered, commits < MAX_COMMITS, auditPasses, commits' = commits + 1, commitAudit' = auditPasses,
    phase' = phase, status' = status, kinds' = kinds, everKinds' = everKinds, link' = link, keepD }

  // ---- 2.2 поручение помощнику ----
  action contract = all { dphase == Idle, dphase' = Contract,
    returns' = returns, rerun' = false, hiddenOk' = false, acceptedBy' = acceptedBy, keepH }
  action work = all { dphase == Contract, dphase' = Working,
    returns' = returns, rerun' = rerun, hiddenOk' = hiddenOk, acceptedBy' = acceptedBy, keepH }
  action helperReport = all { dphase == Working, dphase' = Reported,
    returns' = returns, rerun' = false, hiddenOk' = false, acceptedBy' = acceptedBy, keepH }
  action mainRerun = all { dphase == Reported, not(rerun), rerun' = true,
    dphase' = dphase, returns' = returns, hiddenOk' = hiddenOk, acceptedBy' = acceptedBy, keepH }
  action mainHiddenCheck(caught: bool): bool = all { dphase == Reported, rerun, hiddenOk' = caught,
    dphase' = dphase, returns' = returns, rerun' = rerun, acceptedBy' = acceptedBy, keepH }
  action mainAccept = all { dphase == Reported, rerun, hiddenOk, dphase' = Accepted, acceptedBy' = "main",
    returns' = returns, rerun' = rerun, hiddenOk' = hiddenOk, keepH }
  action mainReturn = all { dphase == Reported, rerun, not(hiddenOk),
    returns' = returns + 1, dphase' = if (returns + 1 >= 2) Escalated else Working,
    rerun' = false, hiddenOk' = false, acceptedBy' = acceptedBy, keepH }

  action step = any {
    encounter, record, reopen, commit,
    nondet k = Set(Kod, Mat, Ist, Viki, Arhiv, Gum).oneOf()
    addEvidence(k),
    nondet s = Set(Ok, No).oneOf()
    decide(s),
    contract, work, helperReport, mainRerun, mainAccept, mainReturn,
    nondet b = Set(true, false).oneOf()
    mainHiddenCheck(b),
  }

  // ---- инварианты ----
  val decidedHasStrong = (status == Ok or status == No) implies kinds.intersect(STRONG) != Set()
  val unknownHasLink = status == Unk implies link
  val evidenceNeverDeleted = everKinds.subseteq(kinds)
  val committedOnlyAudited = commitAudit and commits <= MAX_COMMITS
  val acceptedOnlyByMain = dphase == Accepted implies (acceptedBy == "main" and rerun and hiddenOk)
  val returnsBounded = returns <= 2 and (dphase == Escalated iff returns == 2)
  val invariants = decidedHasStrong and unknownHasLink and evidenceNeverDeleted
    and committedOnlyAudited and acceptedOnlyByMain and returnsBounded

  // ---- тесты сценариев ----
  run decideWithoutStrongFailsTest = init.then(encounter).then(record).then(addEvidence(Viki))
    .then(decide(Ok)).fail()
  run decideWithStrongTest = init.then(encounter).then(record).then(addEvidence(Kod)).then(decide(Ok))
    .then(all { assert(status == Ok and auditPasses), keepH, keepD })
  run commitBlockedWhenEncounteredTest = init.then(encounter).then(commit).fail()
  run recordGivesLinkTest = init.then(encounter).then(record)
    .then(all { assert(status == Unk and link and auditPasses), keepH, keepD })
  run acceptNeedsHiddenCheckTest = init.then(contract).then(work).then(helperReport).then(mainRerun)
    .then(mainHiddenCheck(false)).then(mainAccept).fail()
  run twoReturnsEscalateTest = init.then(contract).then(work).then(helperReport).then(mainRerun)
    .then(mainHiddenCheck(false)).then(mainReturn).then(helperReport).then(mainRerun)
    .then(mainHiddenCheck(false)).then(mainReturn)
    .then(all { assert(dphase == Escalated and returns == 2), keepH, keepD })
}
