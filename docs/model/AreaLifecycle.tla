---------------------------- MODULE AreaLifecycle ----------------------------
(***************************************************************************)
(* One experiment area under labkit: one protocol of type TYPE at repeat   *)
(* cost LANE ("low" or "high"), its registered report, and the git commits *)
(* that hold them.                                                         *)
(*                                                                         *)
(* Each action is a command the author runs. Its guard is what the command *)
(* checks, read from the gate's stations (docs/gate-stations.md) and code. *)
(* The INVARIANTs are the workflow's promises (docs/workflow.md), stated   *)
(* on every state a commit takes where the commit hook promises them.      *)
(*                                                                         *)
(* A model, not the code: a broken rule here is a path to replay against   *)
(* the real commands before it counts as a finding.                        *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS Lane, Type, MaxRuns, MaxEdits, Edits

ASSUME Lane \in {"low", "high"}
ASSUME Type \in {"confirmatory", "exploratory"}
\* the kinds of change a config draws, each up to MaxEdits times
ASSUME Edits \subseteq {"registration", "code", "outside data", "area data", "claim"}

Runs == 1..MaxRuns

VARIABLES
    reg,            \* "open" | "written": the registration fields
    regVer,         \* version of the registration text
    preflight,      \* "none" | "findings" | "decided": the newest preflight record (high)
    preAt,          \* the code and registration the newest preflight record saw
    frozen,         \* the protocol's `frozen = true` (high)
    named,          \* the code and registration the record the head names saw (`preflight_audit`)
    code,           \* version of the measurement code (area scripts, lib/ helpers)
    data,           \* version of a data input outside the area, not in a promise's scope
    areaData,       \* version of a data input inside the area (data/prepared/)
    runs,           \* number of runs started; run i is the i-th
    rec,            \* rec[i]: what run i was started under, and its status
    first,          \* what the first measurement was started under
    aud,            \* aud[i]: the newest analysis audit record bound to run i
    adopted,        \* 0, or the run the protocol declares as its result
    claim,          \* version of the Conclusion, the claim the author makes of the result
    report,         \* "none" | "progress" | "result" | "handover": the registered report
    reportReviewed, \* a report review of exactly this state named no claim
    reviewSaw,      \* what that review read of the result (Reported), else NoReview
    cm,             \* the last commit, as far as a guard reads it (see Rest)
    commit          \* the whole last commit, a snapshot of the above; no step reads it

work == <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData, runs,
          rec, first, aud, adopted, claim, report, reportReviewed, reviewSaw>>
vars == <<work, cm, commit>>
\* what the full check counts (VIEW): `commit` follows the steps and is read by
\* none, so states that differ only in it have the same future
checked == <<work, cm>>

Snap == [reg |-> reg, regVer |-> regVer, preflight |-> preflight, preAt |-> preAt,
         frozen |-> frozen, named |-> named, code |-> code, data |-> data,
         areaData |-> areaData, runs |-> runs, rec |-> rec, first |-> first, aud |-> aud,
         adopted |-> adopted, claim |-> claim, report |-> report,
         reportReviewed |-> reportReviewed, reviewSaw |-> reviewSaw]

\* every variable but the outside data input, which AreaTouched reads apart
Rest == <<reg, regVer, preflight, preAt, frozen, named, code, areaData, runs, rec,
          first, aud, adopted, claim, report, reportReviewed, reviewSaw>>

\* cm holds of the last commit only what a guard reads of it; the promises are
\* stated on each state the hook lets through, before Commit takes it (the end
\* of this module), so no guard or promise needs `commit`. The charts show it,
\* and the comparison at the end checks the flags against it.
\*   regHeld      the registration as it stands is the one in the commit; reg
\*                only goes open -> written, so it holds until regVer changes
\*   changed      a variable of Rest changed since the commit
\*   dataChanged  the outside data input changed since the commit
\* A value that returns to the committed one (Withdraw sets adopted back to 0,
\* the report goes progress -> handover -> progress, a review flag flips back)
\* leaves `changed` set: the state counts as differing though it equals the
\* commit. That adds only commits that record the last commit again, and
\* refuses none (NoCommitRefused at the end): refused would be a commit of the
\* outside data alone, nothing adopted, while the hook fails (runs > 0 and no
\* progress or handover report). Then the last commit that changed more than the
\* outside data had the same runs and report and failed the hook too, and before
\* it there are only commits of the outside data, back to Init with runs = 0.
\* The data input never returns (EditOutsideData counts up).

\* status: "none" | "running" | "completed" | "crashed"
NoRun == [status |-> "none", kind |-> "none", code |-> 0, data |-> 0, areaData |-> 0,
          reg |-> 0, frozen |-> FALSE, regCommitted |-> FALSE, preflightDecided |-> FALSE,
          preflightSaw |-> FALSE]

\* answering_run.first_measurement_groups: a run that declared itself a
\* measurement, finished or not, from its start on
NoFirst == [set |-> FALSE, reg |-> 0, regCommitted |-> FALSE]

\* state: "none" | "findings" | "decided"; bound to its run and to the code.
\* reviewed: a decision review of the decision and the claim as they stand upheld it
\* (reviews.verdicts_on_state); reviewedClaim: the claim that review judged, else 0
NoAudit == [state |-> "none", code |-> 0, reviewOwed |-> FALSE, reviewed |-> FALSE,
            reviewedClaim |-> 0]

\* what a preflight record saw (findings.AuditedState): the code and the registration;
\* the model's one registration version stands for the promise block too
Nowhere == [code |-> 0, reg |-> 0]
Here == [code |-> code, reg |-> regVer]

NoReview == [adopted |-> 0, reg |-> 0, claim |-> 0, aud |-> NoAudit]

Init ==
    /\ reg = "open" /\ regVer = 0 /\ preflight = "none" /\ preAt = Nowhere
    /\ frozen = FALSE /\ named = Nowhere
    /\ code = 0 /\ data = 0 /\ areaData = 0
    /\ runs = 0 /\ rec = [i \in Runs |-> NoRun] /\ first = NoFirst
    /\ aud = [i \in Runs |-> NoAudit]
    /\ adopted = 0 /\ claim = 0 /\ report = "none" /\ reportReviewed = FALSE
    /\ reviewSaw = NoReview
    /\ cm = [regHeld |-> FALSE, changed |-> FALSE, dataChanged |-> FALSE]
    /\ commit = Snap

Newest == IF runs = 0 THEN NoRun ELSE rec[runs]

\* answering_run.bound_answering_run: the adopted run once there is one, else
\* the newest completed run. The model takes every run to report the intent
\* keys, so a probe can answer (and the chain refuses it at station 4).
Answering ==
    IF adopted /= 0 THEN adopted
    ELSE LET done == {i \in 1..runs : rec[i].status = "completed"}
         IN IF done = {} THEN 0 ELSE CHOOSE i \in done : \A j \in done : j <= i

(***************************************************************************)
(* The gates as predicates: checks are pure, they write nothing.           *)
(***************************************************************************)

\* the registration as the last commit holds it (start_check._committed_registration)
RegCommitted == cm.regHeld

\* start_check.freeze_gate for run_kind = "measurement": an undecided
\* preflight BLOCKER refuses first; then the lane's gaps (_freeze_findings).
\* Low: the registration written, and committed for the first measurement —
\* later ones use the first one's binding (_committed_registration).
\* High: the freeze, and the record the head names saw this code and this
\* registration (_audit_line_findings, audit_gaps.audit_record_gap)
MeasurementMayStart ==
    /\ preflight /= "findings"
    /\ IF Lane = "low" THEN reg = "written" /\ (first.set \/ RegCommitted)
       ELSE frozen /\ named = Here

\* registration_station.station_registration: a confirmatory protocol is held
\* to the registration its first measurement recorded, an exploratory one
\* holds each run to its own text
RegAnchor(D) == IF Type = "confirmatory" THEN first.reg ELSE rec[D].reg

\* finalize.finalize_area (labkit/gates/finalize.py) on the answering run D
FinalizeClean(D) ==
    /\ D /= 0 /\ rec[D].status = "completed" \* 1. answering run
    /\ RegAnchor(D) = regVer                 \* 2. the registration as the first measurement recorded it
    /\ rec[D].code = code                    \* 4. the run's code and the declared scopes
    /\ rec[D].data = data                    \* 6. provenance: each recorded input's bytes,
    /\ rec[D].areaData = areaData            \*    on every repeat cost (recorded_bytes_findings)

\* report_check.chain_gaps for a declared run D (labkit/gates/report_check.py);
\* station 1, the declaration, makes D the answering run
ChainClean(D, withReport) ==
    /\ IF Lane = "high"               \* 2. the freeze where the lane owes it,
       THEN frozen                    \*    else the registration committed at the first measurement
       ELSE first.regCommitted
    /\ FinalizeClean(D)               \* 3. finalize
    /\ rec[D].kind = "measurement"    \* 4. full run (runs.unreportable)
    /\ aud[D].state = "decided"       \* 5. analysis: a decided record bound to this run and code
    /\ aud[D].code = code             \*    (audit_gaps.audit_coverage)
    /\ (aud[D].reviewOwed => aud[D].reviewed) \* 7. the review a released BLOCKER owes,
                                              \*    of the decision and the claim as they stand
    /\ (withReport => report = "result" /\ reportReviewed)   \* 8. report, with its review

\* report_check.hold_changed_paths: the stop and the commit. It runs only for
\* areas the changed paths reach (scope_sha.areas_touched): files in the
\* area, a promise's scope, bound validation, an input the adopted run
\* recorded (adopted_inputs), lib/ or src/ modules the code imports, and a
\* report that registers or cites the protocol.
AreaTouched ==
    \/ cm.changed
    \/ adopted /= 0 /\ cm.dataChanged

\* the working state differs from the last commit (see Rest)
Differs == cm.changed \/ cm.dataChanged

\* every command but Commit ends with this: what it leaves of the last commit
CommitKept ==
    cm' = [regHeld     |-> cm.regHeld /\ regVer' = regVer,
           changed     |-> cm.changed \/ Rest' /= Rest,
           dataChanged |-> cm.dataChanged \/ data' /= data]
    /\ UNCHANGED commit

\* hold_declared_result: a declared result is held to the whole chain; an
\* undeclared protocol only to its registered report (hold_registered_report)
HoldWhen(touched) ==
    IF ~touched THEN TRUE
    ELSE IF adopted /= 0 THEN ChainClean(adopted, TRUE)
    ELSE runs > 0 => report \in {"progress", "handover"}

Hold == HoldWhen(AreaTouched)

(***************************************************************************)
(* What a review is bound to. A review counts while what it read stands.   *)
(***************************************************************************)

\* report_hold.review_gap: the fingerprint of what the report review read
\* (report_review_inputs.review_pieces) — the report, the adopted run, the
\* protocol's text, every run of the area in one line, every audit record with
\* its findings and decisions. Not the code, not a data input, not a decision
\* review. labkit's fingerprint also takes the review brief and the runs' metrics,
\* for which the model has no variable.
ReviewInputs ==
    [adopted |-> adopted, report |-> report, reg |-> regVer, claim |-> claim,
     frozen |-> frozen, named |-> named, preflight |-> preflight, preAt |-> preAt,
     runs |-> [i \in Runs |-> rec[i].status],
     aud |-> [i \in Runs |-> [aud[i] EXCEPT !.reviewed = FALSE, !.reviewedClaim = 0]]]

\* Every command but the report review and the commit ends with this: the review stands only
\* while its inputs do. Stricter than labkit, which counts an old review again
\* once the state returns to the one it read.
ReviewKept ==
    /\ reportReviewed' = (reportReviewed /\ ReviewInputs' = ReviewInputs)
    /\ reviewSaw' = IF reportReviewed' THEN reviewSaw ELSE NoReview

\* what the report's result block states, for the rule on the reviewed report:
\* the adopted run, the registration and the claim it is reported under, and the
\* audit decisions on that run
Reported(s) ==
    [adopted |-> s.adopted, reg |-> s.regVer, claim |-> s.claim,
     aud |-> IF s.adopted = 0 THEN NoAudit
             ELSE [s.aud[s.adopted] EXCEPT !.reviewed = FALSE, !.reviewedClaim = 0]]

(***************************************************************************)
(* The commands.                                                           *)
(***************************************************************************)

\* protocol-fill PROTOCOL "field=..."; after a measurement it is a new version
WriteRegistration ==
    /\ IF runs = 0 THEN reg = "open" ELSE "registration" \in Edits /\ regVer < MaxEdits
    /\ reg' = "written"
    /\ regVer' = IF runs > 0 THEN regVer + 1 ELSE regVer
    /\ UNCHANGED <<preflight, preAt, frozen, named, code, data, areaData, runs, rec,
                   first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* labkit-audit AREA --mode preflight (high): the audit before the freeze, and
\* again once the code or the registration is no longer what the newest record saw
PreflightAudit ==
    /\ Lane = "high" /\ reg = "written" /\ preflight /= "findings"
    /\ preflight = "none" \/ preAt /= Here
    /\ preflight' = "findings" /\ preAt' = Here
    /\ UNCHANGED <<reg, regVer, frozen, named, code, data, areaData, runs, rec, first,
                   aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* labkit-audit AREA --decide N STATUS on the preflight record
DecidePreflight ==
    /\ preflight = "findings"
    /\ preflight' = "decided"
    /\ UNCHANGED <<reg, regVer, preAt, frozen, named, code, data, areaData, runs, rec,
                   first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* protocol-fill PROTOCOL --freeze RECORD (audit_gaps.freeze_refusals): the fields
\* written, the record decided and covering this code and registration. It names
\* the record in the head; on a frozen protocol it names a newer one
Freeze ==
    /\ Lane = "high" /\ reg = "written" /\ preflight = "decided" /\ preAt = Here
    /\ ~frozen \/ named /= preAt
    /\ frozen' = TRUE /\ named' = preAt
    /\ UNCHANGED <<reg, regVer, preflight, preAt, code, data, areaData, runs, rec,
                   first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* an edit of an area script or of a lib/ helper it imports
EditCode ==
    /\ "code" \in Edits /\ code < MaxEdits
    /\ code' = code + 1
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, data, areaData, runs,
                   rec, first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* a data file outside the area that the run reads, not declared in scope
EditOutsideData ==
    /\ "outside data" \in Edits /\ data < MaxEdits
    /\ data' = data + 1
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, areaData, runs,
                   rec, first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* a data file inside the area that the run reads (write-protected, lifted on purpose)
EditAreaData ==
    /\ "area data" \in Edits /\ areaData < MaxEdits
    /\ areaData' = areaData + 1
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, runs, rec,
                   first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* protocol-fill PROTOCOL "Conclusion=...": another claim. A decision review judged
\* the claim as it stood (reviews.claim_digest). Drawn only where a review stands:
\* a claim is only ever compared with the one a review judged, so a change
\* before any review reaches no other state and would only use up MaxEdits
EditClaim ==
    /\ "claim" \in Edits /\ claim < MaxEdits
    /\ reportReviewed \/ \E i \in Runs : aud[i].reviewed
    /\ claim' = claim + 1
    /\ aud' = [i \in Runs |-> [aud[i] EXCEPT !.reviewed = FALSE, !.reviewedClaim = 0]]
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, adopted, report>>
    /\ ReviewKept
    /\ CommitKept

StartAs(kind) ==
    /\ Newest.status /= "running"
    /\ runs < MaxRuns
    /\ runs' = runs + 1
    /\ rec' = [rec EXCEPT ![runs + 1] =
                 [status |-> "running", kind |-> kind, code |-> code, data |-> data,
                  areaData |-> areaData, reg |-> regVer, frozen |-> frozen,
                  regCommitted |-> RegCommitted, preflightDecided |-> preflight = "decided",
                  preflightSaw |-> frozen /\ named = Here]]
    /\ first' = IF kind = "measurement" /\ ~first.set
                THEN [set |-> TRUE, reg |-> regVer, regCommitted |-> RegCommitted]
                ELSE first
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* the measuring script with run_kind = "measurement"; runlog's start check
StartMeasurement == MeasurementMayStart /\ StartAs("measurement")

\* the same script with run_kind = "probe": no freeze, no registration owed.
\* Low repeat cost has no separate probe stage and refuses it (start_check)
StartProbe == Lane = "high" /\ StartAs("probe")

RunCompletes ==
    /\ Newest.status = "running"
    /\ rec' = [rec EXCEPT ![runs].status = "completed"]
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

RunCrashes ==
    /\ Newest.status = "running"
    /\ rec' = [rec EXCEPT ![runs].status = "crashed"]
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, first, aud, adopted, claim, report>>
    /\ ReviewKept
    /\ CommitKept

\* labkit-audit AREA --mode analysis [--run RUN_ID]: the answering run, or
\* before an adoption any completed run given with --run
\* (audit_binding.audited_run); earlier undecided findings first
AnalysisAudit ==
    \E D \in 1..runs :
        /\ \/ D = Answering
           \/ adopted = 0 /\ rec[D].status = "completed"
        /\ \A i \in Runs : aud[i].state /= "findings"
        /\ aud' = [aud EXCEPT ![D] =
                     [state |-> "findings", code |-> code, reviewOwed |-> FALSE,
                      reviewed |-> FALSE, reviewedClaim |-> 0]]
        /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data,
                       areaData, runs, rec, first, adopted, claim, report>>
        /\ ReviewKept
        /\ CommitKept

