# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""A fast linter that gives the same findings as the Exercism Python analyzer's Pylint checks."""
from .finding import Finding
from .linter import lint

__all__ = ["Finding", "lint"]
