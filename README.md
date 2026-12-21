## Overview

This repository contains a [MapProxy application](https://mapproxy.org/) for the Datapunt Map project. It provides a UWSGI-based WMTS and WMS server to serve pre-generated tiles from a storage backend (typically an object store).

`mapproxy.yaml` - Mapproxy generic config, this defines the services, sources, caches, layers and globals

## Config files

* `mapproxy.yaml` - MapProxy WMTS config, this defines the service, sources, caches, layers and globals for the WMTS server.
* `mapproxy-seed.yaml` - Defines the sources and caches used in seeding the basiskaarten and luchtfotos.
* `seed.yaml` - MapProxy caching configuration defines the caches to build and their bboxes and zoom levels.

Run this for local development (Windows)

```bash
    setx OS_URL "t1.data.amsterdam.nl"
    docker compose up
```

This will spawn a MapProxy container that serves WMTS and WMS services from the pre-generated tiles on `OS_URL` (default `t1.data.amsterdam.nl`). `OS_URL` is filled in at build time, so run `docker compose up --build` after changing it.

## Application Insights

Logging and telemetry are configured in `src/appinsights_config.py`, which is
called by the WSGI entry point in `src/app.py`.

Set `APPLICATIONINSIGHTS_INSTRUMENTATION_KEY` in the container environment to
enable request telemetry and Python logging telemetry. Console logging remains
enabled.
MapProxy catches request exceptions and logs them with exception
information; the Application Insights logging handler sends these records to
the `exceptions` table. Only WARNING and higher log records are sent to
Application Insights; Records without exception information are sent to `traces`. WARNING and higher source request logs are also sent to `traces`.

When the instrumentation key is empty or unset, Application Insights telemetry
is disabled.

### uWSGI queue metrics

A dedicated uWSGI mule sends `uwsgi.listen_queue` to Application Insights
`customMetrics` every 30 seconds, including zero values. This measures the first
uWSGI application socket's listen backlog, not active requests, nor the separate
HTTP router, ingress, or load-balancer queues. It requires uWSGI master mode,
which is enabled by the image command. No stats endpoint is exposed.

```kusto
customMetrics
| where timestamp > ago(1h) and name == "uwsgi.listen_queue"
| summarize avg(value), max(value) by bin(timestamp, 1m), cloud_RoleInstance
```

Run the telemetry regression tests with `appinsights` and `MapProxy==3.1.1` installed:

```bash
python -m unittest discover -s tests
```


## Seeding

To fill the Azure Blob store container with new tiles, run this (Linux):

```bash
    export AZURE_STORAGE_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=my-storage-account;AccountKey=my-key
    ./start_tiles {rd|rd_light|rd_zw|rd_lufo|wm|wm_light|wm_zw|wm_lufo}
```

The `MAPSERVER_URL_REPLACE` placeholder in `mapproxy-seed.yaml` is filled at build time from the `MAPSERVER_URL` build arg. It defaults to the env's own mapserver, which the k8s pipeline passes as `EXTRA_ARG2` (`MAPS_URL`), so prd seeds from the prd mapserver. It falls back to the o mapserver `https://map.data-o.azure.amsterdam.nl` when `EXTRA_ARG2` is unset, and for test, because test's mapserver has no data. Override with `--build-arg MAPSERVER_URL=...`; `https://host`, `host` and `host/tiled` all work (the Dockerfile normalizes to `https://host`) and `/tiled/maps/...` is added in `mapproxy-seed.yaml`.

## Support

If we need help with MapProxy, we can contact the following person:

Edward Mac Gillavry
webmapper.net