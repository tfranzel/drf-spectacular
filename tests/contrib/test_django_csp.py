import sys
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from unittest import mock

import pytest
from django import __version__ as DJANGO_VERSION
from django.conf import settings
from django.test import override_settings
from django.urls import path
from rest_framework.test import APIClient

from drf_spectacular.views import (
    SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerSplitView, SpectacularSwaggerView,
)
from tests import assert_all_scripts_nonced

# CONTENT_SECURITY_POLICY arrived in django-csp 4.0, which needs Django 4.2 and Python 3.9.
# Older setups are skipped without importing csp. A missing package is left to the contrib marker.
try:
    DJANGO_CSP_VERSION = version('django-csp')
except PackageNotFoundError:
    DJANGO_CSP_VERSION = ''
SKIP_DJANGO_CSP = bool(DJANGO_CSP_VERSION) and (
    DJANGO_CSP_VERSION < '4' or DJANGO_VERSION < '4.2' or sys.version_info < (3, 9)
)

urlpatterns = [
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/schema/swagger-ui/', SpectacularSwaggerView.as_view(), name='swagger'),
    path('api/schema/swagger-ui-alt/', SpectacularSwaggerSplitView.as_view(), name='swagger-alt'),
    path('api/schema/redoc/', SpectacularRedocView.as_view(), name='redoc'),
]


@pytest.mark.skipif(SKIP_DJANGO_CSP, reason='requires django-csp>=4.0, Django>=4.2 and Python>=3.9')
@pytest.mark.parametrize(['ui', 'redoc_settings'], [
    ('swagger-ui', {}),
    ('swagger-ui-alt', {}),
    ('redoc', {}),
    ('redoc', {'hideDownloadButtons': True}),
])
@pytest.mark.urls(__name__)
@pytest.mark.contrib('csp')
def test_django_csp_nonce(no_warnings, ui, redoc_settings):
    csp_constants = import_module('csp.constants')
    csp_settings = {
        'MIDDLEWARE': [*settings.MIDDLEWARE, 'csp.middleware.CSPMiddleware'],
        'CONTENT_SECURITY_POLICY': {
            'DIRECTIVES': {
                'script-src': [csp_constants.SELF, csp_constants.NONCE, csp_constants.STRICT_DYNAMIC],
            },
        },
    }
    with mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_UI_SETTINGS', redoc_settings):
        with override_settings(**csp_settings):
            response = APIClient().get(f'/api/schema/{ui}/')
    assert response.status_code == 200
    assert_all_scripts_nonced(response)
