from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from tenants.services import DEFAULT_PLAN_CODE, create_tenant


class Command(BaseCommand):
    help = "Create a wholesaler, e.g.: python manage.py create_tenant acme 'Acme Bakery'"

    def add_arguments(self, parser):
        parser.add_argument("slug")
        parser.add_argument("name")
        parser.add_argument("--plan", default=DEFAULT_PLAN_CODE)
        parser.add_argument("--abn", default="")
        parser.add_argument("--brand-color", default="")
        parser.add_argument("--owner-email", help="Email of the wholesaler's first owner")
        parser.add_argument("--owner-name", default="", help="Owner's full name")

    def handle(self, *args, **options):
        try:
            tenant = create_tenant(
                name=options["name"],
                slug=options["slug"],
                plan_code=options["plan"],
                abn=options["abn"],
                brand_color=options["brand_color"],
            )
        except ValidationError as error:
            raise CommandError(error.message_dict) from error
        self.stdout.write(self.style.SUCCESS(f"Created {tenant.name}"))
        if options["owner_email"]:
            from accounts.invitations import create_owner_invitation

            link = create_owner_invitation(
                tenant, email=options["owner_email"], full_name=options["owner_name"]
            )
            self.stdout.write(
                f"Owner invitation for {options['owner_email']} (valid 7 days, works once):\n{link}"
            )
