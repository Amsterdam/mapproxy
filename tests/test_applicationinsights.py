import io
import logging
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

from applicationinsights.logging import LoggingHandler
from applicationinsights.requests import WSGIApplication
from logging.config import fileConfig
from mapproxy.client.http import HTTPClientError
from mapproxy.wsgiapp import make_wsgi_app

from src.appinsights_config import configure


ROOT = Path(__file__).resolve().parents[1]


class ApplicationInsightsTests(unittest.TestCase):
    def setUp(self):
        self.root = logging.getLogger()
        self.handlers = self.root.handlers[:]
        self.level = self.root.level
        self.error_logger = logging.getLogger("mapproxy.wsgiapp")
        self.error_disabled = self.error_logger.disabled
        self.source_logger = logging.getLogger("mapproxy.source.request")
        self.source_state = (
            self.source_logger.handlers[:],
            self.source_logger.level,
            self.source_logger.propagate,
            self.source_logger.disabled,
        )

    def tearDown(self):
        self.root.handlers = self.handlers
        self.root.setLevel(self.level)
        self.error_logger.disabled = self.error_disabled
        (
            self.source_logger.handlers,
            self.source_logger.level,
            self.source_logger.propagate,
            self.source_logger.disabled,
        ) = self.source_state

    def configure(self, key, application):
        with (
            patch.dict(os.environ, {"APPLICATIONINSIGHTS_INSTRUMENTATION_KEY": key}),
            patch(
                "src.appinsights_config.fileConfig",
                side_effect=lambda *args, **kwargs: fileConfig(ROOT / "log.ini", **kwargs),
            ),
            patch("sys.stdout", new_callable=io.StringIO),
        ):
            return configure(application)

    def test_caught_request_exception_emits_exception_and_failed_request(self):
        def application(environ, start_response):
            try:
                raise ValueError("test request failure")
            except ValueError:
                self.error_logger.critical("request failed", exc_info=True)
            start_response("500 Internal Server Error", [])
            return [b"internal error"]

        with patch("applicationinsights.TelemetryClient") as client_class:
            wrapped = self.configure("test-key", application)
            self.assertIsInstance(wrapped, WSGIApplication)
            self.assertFalse(self.error_logger.disabled)
            self.assertTrue(
                any(isinstance(handler, LoggingHandler) for handler in self.root.handlers)
            )
            self.assertTrue(
                any(type(handler) is logging.StreamHandler for handler in self.root.handlers)
            )
            environ = {}
            setup_testing_defaults(environ)
            self.assertEqual(list(wrapped(environ, lambda *args: None)), [b"internal error"])
            client = client_class.return_value
            client.track_exception.assert_called_once()
            exception_type, exception, traceback = client.track_exception.call_args.args
            self.assertIs(exception_type, ValueError)
            self.assertEqual(str(exception), "test request failure")
            self.assertIsNotNone(traceback)
            client.track_request.assert_called_once()
            self.assertFalse(client.track_request.call_args.args[2])
            self.assertEqual(client.track_request.call_args.args[5], "500")

    def test_error_without_exception_emits_trace(self):
        with patch("applicationinsights.TelemetryClient") as client_class:
            self.configure("test-key", lambda *args: [])
            logging.getLogger().error("ordinary error message")
            client_class.return_value.track_trace.assert_called_once()
            client_class.return_value.track_exception.assert_not_called()

    def test_source_request_logger_emits_trace_without_propagation(self):
        with patch("applicationinsights.TelemetryClient") as client_class:
            self.configure("test-key", lambda *args: [])
            self.assertFalse(self.source_logger.propagate)
            self.source_logger.warning("GET https://example.invalid/tile.png 404")
            client_class.return_value.track_trace.assert_called_once()
            client_class.return_value.track_exception.assert_not_called()

    def test_info_and_debug_logs_remain_console_only(self):
        with patch("applicationinsights.TelemetryClient") as client_class:
            self.configure("test-key", lambda *args: [])
            for logger in (self.root, self.source_logger):
                with self.subTest(logger=logger.name):
                    console = next(
                        handler for handler in logger.handlers
                        if type(handler) is logging.StreamHandler
                    )
                    logger.info("info message")
                    self.assertIn("info message", console.stream.getvalue())
                    logger.debug("debug message")
                    client_class.return_value.track_trace.assert_not_called()
                    client_class.return_value.track_exception.assert_not_called()

    def test_wmts_upstream_failure_emits_trace_and_failed_request(self):
        application = make_wsgi_app(str(ROOT / "src" / "mapproxy.yaml"))
        with (
            patch("applicationinsights.TelemetryClient") as client_class,
            patch(
                "mapproxy.client.http.HTTPClient.open",
                side_effect=HTTPClientError(
                    "HTTP Error (see logs for URL and reason).", response_code=404
                ),
            ),
        ):
            wrapped = self.configure("test-key", application)
            environ = {}
            setup_testing_defaults(environ)
            environ["PATH_INFO"] = "/service"
            environ["QUERY_STRING"] = (
                "SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=topografie"
                "&STYLE=default&FORMAT=image%2Fpng&TILEMATRIXSET=nl_grid"
                "&TILEMATRIX=12&TILEROW=1999&TILECOL=1788"
            )
            statuses = []
            body = b"".join(
                wrapped(environ, lambda status, *args: statuses.append(status))
            )
            self.assertEqual(statuses, ["500 Internal Server Error"])
            self.assertIn(b"HTTP Error", body)
            client = client_class.return_value
            self.assertTrue(
                any(
                    "could not retrieve tile" in call.args[0]
                    for call in client.track_trace.call_args_list
                )
            )
            client.track_exception.assert_not_called()
            client.track_request.assert_called_once()
            self.assertFalse(client.track_request.call_args.args[2])

    def test_empty_key_preserves_application_and_console_logging(self):
        application = lambda *args: []
        with patch("applicationinsights.TelemetryClient") as client_class:
            self.assertIs(self.configure("", application), application)
            client_class.assert_not_called()
            self.assertEqual(len(self.root.handlers), 1)
            self.assertIsInstance(self.root.handlers[0], logging.StreamHandler)
            self.assertFalse(self.error_logger.disabled)


if __name__ == "__main__":
    unittest.main()
