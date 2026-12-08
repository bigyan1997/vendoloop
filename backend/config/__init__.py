# Load the background-job app with Django, so tasks can be queued from anywhere.
from .celery import app as celery_app  # noqa: E402

__all__ = ["celery_app"]
