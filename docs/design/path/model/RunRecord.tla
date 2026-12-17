----------------------------- MODULE RunRecord -----------------------------
(***************************************************************************)
(* The record of a run, as docs/design/path/record.md states the contract. *)
(* A model of the contract, not of labkit/core/record.py.                  *)
(*                                                                         *)
(* Per run the model holds what lies in the run folder (present, warn,     *)
(* num, out, sum, inRef, replaces) and, apart from it, what happened       *)
(* (life, atEnd). labkit reads only the folder; the invariants compare     *)
(* what labkit answers with what happened.                                 *)
(*                                                                         *)
(* Actions of labkit and the script: Start, ReadAnswer, AddWarning,        *)
(* ReportEnd, Seal, Abort. Action of the author: Delete, a run folder as a *)
(* whole. Changes                                                          *)
(* from outside to a finished record: ChangeNumber, ChangeOutput,          *)
(* RemoveWarning, InsertWarning. Asking for a number changes nothing and   *)
(* is no action: Refusal, InputWriter, ReplacedState and Resolved compute  *)
(* the answer from the folders.                                            *)
(*                                                                         *)
(* A run that continues an earlier one is a Start whose input names that   *)
(* run (inRef); a run that replaces one names it in replaces.              *)
(*                                                                         *)
(* A model answer read from the cache is an input whose reference the      *)
(* record takes while the run is open, not at the start, and whose storing *)
(* run can have started later than the reading run (record.md, section 9): *)
(* ReadAnswer. The record holds that reference under the same rule as at   *)
(* the start. `out` of the storing run stands for its file of answers.     *)
(*                                                                         *)
(* Fault builds one defect into the rules. With "none" every invariant and *)
(* the property hold. Under each other value the one named for it in       *)
(* check-record.sh is the first that TLC reports as violated, which shows  *)
(* that this check can fail; whether the fault breaks others too is not    *)
(* checked. TypeOK has no fault.                                           *)
(*                                                                         *)
(* A run that another run refers to reads as confirmed only if its folder  *)
(* is there, it has ended and its checksum is equal. Only then can one of  *)
(* its warnings count as resolved; the warnings of a run that never ended  *)
(* are shown as not confirmed (record.md, section 6).                      *)
(*                                                                         *)
(* Not modelled: the values of configuration and code; several inputs,     *)
(* outputs or numbers per run, so also a number that is asked for and not  *)
(* in the record; what a warning is about (a warning is its kind alone)    *)
(* and the warning for a dataset that differs from its entered checksum;   *)
(* a folder that is there and does not read; whether an input's bytes      *)
(* differ today from those at the start;                                   *)
(* errors at the start (the run then does not exist) and an error that     *)
(* ends a run without a number, other than as Abort; a                     *)
(* change from outside before the run has ended (the checksum covers the   *)
(* record as it stands at the end); a change to start, inputs or the       *)
(* checksum file (the checksum covers them like warn, num and out);        *)
(* someone who rewrites record and checksum together; the query for the    *)
(* newest finished run. Of section 9: the cache as a second place of an    *)
(* answer's bytes, so also replay and a missing answer; a call that goes   *)
(* past the cache; a stand-in; the models and what a server reports; a run *)
(* that has both an input at the start and an answer read later (the model *)
(* has one reference per run).                                             *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS N, Fault

Faults == {"none",
           "ask skips checksum",
           "warning after end",
           "warning blocks start",
           "warning blocks end",
           "warning blocks ask",
           "resolved from unchecked record",
           "deleted run reads as confirmed",
           "start holds reference to open run",
           "unconfirmed writer without warning",
           "resolved warnings left out",
           "warnings of an unended run left out"}

ASSUME N \in 1..3 /\ Fault \in Faults

Runs == 1..N
NoRun == 0

\* what a check may find, and what labkit notes when a named run does not hold
Found == {"ids shared between splits"}
RefWarn == "named run does not match"
Warnings == Found \union {RefWarn}

NoSum == <<>>

VARIABLES
    life,      \* "none" | "open" | "ended" | "aborted": what happened to the run
    atEnd,     \* the record as it stood when the run ended; NoSum before. Seal writes it
               \* with the same value as sum; unlike sum, nothing changes or deletes it later.
    present,   \* the run folder exists
    warn,      \* the warnings in the folder
    num,       \* "none" | "reported" | "altered": the number in the folder
    out,       \* "none" | "written" | "altered": the output file in the folder
    sum,       \* the checksum in the folder: the record it was computed from; NoSum before the end
    inRef,     \* the run named as writer of the input, and whether the record holds the reference
    replaces   \* the run this run replaces, or NoRun

vars == <<life, atEnd, present, warn, num, out, sum, inRef, replaces>>

Content(r) == <<warn[r], num[r], out[r]>>
Folder(r) == <<present[r], warn[r], num[r], out[r], sum[r], inRef[r], replaces[r]>>

NoRef == [run |-> NoRun, held |-> FALSE]

TypeOK ==
    /\ life \in [Runs -> {"none", "open", "ended", "aborted"}]
    /\ present \in [Runs -> BOOLEAN]
    /\ warn \in [Runs -> SUBSET Warnings]
    /\ num \in [Runs -> {"none", "reported", "altered"}]
    /\ out \in [Runs -> {"none", "written", "altered"}]
    /\ inRef \in [Runs -> [run : Runs \union {NoRun}, held : BOOLEAN]]
    /\ replaces \in [Runs -> Runs \union {NoRun}]

\* ---------------------------------------------------------------- the rules

\* The two switches for the faults "warning blocks start" and "warning blocks
\* end"; without the fault both are TRUE.
CanStart(found) == Fault = "warning blocks start" => found = {}
CanEnd(r) == Fault = "warning blocks end" => warn[r] = {}

\* section 4: the named run recorded these bytes for its output
Recorded(p) == present[p] /\ sum[p] /= NoSum /\ out[p] = sum[p][3]

\* what a run folder shows, in the order of section 8, checks 1 to 3. Check 4
\* needs a second number; check 5 is check 3, since the output lies in the
\* run folder (section 3).
RecordState(p) ==
    IF ~present[p] THEN "gone"
    ELSE IF sum[p] = NoSum THEN "not ended"
    ELSE IF sum[p] /= Content(p) THEN "changed"
    ELSE "unchanged"

Refusal(r) ==
    LET state == RecordState(r)
    IN IF state = "changed" /\ Fault = "ask skips checksum" THEN "none"
       ELSE IF state /= "unchanged" THEN state
       ELSE IF warn[r] /= {} /\ Fault = "warning blocks ask" THEN "has a warning"
       ELSE "none"

HandsOut(r) == Refusal(r) = "none"

\* what the answer says about a run another run refers to (sections 3 and 6)
RefState(p) ==
    LET state == RecordState(p)
    IN IF state = "unchanged" \/ (state = "gone" /\ Fault = "deleted run reads as confirmed")
       THEN "confirmed" ELSE state

InputWriter(r) ==
    IF inRef[r].run = NoRun THEN "not stated"
    ELSE IF ~inRef[r].held THEN "named, does not match"
    ELSE RefState(inRef[r].run)

ReplacedState(r) == IF replaces[r] = NoRun THEN "none" ELSE RefState(replaces[r])

\* section 6: what the replaced run has and this run has not is resolved if
\* the replaced run reads as confirmed, and shown as not confirmed if that
\* run never ended
NotFoundAgain(r) == warn[replaces[r]] \ warn[r]

Resolved(r) ==
    IF replaces[r] = NoRun \/ Fault = "resolved warnings left out" THEN {}
    ELSE IF ReplacedState(r) = "confirmed" \/ Fault = "resolved from unchecked record"
         THEN NotFoundAgain(r)
         ELSE {}

NotConfirmed(r) ==
    IF replaces[r] = NoRun \/ Fault = "warnings of an unended run left out" THEN {}
    ELSE IF ReplacedState(r) = "not ended" THEN NotFoundAgain(r)
    ELSE {}

\* ---------------------------------------------------------------- labkit and the script

Init ==
    /\ life = [r \in Runs |-> "none"]
    /\ atEnd = [r \in Runs |-> NoSum]
    /\ present = [r \in Runs |-> FALSE]
    /\ warn = [r \in Runs |-> {}]
    /\ num = [r \in Runs |-> "none"]
    /\ out = [r \in Runs |-> "none"]
    /\ sum = [r \in Runs |-> NoSum]
    /\ inRef = [r \in Runs |-> NoRef]
    /\ replaces = [r \in Runs |-> NoRun]

\* The record holds a reference to run p only if p has ended and recorded
\* these bytes (sections 4 and 9); a run that is named and not held leaves a
\* warning. The same rule at the start and when an answer is read.
Held(p, same) ==
    /\ p /= NoRun /\ same
    /\ (Recorded(p) \/ Fault = "start holds reference to open run")

Noted(p, same) ==
    IF p /= NoRun /\ ~Held(p, same) /\ Fault /= "unconfirmed writer without warning"
    THEN {RefWarn} ELSE {}

\* Runs start in the order of their numbers; at the start a run can name only
\* an earlier one. `found`: what the checks at the start find. `same`: the input has the
\* bytes the named run recorded.
Startable(r) == life[r] = "none" /\ (IF r = 1 THEN TRUE ELSE life[r - 1] /= "none")

StartWith(r, found) ==
    /\ Startable(r) /\ CanStart(found)
    /\ \E p \in 0..(r - 1), q \in 0..(r - 1), same \in BOOLEAN :
        /\ life' = [life EXCEPT ![r] = "open"]
        /\ present' = [present EXCEPT ![r] = TRUE]
        /\ warn' = [warn EXCEPT ![r] = found \union Noted(p, same)]
        /\ inRef' = [inRef EXCEPT ![r] = [run |-> p, held |-> Held(p, same)]]
        /\ replaces' = [replaces EXCEPT ![r] = q]
    /\ UNCHANGED <<atEnd, num, out, sum>>

Start(r) == \E found \in SUBSET Found : StartWith(r, found)

Writable(r) == present[r] /\ life[r] = "open"

\* section 9: an open run reads an answer that run p stored. p is any other
\* run that has started, also one that started later. Only a run without a
\* reference from its start reads one, since the model has one per run.
ReadAnswer(r) ==
    /\ Writable(r) /\ num[r] = "none" /\ inRef[r] = NoRef
    /\ \E p \in Runs \ {r}, same \in BOOLEAN :
        /\ life[p] /= "none"
        /\ warn' = [warn EXCEPT ![r] = warn[r] \union Noted(p, same)]
        /\ inRef' = [inRef EXCEPT ![r] = [run |-> p, held |-> Held(p, same)]]
    /\ UNCHANGED <<life, atEnd, present, num, out, sum, replaces>>

AddWarning(r) ==
    /\ present[r]
    /\ life[r] = "open" \/ (life[r] = "ended" /\ Fault = "warning after end")
    /\ \E w \in Found \ warn[r] : warn' = [warn EXCEPT ![r] = warn[r] \union {w}]
    /\ UNCHANGED <<life, atEnd, present, num, out, sum, inRef, replaces>>

\* the end comes in two writes: outputs and numbers, then the checksum
ReportEnd(r) ==
    /\ Writable(r) /\ num[r] = "none" /\ CanEnd(r)
    /\ num' = [num EXCEPT ![r] = "reported"]
    /\ out' = [out EXCEPT ![r] = "written"]
    /\ UNCHANGED <<life, atEnd, present, warn, sum, inRef, replaces>>

Seal(r) ==
    /\ Writable(r) /\ num[r] /= "none" /\ CanEnd(r)
    /\ sum' = [sum EXCEPT ![r] = Content(r)]
    /\ atEnd' = [atEnd EXCEPT ![r] = Content(r)]
    /\ life' = [life EXCEPT ![r] = "ended"]
    /\ UNCHANGED <<present, warn, num, out, inRef, replaces>>

Abort(r) ==
    /\ Writable(r)
    /\ life' = [life EXCEPT ![r] = "aborted"]
    /\ UNCHANGED <<atEnd, present, warn, num, out, sum, inRef, replaces>>

\* ---------------------------------------------------------------- the author

\* the whole folder goes, whatever state the run is in; an open run whose
\* folder is gone writes nothing further
Delete(r) ==
    /\ present[r]
    /\ present' = [present EXCEPT ![r] = FALSE]
    /\ warn' = [warn EXCEPT ![r] = {}]
    /\ num' = [num EXCEPT ![r] = "none"]
    /\ out' = [out EXCEPT ![r] = "none"]
    /\ sum' = [sum EXCEPT ![r] = NoSum]
    /\ inRef' = [inRef EXCEPT ![r] = NoRef]
    /\ replaces' = [replaces EXCEPT ![r] = NoRun]
    /\ UNCHANGED <<life, atEnd>>

\* ---------------------------------------------------------------- changes from outside

EndedAndPresent(r) == present[r] /\ life[r] = "ended"

ChangeNumber(r) ==
    /\ EndedAndPresent(r) /\ num[r] = "reported"
    /\ num' = [num EXCEPT ![r] = "altered"]
    /\ UNCHANGED <<life, atEnd, present, warn, out, sum, inRef, replaces>>

ChangeOutput(r) ==
    /\ EndedAndPresent(r) /\ out[r] = "written"
    /\ out' = [out EXCEPT ![r] = "altered"]
    /\ UNCHANGED <<life, atEnd, present, warn, num, sum, inRef, replaces>>

RemoveWarning(r) ==
    /\ EndedAndPresent(r)
    /\ \E w \in warn[r] : warn' = [warn EXCEPT ![r] = warn[r] \ {w}]
    /\ UNCHANGED <<life, atEnd, present, num, out, sum, inRef, replaces>>

InsertWarning(r) ==
    /\ EndedAndPresent(r)
    /\ \E w \in Warnings \ warn[r] : warn' = [warn EXCEPT ![r] = warn[r] \union {w}]
    /\ UNCHANGED <<life, atEnd, present, num, out, sum, inRef, replaces>>

FromOutside(r) == ChangeNumber(r) \/ ChangeOutput(r) \/ RemoveWarning(r) \/ InsertWarning(r)

Next ==
    \E r \in Runs :
        \/ Start(r) \/ ReadAnswer(r) \/ AddWarning(r) \/ ReportEnd(r) \/ Seal(r) \/ Abort(r)
        \/ Delete(r) \/ FromOutside(r)

Spec == Init /\ [][Next]_vars

\* ---------------------------------------------------------------- what the contract promises

\* the run ended, its folder is there, and the record is as it was at the end
EndedAndUnchanged(r) == life[r] = "ended" /\ present[r] /\ Content(r) = atEnd[r]

\* a number goes out only from such a run
NumberOnlyFromUnchangedRecord == \A r \in Runs : HandsOut(r) => EndedAndUnchanged(r)

\* and from every such run: nothing else refuses, in particular no warning
WarningNeverRefuses == \A r \in Runs : EndedAndUnchanged(r) => HandsOut(r)

\* a run that can start does start, whatever its checks find
WarningNeverStopsStart ==
    \A r \in Runs, found \in SUBSET Found : Startable(r) => ENABLED StartWith(r, found)

\* an open run can take its next step towards the end, whatever warnings it has
WarningNeverStopsEnd ==
    \A r \in Runs :
        Writable(r) => IF num[r] = "none" THEN ENABLED ReportEnd(r) ELSE ENABLED Seal(r)

\* no step of labkit or the script alters the folder of a run that has ended
ByLabkit ==
    \E s \in Runs : Start(s) \/ ReadAnswer(s) \/ AddWarning(s) \/ ReportEnd(s) \/ Seal(s) \/ Abort(s)

FinishedRecordStays ==
    [][ByLabkit => \A r \in Runs : life[r] = "ended" => Folder(r)' = Folder(r)]_vars

\* resolved are exactly the warnings the replaced run ended with and this run
\* ended without, and only while the replaced run's record is there and unchanged
ResolvedFromTheTwoRecords ==
    \A r \in Runs : HandsOut(r) /\ replaces[r] /= NoRun =>
        Resolved(r) = IF EndedAndUnchanged(replaces[r])
                      THEN atEnd[replaces[r]][1] \ atEnd[r][1]
                      ELSE {}

\* the warnings of a replaced run that never ended are shown as not confirmed:
\* exactly those this run ended without. The model changes no open record from
\* outside, so warn of such a run is what labkit wrote.
UnendedWarningsShown ==
    \A r \in Runs : HandsOut(r) /\ replaces[r] /= NoRun =>
        NotConfirmed(r) = IF present[replaces[r]] /\ life[replaces[r]] /= "ended"
                          THEN warn[replaces[r]] \ atEnd[r][1]
                          ELSE {}

\* a run another run refers to reads as confirmed only under the checks of its own number
ReferenceConfirmedOnlyIfUnchanged ==
    \A r \in Runs : HandsOut(r) =>
        /\ InputWriter(r) = "confirmed" => EndedAndUnchanged(inRef[r].run)
        /\ ReplacedState(r) = "confirmed" => EndedAndUnchanged(replaces[r])

\* the record holds a reference only to a run that has ended, whether it took
\* the reference at the start or when it read an answer
HeldOnlyFromEndedRun ==
    \A r \in Runs : present[r] /\ inRef[r].held => life[inRef[r].run] = "ended"

\* a run named as writer without the record holding the reference leaves a
\* warning; checked while the run is open, afterwards the checksum covers it
UnconfirmedWriterWarns ==
    \A r \in Runs :
        Writable(r) /\ inRef[r].run /= NoRun /\ ~inRef[r].held => RefWarn \in warn[r]

\* ---------------------------------------------------------------- witnesses
\* each is expected to be violated: the trace shows that the state is reachable

NeverHandedOut == \A r \in Runs : ~HandsOut(r)
NeverHandedOutWithWarning == \A r \in Runs : ~(HandsOut(r) /\ warn[r] /= {})
NeverResolved == \A r \in Runs : ~(HandsOut(r) /\ Resolved(r) /= {})
NeverShownAsNotConfirmed == \A r \in Runs : ~(HandsOut(r) /\ NotConfirmed(r) /= {})
NeverConfirmedWriter == \A r \in Runs : ~(HandsOut(r) /\ InputWriter(r) = "confirmed")
NeverReplacedGone == \A r \in Runs : ~(HandsOut(r) /\ ReplacedState(r) = "gone")
NeverRefusedAsChanged == \A r \in Runs : Refusal(r) /= "changed"
=============================================================================