\* labkit-audit AREA --decide N STATUS; a released BLOCKER owes a review
Decide ==
    \E i \in Runs, owed \in BOOLEAN :
        /\ aud[i].state = "findings"
        /\ aud' = [aud EXCEPT ![i] = [@ EXCEPT !.state = "decided", !.reviewOwed = owed,
                                              !.reviewed = FALSE, !.reviewedClaim = 0]]
        /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data,
                       areaData, runs, rec, first, adopted, claim, report>>
        /\ ReviewKept
        /\ CommitKept

\* labkit-audit AREA --review: the decision under the claim as it stands
DecisionReview ==
    \E i \in Runs :
        /\ aud[i].reviewOwed /\ ~aud[i].reviewed
        /\ aud' = [aud EXCEPT ![i] = [@ EXCEPT !.reviewed = TRUE, !.reviewedClaim = claim]]
        /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data,
                       areaData, runs, rec, first, adopted, claim, report>>
        /\ ReviewKept
        /\ CommitKept

\* labkit-adopt AREA [RUN_ID]: any completed run of the area; step 1 keeps the
\* proposal only when report-check passes on it without the report station;
\* step 2 writes the result block
Adopt ==
    \E D \in 1..runs :
        /\ D /= adopted
        /\ ChainClean(D, FALSE)
        /\ adopted' = D
        /\ report' = "result"
        /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data,
                       areaData, runs, rec, first, aud, claim>>
        /\ ReviewKept
        /\ CommitKept

