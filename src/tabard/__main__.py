"""`python -m tabard`: the same command line as the `tabard` program."""

import sys

from .cli import main

sys.exit(main())
