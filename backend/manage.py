#!/usr/bin/env python
"""Django command-line entrypoint for vapt_central."""
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vapt_central.settings.dev")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Activate the venv (backend/.venv) and "
            "run `pip install -e .` from the backend directory."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
