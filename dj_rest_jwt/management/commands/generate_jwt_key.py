from django.core.management.base import BaseCommand

from dj_rest_jwt.keys import BITS, generate_private_key


class Command(BaseCommand):
    help = (
        "Print a new RSA private key (PEM) for HEADLESS_JWT_PRIVATE_KEY. Store it in "
        "your secrets manager or environment, never in source control."
    )
    # The checks fail while there is no key, which is when this command is needed.
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--bits", type=int, default=3072, choices=BITS)

    def handle(self, *args, bits, **options):
        self.stdout.write(generate_private_key(bits), ending="")