\* labkit-audit AREA --report-review REPORT: a review of exactly this state
ReportReview ==
    /\ report = "result" /\ ~reportReviewed
    /\ reportReviewed' = TRUE
    /\ reviewSaw' = Reported(Snap)
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, adopted, claim, report>>
    /\ CommitKept

\* protocol-fill PROTOCOL --discuss RUN --into REPORT: the progress account
ProgressAccount ==
    /\ runs > 0 /\ adopted = 0 /\ report /= "progress"
    /\ report' = "progress"
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, adopted, claim>>
    /\ ReviewKept
    /\ CommitKept

\* protocol-fill PROTOCOL --withdraw --into REPORT
Withdraw ==
    /\ adopted /= 0
    /\ adopted' = 0 /\ report' = "none"
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, claim>>
    /\ ReviewKept
    /\ CommitKept

\* protocol-fill PROTOCOL --handover --into REPORT
Handover ==
    /\ runs > 0 /\ adopted = 0 /\ report /= "handover"
    /\ report' = "handover"
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, adopted, claim>>
    /\ ReviewKept
    /\ CommitKept

\* git commit of every change; the pre-commit hook holds
Commit ==
    /\ Differs
    /\ Hold
    /\ cm' = [regHeld |-> reg = "written", changed |-> FALSE, dataChanged |-> FALSE]
    /\ commit' = Snap
    /\ UNCHANGED work

