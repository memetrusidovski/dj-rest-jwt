"""
``python -m dj_rest_jwt generate_jwt_key [--bits N]``

Prints a new RSA private key for ``HEADLESS_JWT_PRIVATE_KEY``. It does not
load Django settings, so it works before the project has a key to load.
"""
import argparse
import sys

from .keys import BITS, generate_private_key


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m dj_rest_jwt")
    commands = parser.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("generate_jwt_key", help="print a new RSA private key (PEM)")
    keygen.add_argument("--bits", type=int, default=3072, choices=BITS)
    args = parser.parse_args(argv)
    sys.stdout.write(generate_private_key(args.bits))


if __name__ == "__main__":
    main()
