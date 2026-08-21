#!/bin/bash

usage() {
    cat << EOF
``example_bash_greet``

Greets whoever is named, from a bash script.

..  qx_command:
    type: utility
    language: bash

Parameters:
    --example_name (str, default 'world'):
        Who to greet.

EOF
    exit 0
}

if [[ "$1" == "--help" ]] || [[ "$1" == "-h" ]]; then usage; fi

example_name="world"

for arg in "$@"; do
    case ${arg} in
        --example_name=*) example_name="${arg#*=}" ;;
    esac
done

echo "Hello, ${example_name}! (from bash)"
