#!/bin/bash
#
# A plain script, not a QuNex command. QuNex puts an extension's `bin` folder
# on PATH, so this is callable by name from anywhere that has the QuNex
# environment sourced -- from a terminal, or from the extension's own python
# or MATLAB code. It carries no docstring and is not in the registry, so
# `qunex example_helper.sh` will not find it.

echo "example_helper.sh: $(date)"
