import logging
import os
import time

from applicationinsights import TelemetryClient


def sample_queue(client, queue_size):
    if not isinstance(queue_size, int) or queue_size < 0:
        raise ValueError(f"Invalid uWSGI listen queue size: {queue_size!r}")
    client.track_metric("uwsgi.listen_queue", queue_size)
    client.flush()


def run():
    import uwsgi

    instrumentation_key = os.getenv("APPLICATIONINSIGHTS_INSTRUMENTATION_KEY", "")
    if not instrumentation_key:
        return
    client = TelemetryClient(instrumentation_key)
    client.context.properties["service"] = "MapProxy"
    client.context.cloud.role = "MapProxy"
    client.context.cloud.role_instance = os.environ["HOSTNAME"]
    while True:
        time.sleep(30)
        try:
            sample_queue(client, uwsgi.listen_queue())
        except (OSError, ValueError):
            logging.getLogger(__name__).exception("Failed to sample uWSGI listen queue")
