#!/bin/zsh
# Check the path model: the main configuration, the expected breaks and the
# four honest witnesses. Needs Java and tla2tools.jar:
#   JAVA (default: java), TLA2TOOLS (default: ~/tools/labkit-model/tla2tools.jar).
# Writes the logs and a summary into OUT (default: a new temporary directory).
# A full run takes about 30 minutes on 10 cores.
set -u
cd "${0:A:h}"
J=${JAVA:-java}; T=${TLA2TOOLS:-$HOME/tools/labkit-model/tla2tools.jar}; S=${OUT:-$(mktemp -d)}
run() { name=$1; cfg=$2; rm -rf $S/m-$name; $J -XX:+UseParallelGC -jar $T -config $cfg -metadir $S/m-$name -workers auto PathNumber.tla > $S/$name.log 2>&1; echo "$name exit=$? $(grep -o 'Invariant [A-Za-z]* is violated\|No error has been found' $S/$name.log | head -1) $(grep -o '[0-9]* distinct states found' $S/$name.log | tail -1)"; }
mk() { sed -e "s/IdentitySettled = TRUE/IdentitySettled = $2/" -e "s/FriendlyReader = FALSE/FriendlyReader = $3/" -e "/^INVARIANTS/,\$d" path-number.cfg > $S/$1.cfg; printf "INVARIANTS\n    %s\n" $4 >> $S/$1.cfg; }
{
run main path-number.cfg                                                       # expected: holds
mk unsettled FALSE FALSE IntentUntouchedTest; run unsettled $S/unsettled.cfg    # expected: violated
mk friendly-sel TRUE TRUE IntentNoSelectionOnTest; run friendly-sel $S/friendly-sel.cfg   # expected: holds
mk friendly-dec TRUE TRUE IntentNoDecisionAfterResult; run friendly-dec $S/friendly-dec.cfg  # expected: violated
mk friendly-crit TRUE TRUE IntentCriterionHeld; run friendly-crit $S/friendly-crit.cfg      # expected: holds
for w in NeverConfirmedOwn NeverConfirmedDerivation NeverConfirmedOnExploratoryData NeverConfirmedAfterRepair; do
  mk $w TRUE FALSE $w; run $w $S/$w.cfg                                        # expected: violated (the path is reachable)
done
} | tee $S/summary.txt
echo "logs: $S"
