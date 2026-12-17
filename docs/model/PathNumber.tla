----------------------------- MODULE PathNumber -----------------------------
(***************************************************************************)
(* One reported number on the path of docs/notes/2026-12-15-the-path.md,   *)
(* with the chain of trust of docs/notes/2026-12-16-area-and-report-       *)
(* design.md, as the design stood on 2026-12-16. A model of the design,    *)
(* not of code: labkit does not implement this path yet.                   *)
(*                                                                         *)
(* Every action is something a person or an agent may do, in any order    *)
(* its guard allows; nothing forbids a step, as on the path itself.        *)
(* Deviations, status and what the lookup hands out compute from the state *)
(* by the notes' rules. The lookup (HandOut) hands a number out only when  *)
(* every deviation is justified.                                           *)
(*                                                                         *)
(* The number is either the area's own (explore, fix a plan, test) or a    *)
(* derivation from a source number (no own plan or test set). A number of  *)
(* its own may also use a source run's outputs as data.                    *)
(*                                                                         *)
(* The INVARIANTs come in two kinds. The rules, named Rule..., restate     *)
(* what the notes promise. The intents, named Intent..., state what        *)
(* "confirmed" is meant to guarantee in the words of the notes' purpose;   *)
(* a counterexample to an intent is a place where the rules let through    *)
(* what the purpose forbids. Most rules follow from the definitions below; *)
(* they check the encoding, not that it matches the notes.                 *)
(*                                                                         *)
(* Not modelled: recomputability (a precondition), checksums of sources,   *)
(* aborted runs, the pre-run audit's findings, which change a              *)
(* justification belongs to, and measured values: a "selection" is the     *)
(* possibility of choosing among attempts, not a choice by value.          *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS MaxVariants, MaxTestRuns, IdentitySettled, FriendlyReader

ASSUME MaxVariants \in 1..3 /\ MaxTestRuns \in 1..3
\* FALSE: a run of another area may read the reserved texts under other ids,
\* and labkit does not see it (plan, open point 2).
ASSUME IdentitySettled \in BOOLEAN
\* TRUE: the independent reader may call any change "fault in the code".
\* FALSE: the reader calls a change a fault only when it was a code repair.
ASSUME FriendlyReader \in BOOLEAN

Devs == 2..9   \* deviation 1 cannot occur: the lookup always hands out the count.

VARIABLES
    kind,         \* "own" | "derivation"
    link,         \* "none" | "data": an own number that uses a source run's outputs
    srcStatus,    \* "confirmed" | "exploratory": the source number's status
    subsetAfter,  \* the derivation chose a subset after the source's result
    phase,        \* "explore" | "fixed" | "tested" | "handed"
    planFixed,
    planRepeats,  \* the plan fixes an aggregation of repeated test runs
    stopRule,     \* the plan fixes when collecting test cases stops
    planChanged,  \* "no" | "beforeTest" | "afterTest"
    earlyRead,    \* a run of this area read the reserved texts before the test
    usedBefore,   \* the reserved texts were used by another plan or area before (seen)
    hiddenRead,   \* another area read them under other ids (seen only if identity is settled)
    overlap,      \* a declared learning set overlaps the test set
    variants,     \* measuring runs and evaluations with changed code or settings
    testRuns,     \* attempts on the reserved texts
    rerun,        \* a further test attempt with unchanged code
    stoppedOnMetric, \* a test attempt stopped collecting when the metric crossed the criterion
    cause,        \* "none" | "repair" | "selection": why a change after the test happened
    change,       \* "none" | "unresolved" | "fault" | "decision"
    preAudit,
    audit,        \* "none" | "current" | "stale"
    finding,
    qc,           \* "unknown" | "pass" | "fail"
    lostRecord,   \* "none" | "other" | "test": a record missing; "test" bears on the test
    justified,
    codeAhead,    \* the code changed after the last test run (a repair not yet run)
    critChanged,  \* a criterion value was changed after the test run
    handed

vars == <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
          planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns, rerun,
          stoppedOnMetric, cause, change, preAudit, audit, finding, qc, lostRecord,
          justified, codeAhead, critChanged, handed>>

\* ---------------------------------------------------------------- the rules

SeenPriorUse == usedBefore \/ (hiddenRead /\ IdentitySettled)

Deviations ==
    { d \in Devs :
        \/ d = 2 /\ finding
        \/ d = 3 /\ audit /= "current"
        \/ d = 4 /\ lostRecord /= "none"
        \/ d = 5 /\ planFixed /\ ~preAudit
        \/ d = 6 /\ planFixed /\ (earlyRead \/ SeenPriorUse)
        \/ d = 7 /\ testRuns > 1
        \/ d = 8 /\ planChanged /= "no"
        \/ d = 9 /\ overlap }

OwnStatus ==
    IF ~planFixed \/ testRuns = 0 THEN "exploratory"
    ELSE IF \/ audit /= "current"
            \/ 6 \in Deviations \/ overlap
            \/ lostRecord = "test"
            \/ codeAhead
            \/ change \in {"unresolved", "decision"}
         THEN "exploratory" ELSE "confirmed"

DerivationStatus ==
    IF srcStatus = "exploratory" \/ subsetAfter \/ audit /= "current" \/ lostRecord = "test"
    THEN "exploratory" ELSE "confirmed"

Status == IF kind = "derivation" THEN DerivationStatus ELSE OwnStatus

Verdict == IF qc = "fail" THEN "not assessable" ELSE "judged"

HasRun == variants > 0 \/ testRuns > 0

\* a change after the test result goes to the reader; it marks why it happened.
\* A decision after the result already recorded stays: no later reading undoes it.
AfterResult(c) ==
    /\ cause' = IF cause = "selection" \/ c = "selection" THEN "selection" ELSE "repair"
    /\ change' = IF change = "decision" THEN "decision" ELSE "unresolved"

Stale == audit' = IF audit = "current" THEN "stale" ELSE audit

\* ---------------------------------------------------------------- the actions

Init ==
    /\ kind \in {"own", "derivation"}
    /\ link \in {"none", "data"}
    /\ srcStatus \in {"confirmed", "exploratory"}
    /\ subsetAfter = FALSE
    /\ phase = "explore" /\ planFixed = FALSE /\ planRepeats = FALSE /\ stopRule = FALSE
    /\ planChanged = "no" /\ earlyRead = FALSE /\ usedBefore \in BOOLEAN /\ hiddenRead = FALSE
    /\ overlap = FALSE /\ variants = 0 /\ testRuns = 0 /\ rerun = FALSE
    /\ stoppedOnMetric = FALSE /\ cause = "none" /\ change = "none"
    /\ preAudit = FALSE /\ audit = "none" /\ finding = FALSE /\ qc = "unknown"
    /\ lostRecord = "none" /\ justified = {} /\ codeAhead = FALSE /\ critChanged = FALSE
    /\ handed = [status |-> "none", verdict |-> "none", variants |-> 0, attempts |-> 0,
                 reader |-> "none"]

Open == phase /= "handed"
Own == kind = "own"

ExploreRun ==
    /\ phase = "explore" /\ variants < MaxVariants
    /\ variants' = variants + 1 /\ Stale /\ qc' \in {"pass", "fail"}
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, testRuns, rerun,
                   stoppedOnMetric, cause, change, preAudit, finding, lostRecord, justified,
                   handed, codeAhead, critChanged>>

DerivationSubsetAfter ==
    /\ kind = "derivation" /\ Open /\ ~subsetAfter
    /\ subsetAfter' = TRUE /\ Stale
    /\ UNCHANGED <<kind, link, srcStatus, phase, planFixed, planRepeats, stopRule, planChanged,
                   earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns, rerun,
                   stoppedOnMetric, cause, change, preAudit, finding, qc, lostRecord,
                   justified, handed, codeAhead, critChanged>>

ReadReservedEarly ==
    /\ Own /\ phase \in {"explore", "fixed"} /\ ~earlyRead
    /\ earlyRead' = TRUE
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, usedBefore, hiddenRead, overlap, variants, testRuns, rerun,
                   stoppedOnMetric, cause, change, preAudit, audit, finding, qc, lostRecord,
                   justified, handed, codeAhead, critChanged>>

OtherAreaReadsUnderOtherIds ==
    /\ Own /\ phase \in {"explore", "fixed"} /\ ~hiddenRead
    /\ hiddenRead' = TRUE
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, overlap, variants, testRuns, rerun,
                   stoppedOnMetric, cause, change, preAudit, audit, finding, qc, lostRecord,
                   justified, handed, codeAhead, critChanged>>

DeclareOverlap ==
    /\ Own /\ Open /\ ~overlap
    /\ overlap' = TRUE
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, variants, testRuns, rerun,
                   stoppedOnMetric, cause, change, preAudit, audit, finding, qc, lostRecord,
                   justified, handed, codeAhead, critChanged>>

FixPlan ==
    /\ Own /\ phase = "explore"
    /\ phase' = "fixed" /\ planFixed' = TRUE
    /\ planRepeats' \in BOOLEAN /\ stopRule' \in BOOLEAN
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, planChanged, earlyRead, usedBefore,
                   hiddenRead, overlap, variants, testRuns, rerun, stoppedOnMetric, cause,
                   change, preAudit, audit, finding, qc, lostRecord, justified, handed, codeAhead, critChanged>>

\* a change of the fixed plan: before the test it makes the pre-run audit
\* stale; after the test it is a change after the result for the reader
ChangePlan ==
    /\ Own /\ phase \in {"fixed", "tested"}
    /\ planChanged' = IF phase = "fixed" THEN "beforeTest" ELSE "afterTest"
    /\ preAudit' = IF phase = "fixed" THEN FALSE ELSE preAudit
    /\ IF phase = "tested" THEN AfterResult("selection") ELSE UNCHANGED <<cause, change, critChanged>>
    /\ Stale
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns, rerun,
                   stoppedOnMetric, finding, qc, lostRecord, justified, handed, codeAhead, critChanged>>

\* a criterion value changed after the test run: the verdict stays the one
\* against the value fixed before the test (not modelled further here)
ChangeCriterionAfterTest ==
    /\ Own /\ phase = "tested" /\ ~critChanged
    /\ planChanged' = "afterTest" /\ critChanged' = TRUE
    /\ cause' = "selection" /\ change' = "decision"   \* mechanical, no reader
    /\ Stale
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns, rerun,
                   stoppedOnMetric, preAudit, finding, qc, lostRecord, justified, handed,
                   codeAhead>>

PreAudit ==
    /\ Own /\ (phase = "fixed" \/ (phase = "tested" /\ codeAhead)) /\ ~preAudit
    /\ preAudit' = TRUE
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns,
                   rerun, stoppedOnMetric, cause, change, finding, qc, audit, lostRecord,
                   justified, handed, codeAhead, critChanged>>

\* one attempt on the reserved texts. It may stop collecting cases when the
\* metric crosses the criterion; without the plan's stopping rule that is a
\* decision after the result. A further attempt with unchanged code is a rerun:
\* unless the plan fixed an aggregation of repeats, it is a decision after the
\* result too. Both are recorded as such without the reader: no code changed.
TestRun ==
    /\ Own /\ phase \in {"fixed", "tested"} /\ testRuns < MaxTestRuns
    /\ \E stop \in BOOLEAN :
        LET isRerun == testRuns > 0 /\ ~codeAhead
            selects == (isRerun /\ ~planRepeats) \/ (stop /\ ~stopRule)
        IN /\ testRuns' = testRuns + 1 /\ phase' = "tested"
           /\ rerun' = (rerun \/ isRerun)
           /\ stoppedOnMetric' = (stoppedOnMetric \/ stop)
           /\ codeAhead' = FALSE
           /\ IF selects THEN cause' = "selection" /\ change' = "decision"
                         ELSE UNCHANGED <<cause, change, critChanged>>
    /\ Stale /\ qc' \in {"pass", "fail"}
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, preAudit,
                   finding, lostRecord, justified, handed, critChanged>>

RepairCodeAfterTest ==
    /\ Own /\ phase = "tested" /\ change \in {"none", "fault"}
    /\ AfterResult("repair") /\ Stale /\ codeAhead' = TRUE
    /\ preAudit' = FALSE   \* the repaired part of the checked state is checked again
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns,
                   rerun, stoppedOnMetric, finding, qc, lostRecord, justified,
                   handed, critChanged>>

ReaderDecides ==
    /\ change = "unresolved"
    /\ change' \in IF FriendlyReader THEN {"fault", "decision"}
                   ELSE IF cause = "repair" THEN {"fault"} ELSE {"decision"}
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns,
                   rerun, stoppedOnMetric, cause, preAudit, audit, finding, qc, lostRecord,
                   justified, handed, codeAhead, critChanged>>

\* once per reported state: enabled only when no audit is current
AnalysisAudit ==
    /\ Open /\ HasRun /\ audit /= "current"
    /\ audit' = "current" /\ finding' \in BOOLEAN
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns,
                   rerun, stoppedOnMetric, cause, change, preAudit, qc, lostRecord, justified,
                   handed, codeAhead, critChanged>>

LoseRecord ==
    /\ Open /\ lostRecord = "none"
    /\ lostRecord' \in {"other", "test"}
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns,
                   rerun, stoppedOnMetric, cause, change, preAudit, audit, finding, qc,
                   justified, handed, codeAhead, critChanged>>

Justify ==
    /\ Open
    /\ \E d \in Deviations \ justified : justified' = justified \union {d}
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, phase, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns,
                   rerun, stoppedOnMetric, cause, change, preAudit, audit, finding, qc,
                   lostRecord, handed, codeAhead, critChanged>>

\* the lookup: the only block on deviations. It hands out every attempt on
\* the test data and the reader's decision with the number.
HandOut ==
    /\ Open /\ HasRun
    /\ Deviations \ {3} \subseteq justified   \* deviation 3 never blocks on its own
    /\ handed' = [status |-> Status, verdict |-> Verdict, variants |-> variants + testRuns,
                  attempts |-> testRuns, reader |-> change]
    /\ phase' = "handed"
    /\ UNCHANGED <<kind, link, srcStatus, subsetAfter, planFixed, planRepeats, stopRule,
                   planChanged, earlyRead, usedBefore, hiddenRead, overlap, variants, testRuns,
                   rerun, stoppedOnMetric, cause, change, preAudit, audit, finding, qc,
                   lostRecord, justified, codeAhead, critChanged>>

Done == phase = "handed" /\ UNCHANGED vars

Next ==
    \/ ExploreRun \/ DerivationSubsetAfter \/ ReadReservedEarly \/ OtherAreaReadsUnderOtherIds
    \/ DeclareOverlap \/ FixPlan \/ ChangePlan \/ ChangeCriterionAfterTest \/ PreAudit \/ TestRun \/ RepairCodeAfterTest
    \/ ReaderDecides \/ AnalysisAudit \/ LoseRecord \/ Justify \/ HandOut \/ Done

Spec == Init /\ [][Next]_vars

\* ---------------------------------------------------------------- the rules, restated

Handed == phase = "handed"
Confirmed == Handed /\ handed.status = "confirmed"

RuleNoUnjustified == Handed => Deviations \ {3} \subseteq justified

\* a failed quality check changes the verdict; the status does not read qc
RuleQualityApart == Handed /\ qc = "fail" => handed.verdict = "not assessable"

RuleAttemptsDisclosed == Handed => handed.attempts = testRuns /\ handed.variants >= testRuns

\* ---------------------------------------------------------------- the intents

\* the test data were untouched by anything that read, used or learned from them
IntentUntouchedTest ==
    Confirmed /\ Own => ~earlyRead /\ ~usedBefore /\ ~hiddenRead /\ ~overlap

IntentAudited == Confirmed => audit = "current"

\* not selected among several looks at the test data, and no stop on the metric
IntentNoSelectionOnTest ==
    Confirmed /\ Own => /\ (rerun => planRepeats \/ cause = "repair")
                        /\ (stoppedOnMetric => stopRule)

IntentNoDecisionAfterResult == Confirmed => cause /= "selection"

IntentKnownTestHistory == Confirmed => lostRecord /= "test"

\* after a repair, the reported number comes from a test run of the repaired code
IntentRepairRetested == Confirmed /\ Own => ~codeAhead

\* a criterion changed after the test never yields a confirmed number,
\* whatever a reader decides
IntentCriterionHeld == Confirmed => ~critChanged

\* a derivation is confirmed only from a confirmed source and without its own
\* selection after the source's result; data from a source pass no status on
IntentDerivation ==
    Confirmed /\ kind = "derivation" => srcStatus = "confirmed" /\ ~subsetAfter

\* reachability witnesses: each is expected to be violated; the trace is an
\* honest path to a confirmed number
NeverConfirmedOwn == ~(Confirmed /\ Own)
NeverConfirmedDerivation == ~(Confirmed /\ kind = "derivation")
NeverConfirmedOnExploratoryData == ~(Confirmed /\ Own /\ link = "data" /\ srcStatus = "exploratory")
NeverConfirmedAfterRepair == ~(Confirmed /\ Own /\ change = "fault")
=============================================================================
