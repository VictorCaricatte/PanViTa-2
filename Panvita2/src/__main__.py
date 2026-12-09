"""Allows ``python -m panvita`` in addition to the ``panvita`` console script."""

from .panvita import main

if __name__ == "__main__":
    raise SystemExit(main())
