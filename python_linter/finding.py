# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

from typing import NamedTuple


class Finding(NamedTuple):
    line: int
    column: int
    id: str
    symbol: str
    message: str
    end_line: int | None = None
    end_column: int | None = None
