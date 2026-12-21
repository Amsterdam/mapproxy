import logging
import os
from logging.config import fileConfig

from applicationinsights.logging import enable
from applicationinsights.requests import WSGIApplication


def configure(application):
    fileConfig(
        "/app/log.ini",
        {"here": os.path.dirname(__file__)},
        disable_existing_loggers=False,
    )
    instrumentation_key = os.getenv("APPLICATIONINSIGHTS_INSTRUMENTATION_KEY", "")
    if instrumentation_key:
        handler = enable(instrumentation_key, async_=True, level=logging.WARNING)
        logging.getLogger("mapproxy.source.request").addHandler(handler)
        application = WSGIApplication(
            instrumentation_key,
            application,
            common_properties={"service": "MapProxy"},
        )
    return application
