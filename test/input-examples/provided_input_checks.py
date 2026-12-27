import io
import sys
from unittest.mock import patch

from solution import hello


def test_hello():
    with patch.object(sys, "stdin", io.StringIO("Hello, World!\n")):
        assert hello() == "Hello, World!"
