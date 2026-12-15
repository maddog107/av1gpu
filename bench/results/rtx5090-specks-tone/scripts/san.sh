#!/bin/bash
# compute-sanitizer over the new paths: memcheck and synccheck on every kernel, racecheck on the changed kernels
#   san.sh BIN DIR (DIR: the images, list.txt)
B=$1; D=$2; CS=/usr/local/cuda/bin/compute-sanitizer; O=$(mktemp -d)
T="--trim --fuzz 10% --trim-specks 4"
sets=("$T" "$T --yuv 444" "$T --depth 10" "$T --lossless" "--trim --trim-specks 1 --trim-margin 1% --skip-blank 99" "--trim --fuzz 3% --trim-specks 33"
      "--trim --trim-specks 10%" "--brightness-contrast 10x20 --sigmoidal-contrast 5 --modulate 105,110,95" "--brightness-contrast 10x20 --sigmoidal-contrast 5 --modulate 105,110,95 --depth 10"
      "$T --modulate 80,150,30 --resize 50% --grayscale Rec709Luma" "--modulate 120 --lossless")
n=0; bad=0
one() {  # tool kind args...
  local tool=$1; shift
  local extra=""
  [ $tool = racecheck ] && extra="--kernel-name kns=k_speck --kernel-name kns=k_trim_measure --kernel-name kns=k_tone"
  out=$($CS --tool $tool $extra --error-exitcode 99 "$@" 2>&1); st=$?
  n=$((n+1))
  errs=$(echo "$out" | grep -E "ERROR SUMMARY|RACECHECK SUMMARY" | tail -1)
  if [ $st -eq 99 ] || ! echo "$errs" | grep -qE " 0 (errors|hazards)"; then bad=$((bad+1)); echo "  $tool status $st: $errs :: $*" | cut -c1-300; fi
}
for tool in ${TOOLS:-memcheck synccheck racecheck}; do
  b0=$bad; n0=$n
  for s in "${sets[@]}"; do
    one $tool $B --batch $D/list.txt --outdir $O/b $s
    for f in dusty.png dusty16.png s1x1.png s5x7.png dusty420.jpg; do one $tool $B $D/$f $O/o.avif $s; done
  done
  one $tool $B --batch $D/list.txt --identify $T
  one $tool $B $D/dusty.png --identify $T --trim-margin 5
  echo "$tool: $((n-n0)) runs, $((bad-b0)) with errors"
done
rm -rf $O
