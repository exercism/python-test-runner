# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""Lint the files named on the command line and print each finding."""
import sys
from pathlib import Path

from . import lint


def main(paths):
    for path in paths:
        source = Path(path).read_bytes().decode("utf-8", errors="replace")
        for finding in lint(source, path, strict=True):
            print(f"{path}:{finding.line}:{finding.column}: {finding.id}: {finding.message} ({finding.symbol})")


if __name__ == "__main__":
    main(sys.argv[1:])
