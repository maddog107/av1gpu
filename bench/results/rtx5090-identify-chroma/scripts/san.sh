#!/bin/bash
# compute-sanitizer over --identify-chroma: memcheck and synccheck on every kernel, racecheck on k_chroma_hist
#   san.sh BIN DIR (DIR: small images of every kind)
B=$1; D=$2; CS=/usr/local/cuda-13.4/bin/compute-sanitizer
sets=("" "--yuv 444" "--depth 10" "--yuv 444 --depth 10" "--lossless" "--lossless --ycgco-re" "--trim --fuzz 10% --trim-specks 4" "--trim --fuzz 5% --depth 10")
n=0; bad=0
one() {
  local tool=$1; shift; local extra=""
  [ $tool = initcheck ] && export GP_INGEST_DECODER=1 || unset GP_INGEST_DECODER   # (initcheck does not see nvJPEG's writes)
  [ $tool = racecheck ] && extra="--kernel-name kns=k_chroma_hist"
  out=$($CS --tool $tool $extra --error-exitcode 99 "$@" 2>&1); st=$?; n=$((n+1))
  errs=$(echo "$out" | grep -E "ERROR SUMMARY|RACECHECK SUMMARY" | tail -1)
  if [ $st -ne 0 ] || ! echo "$errs" | grep -qE " 0 (errors|hazards)"; then bad=$((bad+1)); echo "  $tool status $st: $errs :: $*" | cut -c1-300; fi
}
for tool in memcheck synccheck initcheck racecheck; do
  b0=$bad; n0=$n
  for s in "${sets[@]}"; do
    one $tool $B --batch $D --identify --identify-chroma $s
    for f in $(ls $D/*); do
      case "$f $s" in *.jpg*--lossless*|*/gray.png*--ycgco-re*) continue;; esac   # (refused, as on main)
      one $tool $B $f --identify --identify-chroma $s
    done
  done
  echo "$tool: $((n-n0)) runs, $((bad-b0)) with errors"
done
[ $bad -eq 0 ]
