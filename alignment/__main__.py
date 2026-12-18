"""Verify the aligned release offline. Use --build once with a populated local input cache."""

import argparse

from .release import build, check_release

parser = argparse.ArgumentParser(description=__doc__)
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--build", action="store_true", help="Create the versioned ZIP and extracted directory")
mode.add_argument("--reproduce", action="store_true", help="Rebuild in temporary storage and compare the ZIP")
args = parser.parse_args()
if args.build or args.reproduce:
    build(args.reproduce)
else:
    check_release()
