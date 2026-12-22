#!/usr/bin/env python
"""Django's command-line entry point (migrate, seed, createsuperuser, runserver, test, ...)."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.combined")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
