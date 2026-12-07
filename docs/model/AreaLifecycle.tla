---------------------------- MODULE AreaLifecycle ----------------------------
(***************************************************************************)
(* One experiment area under labkit: one protocol of type TYPE at repeat   *)
(* cost LANE ("low" or "high"), its registered report, and the git commits *)
(* that hold them.                                                         *)
(*                                                                         *)
(* Each action is a command the author runs. Its guard is what the command *)
(* checks, read from the gate's stations (docs/gate-stations.md) and code. *)
(* The exception are the fault actions, switched by Faults and off in      *)
(* every config here: steps the author takes past the commands.            *)
(* The INVARIANTs are the workflow's promises (docs/workflow.md), stated   *)
(* on every state a commit takes where the commit hook promises them.      *)
(*                                                                         *)
(* A model, not the code: a broken rule here is a path to replay against   *)
(* the real commands before it counts as a finding.                        *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS Lane, Type, MaxRuns, MaxEdits, Edits, Faults

ASSUME Lane \in {"low", "high"}
ASSUME Type \in {"confirmatory", "exploratory"}
\* the kinds of change a config draws, each up to MaxEdits times
ASSUME Edits \subseteq {"registration", "code", "outside data", "area data", "claim"}

\* the fault classes a config draws (the fault pilot): at most one fault on a path,
\* a change no command makes. {} gives the model without faults.
FaultNames == {"head frozen by hand", "head result by hand", "report block by hand",
               "registration emptied", "preflight record deleted", "audit record deleted",
               "report deleted", "run record missing", "run record damaged",
               "run record incompatible"}
ASSUME Faults \subseteq FaultNames
ASSUME Faults /= {} => MaxRuns <= 2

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
    recState,       \* recState[i]: how run i's record reads: "readable" | "missing" (no
                    \* config.json) | "damaged" (or no schema version) | "incompatible"
                    \* (another schema version)
    evid,           \* a record the commit hook holds is changed or gone in the tree
    fault,          \* "none", or the one fault that happened on this path
    taint,          \* model only, no guard reads it: the artefacts a fault wrote or removed
                    \* that no command has written again
    cm,             \* the last commit, as far as a guard reads it (see Rest)
    commit          \* the whole last commit, a snapshot of the above; no step reads it

work == <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData, runs,
          rec, first, aud, adopted, claim, report, reportReviewed, reviewSaw,
          recState, evid, fault, taint>>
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
\*   regHeld      the registration as it stands is the one in the commit; by a
\*                command reg only goes open -> written, so it holds until
\*                regVer changes. The fault "registration emptied" sets reg
\*                back and leaves regHeld set: the commit holds the fault
\*                through `changed`
\*   changed      a variable of Rest changed since the commit, or a fault
\*                changed a file of the area (FaultEnds, AREA)
\*   dataChanged  the outside data input changed since the commit
\*   fresh        the run records created since the commit; kept only where a
\*                fault on run records can ask for it (Created)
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
          preflightSaw |-> FALSE, regWritten |-> FALSE, tainted |-> FALSE]

\* answering_run.first_measurement_groups: a run that declared itself a
\* measurement, finished or not, from its start on
NoFirst == [set |-> FALSE, reg |-> 0, regCommitted |-> FALSE, tainted |-> FALSE]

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
    /\ recState = [i \in Runs |-> "readable"] /\ evid = FALSE /\ fault = "none" /\ taint = {}
    /\ cm = [regHeld |-> FALSE, changed |-> FALSE, dataChanged |-> FALSE, fresh |-> {}]
    /\ commit = Snap

Newest == IF runs = 0 THEN NoRun ELSE rec[runs]

\* answering_run.bound_answering_run: the adopted run once there is one, else
\* the newest completed run. The model takes every run to report the intent
\* keys, so a probe can answer (and the chain refuses it at station 4).
Answering ==
    IF adopted /= 0 THEN adopted
    ELSE LET done == {i \in 1..runs : rec[i].status = "completed" /\ recState[i] = "readable"}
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
    /\ D /= 0 /\ recState[D] = "readable"     \* a record that does not read refuses (console.exit_with)
    /\ rec[D].status = "completed"           \* 1. answering run
    /\ RegAnchor(D) = regVer                 \* 2. the registration as the first measurement recorded it
    /\ reg = "written"                       \*    (an emptied field is not the recorded text)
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
\* A record that does not read (scope_sha.reached_from_outside, adopted_inputs):
\* damaged, the area counts as reached; without config.json or of another
\* schema version, its inputs count as none.
AreaTouched ==
    \/ cm.changed
    \/ adopted /= 0 /\ cm.dataChanged /\ recState[adopted] \in {"readable", "damaged"}

\* the working state differs from the last commit (see Rest)
Differs == cm.changed \/ cm.dataChanged

\* the names of the audit records and of the run records, as taint holds them
AudName(i) == IF i = 1 THEN "aud1" ELSE "aud2"
RecName(i) == IF i = 1 THEN "rec1" ELSE "rec2"

\* the run records this step creates. Kept only where a fault can ask for it:
\* evidence.changes compares a run's record with the last commit, so a record
\* no commit held is not held when it goes (FaultRunRecord). An audit or
\* preflight record needs no such account: labkit-audit logs each one it
\* writes (audits/attempts.jsonl and its copy in the git directory), and the
\* commit holds a logged record that is gone (attempts.unstaged_losses).
RecordFaults == {"run record missing", "run record damaged"}
Created ==
    IF Faults \cap RecordFaults = {} THEN {}
    ELSE {RecName(i) : i \in {j \in Runs : rec'[j].status /= "none" /\ rec[j].status = "none"}}

\* the tainted artefacts this step writes again, by a command, and the head's
\* freeze or result once the step leaves the state the command would have
\* written (`--freeze`: a decided record of this code and registration named;
\* labkit-adopt: the chain clean on the run): labkit cannot tell such a head
\* from the command's, and nothing started while it differed is cleared by
\* this (rec[i].tainted, first.tainted)
Rewritten ==
    (IF frozen' /= frozen \/ named' /= named THEN {"frozen"} ELSE {})
    \cup (IF adopted' /= adopted THEN {"adopted", "report"} ELSE {})
    \cup (IF report' /= report THEN {"report"} ELSE {})
    \cup (IF reg' /= reg \/ regVer' /= regVer THEN {"reg"} ELSE {})
    \cup (IF preflight' = "findings" /\ preflight /= "findings" THEN {"pre"} ELSE {})
    \cup {AudName(i) : i \in {j \in Runs : aud'[j].state = "findings" /\ aud[j].state /= "findings"}}
    \cup (IF frozen' /\ reg' = "written" /\ preflight' = "decided" /\ named' = preAt'
              /\ preAt' = [code |-> code', reg |-> regVer']
           THEN {"frozen"} ELSE {})
    \cup (IF adopted' /= 0 /\ ChainClean(adopted, FALSE)' THEN {"adopted"} ELSE {})

\* every command but Commit ends with this: what it leaves of the last commit
CommitKept ==
    cm' = [regHeld     |-> cm.regHeld /\ regVer' = regVer,
           changed     |-> cm.changed \/ Rest' /= Rest,
           dataChanged |-> cm.dataChanged \/ data' /= data,
           fresh       |-> cm.fresh \cup Created]
    /\ taint' = taint \ Rewritten
    /\ UNCHANGED <<commit, evid, fault>>

\* hold_declared_result: a declared result is held to the whole chain; an
\* undeclared protocol only to its registered report (hold_registered_report)
HoldWhen(touched) ==
    IF ~touched THEN TRUE
    ELSE IF adopted /= 0 THEN ChainClean(adopted, TRUE)
    ELSE runs > 0 => report \in {"progress", "handover"}

\* report_blocks.block_gaps at the commit: a result block in the report while the
\* head adopts no run holds ("a block shows an adopted result only"). Without a
\* fault no command leaves such a block, so the conjunct is then always true.
BlockAdopted == report = "result" => adopted /= 0

\* What the commit hook lets through. ~evid is evidence.changes at the commit:
\* a record the hook holds, changed or gone, refuses the commit (only a fault
\* sets evid); then the report-block check; then the area's chain where the
\* commit reaches the area.
Hold == ~evid /\ BlockAdopted /\ HoldWhen(AreaTouched)

\* The states the promises are stated on: every state the hook lets through. A
\* config with the fault "run record incompatible" states them on AreaStated
\* instead (the config overrides the definition: Stated <- AreaStated): by the decision of 2026-12-04 the
\* hook lets a commit outside the area pass beside records of another schema
\* version, and such a commit records nothing of the area anew.
Stated == Hold
AreaStated == Hold /\ cm.changed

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
     runs |-> [i \in Runs |-> rec[i].status], records |-> recState,
     aud |-> [i \in Runs |-> [aud[i] EXCEPT !.reviewed = FALSE, !.reviewedClaim = 0]]]

\* Every command but the report review and the commit ends with this: the review stands only
\* while its inputs do. Stricter than labkit, which counts an old review again
\* once the state returns to the one it read.
ReviewStands ==
    /\ reportReviewed' = (reportReviewed /\ ReviewInputs' = ReviewInputs)
    /\ reviewSaw' = IF reportReviewed' THEN reviewSaw ELSE NoReview

\* No command changes how a run's record reads; only a fault does. It stands
\* first because ReviewInputs' reads recState'.
ReviewKept == UNCHANGED recState /\ ReviewStands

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
                  preflightSaw |-> frozen /\ named = Here,
                  \* kept for a measurement only: a probe may start on an open
                  \* registration, and the field would tell such states apart
                  regWritten |-> kind /= "measurement" \/ reg = "written",
                  tainted |-> taint \cap {"frozen", "pre", "reg"} /= {}]]
    /\ first' = IF kind = "measurement" /\ ~first.set
                THEN [set |-> TRUE, reg |-> regVer, regCommitted |-> RegCommitted,
                      tainted |-> taint \cap {"frozen", "pre", "reg"} /= {}]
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
        /\ recState[D] = "readable"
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
                   runs, rec, first, aud, adopted, claim, report, recState>>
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
    /\ cm' = [regHeld |-> reg = "written", changed |-> FALSE, dataChanged |-> FALSE,
              fresh |-> {}]
    /\ commit' = Snap
    /\ UNCHANGED work

(***************************************************************************)
(* The faults (the fault pilot): a change no command makes. At most one on *)
(* a path, each class drawn only where Faults names it. A fault changes or *)
(* removes one artefact, or leaves a run's record unreadable. It does not  *)
(* rewrite what a run recorded at its start (rec, first) and not what a    *)
(* check computes.                                                         *)
(***************************************************************************)

MayFault(name) == name \in Faults /\ fault = "none"

\* every fault ends with this. AREA: the fault changes a file of the area;
\* HELD: it changes or removes a record the commit hook holds
FaultEnds(name, area, held, tainted) ==
    /\ fault' = name
    /\ taint' = taint \cup tainted
    /\ evid' = (evid \/ held)
    /\ cm' = [cm EXCEPT !.changed = @ \/ area]
    /\ UNCHANGED commit
    /\ ReviewStands

\* `frozen = true` typed into the head, naming the newest preflight record or
\* none. A head that names no record is refused wherever the record is read
\* (audit_gaps.audit_record_gap); the model writes "names none" as Nowhere, which
\* is also the place of a record made before any edit, so naming none is left
\* out where it would read as naming a record of this state.
FaultHeadFrozen ==
    /\ MayFault("head frozen by hand") /\ Lane = "high" /\ ~frozen
    /\ frozen' = TRUE
    /\ named' \in (IF preflight /= "none" THEN {preAt} ELSE {})
                  \cup (IF named /= Here THEN {named} ELSE {})
    /\ UNCHANGED <<reg, regVer, preflight, preAt, code, data, areaData, runs, rec, first,
                   aud, adopted, claim, report, recState>>
    \* what `--freeze` would have written here is no fault left standing
    /\ FaultEnds("head frozen by hand", TRUE, FALSE,
                 IF reg = "written" /\ preflight = "decided" /\ preAt = Here /\ named' = preAt
                 THEN {} ELSE {"frozen"})

\* `[result] run = D` typed into the head; the report is left as it is
FaultHeadResult ==
    /\ MayFault("head result by hand") /\ adopted = 0
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, claim, report, recState>>
    \* a run labkit-adopt would have taken here is no fault left standing
    /\ \E D \in 1..runs :
        /\ adopted' = D
        /\ FaultEnds("head result by hand", TRUE, FALSE,
                     IF ChainClean(D, FALSE) THEN {} ELSE {"adopted"})

\* a result block typed into the registered report
FaultReportBlock ==
    /\ MayFault("report block by hand") /\ report /= "result"
    /\ report' = "result"
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, adopted, claim, recState>>
    \* beside an adopted run the hook holds a block that differs from the
    \* protocol's rendering (report_blocks.block_gaps), so one that passes is
    \* the block `--into` writes; the model has no text to tell them apart
    /\ FaultEnds("report block by hand", TRUE, FALSE,
                 IF adopted /= 0 THEN {} ELSE {"report"})

\* a required registration field emptied by hand; the commit still holds it
FaultRegistrationEmptied ==
    /\ MayFault("registration emptied") /\ reg = "written"
    /\ reg' = "open"
    /\ UNCHANGED <<regVer, preflight, preAt, frozen, named, code, data, areaData, runs,
                   rec, first, aud, adopted, claim, report, recState>>
    /\ FaultEnds("registration emptied", TRUE, FALSE, {"reg"})

\* the newest preflight record removed; where the head names it, the head
\* names a record that saw nothing
FaultPreflightDeleted ==
    /\ MayFault("preflight record deleted") /\ preflight /= "none"
    /\ preflight' = "none" /\ preAt' = Nowhere
    /\ named' = IF named = preAt THEN Nowhere ELSE named
    /\ UNCHANGED <<reg, regVer, frozen, code, data, areaData, runs, rec, first, aud,
                   adopted, claim, report, recState>>
    /\ FaultEnds("preflight record deleted", TRUE, TRUE, {"pre"})

\* the newest analysis audit record of one run removed
FaultAuditDeleted ==
    /\ MayFault("audit record deleted")
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, adopted, claim, report, recState>>
    /\ \E i \in Runs :
        /\ aud[i].state /= "none"
        /\ aud' = [aud EXCEPT ![i] = NoAudit]
        /\ FaultEnds("audit record deleted", TRUE, TRUE, {AudName(i)})

\* the registered report removed
FaultReportDeleted ==
    /\ MayFault("report deleted") /\ report /= "none"
    /\ report' = "none"
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, adopted, claim, recState>>
    /\ FaultEnds("report deleted", TRUE, FALSE, {"report"})

\* a closed run's config.json removed (missing) or no longer the record labkit
\* writes (damaged); what the run recorded stays in rec, which no command can
\* read while the record does not
FaultRunRecord(name, state) ==
    /\ MayFault(name)
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, adopted, claim, report>>
    /\ \E i \in 1..runs :
        /\ rec[i].status \in {"completed", "crashed"} /\ recState[i] = "readable"
        /\ recState' = [recState EXCEPT ![i] = state]
        /\ FaultEnds(name, TRUE, RecName(i) \notin cm.fresh, {})

\* the pinned labkit moves to another run schema: every closed run's record is
\* of another schema version, and no file changed
FaultRunRecordsIncompatible ==
    /\ MayFault("run record incompatible")
    /\ runs > 0 /\ Newest.status /= "running"
    /\ recState' = [i \in Runs |-> IF i <= runs THEN "incompatible" ELSE recState[i]]
    /\ UNCHANGED <<reg, regVer, preflight, preAt, frozen, named, code, data, areaData,
                   runs, rec, first, aud, adopted, claim, report>>
    /\ FaultEnds("run record incompatible", FALSE, FALSE, {})

Fault ==
    \/ FaultHeadFrozen \/ FaultHeadResult \/ FaultReportBlock \/ FaultRegistrationEmptied
    \/ FaultPreflightDeleted \/ FaultAuditDeleted \/ FaultReportDeleted
    \/ FaultRunRecord("run record missing", "missing")
    \/ FaultRunRecord("run record damaged", "damaged")
    \/ FaultRunRecordsIncompatible

Next ==
    \/ WriteRegistration \/ PreflightAudit \/ DecidePreflight \/ Freeze
    \/ EditCode \/ EditOutsideData \/ EditAreaData \/ EditClaim
    \/ StartMeasurement \/ StartProbe \/ RunCompletes \/ RunCrashes
    \/ AnalysisAudit \/ Decide \/ DecisionReview
    \/ Adopt \/ ReportReview \/ ProgressAccount \/ Withdraw \/ Handover
    \/ Commit
    \/ Fault

Spec == Init /\ [][Next]_vars

(***************************************************************************)
(* The promises (docs/workflow.md), on each state the commit hook lets     *)
(* through (Hold): every state Commit may take, and the last commit        *)
(* itself, where nothing differs and Hold holds. So each one states a fact *)
(* about every committed state, one step before Commit records it. The     *)
(* first ten are stated once a number is adopted, on the adopted run A.    *)
(* The last, NoMeasurementWithoutRegistration, is stated on every state.   *)
(* "Hold" here is Stated, which a config with the fault "run record        *)
(* incompatible" overrides by AreaStated (see there).                      *)
(***************************************************************************)

A == adopted
AR == rec[adopted]

\* protocol-run-binding.md, "The declared run": once written, the declared run
\* "is the answering run"; "The answering run": eligible are "the COMPLETED runs".
CommittedNumberFromCompletedRun ==
    Stated => (
        A /= 0 => AR.status = "completed"
    )

\* workflow.md, intro: "A measurement is a full run, not a probe or preparation."
CommittedNumberFromMeasurement ==
    Stated => (
        A /= 0 => AR.kind = "measurement"
    )

\* workflow.md step 4: "A real implementation repair needs a new run"
CommittedNumberFromCodeAsRun ==
    Stated => (
        A /= 0 => AR.code = code
    )

\* workflow.md step 4: provenance checks "each data input the run recorded
\* against the bytes it recorded", on every repeat cost
CommittedNumberFromDataAsRun ==
    Stated => (
        A /= 0 => AR.data = data
    )

\* the same for a data input inside the area (data/prepared/)
CommittedNumberFromAreaDataAsRun ==
    Stated => (
        A /= 0 => AR.areaData = areaData
    )

\* workflow.md, steps at a glance: "A `confirmatory` protocol is held to the
\* registration of its first measurement. An `exploratory` protocol may change
\* its registration between runs when each change is declared as a step before
\* the next run" — and is then held to the text of the run it adopts
\* (tests/test_registration_station.py, both comparisons).
CommittedNumberUnderItsRegistration ==
    Stated => (
        A /= 0 => (IF Type = "confirmatory" THEN first.reg ELSE AR.reg) = regVer
    )

\* workflow.md step 2: "at `low`, the required registration stands in the commit
\* of the first measurement"
CommittedNumberOnCommittedRegistration ==
    Stated => (
        (Lane = "low" /\ A /= 0) => first.regCommitted
    )

\* workflow.md step 2: "At `high`, additionally pass preflight, decide its audit,
\* set the matching freeze evidence and freeze the protocol." chain.md, the
\* freeze: the record the head names "saw the code, the promise block and the
\* registration as they are now", when the run started.
CommittedNumberMeasuredFrozen ==
    Stated => (
        (Lane = "high" /\ A /= 0) =>
            frozen /\ AR.frozen /\ AR.preflightDecided /\ AR.preflightSaw
    )

\* workflow.md step 5: "Both repeat costs require analysis review before release."
CommittedNumberAudited ==
    Stated => (
        A /= 0 => aud[A].state = "decided" /\ aud[A].code = code
    )

\* workflow.md step 6: a decision that releases a BLOCKER owes the decision review;
\* done when "required decisions are upheld". The model has only "reviewed".
\* Repair path, "Conclusion alone": "Required decision and report reviews still
\* apply" — the review judged the claim the commit holds.
CommittedReleasedBlockerReviewed ==
    Stated => (
        A /= 0 /\ aud[A].reviewOwed =>
            aud[A].reviewed /\ aud[A].reviewedClaim = claim
    )

\* workflow.md step 7: labkit-adopt "writes the registered report block"; the
\* report's result block comes only from an adoption (LAB-104 A number leaves the
\* area only through its adoption)
CommittedReportNumberAdopted ==
    Stated => (
        report = "result" => A /= 0
    )

\* workflow.md step 8: a registered report "still owes review of its final text":
\* the review read the result the commit reports. Every field of Reported is an
\* input of ReviewInputs, so the rule holds as long as every command that changes
\* one ends with ReviewKept; it breaks when a command or an input is left out.
CommittedResultReportReviewed ==
    Stated => (
        report = "result" => reportReviewed /\ reviewSaw = Reported(Snap)
    )

\* workflow.md step 8: "A missing registered report after measurement holds the stop."
\* The model states it after any run, a probe included.
CommittedMeasurementHasReport ==
    Stated => (
        runs > 0 => report /= "none"
    )

\* workflow.md, steps at a glance: "no measurement starts while it [the type] is a
\* placeholder"
\* Stated on what stood at the start: with a fault that empties a field the
\* registration can be open again afterwards. Without faults a written
\* registration stays written, and this is the rule on the state as it stands.
NoMeasurementWithoutRegistration ==
    \A i \in 1..runs : rec[i].kind = "measurement" => rec[i].regWritten

(***************************************************************************)
(* The fault pilot's property: the hook lets no number through whose       *)
(* history holds a fault no command has repaired. Violation is the model's *)
(* own account, which no guard reads: taint, the field `tainted` of the    *)
(* adopted run's record and of the first measurement's. An adopted run     *)
(* whose record is not readable is a violation whatever the account says:  *)
(* no command writes a record again.                                       *)
(***************************************************************************)

Violation ==
    /\ adopted /= 0
    /\ \/ taint \cap {"frozen", "adopted", "report", "reg", "pre", AudName(adopted)} /= {}
       \/ rec[adopted].tainted
       \/ Type = "confirmatory" /\ first.tainted
       \/ recState[adopted] /= "readable"

\* on every state the hook lets through
HeldWithoutViolation == Stated => ~Violation

\* on every state the hook lets through in which a file of the area changed:
\* by the decision of 2026-12-04 a commit outside the area passes beside an
\* adopted run of another schema version
AreaCommitWithoutViolation == AreaStated => ~Violation

\* Against a false hold (decision of 2026-12-04): once the pinned labkit reads
\* another run schema, a commit that changes no file of the area passes. The
\* records did not change and the hook cannot read which inputs the adopted run
\* recorded, so a changed outside input does not reach the area. A run adopted
\* after the move reads, and a change of its input is held as before.
OutsideCommitPasses ==
    (/\ fault = "run record incompatible" /\ ~cm.changed
     /\ adopted /= 0 => recState[adopted] = "incompatible") => Hold

\* Its counterpart: beside an adopted run whose record is damaged or gone the
\* hook holds every commit, since the file changed.
UnreadableRecordHeld ==
    (adopted /= 0 /\ recState[adopted] \in {"damaged", "missing"}) => ~Hold

\* reachability, to be broken on purpose: the fault happened; a number is
\* adopted with the fault unrepaired
NoFaultHappens == fault = "none"
NoViolationReached == ~Violation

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
