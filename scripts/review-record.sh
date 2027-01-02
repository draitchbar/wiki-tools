#!/usr/bin/env bash
# review-record.sh: read the record line that ends a review's comment.
#
#   review-record.sh check <head-sha> < comments   the judge's, oldest first
#   review-record.sh table <pr>...                 a Markdown row for each
#
# check prints `verdict=<blocked|findings|clear> health=<better|same|worse>`,
# or one problem a line on stderr and exit 1. table joins each pull request's
# record with the answers comment, through gh; a dash is a missing value.
#
#   <!-- review-record v=1 head=<sha> rubric=<sha> yes=<ids|none>[ blast=<b>
#   risk=<r>] findings=<F|L><n>:<id>:<state>:<place>,...|none -->   (one line)
#
# Comments are untrusted: only what passed this grammar is ever printed.
# It may run as `bash <(git show ...)`, so it looks for nothing beside itself.

LC_ALL=C # a-z means those 26 letters, and emojis are plain bytes
set -u

ids=' B1 B2 B3 B4 T1 T2 T3 S1 S2 S3 S4 S5 D1 D2 D3 D4 H1 H2 H3 H4 H5 G1 '
blasts=' none contributors one-source all-wikis guard irreversible '
risks=' low medium high '
states=' open fixed filed declined withdrawn '

usage() {
  echo 'usage: review-record.sh check <head-sha> < comments | table <pr>...' >&2
  exit 2
}

problem() { problems+=("$1"); }

print_problems() { printf "review-record: $1%s\n" "${problems[@]}" >&2; }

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
    finding_names+=("${parts[0]}")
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
    risk) among "$risks" "$2" && risk=$2 ;;
    findings) parse_findings "$2" ;;
  esac
}

# parse_record: `record` taken apart; a problem for each value outside the
# grammar, or for the first key that isn't where it belongs.
parse_record() {
  local key keys=(v head rubric yes) words at=2
  yes=' ' head= blast= risk= finding_names=() finding_ids=() finding_states=()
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
    print_problems ''
    return 1
  fi
  echo "verdict=$verdict health=$health"
}

# fetch PR: a line for each comment, oldest first: association, login, body.
# @tsv writes a backslash, tab, CR and LF as \\, \t, \r and \n; %b undoes it.
fetch() {
  gh api --paginate "repos/{owner}/{repo}/issues/$1/comments?per_page=100" \
    --jq '.[] | [.author_association, .user.login // "ghost", .body // ""] | @tsv'
}

# read_answers LINE...: what an answers comment declined or filed, by finding.
# Its `fixed` is the author's claim: only the judge sets that.
read_answers() {
  local line dash name state rest
  answers=()
  for line; do
    read -r dash name state rest <<< "$line"
    state=${state%%[!a-z]*}
    [[ $dash == - && $name =~ ^F[1-9][0-9]{0,3}$ && $state =~ ^(declined|filed)$ ]] &&
      answers[$name]=$state
  done
}

# join_answers: the CI judge's findings (F), an open one with its answer.
join_answers() {
  local i name
  for i in "${!finding_names[@]}"; do
    name=${finding_names[i]}
    if [[ $name == L* ]]; then
      unset "finding_names[i]" "finding_ids[i]" "finding_states[i]"
    elif [ "${finding_states[i]}" = open ]; then
      finding_states[i]=${answers[$name]:-open}
    fi
  done
}

row() {
  local comments association login body lines state
  local record= health_row= problems=()
  local -A answers=() count=([open]=0 [fixed]=0 [filed]=0 [declined]=0 [withdrawn]=0)
  comments=$(fetch "$1") || return
  while IFS=$'\t' read -r association login body; do
    printf -v body %b "$body"
    mapfile -t lines <<< "$body"
    if [ "${lines[0]%$'\r'}" = '<!-- review-answers -->' ]; then
      [[ $association =~ ^(OWNER|MEMBER|COLLABORATOR)$ ]] && read_answers "${lines[@]}"
    elif [ "$login" = 'claude[bot]' ]; then
      scan "${lines[@]}"
    fi
  done <<< "$comments"
  parse_record
  if [ "${#problems[@]}" -gt 0 ]; then
    print_problems "#$1: "
    echo "| #$1 | - | - | - | - | - | - | - | - | - |"
    return
  fi
  join_answers
  rate
  for state in "${finding_states[@]}"; do
    count[$state]=$((count[$state] + 1))
  done
  echo "| #$1 | $verdict | $health | ${blast:--} | ${risk:--} | ${#finding_ids[@]}" \
    "| ${count[open]} | ${count[fixed]} | ${count[filed]} | ${count[declined]} |"
}

table() {
  local pr
  for pr; do [[ $pr =~ ^[1-9][0-9]*$ ]] || usage; done
  echo '| PR | Verdict | Health | Blast radius | Risk | Findings | Open | Fixed | Filed | Declined |'
  echo '|---|---|---|---|---|---|---|---|---|---|'
  for pr; do row "$pr" || return; done
}

case ${1:-}:$# in
  check:2) is_sha "$2" || usage; check "$2" ;;
  table:1) usage ;;
  table:*) shift; table "$@" ;;
  *) usage ;;
esac
