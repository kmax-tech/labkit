---------------------------- MODULE AreaLifecycle ----------------------------
(***************************************************************************)
(* One experiment area under labkit: one protocol of type TYPE at repeat   *)
(* cost LANE ("low" or "high"), its registered report, and the git commits *)
(* that hold them.                                                         *)
(*                                                                         *)
(* Each action is a command the author runs. Its guard is what the command *)
(* checks, read from the gate's stations (docs/gate-stations.md) and code. *)
(* The INVARIANTs are the workflow's promises (docs/workflow.md), stated   *)
(* on the last commit where the commit hook is what promises them.         *)
(*                                                                         *)
(* A model, not the code: a broken rule here is a path to replay against   *)
(* the real commands before it counts as a finding.                        *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS Lane, Type, MaxRuns, MaxEdits

ASSUME Lane \in {"low", "high"}
ASSUME Type \in {"confirmatory", "exploratory"}

Runs == 1..MaxRuns

VARIABLES
    reg,            \* "open" | "written": the registration fields
    regVer,         \* version of the registration text
    preflight,      \* "none" | "findings" | "decided": the preflight audit (high)
    frozen,         \* the protocol's `frozen = true` (high)
    code,           \* version of the measurement code (area scripts, lib/ helpers)
    data,           \* version of a data input outside the area, not in a promise's scope
    areaData,       \* version of a data input inside the area (data/prepared/)
    runs,           \* number of runs started; run i is the i-th
    rec,            \* rec[i]: what run i was started under, and its status
    first,          \* what the first measurement was started under
    aud,            \* aud[i]: the newest analysis audit record bound to run i
    adopted,        \* 0, or the run the protocol declares as its result
    report,         \* "none" | "progress" | "result" | "handover": the registered report
    reportReviewed, \* the report review of its final text named no claim
    cm              \* the last commit: a snapshot of the above

work == <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec, first,
          aud, adopted, report, reportReviewed>>
vars == <<work, cm>>

Snap == [reg |-> reg, regVer |-> regVer, preflight |-> preflight,
         frozen |-> frozen, code |-> code, data |-> data, areaData |-> areaData,
         runs |-> runs, rec |-> rec, first |-> first, aud |-> aud,
         adopted |-> adopted, report |-> report, reportReviewed |-> reportReviewed]

\* status: "none" | "running" | "completed" | "crashed"
NoRun == [status |-> "none", kind |-> "none", code |-> 0, data |-> 0, areaData |-> 0,
          reg |-> 0, frozen |-> FALSE, regCommitted |-> FALSE, preflightDecided |-> FALSE]

\* answering_run.first_measurement_groups: a run that declared itself a
\* measurement, finished or not, from its start on
NoFirst == [set |-> FALSE, reg |-> 0, regCommitted |-> FALSE]

\* state: "none" | "findings" | "decided"; bound to its run and to the code
NoAudit == [state |-> "none", code |-> 0, reviewOwed |-> FALSE, reviewed |-> FALSE]

Init ==
    /\ reg = "open" /\ regVer = 0 /\ preflight = "none" /\ frozen = FALSE
    /\ code = 0 /\ data = 0 /\ areaData = 0
    /\ runs = 0 /\ rec = [i \in Runs |-> NoRun] /\ first = NoFirst
    /\ aud = [i \in Runs |-> NoAudit]
    /\ adopted = 0 /\ report = "none" /\ reportReviewed = FALSE
    /\ cm = Snap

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
RegCommitted == cm.reg = "written" /\ cm.regVer = regVer

\* start_check.freeze_gate for run_kind = "measurement": an undecided
\* preflight BLOCKER refuses first; then the lane's gaps (_freeze_findings):
\* the committed registration at low, the freeze at high
MeasurementMayStart ==
    /\ preflight /= "findings"
    /\ IF Lane = "low" THEN reg = "written" /\ RegCommitted ELSE frozen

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
    /\ (aud[D].reviewOwed => aud[D].reviewed) \* 7. the review a released BLOCKER owes
    /\ (withReport => report = "result" /\ reportReviewed)   \* 8. report, with its review

\* report_check.hold_changed_paths: the stop and the commit. It runs only for
\* areas the changed paths reach (scope_sha.areas_touched): files in the
\* area, a promise's scope, bound validation, an input the adopted run
\* recorded (adopted_inputs), lib/ or src/ modules the code imports, and a
\* report that registers or cites the protocol.
AreaTouched ==
    \/ [cm EXCEPT !.data = data] /= Snap
    \/ adopted /= 0 /\ data /= cm.data

\* hold_declared_result: a declared result is held to the whole chain; an
\* undeclared protocol only to its registered report (hold_registered_report)
Hold ==
    IF ~AreaTouched THEN TRUE
    ELSE IF adopted /= 0 THEN ChainClean(adopted, TRUE)
    ELSE runs > 0 => report \in {"progress", "handover"}

(***************************************************************************)
(* The commands.                                                           *)
(***************************************************************************)

\* protocol-fill PROTOCOL "field=..."; after a measurement it is a new version
WriteRegistration ==
    /\ IF runs = 0 THEN reg = "open" ELSE regVer < MaxEdits
    /\ reg' = "written"
    /\ regVer' = IF runs > 0 THEN regVer + 1 ELSE regVer
    /\ UNCHANGED <<preflight, frozen, code, data, areaData, runs, rec, first, aud,
                   adopted, report, reportReviewed, cm>>

\* labkit-audit AREA --mode preflight (high): the audit before the freeze
PreflightAudit ==
    /\ Lane = "high" /\ reg = "written" /\ ~frozen /\ preflight = "none"
    /\ preflight' = "findings"
    /\ UNCHANGED <<reg, regVer, frozen, code, data, areaData, runs, rec, first,
                   aud, adopted, report, reportReviewed, cm>>

\* labkit-audit AREA --decide N STATUS on the preflight record
DecidePreflight ==
    /\ preflight = "findings"
    /\ preflight' = "decided"
    /\ UNCHANGED <<reg, regVer, frozen, code, data, areaData, runs, rec, first,
                   aud, adopted, report, reportReviewed, cm>>

\* protocol-fill PROTOCOL --freeze RECORD: preflight clean, its audit decided
Freeze ==
    /\ Lane = "high" /\ reg = "written" /\ preflight = "decided" /\ ~frozen
    /\ frozen' = TRUE
    /\ UNCHANGED <<reg, regVer, preflight, code, data, areaData, runs, rec, first,
                   aud, adopted, report, reportReviewed, cm>>

\* an edit of an area script or of a lib/ helper it imports
EditCode ==
    /\ code < MaxEdits
    /\ code' = code + 1
    /\ UNCHANGED <<reg, regVer, preflight, frozen, data, areaData, runs, rec,
                   first, aud, adopted, report, reportReviewed, cm>>

\* a data file outside the area that the run reads, not declared in scope
EditOutsideData ==
    /\ data < MaxEdits
    /\ data' = data + 1
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, areaData, runs, rec,
                   first, aud, adopted, report, reportReviewed, cm>>

\* a data file inside the area that the run reads (write-protected, lifted on purpose)
EditAreaData ==
    /\ areaData < MaxEdits
    /\ areaData' = areaData + 1
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, runs, rec, first,
                   aud, adopted, report, reportReviewed, cm>>

StartAs(kind) ==
    /\ Newest.status /= "running"
    /\ runs < MaxRuns
    /\ runs' = runs + 1
    /\ rec' = [rec EXCEPT ![runs + 1] =
                 [status |-> "running", kind |-> kind, code |-> code, data |-> data,
                  areaData |-> areaData, reg |-> regVer, frozen |-> frozen,
                  regCommitted |-> RegCommitted, preflightDecided |-> preflight = "decided"]]
    /\ first' = IF kind = "measurement" /\ ~first.set
                THEN [set |-> TRUE, reg |-> regVer, regCommitted |-> RegCommitted]
                ELSE first
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, aud,
                   adopted, report, reportReviewed, cm>>

\* the measuring script with run_kind = "measurement"; runlog's start check
StartMeasurement == MeasurementMayStart /\ StartAs("measurement")

\* the same script with run_kind = "probe": no freeze, no registration owed
StartProbe == StartAs("probe")

RunCompletes ==
    /\ Newest.status = "running"
    /\ rec' = [rec EXCEPT ![runs].status = "completed"]
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs,
                   first, aud, adopted, report, reportReviewed, cm>>

RunCrashes ==
    /\ Newest.status = "running"
    /\ rec' = [rec EXCEPT ![runs].status = "crashed"]
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs,
                   first, aud, adopted, report, reportReviewed, cm>>

\* labkit-audit AREA --mode analysis audits the answering run (it takes no run);
\* earlier undecided findings first
AnalysisAudit ==
    /\ Answering /= 0
    /\ \A i \in Runs : aud[i].state /= "findings"
    /\ aud' = [aud EXCEPT ![Answering] =
                 [state |-> "findings", code |-> code, reviewOwed |-> FALSE, reviewed |-> FALSE]]
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                   first, adopted, report, reportReviewed, cm>>

\* labkit-audit AREA --decide N STATUS; a released BLOCKER owes a review
Decide ==
    \E i \in Runs, owed \in BOOLEAN :
        /\ aud[i].state = "findings"
        /\ aud' = [aud EXCEPT ![i] = [@ EXCEPT !.state = "decided", !.reviewOwed = owed,
                                              !.reviewed = FALSE]]
        /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                       first, adopted, report, reportReviewed, cm>>

