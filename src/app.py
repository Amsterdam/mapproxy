from mapproxy.wsgiapp import make_wsgi_app

from appinsights_config import configure


application = configure(make_wsgi_app("/app/mapproxy.yaml"))
