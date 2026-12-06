from django.core.management.base import BaseCommand, CommandError

from accounts import two_factor
from accounts.models import BackupCode, TwoFactorDevice, User, normalise_email


class Command(BaseCommand):
    help = (
        "Set up two-factor sign-in for a login (e.g. platform staff before using /django-admin/). "
        "Prints the secret, then asks for a code from the app to confirm."
    )

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument(
            "--reset", action="store_true", help="Replace an existing authenticator (lost phone)"
        )

    def handle(self, *args, **options):
        user = User.objects.filter(email=normalise_email(options["email"])).first()
        if user is None:
            raise CommandError("No login with that email.")
        if options["reset"]:
            TwoFactorDevice.objects.filter(user=user).delete()
            BackupCode.objects.filter(user=user).delete()
        try:
            secret, uri = two_factor.start_setup(user)
        except two_factor.TwoFactorAlreadyOn as error:
            raise CommandError("Already set up. Use --reset to replace it.") from error

        self.stdout.write("Add this to your authenticator app (enter the key manually):")
        self.stdout.write(f"  Key: {secret}")
        self.stdout.write(f"  Or open this link on the phone: {uri}")
        code = input("Then type the 6-digit code it shows: ")
        try:
            codes = two_factor.confirm_setup(user, code)
        except two_factor.TwoFactorError as error:
            raise CommandError(error.message) from error
        self.stdout.write(self.style.SUCCESS("Two-factor sign-in is on."))
        self.stdout.write("Backup codes (each works once; store them somewhere safe):")
        for backup in codes:
            self.stdout.write(f"  {backup}")
