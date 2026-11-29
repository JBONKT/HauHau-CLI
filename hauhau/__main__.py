import sys

# --version must not pay for the TUI stack: importing hauhau.cli pulls in
# prompt_toolkit.application (about 110 ms of the 340 ms it takes to print a
# string) plus rich and the dashboard. This check runs before any of it.
if "--version" in sys.argv[1:] or "-V" in sys.argv[1:]:
    from . import __version__

    print(f"hauhau {__version__}")
    raise SystemExit(0)

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
