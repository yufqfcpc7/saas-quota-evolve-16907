"""Package entry point delegating to the command line module."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
