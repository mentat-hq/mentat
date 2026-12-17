"""`python3 -m mentat` runs the CLI from a source tree (used by F5 dev mode, MENTAT_DEV_ROOT)."""

import sys

from .cli import main

sys.exit(main())