\* labkit-audit AREA --review
DecisionReview ==
    \E i \in Runs :
        /\ aud[i].reviewOwed /\ ~aud[i].reviewed
        /\ aud' = [aud EXCEPT ![i].reviewed = TRUE]
        /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                       first, adopted, report, reportReviewed, cm>>

\* labkit-adopt AREA [RUN_ID]: any completed run of the area; step 1 keeps the
\* proposal only when report-check passes on it without the report station;
\* step 2 writes the result block
Adopt ==
    \E D \in 1..runs :
        /\ D /= adopted
        /\ ChainClean(D, FALSE)
        /\ adopted' = D
        /\ report' = "result"
        /\ reportReviewed' = FALSE
        /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                       first, aud, cm>>

\* labkit-audit AREA --report-review REPORT
ReportReview ==
    /\ report = "result" /\ ~reportReviewed
    /\ reportReviewed' = TRUE
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                   first, aud, adopted, report, cm>>

\* protocol-fill PROTOCOL --discuss RUN --into REPORT: the progress account
ProgressAccount ==
    /\ runs > 0 /\ adopted = 0 /\ report /= "progress"
    /\ report' = "progress" /\ reportReviewed' = FALSE
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                   first, aud, adopted, cm>>

\* protocol-fill PROTOCOL --withdraw --into REPORT
Withdraw ==
    /\ adopted /= 0
    /\ adopted' = 0 /\ report' = "none" /\ reportReviewed' = FALSE
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                   first, aud, cm>>