Next ==
    \/ WriteRegistration \/ PreflightAudit \/ DecidePreflight \/ Freeze
    \/ EditCode \/ EditOutsideData \/ EditAreaData \/ EditClaim
    \/ StartMeasurement \/ StartProbe \/ RunCompletes \/ RunCrashes
    \/ AnalysisAudit \/ Decide \/ DecisionReview
    \/ Adopt \/ ReportReview \/ ProgressAccount \/ Withdraw \/ Handover
    \/ Commit

Spec == Init /\ [][Next]_vars

(***************************************************************************)
(* The promises (docs/workflow.md), on each state the commit hook lets     *)
(* through (Hold): every state Commit may take, and the last commit        *)
(* itself, where nothing differs and Hold holds. So each one states a fact *)
(* about every committed state, one step before Commit records it. The     *)
(* first ten are stated once a number is adopted, on the adopted run A.    *)
(***************************************************************************)

A == adopted
AR == rec[adopted]

\* protocol-run-binding.md, "The declared run": once written, the declared run
\* "is the answering run"; "The answering run": eligible are "the COMPLETED runs".
CommittedNumberFromCompletedRun ==
    Hold => (
        A /= 0 => AR.status = "completed"
    )

\* workflow.md, intro: "A measurement is a full run, not a probe or preparation."
CommittedNumberFromMeasurement ==
    Hold => (
        A /= 0 => AR.kind = "measurement"
    )

