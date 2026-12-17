#!/bin/zsh
# Check the model of the record (RunRecord.tla): the model without a fault with
# three runs, each built-in fault with two runs, and the witnesses.
# Needs Java and tla2tools.jar:
#   JAVA (default: java), TLA2TOOLS (default: ~/tools/labkit-model/tla2tools.jar).
# Writes the logs and summary.txt into OUT (default: a new temporary directory).
# Each line of the summary ends in "as expected" or "UNEXPECTED"; the exit
# status is 0 only if all 19 lines are there and none is unexpected. TLC stops
# at the first violation, so a fault line shows which check failed first, not
# that no other would. -deadlock turns TLC's deadlock check off: a state where
# every run is over has no next step by design. A full run takes about two
# minutes on 10 cores.
set -u
cd "${0:A:h}"
J=${JAVA:-java}; T=${TLA2TOOLS:-$HOME/tools/labkit-model/tla2tools.jar}; S=${OUT:-$(mktemp -d)}

# run NAME CFG EXPECTED: EXPECTED is "holds" or the name of the invariant or
# property that must be the first one violated. "holds" counts only with at
# least 1000 distinct states: a model that reaches nothing holds everything.
run() {
  local name=$1 cfg=$2 expected=$3 found verdict states
  rm -rf $S/m-$name
  $J -XX:+UseParallelGC -jar $T -deadlock -config $cfg -metadir $S/m-$name -workers auto RunRecord.tla > $S/$name.log 2>&1
  local code=$?
  found=$(grep -o 'Invariant [A-Za-z]* is violated\|Action property [A-Za-z]* is violated\|No error has been found' $S/$name.log | head -1)
  case $found in
    'No error has been found') found=holds ;;
    *' is violated') found=${${found% is violated}##* } ;;
    *) found="no result (exit $code)" ;;
  esac
  states=$(grep -o '[0-9]* distinct states found' $S/$name.log | tail -1); states=${states%% *}
  if [[ $found != $expected ]]; then verdict="UNEXPECTED, expected $expected"
  elif [[ $found == holds && $code -ne 0 ]]; then verdict="UNEXPECTED, TLC exit $code"
  elif [[ $found != holds && $code -eq 0 ]]; then verdict='UNEXPECTED, TLC exit 0 with a violation'
  elif [[ $found == holds && ${states:-0} -lt 1000 ]]; then verdict='UNEXPECTED, fewer than 1000 states'
  else verdict='as expected'; fi
  echo "$name: $found, ${states:-no} distinct states; $verdict"
}

# mk NAME FAULT [INVARIANT]: the main configuration with two runs and this
# fault; with INVARIANT, only that invariant is checked.
mk() {
  sed -e 's/N = 3/N = 2/' -e "s/Fault = \"none\"/Fault = \"$2\"/" run-record.cfg > $S/$1.cfg
  if [[ $# -eq 3 ]]; then
    sed -i '' -e '/^PROPERTIES/,$d' $S/$1.cfg
    printf "INVARIANTS\n    %s\n" $3 >> $S/$1.cfg
  fi
}

{
run contract run-record.cfg holds
while IFS='|' read -r fault expected; do
  name=fault-${fault// /-}
  mk $name $fault; run $name $S/$name.cfg $expected
done <<'FAULTS'
ask skips checksum|NumberOnlyFromUnchangedRecord
warning after end|FinishedRecordStays
warning blocks start|WarningNeverStopsStart
warning blocks end|WarningNeverStopsEnd
warning blocks ask|WarningNeverRefuses
resolved from unchecked record|ResolvedFromTheTwoRecords
deleted run reads as confirmed|ReferenceConfirmedOnlyIfUnchanged
start holds reference to open run|HeldOnlyFromEndedRun
unconfirmed writer without warning|UnconfirmedWriterWarns
resolved warnings left out|ResolvedFromTheTwoRecords
warnings of an unended run left out|UnendedWarningsShown
FAULTS
for w in NeverHandedOut NeverHandedOutWithWarning NeverResolved NeverShownAsNotConfirmed NeverConfirmedWriter NeverReplacedGone NeverRefusedAsChanged; do
  mk $w none $w; run $w $S/$w.cfg $w    # violated: the state is reachable
done
} | tee $S/summary.txt
echo "logs: $S"
[[ $(grep -c 'as expected$' $S/summary.txt) -eq 19 ]] || exit 1
grep -q UNEXPECTED $S/summary.txt && exit 1
exit 0
