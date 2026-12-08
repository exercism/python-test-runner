#!/usr/bin/env sh

# Copy Exercism's Python linter into this repo from a checkout of exercism/python-linter.
# Usage: bin/update-linter.sh PATH_TO_PYTHON_LINTER

set -e

source="$1"
root="$( dirname "$( cd "$( dirname "$0" )" >/dev/null 2>&1 && pwd )" )"

rm -r "$root/python_linter"
mkdir "$root/python_linter"
( cd "$source" && git archive HEAD python_linter LICENSE NOTICE PYLINT_CONTRIBUTORS.txt ) | tar -x -C "$root/python_linter"
mv "$root/python_linter/python_linter"/* "$root/python_linter/"
rmdir "$root/python_linter/python_linter"
( cd "$source" && git rev-parse HEAD ) > "$root/python_linter/VERSION"