\* workflow.md step 4: "A real implementation repair needs a new run"
CommittedNumberFromCodeAsRun ==
    Hold => (
        A /= 0 => AR.code = code
    )

\* workflow.md step 4: provenance checks "each data input the run recorded
\* against the bytes it recorded", on every repeat cost
CommittedNumberFromDataAsRun ==
    Hold => (
        A /= 0 => AR.data = data
    )

\* the same for a data input inside the area (data/prepared/)
CommittedNumberFromAreaDataAsRun ==
    Hold => (
        A /= 0 => AR.areaData = areaData
    )

\* workflow.md, steps at a glance: "A `confirmatory` protocol is held to the
\* registration of its first measurement. An `exploratory` protocol may change
\* its registration between runs when each change is declared as a step before
\* the next run" — and is then held to the text of the run it adopts
\* (tests/test_registration_station.py, both comparisons).
CommittedNumberUnderItsRegistration ==
    Hold => (
        A /= 0 => (IF Type = "confirmatory" THEN first.reg ELSE AR.reg) = regVer
    )

\* workflow.md step 2: "at `low`, the required registration stands in the commit
\* of the first measurement"
CommittedNumberOnCommittedRegistration ==
    Hold => (
        (Lane = "low" /\ A /= 0) => first.regCommitted
    )

