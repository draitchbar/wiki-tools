#!/usr/bin/env bash
# review-record.sh: read the record line that ends a calibration answer
# (record.md), for calibrate.py.
#
#   review-record.sh check <head-sha> < answer
#
# It prints `verdict=<blocked|findings|clear> health=<better|same|worse>`,
# or one problem a line on stderr and exit 1.
#
#   <!-- review-record v=1 head=<sha> rubric=<sha> yes=<ids|none>[ blast=<b>
#   risk=<r>] findings=<F|L><n>:<id>:<state>:<place>,...|none -->   (one line)
#
# Answers are untrusted: only what passed this grammar is ever printed.

LC_ALL=C # a-z means those 26 letters, and emojis are plain bytes
set -u

ids=' B1 B2 B3 B4 T1 T2 T3 S1 S2 S3 S4 S5 D1 D2 D3 D4 H1 H2 H3 H4 H5 G1 '
blasts=' none contributors one-source all-wikis guard irreversible '
risks=' low medium high '
states=' open fixed filed declined withdrawn '

usage() {
  echo 'usage: review-record.sh check <head-sha> < answer' >&2
  exit 2
}

problem() { problems+=("$1"); }

print_problems() { printf 'review-record: %s\n' "${problems[@]}" >&2; }

among() { [[ $1 == *" $2 "* ]]; }

is_sha() { [[ $1 =~ ^[0-9a-f]{7,40}$ ]]; }

# split SEPARATOR TEXT: TEXT's parts in `parts`; fails on an empty one.
split() {
  [[ $1$2$1 != *"$1$1"* ]] && IFS=$1 read -r -a parts <<< "$2"
}

# scan LINE...: the last record line in `record`, and in `health_row` that
# row of the newest guide.
scan() {
  local line
  for line; do
    line=${line%$'\r'}
    case $line in
      '<!-- review-record '*) record=$line ;;
      '## Reviewer guide'*) health_row= ;;
      '| **Code base health**'*) health_row=$line ;;
    esac
  done
}

parse_yes() {
  local id seen=' '
  [ "$1" = none ] && return
  split , "$1" || return
  for id in "${parts[@]}"; do
    among "$ids" "$id" && ! among "$seen" "$id" || return
    seen+="$id "
  done
  yes=$seen
}

parse_findings() {
  local finding seen=' ' findings
  [ "$1" = none ] && return
  split , "$1" || return
  findings=("${parts[@]}")
  for finding in "${findings[@]}"; do
    split : "$finding" && [ "${#parts[@]}" -eq 4 ] || return
    [[ ${parts[0]} =~ ^[FL][1-9][0-9]{0,3}$ ]] && ! among "$seen" "${parts[0]}" || return
    among "$ids" "${parts[1]}" && [ "${parts[1]}" != G1 ] || return
    among "$states" "${parts[2]}" || return
    [[ ${parts[3]} != *[!A-Za-z0-9._/@+-]* ]] || return
    seen+="${parts[0]} "
    finding_ids+=("${parts[1]}")
    finding_states+=("${parts[2]}")
  done
}

parse_value() {
  case $1 in
    v) [ "$2" = 1 ] ;;
    head) is_sha "$2" && head=$2 ;;
    rubric) is_sha "$2" ;;
    yes) parse_yes "$2" ;;
    blast) among "$blasts" "$2" && blast=$2 ;;
    risk) among "$risks" "$2" ;;
    findings) parse_findings "$2" ;;
  esac
}

# parse_record: `record` taken apart; a problem for each value outside the
# grammar, or for the first key that isn't where it belongs.
parse_record() {
  local key keys=(v head rubric yes) words at=2
  yes=' ' head= blast= finding_ids=() finding_states=()
  if [ -z "$record" ]; then
    problem 'no record line'
    return
  fi
  if ! split ' ' "$record"; then
    problem 'malformed record: one space between its parts'
    return
  fi
  words=("${parts[@]}")
  [[ ${words[6]:-} == blast=* ]] && keys+=(blast risk)
  for key in "${keys[@]}" findings; do
    if [[ ${words[at]:-} != "$key="* ]]; then
      problem "malformed record: no $key= in its place"
      return
    fi
    parse_value "$key" "${words[at]#*=}" || problem "malformed record: the value of $key="
    at=$((at + 1))
  done
  [ "${words[*]:at}" = '-->' ] || problem 'malformed record: it must end in --> after findings='
}

# rate: `verdict` and `health` from the answers and the findings.
rate() {
  local i
  verdict=clear health=same
  among "$yes" G1 && health=better
  for i in "${!finding_ids[@]}"; do
    case ${finding_ids[i]}:${finding_states[i]} in
      B?:open) verdict=blocked ;;
      ??:open) [ "$verdict" = blocked ] || verdict=findings ;;
    esac
    case ${finding_ids[i]}:${finding_states[i]} in
      H?:open|H?:filed|H?:declined) health=worse ;;
    esac
  done
}

check_findings() {
  local id i held=' '
  for i in "${!finding_ids[@]}"; do
    case ${finding_states[i]} in open|filed|declined) held+="${finding_ids[i]} " ;; esac
  done
  for id in $yes; do
    [[ $id == [BH]? ]] && ! among "$held" "$id" &&
      problem "$id is answered yes without a finding that is open, filed or declined"
  done
}

check_health_row() {
  local rating
  [ -n "$blast" ] || return
  if [ -z "$health_row" ]; then
    problem "the newest guide has no row for the code base health"
    return
  fi
  rating=${health_row#'| **Code base health**'*'|'}
  rating=${rating%%|*}
  [ "${rating//[!A-Za-z]/}" = "$health" ] ||
    problem "the guide's row for the code base health doesn't say $health, as the answers do"
}

check() {
  local lines record= health_row= problems=()
  mapfile -t lines
  scan "${lines[@]}"
  parse_record
  if [ "${#problems[@]}" -eq 0 ]; then
    rate
    [[ $1 == "$head"* ]] || problem "the record is for commit $head, not $1"
    check_findings
    check_health_row
  fi
  if [ "${#problems[@]}" -gt 0 ]; then
    print_problems
    return 1
  fi
  echo "verdict=$verdict health=$health"
}

case ${1:-}:$# in
  check:2) is_sha "$2" || usage; check "$2" ;;
  *) usage ;;
esac
