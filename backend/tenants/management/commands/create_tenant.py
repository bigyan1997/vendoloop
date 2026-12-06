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
        self.stdout.write(
            self.style.SUCCESS(f"Created {tenant.name}: http://{tenant.slug}.localhost:5174")
        )
