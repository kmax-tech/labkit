----------------------------- MODULE PathNumber -----------------------------
(***************************************************************************)
(* One reported number on the path of docs/notes/2026-12-15-the-path.md,   *)
(* as the design stood on 2026-12-16. A model of the design, not of code:  *)
(* labkit does not implement this path yet.                                *)
(*                                                                         *)
(* Every action is something a person or an agent may do, in any order the *)
(* guards allow; nothing forbids a step, as on the path itself. The record *)
(* holds what labkit sees. Deviations, Status and Verdict compute from the *)
(* record by the rules of the notes. The lookup (HandOut) hands a number   *)
(* out only when every deviation is justified.                             *)
(*                                                                         *)
(* The INVARIANTs come in two kinds. The rules, named Rule..., restate   *)
(* what the notes promise; they check the model against the notes. The   *)
(* intents, named Intent..., state what "confirmed" is meant to guarantee *)
(* in the words of the notes' purpose; a counterexample to an intent is *)
(* a place where the rules let through what the purpose forbids.         *)
(*                                                                         *)
(* The second part models one link of the chain of trust: the number may   *)
(* rest on a source number of another run, as a derivation or as data.     *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS MaxVariants, MaxTestRuns, CrossAreaReads

ASSUME MaxVariants \in 1..3 /\ MaxTestRuns \in 1..3
\* TRUE: a run of another area may read this area's reserved texts; labkit
\* sees that only if identity across areas is settled (plan, open point 2).
ASSUME CrossAreaReads \in BOOLEAN

Devs == 2..9   \* deviation 1 (undisclosed selection) cannot occur: the lookup
               \* always hands out the count of variants with the number.

VARIABLES
    phase,        \* "explore" | "fixed" | "tested" | "handed"
    planFixed,    \* the plan was fixed (station 2)
    planChanged,  \* "no" | "beforeTest" | "afterTest": change of the fixed plan
    earlyRead,    \* a run read the reserved texts before the plan was fixed
    crossRead,    \* a run of another area read them (unseen unless identity is settled)
    overlap,      \* a declared learning set overlaps the declared test set
    variants,     \* recorded measuring runs or evaluations with changed code or settings
    testRuns,     \* runs on the reserved texts
    sameCodeRerun,\* a further test run with unchanged code, data and settings
    change,       \* "none" | "unresolved" | "fault" | "decision": code changed after the test
    preAudit,     \* the pre-run audit ran on the checked state
    audit,        \* "none" | "current" | "stale": the analysis audit on the reported state
    finding,      \* the analysis audit has a finding
    qc,           \* "unknown" | "pass" | "fail": the quality check of the answering run
    recordsOk,    \* no record missing, broken or contradicting
    justified,    \* deviations with a justification
    link,         \* "none" | "derivation" | "data": what the number takes from a source run
    srcStatus,    \* "confirmed" | "exploratory": the source number's status
    handed        \* [status, verdict, variants], "none" until handed out

vars == <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, variants, testRuns,
          sameCodeRerun, change, preAudit, audit, finding, qc, recordsOk, justified,
          link, srcStatus, handed>>

\* ---------------------------------------------------------------- the rules

Deviations ==
    { d \in Devs :
        \/ d = 2 /\ finding
        \/ d = 3 /\ audit /= "current"
        \/ d = 4 /\ ~recordsOk
        \/ d = 5 /\ planFixed /\ ~preAudit
        \/ d = 6 /\ planFixed /\ (earlyRead \/ (crossRead /\ ~CrossAreaReads))
        \/ d = 7 /\ testRuns > 1
        \/ d = 8 /\ planChanged /= "no"
        \/ d = 9 /\ overlap }
\* deviation 6 for a read by another area counts only where labkit can see it:
\* with CrossAreaReads = FALSE identity is assumed settled and the read is seen.

OwnStatus ==
    IF ~planFixed \/ testRuns = 0 THEN "exploratory"
    ELSE IF \/ audit /= "current"
            \/ 6 \in Deviations \/ overlap
            \/ change \in {"unresolved", "decision"}
         THEN "exploratory" ELSE "confirmed"

Status ==
    IF link = "derivation" /\ srcStatus = "exploratory" THEN "exploratory"
    ELSE OwnStatus                      \* "data": the source's status is not inherited

Verdict == IF qc = "fail" THEN "not assessable" ELSE "judged"

HasRun == variants > 0 \/ testRuns > 0

\* ---------------------------------------------------------------- the actions

Init ==
    /\ phase = "explore" /\ planFixed = FALSE /\ planChanged = "no"
    /\ earlyRead = FALSE /\ crossRead = FALSE /\ overlap = FALSE
    /\ variants = 0 /\ testRuns = 0 /\ sameCodeRerun = FALSE /\ change = "none"
    /\ preAudit = FALSE /\ audit = "none" /\ finding = FALSE /\ qc = "unknown"
    /\ recordsOk = TRUE /\ justified = {}
    /\ link \in {"none", "derivation", "data"}
    /\ srcStatus \in {"confirmed", "exploratory"}
    /\ handed = [status |-> "none", verdict |-> "none", variants |-> 0]

Open == phase /= "handed"

ExploreRun ==
    /\ phase = "explore" /\ variants < MaxVariants
    /\ variants' = variants + 1
    /\ audit' = IF audit = "current" THEN "stale" ELSE audit
    /\ qc' \in {"pass", "fail"}
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, testRuns,
                   sameCodeRerun, change, preAudit, finding, recordsOk, justified, link,
                   srcStatus, handed>>

ReadReservedEarly ==
    /\ phase = "explore" /\ ~earlyRead
    /\ earlyRead' = TRUE
    /\ UNCHANGED <<phase, planFixed, planChanged, crossRead, overlap, variants, testRuns,
                   sameCodeRerun, change, preAudit, audit, finding, qc, recordsOk, justified,
                   link, srcStatus, handed>>

OtherAreaReadsReserved ==
    /\ phase \in {"explore", "fixed"} /\ ~crossRead
    /\ crossRead' = TRUE
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, overlap, variants, testRuns,
                   sameCodeRerun, change, preAudit, audit, finding, qc, recordsOk, justified,
                   link, srcStatus, handed>>

DeclareOverlap ==
    /\ Open /\ ~overlap
    /\ overlap' = TRUE
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, variants, testRuns,
                   sameCodeRerun, change, preAudit, audit, finding, qc, recordsOk, justified,
                   link, srcStatus, handed>>

FixPlan ==
    /\ phase = "explore"
    /\ phase' = "fixed" /\ planFixed' = TRUE
    /\ UNCHANGED <<planChanged, earlyRead, crossRead, overlap, variants, testRuns,
                   sameCodeRerun, change, preAudit, audit, finding, qc, recordsOk, justified,
                   link, srcStatus, handed>>

ChangePlan ==
    /\ phase \in {"fixed", "tested"}
    /\ planChanged' = IF phase = "fixed" THEN "beforeTest" ELSE "afterTest"
    \* after the test a change of the plan is a change after the result:
    \* the independent reader classifies it (the path, "Justification")
    /\ change' = IF phase = "tested" THEN "unresolved" ELSE change
    /\ audit' = IF audit = "current" THEN "stale" ELSE audit
    /\ UNCHANGED <<phase, planFixed, earlyRead, crossRead, overlap, variants, testRuns,
                   sameCodeRerun, preAudit, finding, qc, recordsOk, justified, link,
                   srcStatus, handed>>

PreAudit ==
    /\ phase = "fixed" /\ ~preAudit
    /\ preAudit' = TRUE
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, variants,
                   testRuns, sameCodeRerun, change, audit, finding, qc, recordsOk, justified,
                   link, srcStatus, handed>>

\* a test run; a further one after a code change is the repair, without one it is a rerun
TestRun ==
    /\ phase \in {"fixed", "tested"} /\ testRuns < MaxTestRuns
    /\ testRuns' = testRuns + 1 /\ phase' = "tested"
    /\ sameCodeRerun' = (sameCodeRerun \/ (testRuns > 0 /\ change = "none"))
    /\ audit' = IF audit = "current" THEN "stale" ELSE audit
    /\ qc' \in {"pass", "fail"}
    /\ UNCHANGED <<planFixed, planChanged, earlyRead, crossRead, overlap, variants, change,
                   preAudit, finding, recordsOk, justified, link, srcStatus, handed>>

ChangeCodeAfterTest ==
    /\ phase = "tested" /\ change = "none"
    /\ change' = "unresolved"
    /\ audit' = IF audit = "current" THEN "stale" ELSE audit
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, variants,
                   testRuns, sameCodeRerun, preAudit, finding, qc, recordsOk, justified,
                   link, srcStatus, handed>>

ReaderDecides ==
    /\ change = "unresolved"
    /\ change' \in {"fault", "decision"}
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, variants,
                   testRuns, sameCodeRerun, preAudit, audit, finding, qc, recordsOk, justified,
                   link, srcStatus, handed>>

\* once per reported state: enabled only when no audit is current
AnalysisAudit ==
    /\ Open /\ HasRun /\ audit /= "current"
    /\ audit' = "current" /\ finding' \in BOOLEAN
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, variants,
                   testRuns, sameCodeRerun, change, preAudit, qc, recordsOk, justified,
                   link, srcStatus, handed>>

LoseRecord ==
    /\ Open /\ recordsOk
    /\ recordsOk' = FALSE
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, variants,
                   testRuns, sameCodeRerun, change, preAudit, audit, finding, qc, justified,
                   link, srcStatus, handed>>

Justify ==
    /\ Open
    /\ \E d \in Deviations \ justified : justified' = justified \union {d}
    /\ UNCHANGED <<phase, planFixed, planChanged, earlyRead, crossRead, overlap, variants,
                   testRuns, sameCodeRerun, change, preAudit, audit, finding, qc, recordsOk,
                   link, srcStatus, handed>>

\* the lookup: the only block on deviations
HandOut ==
    /\ Open /\ HasRun
    /\ Deviations \subseteq justified
    /\ handed' = [status |-> Status, verdict |-> Verdict, variants |-> variants]
    /\ phase' = "handed"
    /\ UNCHANGED <<planFixed, planChanged, earlyRead, crossRead, overlap, variants, testRuns,
                   sameCodeRerun, change, preAudit, audit, finding, qc, recordsOk, justified,
                   link, srcStatus>>

Done == phase = "handed" /\ UNCHANGED vars

Next ==
    \/ ExploreRun \/ ReadReservedEarly \/ OtherAreaReadsReserved \/ DeclareOverlap
    \/ FixPlan \/ ChangePlan \/ PreAudit \/ TestRun \/ ChangeCodeAfterTest \/ ReaderDecides
    \/ AnalysisAudit \/ LoseRecord \/ Justify \/ HandOut \/ Done

Spec == Init /\ [][Next]_vars

\* ---------------------------------------------------------------- the rules, restated

Handed == phase = "handed"

\* no number leaves the lookup with an unjustified deviation
RuleNoUnjustified == Handed => Deviations \subseteq justified

\* a failed quality check changes the verdict, never the status
RuleQualityApart == Handed /\ qc = "fail" => handed.verdict = "not assessable"

\* a derivation from an exploratory number is exploratory
RuleDerivationInherits ==
    Handed /\ link = "derivation" /\ srcStatus = "exploratory" => handed.status = "exploratory"

\* ---------------------------------------------------------------- the intents

Confirmed == Handed /\ handed.status = "confirmed"

\* "confirmed" means: the plan stood before the test, and the test data were
\* untouched by anything that read or learned from them before the test
IntentUntouchedTest == Confirmed => ~earlyRead /\ ~crossRead /\ ~overlap

\* ... the analysis audit read the reported state
IntentAudited == Confirmed => audit = "current"

\* ... the number was not selected among several looks at the test data:
\* a second test run is allowed only as the repair of a fault in the code
IntentNoSelectionOnTest == Confirmed => ~sameCodeRerun

\* ... nothing decided after the result changed what was measured
IntentNoDecisionAfterResult == Confirmed => change \in {"none", "fault"}

\* reachability: an honest path ends confirmed (expect a counterexample in the
\* config that checks it; the trace is the honest path)
NeverConfirmed == ~Confirmed

\* the analysis audit runs at most once per reported state: it is enabled only
\* while no audit is current, so a justification never starts a second round
=============================================================================
