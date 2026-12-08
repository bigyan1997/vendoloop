"""The background-job app. Run it next to Django (each in its own terminal):

    celery -A config worker -l info     # does the jobs
    celery -A config beat -l info       # starts them on schedule (CELERY_BEAT_SCHEDULE)

Every job must be safe to run twice: a crashed job is run again.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("vendoloop")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
