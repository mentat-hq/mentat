"""`python3 -m mentat` runs the CLI from a source tree."""

import sys

from .cli import main

sys.exit(main())
