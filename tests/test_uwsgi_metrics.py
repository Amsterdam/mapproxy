import unittest
from unittest.mock import Mock, patch

from src.uwsgi_metrics import run, sample_queue


class UwsgiMetricsTests(unittest.TestCase):
    def test_queue_metric_including_zero(self):
        for size in (0, 7):
            with self.subTest(size=size):
                client = Mock()
                sample_queue(client, size)
                client.track_metric.assert_called_once_with("uwsgi.listen_queue", size)
                client.flush.assert_called_once()

    def test_invalid_queue_size_is_not_reported_as_zero(self):
        for size in (-1, None, "3"):
            with self.subTest(size=size):
                client = Mock()
                with self.assertRaises(ValueError):
                    sample_queue(client, size)
                client.track_metric.assert_not_called()

    def test_mule_samples_every_thirty_seconds(self):
        uwsgi = Mock()
        uwsgi.listen_queue.return_value = 4
        with (
            patch.dict("sys.modules", {"uwsgi": uwsgi}),
            patch.dict("os.environ", {
                "APPLICATIONINSIGHTS_INSTRUMENTATION_KEY": "test-key",
                "HOSTNAME": "test-pod",
            }),
            patch("src.uwsgi_metrics.TelemetryClient") as client,
            patch("src.uwsgi_metrics.time.sleep", side_effect=[None, KeyboardInterrupt]) as sleep,
        ):
            with self.assertRaises(KeyboardInterrupt):
                run()
            sleep.assert_any_call(30)
            uwsgi.listen_queue.assert_called_once_with()
            client.return_value.track_metric.assert_called_once_with("uwsgi.listen_queue", 4)
            client.return_value.flush.assert_called_once()

    def test_empty_key_disables_metrics(self):
        with (
            patch.dict("sys.modules", {"uwsgi": Mock()}),
            patch.dict("os.environ", {"APPLICATIONINSIGHTS_INSTRUMENTATION_KEY": ""}),
            patch("src.uwsgi_metrics.TelemetryClient") as client,
            patch("src.uwsgi_metrics.time.sleep") as sleep,
        ):
            run()
            client.assert_not_called()
            sleep.assert_not_called()
