"""Signals other modules can listen to, so orders never has to import them.

order_cancelled(sender=Order, order=..., source=...) is sent after an order is cancelled.
`source` is "office" (the wholesaler's team), "skip" (a customer skipping a regular
delivery), "pause" (a regular order being paused) or "template" (a regular order edited so
nothing is left for that day).
"""

from django.dispatch import Signal

order_cancelled = Signal()
