#!/usr/bin/env bash
# run-wrapper.sh: start a bash script with arguments read from stdin.
#
#   printf '%s\0' <script> <arg>... | bash run-wrapper.sh
#
# wiki.py starts every bash script it runs (a type's .sh wrapper, a
# bash-backed command) this way: the script's path and its arguments come
# NUL-separated on stdin, never on bash's command line, where Git Bash,
# started from a native program, would glob them and read an @file
# argument as the file's contents. They reach the script unchanged; its own
# stdin is then empty. Never in the guard's CORE_SCRIPTS: it runs any
# script it is given.

mapfile -d '' -t a
exec bash -- "${a[@]}"