\* workflow.md step 2: "At `high`, additionally pass preflight, decide its audit,
\* set the matching freeze evidence and freeze the protocol." chain.md, the
\* freeze: the record the head names "saw the code, the promise block and the
\* registration as they are now", when the run started.
CommittedNumberMeasuredFrozen ==
    Hold => (
        (Lane = "high" /\ A /= 0) =>
            frozen /\ AR.frozen /\ AR.preflightDecided /\ AR.preflightSaw
    )

\* workflow.md step 5: "Both repeat costs require analysis review before release."
CommittedNumberAudited ==
    Hold => (
        A /= 0 => aud[A].state = "decided" /\ aud[A].code = code
    )

\* workflow.md step 6: a decision that releases a BLOCKER owes the decision review;
\* done when "required decisions are upheld". The model has only "reviewed".
\* Repair path, "Conclusion alone": "Required decision and report reviews still
\* apply" — the review judged the claim the commit holds.
CommittedReleasedBlockerReviewed ==
    Hold => (
        A /= 0 /\ aud[A].reviewOwed =>
            aud[A].reviewed /\ aud[A].reviewedClaim = claim
    )

\* workflow.md step 7: labkit-adopt "writes the registered report block"; the
\* report's result block comes only from an adoption (LAB-104 A number leaves the
\* area only through its adoption)
CommittedReportNumberAdopted ==
    Hold => (
        report = "result" => A /= 0
    )

