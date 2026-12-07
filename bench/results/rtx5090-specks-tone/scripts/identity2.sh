#!/bin/bash
#   MAIN_BIN=build-of-main identity2.sh WORKDIR BRANCH_BIN
# supplement: tone at 10 bits / 16-bit sources (the other k_tone instantiation), status and messages of single runs
S=$1; A=${MAIN_BIN:?the main build (00985f4)}; B=$2
tot=0; bad=0
run() {  # name dir opts...
  local name=$1 dir=$2; shift 2
  rm -rf $S/ident/oa $S/ident/ob
  $A --batch $dir --outdir $S/ident/oa "$@" >$S/ident/la.txt 2>&1; $B --batch $dir --outdir $S/ident/ob "$@" >$S/ident/lb.txt 2>&1
  local n=0 d=0
  for f in $S/ident/oa/*.avif; do [ -e "$f" ] || continue; n=$((n+1)); cmp -s "$f" "$S/ident/ob/$(basename "$f")" || d=$((d+1)); done
  local nb=$(ls $S/ident/ob/*.avif 2>/dev/null | wc -l)
  [ $nb -ne $n ] && d=$((d+1))
  printf "%-60s %4d files, %d differ\n" "$name" $n $d; tot=$((tot+n)); bad=$((bad+d))
}
J=$S/ident/jpg; P=$S/ident/photo; N=$S/ident/png
run "pages --depth 10 --level 5%,95%,1.1 --negate" $J --depth 10 --level 5%,95%,1.1 --negate
run "pages --yuv 444 --depth 10 --auto-level --gamma 0.9" $J --yuv 444 --depth 10 --auto-level --gamma 0.9
run "PNG/WebP --depth 10 --level 5%,95% --negate" $N --depth 10 --level 5%,95% --negate
run "PNG/WebP --lossless --auto-level" $N --lossless --auto-level
run "photos --gamma 1.3 --grayscale Average" $P --gamma 1.3 --grayscale Average
# single-image runs: status and the messages (timings removed)
n=0; d=0
strip() { sed -E 's/[0-9]+(\.[0-9]+)? ?(ms|s|MB|MP\/s|img\/s|cores|MP)\b/T/g' ; }
files=("$N"/*); mapfile -t jp < <(ls "$J"/*.jpg | head -4); mapfile -t ph < <(ls "$P"/*.jpg | head -3); files+=("${jp[@]}" "${ph[@]}")
for f in "${files[@]}"; do
  for o in "" "--trim --fuzz 10% --skip-blank 50" "--crop 99999x5+0+0" "--auto-level --depth 10" "--resize 1x1!"; do
    n=$((n+1))
    $A "$f" $S/ident/sa.avif $o >$S/ident/ma.txt 2>&1; ea=$?
    $B "$f" $S/ident/sb.avif $o >$S/ident/mb.txt 2>&1; eb=$?
    same=1; [ $ea -eq $eb ] || same=0
    [ "$(strip <$S/ident/ma.txt)" == "$(strip <$S/ident/mb.txt)" ] || same=0
    if [ $ea -eq 0 ]; then cmp -s $S/ident/sa.avif $S/ident/sb.avif || same=0; fi
    [ $same -eq 1 ] || { d=$((d+1)); echo "  differs: $(basename "$f" | tail -c 12) [$o] status $ea/$eb"; }
    rm -f $S/ident/sa.avif $S/ident/sb.avif
  done
done
printf "%-60s %4d runs, %d differ\n" "single-image status, messages and bytes" $n $d; tot=$((tot+n)); bad=$((bad+d))
# a bad option: same status and message
for o in "--level x" "--trim-margin 5" "--gamma 0"; do
  $A $N/$(ls $N | head -1) /dev/null $o >$S/ident/ma.txt 2>&1; ea=$?; $B $N/$(ls $N | head -1) /dev/null $o >$S/ident/mb.txt 2>&1; eb=$?
  printf "%-60s status %d / %d, message %s\n" "bad option: $o" $ea $eb "$(cmp -s <(head -1 $S/ident/ma.txt) <(head -1 $S/ident/mb.txt) && echo same || echo DIFFERENT)"
done
echo "TOTAL $tot, $bad differ"
