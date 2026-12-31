from django.core.management.base import BaseCommand

from orders.stock import expire_stock_reservations


class Command(BaseCommand):
    help = "Release expired online stock reservations only when payment is absent or provider-confirmed failed."

    def handle(self, *args, **options):
        released = expire_stock_reservations()
        self.stdout.write(self.style.SUCCESS(
            f"Released {released} expired stock reservation(s)."
        ))