\* protocol-fill PROTOCOL --handover --into REPORT
Handover ==
    /\ runs > 0 /\ adopted = 0 /\ report /= "handover"
    /\ report' = "handover" /\ reportReviewed' = FALSE
    /\ UNCHANGED <<reg, regVer, preflight, frozen, code, data, areaData, runs, rec,
                   first, aud, adopted, cm>>

\* git commit of every change; the pre-commit hook holds
Commit ==
    /\ Snap /= cm
    /\ Hold
    /\ cm' = Snap
    /\ UNCHANGED work

Next ==
    \/ WriteRegistration \/ PreflightAudit \/ DecidePreflight \/ Freeze
    \/ EditCode \/ EditOutsideData \/ EditAreaData
    \/ StartMeasurement \/ StartProbe \/ RunCompletes \/ RunCrashes
    \/ AnalysisAudit \/ Decide \/ DecisionReview
    \/ Adopt \/ ReportReview \/ ProgressAccount \/ Withdraw \/ Handover
    \/ Commit

Spec == Init /\ [][Next]_vars

(***************************************************************************)
(* The promises (docs/workflow.md), on what the last commit holds. The     *)
(* first ten are stated once a number is adopted, on the adopted run A.    *)
(***************************************************************************)

A == cm.adopted
AR == cm.rec[cm.adopted]

