#!/bin/bash
# byte identity: main vs branch, without the new options (and with the options main already has)
#   MAIN_BIN=build-of-main identity.sh WORKDIR BRANCH_BIN
# WORKDIR/ident/{jpg,photo,png} and WORKDIR/gamut hold the image sets (see ../README.md)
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
J=$S/ident/jpg; P=$S/ident/photo; G=$S/gamut; N=$S/ident/png
run "pages default" $J
run "pages --yuv 444 --depth 10" $J --yuv 444 --depth 10
run "pages 444 10-bit turbo3 --max-height 2960" $J --yuv 444 --depth 10 --preset turbo3 --max-height 2960
run "pages --crop 1000x1500+77+33" $J --crop 1000x1500+77+33
run "pages --trim --fuzz 10%" $J --trim --fuzz 10%
run "pages trim as a comic converter asks, 444 10-bit" $J --yuv 444 --depth 10 --trim --fuzz 10% --trim-margin 1% --trim-limits 1%,20% --trim-lightness 80 --skip-blank 99
run "pages --level 5%,95%,1.1 --gamma 1.2 --negate" $J --level 5%,95%,1.1 --gamma 1.2 --negate
run "pages --auto-level --yuv 444" $J --auto-level --yuv 444
run "pages --grayscale Rec709Luma --resize 50%" $J --grayscale Rec709Luma --resize 50%
run "photos default" $P
run "photos --preset fast" $P --preset fast
GP_INGEST_DECODER=1 run "photos via CPU route (GP_INGEST_DECODER=1)" $P
run "photos --level 10%,90% --yuv 444" $P --level 10%,90% --yuv 444
run "gamut photos default" $G
run "gamut photos --yuv 444 --depth 10" $G --yuv 444 --depth 10
run "gamut photos --trim --resize 50%" $G --trim --resize 50%
run "PNG/WebP default" $N
run "PNG/WebP --yuv 444 --depth 10" $N --yuv 444 --depth 10
run "PNG/WebP --lossless" $N --lossless
run "PNG/WebP --lossless --ycgco-re" $N --lossless --ycgco-re
run "PNG/WebP --max-size 97x97" $N --max-size 97x97
run "PNG/WebP --trim --fuzz 5% --auto-level --negate" $N --trim --fuzz 5% --auto-level --negate
run "PNG/WebP --lossless --level 5%,95% --gamma 0.8" $N --lossless --level 5%,95% --gamma 0.8
# single-image mode
n=0; d=0
mapfile -t jp < <(ls "$J"/*.jpg | head -3); mapfile -t ph < <(ls "$P"/*.jpg | head -2)
for f in "$N"/*.png "$N"/*.webp "${jp[@]}" "${ph[@]}"; do
  for o in "" "--yuv 444 --depth 10" "--trim --fuzz 10%" "--level 5%,95%"; do n=$((n+1)); $A "$f" $S/ident/sa.avif $o >/dev/null 2>&1; $B "$f" $S/ident/sb.avif $o >/dev/null 2>&1; cmp -s $S/ident/sa.avif $S/ident/sb.avif || d=$((d+1)); done
done
printf "%-60s %4d files, %d differ\n" "single-image mode" $n $d; tot=$((tot+n)); bad=$((bad+d))
echo "TOTAL $tot files, $bad differ"
