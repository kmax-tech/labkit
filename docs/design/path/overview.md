# Working on the path: the picture on one page

> Design overview, 2026-12-17. Nothing is built, and the commands have no names yet. The page summarises what the author decided in [the path](../../notes/2026-12-15-the-path.md) and [the code of an area and the way to the paper](../../notes/2026-12-16-area-and-report-design.md); where it differs from them, they hold. The section "The floor" is a proposal the author has not decided.

## The idea

labkit describes one way a number gets from a first idea into a paper. While you work, labkit records what happens and warns; it stops nothing. When you ask for a number for the paper, labkit compares the record with the way and answers with the number, its status and everything that deviated. It refuses in two cases only: the number cannot be recomputed from a recorded run, or a deviation has no written reason.

So there is one list of what is allowed, and one way out for everything else: write down why. Today's separate ways out (repair, hand-over, discussion, withdrawal, replacement) go away.

## What you do and what labkit does

| Step                  | You                                                                                                                                                                                                         | labkit                                                                            | labkit warns when                                            |
|-----------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|--------------------------------------------------------------|
| 1. Explore            | keep a short working note; run as often as you like; change question, data and method freely                                                                                                                | records every run: commit, configuration, inputs, outputs                         | a run has no working note; a run reads a reserved text       |
| 2. Fix the plan       | write the hypothesis, the analysis, the criterion, the reserved test texts, how the answering number is formed and when collecting stops; check the code (values by hand, a small trial, the pre-run audit) | freezes the plan and the configuration values it fixes; records the checked state | a change makes part of the checked state invalid             |
| 3. Test               | run once on the reserved texts; write "answered by run X" into the plan                                                                                                                                     | records the test run and whether it matches the plan and the checked state        | the test starts without the pre-run audit; a second test run |
| 4. Ask for the number | start the analysis audit on your sentence about the number; ask the lookup for the number; write a reason for each deviation it lists                                                                       | computes the status from the record; lists the deviations; answers or refuses     | —                                                            |
| 5. Write the paper    | a script of the paper's repository takes each number through the lookup and writes macros (`numbers.tex`); the text uses the macros                                                                         | nothing: labkit does not read the paper                                           | —                                                            |

There are two paths through these steps. A **confirmed** number passes steps 1 to 4. An **exploratory** number goes from step 1 straight to step 4. The short path is allowed and is no deviation; it is the normal case under time pressure and with very little data. The paper labels its number "exploratory".

A warning never holds a run up. It says, at the moment something happens, what the lookup will later list, so that you can still change course.

## What comes back with a number

The lookup answers one question: for an area, a named metric and its selection, what is the value and how did it come about? The block below shows the parts of an answer for a number on the short path. The layout is an illustration; the format is not designed.

```
area stance · metric macro_f1 · model B · set dev
value        0.71    run 2026-12-20-a, commit 3f2a9c1
status       exploratory: no fixed plan; analysis unchecked
criterion    met (>= 0.70)
variants     best of 6, chosen by the result
deviations   3: the analysis audit has not run on this state
earlier use  none
```

The status is computed, never chosen. To report this number as confirmed, you would fix a plan, test once on texts that nothing has read or learned from, and let the analysis audit run on the reported state. No reason you write turns "exploratory" into "confirmed": a reason explains a deviation, it does not replace the missing evidence.

## Who decides what

| Question                                                                                                   | Who decides                                       | How firm the answer is                                                       |
|------------------------------------------------------------------------------------------------------------|---------------------------------------------------|------------------------------------------------------------------------------|
| Can the number be recomputed? Which status? How many variants? Does every deviation have a reason?         | labkit, from the record                           | exact                                                                        |
| Does the code compute what the plan and the sentence say? Does the sentence claim more than the runs show? | the audits (agents), once per reported state      | an opinion with evidence; a finding needs a reason, there is no second round |
| After a change that followed the test result: a fault in the code, or a decision after the result?         | an independent reader who did not make the change | a judgement, recorded with what the reader was given                         |
| Is a reason good? Does the paper print what the lookup answered?                                           | the readers of the paper                          | outside labkit                                                               |

labkit does not judge whether a reason is good. It makes sure that no number leaves the lookup without its deviations and their reasons.

## The floor (proposal, not decided)

One can always demand more reproducibility: was the server's model version the same, did the remote machine run exactly the recorded code, was a checksum computed too late. Two agents asked whether a run is "really" reproducible will also disagree, because each sets its own level of strictness. A rule that depends on that level is not clear.

The proposal is therefore a floor: five statements that hold for every number the lookup hands out, each decided by labkit from the record and by no opinion. Everything above the floor is disclosed with the number and refuses nothing.

1. **A recorded run produced it.** The number is an output of code that ran, stored by a recorded run. No number is typed by hand.
2. **Its origin is known.** The record names the commit, the configuration and the inputs of that run by checksum, and a run that reads another run's outputs names them the same way. labkit compares checksums along this chain and runs nothing again. Recomputing is a separate step one may take; it is no condition for a number.
3. **Every measurement is recorded.** So the number of attempts is known, and "best of 20" cannot appear as "one run".
4. **The status is computed.** "Confirmed" and "exploratory" follow from the record, not from a field someone fills in.
5. **Nothing leaves silently.** Every deviation is handed out with the number, each with its written reason; without the reason the number is not handed out.

What the floor does not state, labkit does not define and does not claim. It records these facts where a run knows them, and a missing one never refuses a number:

- whether calling the model again returns the same answers;
- which model version the server ran;
- whether a remote machine executed exactly the recorded commit;
- when a checksum was computed;
- deliberate manipulation of labkit, of the record or of the git history.

## What follows for the design

- **The contract of the record is the test of simplicity.** Each rule must be decidable from one kind of entry in the record. When a rule needs more, the rule is simplified and the contract stays as it is.
- **Undefined is allowed.** A case the rules do not name is not forbidden and gets no special path. It either shows as one of the listed deviations, or labkit says nothing about it.
- **The inventory comes early and coarse.** One line per gate and per way out of today's labkit: covered by the path, needs a reason of its own, or dropped. That shows how much code goes before any line is written.