\* protocol-run-binding.md, "The declared run": once written, the declared run
\* "is the answering run"; "The answering run": eligible are "the COMPLETED runs".
CommittedNumberFromCompletedRun ==
    A /= 0 => AR.status = "completed"

\* workflow.md, intro: "A measurement is a full run, not a probe or preparation."
CommittedNumberFromMeasurement ==
    A /= 0 => AR.kind = "measurement"

\* workflow.md step 4: "A real implementation repair needs a new run"
CommittedNumberFromCodeAsRun ==
    A /= 0 => AR.code = cm.code

\* workflow.md step 4: provenance checks "each data input the run recorded
\* against the bytes it recorded", on every repeat cost
CommittedNumberFromDataAsRun ==
    A /= 0 => AR.data = cm.data

\* the same for a data input inside the area (data/prepared/)
CommittedNumberFromAreaDataAsRun ==
    A /= 0 => AR.areaData = cm.areaData

\* workflow.md, steps at a glance: "A `confirmatory` protocol is held to the
\* registration of its first measurement. An `exploratory` protocol may change
\* its registration between runs when each change is declared as a step before
\* the next run" — and is then held to the text of the run it adopts
\* (tests/test_registration_station.py, both comparisons).
CommittedNumberUnderItsRegistration ==
    A /= 0 => (IF Type = "confirmatory" THEN cm.first.reg ELSE AR.reg) = cm.regVer

\* workflow.md step 2: "at `low`, the required registration stands in the commit
\* of the first measurement"
CommittedNumberOnCommittedRegistration ==
    (Lane = "low" /\ A /= 0) => cm.first.regCommitted

\* workflow.md step 2: "At `high`, additionally pass preflight, decide its audit,
\* set the matching freeze evidence and freeze the protocol."
CommittedNumberMeasuredFrozen ==
    (Lane = "high" /\ A /= 0) => cm.frozen /\ AR.frozen /\ AR.preflightDecided

\* workflow.md step 5: "Both repeat costs require analysis review before release."
CommittedNumberAudited ==
    A /= 0 => cm.aud[A].state = "decided" /\ cm.aud[A].code = cm.code

\* workflow.md step 6: a decision that releases a BLOCKER owes the decision review;
\* done when "required decisions are upheld". The model has only "reviewed".
CommittedReleasedBlockerReviewed ==
    A /= 0 /\ cm.aud[A].reviewOwed => cm.aud[A].reviewed

\* workflow.md step 7: labkit-adopt "writes the registered report block"; the
\* report's result block comes only from an adoption (LAB-104 A number leaves the
\* area only through its adoption)
CommittedReportNumberAdopted ==
    cm.report = "result" => A /= 0

\* workflow.md step 8: a registered report "still owes review of its final text"
CommittedResultReportReviewed ==
    cm.report = "result" => cm.reportReviewed

\* workflow.md step 8: "A missing registered report after measurement holds the stop."
\* The model states it after any run, a probe included.
CommittedMeasurementHasReport ==
    cm.runs > 0 => cm.report /= "none"

\* workflow.md, steps at a glance: "no measurement starts while it [the type] is a
\* placeholder"
NoMeasurementWithoutRegistration ==
    \A i \in 1..runs : rec[i].kind = "measurement" => reg = "written"

=============================================================================
