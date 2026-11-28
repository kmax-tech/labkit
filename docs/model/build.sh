#!/bin/sh
# Draw the four views of AreaLifecycle.tla on both repeat costs into
# docs/model/charts/LEVEL-LANE/ (chart.mmd, report.md), checking there also the
# comparison with the whole-snapshot model, then check every rule on
# the two-run configs and write each verdict to docs/model/check/CONFIG.txt: low
# with every kind of change on both protocol types, high in two groups of
# changes (README.md, "The full check and its limits").
#
# Inputs (environment):
#   STATECHART  the pstack statechart command, pstack/skills/statechart/scripts/statechart,
#               with CHART_STATES in scripts/ir.ts raised to at least 2500000
#   TLA2TOOLS   tla2tools.jar v1.7.4 (sha256 below)
#   java >= 11 and node >= 22.18 on PATH
#   NODE_OPTIONS  node's options for the charts (default: a 12 GB heap)
# Exits non-zero, naming the cause, when an input is missing or wrong, when a
# chart's report lists a broken or unchecked rule, or when TLC finds an error.
# Writes only under docs/model/charts/ and docs/model/check/; scratch goes to a
# temporary directory that is removed at the end.
set -eu

JAR_SHA256=936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
MIN_CHART_STATES=2500000

die() { echo "model: $*" >&2; exit 1; }

here=$(cd "$(dirname "$0")" && pwd)
[ -n "${STATECHART:-}" ] || die "STATECHART is not set: point it at pstack/skills/statechart/scripts/statechart"
[ -x "$STATECHART" ] || die "STATECHART=$STATECHART is not an executable file"
[ -n "${TLA2TOOLS:-}" ] || die "TLA2TOOLS is not set: point it at tla2tools.jar v1.7.4"
[ -f "$TLA2TOOLS" ] || die "TLA2TOOLS=$TLA2TOOLS does not exist"
sha=$(shasum -a 256 "$TLA2TOOLS" | cut -d' ' -f1)
[ "$sha" = "$JAR_SHA256" ] || die "TLA2TOOLS has sha256 $sha, expected $JAR_SHA256 (v1.7.4)"
JAVA=${JAVA:-$(command -v java)} || die "java is not on PATH"
java_major=$("$JAVA" -version 2>&1 | sed -n 's/.*version "\([0-9]*\).*/\1/p' | head -1)
[ -n "$java_major" ] || die "cannot read the version of $JAVA"
[ "$java_major" -ge 11 ] || die "$JAVA is version $java_major; TLC needs Java 11 or newer"
command -v node >/dev/null || die "node is not on PATH"
node -e 'const [a, b] = process.versions.node.split(".").map(Number); process.exit(a > 22 || (a === 22 && b >= 18) ? 0 : 1)' \
    || die "node is $(node -v); the statechart command needs 22.18 or newer (TypeScript type stripping)"

# The high level-3b chart draws from 2.1 million model states; the command draws
# no chart above CHART_STATES (500 as shipped), and node's default heap is too
# small for it.
ir="$(dirname "$STATECHART")/ir.ts"
limit=$(sed -n 's/^export const CHART_STATES = \([0-9]*\);.*/\1/p' "$ir")
[ -n "$limit" ] || die "no 'export const CHART_STATES = N;' line in $ir"
[ "$limit" -ge "$MIN_CHART_STATES" ] || die "CHART_STATES is $limit in $ir; raise it to $MIN_CHART_STATES"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
NODE_OPTIONS=${NODE_OPTIONS:---max-old-space-size=12288}
export TLA2TOOLS JAVA NODE_OPTIONS

# level name, view file, config suffix
draw() {
    level=$1 view=$2 suffix=$3
    for lane in low high; do
        out="$tmp/$level-$lane"
        (cd "$tmp" && "$STATECHART" "$here/AreaLifecycle.tla" --config "$here/$lane-$suffix.cfg" \
            --view "$here/$view" --out "$out") > "$tmp/$level-$lane.log" 2>&1 \
            || { cat "$tmp/$level-$lane.log" >&2; die "the chart $level-$lane failed (output above)"; }
        [ -f "$out/chart.mmd" ] && [ -f "$out/report.md" ] \
            || die "the chart $level-$lane wrote no chart.mmd or report.md into $out"
        grep -q '^## Rules that hold' "$out/report.md" \
            || die "the report of $level-$lane has no '## Rules that hold' section"
        if grep -q -e '^## Rules that break' -e '^## Rules not checked' "$out/report.md"; then
            cat "$out/report.md" >&2
            die "the chart $level-$lane reports a broken or unchecked rule (report above)"
        fi
        mkdir -p "$here/charts/$level-$lane"
        cp "$out/chart.mmd" "$out/report.md" "$here/charts/$level-$lane/"
        echo "model: charts/$level-$lane: $(sed -n 3p "$out/report.md")"
    done
}

draw 1-overview view-1-overview.ts 1run
draw 2-gates view-2-gates.ts 1run
draw 3a-detail view-3a-detail.ts 1run
draw 3b-changes view-3b-changes.ts 1run-1edit

mkdir -p "$here/check"
for cfg in low-2runs low-2runs-exploratory \
    high-2runs-protocol high-2runs-exploratory-protocol high-2runs-inputs; do
    log="$tmp/tlc-$cfg.log"
    (cd "$tmp" && "$JAVA" -XX:+UseParallelGC -jar "$TLA2TOOLS" -config "$here/$cfg.cfg" \
        -workers auto -metadir "$tmp/meta-$cfg" "$here/AreaLifecycle.tla") > "$log" 2>&1 \
        || { tail -40 "$log" >&2; die "TLC failed on $cfg.cfg (tail above)"; }
    # TLC's states on disk: gigabytes for a high config, so not kept to the end
    rm -rf "$tmp/meta-$cfg"
    grep -q '^Model checking completed. No error has been found.' "$log" \
        || { tail -40 "$log" >&2; die "TLC found an error on $cfg.cfg (tail above)"; }
    states=$(grep -E '^[0-9]+ states generated, [0-9]+ distinct states found' "$log") \
        || die "no state count in TLC's output on $cfg.cfg"
    depth=$(grep '^The depth of the complete state graph search' "$log") \
        || die "no search depth in TLC's output on $cfg.cfg"
    printf '%s\n%s\n%s\n' "$cfg.cfg: every INVARIANT of the config holds." "$states" "$depth" \
        > "$here/check/$cfg.txt"
    echo "model: check/$cfg.txt: $(sed -n 2p "$here/check/$cfg.txt")"
done