\* workflow.md step 8: a registered report "still owes review of its final text":
\* the review read the result the commit reports. Every field of Reported is an
\* input of ReviewInputs, so the rule holds as long as every command that changes
\* one ends with ReviewKept; it breaks when a command or an input is left out.
CommittedResultReportReviewed ==
    Hold => (
        report = "result" => reportReviewed /\ reviewSaw = Reported(Snap)
    )

\* workflow.md step 8: "A missing registered report after measurement holds the stop."
\* The model states it after any run, a probe included.
CommittedMeasurementHasReport ==
    Hold => (
        runs > 0 => report /= "none"
    )

\* workflow.md, steps at a glance: "no measurement starts while it [the type] is a
\* placeholder"
NoMeasurementWithoutRegistration ==
    \A i \in 1..runs : rec[i].kind = "measurement" => reg = "written"

(***************************************************************************)
(* The whole-snapshot model: the earlier form of this module, which kept   *)
(* the whole last commit as `cm`, read it in its guards and stated the     *)
(* promises on it. Here its guards read `commit`.                          *)
(***************************************************************************)

WholeRegCommitted == commit.reg = "written" /\ commit.regVer = regVer

WholeAreaTouched ==
    \/ [commit EXCEPT !.data = data] /= Snap
    \/ adopted /= 0 /\ data /= commit.data

\* the whole-snapshot model's Commit is enabled
WholeCommitAllowed == Snap /= commit /\ HoldWhen(WholeAreaTouched)

(***************************************************************************)
(* The comparison with the whole-snapshot model, checked on the configs    *)
(* the charts draw. The commands read the last commit only through         *)
(* RegCommitted (SameRegistrationCommitted). Every commit the              *)
(* whole-snapshot model takes is one here (NoCommitRefused), and every     *)
(* commit here is one of it or records the last commit again               *)
(* (HeldStateIsCommitted). So both reach the same working states with the  *)
(* same last commits. And the states Hold lets through, on which the       *)
(* promises are stated here, are the last commits on which the             *)
(* whole-snapshot model stated them.                                       *)
(***************************************************************************)

\* the registration counts as committed exactly when the whole commit holds it
SameRegistrationCommitted == RegCommitted = WholeRegCommitted

\* every commit the whole-snapshot model takes is one here: something differs, the hook passes
NoCommitRefused == WholeCommitAllowed => Differs /\ Hold

\* a state Hold lets through is the last commit, or one the whole-snapshot model commits
HeldStateIsCommitted == Hold => Snap = commit \/ WholeCommitAllowed

=============================================================================
