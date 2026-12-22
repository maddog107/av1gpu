#!/bin/bash
# --identify without --identify-chroma: the same lines as the base build's, every option of --identify
#   MAIN_BIN=base identity_identify.sh BRANCH_BIN DIR...
A=${MAIN_BIN:?}; B=$1; shift; tot=0; bad=0; T=$(mktemp -d)
for d in "$@"; do for o in "" "--trim --fuzz 10%" "--trim --fuzz 10% --trim-specks 4 --trim-margin 1% --trim-limits 1%,20% --trim-lightness 80 --skip-blank 99" "--yuv 444 --depth 10 --trim" "--crop 900x900+50+50 --trim"; do
  $A --batch $d --identify $o 2>/dev/null | sort >$T/a; $B --batch $d --identify $o 2>/dev/null | sort >$T/b
  n=$(wc -l <$T/a); x=$(diff $T/a $T/b | grep -c '^[<>]'); [ $n -gt 0 ] || x=999
  printf "%-12s %-110s %5d lines, %d differ\n" "$(basename $d)" "--identify $o" $n $x; tot=$((tot+n)); bad=$((bad+x))
  # with the option: the same lines once the two fields are taken out
  $B --batch $d --identify --identify-chroma $o 2>/dev/null | sed -E 's/,"chroma_p99":[0-9]+,"chroma_max":[0-9]+//' | sort >$T/b
  x=$(diff $T/a $T/b | grep -c '^[<>]'); printf "%-12s %-110s %5d lines, %d differ\n" "" "  + --identify-chroma, its two fields removed" $n $x; tot=$((tot+n)); bad=$((bad+x))
done; done
echo "TOTAL $tot lines, $bad differ"; rm -rf $T
