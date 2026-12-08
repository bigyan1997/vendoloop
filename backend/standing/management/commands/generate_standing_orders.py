from django.core.management.base import BaseCommand

from standing.tasks import generate_standing_orders


class Command(BaseCommand):
    help = "Make the next 14 days of orders from regular orders now (the nightly job)."

    def handle(self, *args, **options):
        made = generate_standing_orders()
        self.stdout.write(f"{made} orders made.")
