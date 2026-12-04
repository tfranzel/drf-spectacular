from unittest import mock

import pytest
import yaml
from django import __version__ as DJANGO_VERSION
from django.http import HttpResponseRedirect
from django.urls import path
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.test import APIClient

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from drf_spectacular.validation import validate_schema
from drf_spectacular.views import (
    SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerOauthRedirectView,
    SpectacularSwaggerSplitView, SpectacularSwaggerView,
)


@extend_schema(responses=OpenApiTypes.FLOAT)
@api_view(http_method_names=['GET'])
def pi(request):
    return Response(3.1415)


urlpatterns_v1 = [path('api/v1/pi/', pi)]
urlpatterns_v1.append(
    path('api/v1/schema/', SpectacularAPIView.as_view(urlconf=urlpatterns_v1))
)

urlpatterns_v2 = [
    path('api/v2/pi/', pi),
    path('api/v2/pi-fast/', pi),
    path('api/v2/schema/swagger-ui/', SpectacularSwaggerView.as_view(), name='swagger'),
    path(
        "api/v1/schema/swagger-ui/oauth2-redirect.html",
        SpectacularSwaggerOauthRedirectView.as_view(),
        name="swagger-oauth-redirect"),
    path('api/v2/schema/swagger-ui-alt/', SpectacularSwaggerSplitView.as_view(), name='swagger-alt'),
    path('api/v2/schema/redoc/', SpectacularRedocView.as_view(), name='redoc'),
]
urlpatterns_v2.append(
    path('api/v2/schema/', SpectacularAPIView.as_view(urlconf=urlpatterns_v2), name='schema'),
)
urlpatterns_str_import = [
    path('api/schema-str1/', SpectacularAPIView.as_view(urlconf=['tests.test_view']), name='schema_str1'),
    path('api/schema-str2/', SpectacularAPIView.as_view(urlconf='tests.test_view'), name='schema_str2'),
    path('api/schema-err1/', SpectacularAPIView.as_view(urlconf=['tests.error']), name='schema_err1'),
    path('api/schema-err2/', SpectacularAPIView.as_view(urlconf='tests.error'), name='schema_err2'),
]

urlpatterns = urlpatterns_v1 + urlpatterns_v2 + urlpatterns_str_import


@pytest.mark.urls(__name__)
def test_spectacular_view(no_warnings):
    response = APIClient().get('/api/v1/schema/')
    assert response.status_code == 200
    assert response.content.startswith(b'openapi: 3.0.3\n')
    assert response.accepted_media_type == 'application/vnd.oai.openapi'

    if DJANGO_VERSION > '3':
        assert response.headers.get('CONTENT-DISPOSITION') == 'inline; filename="schema.yaml"'

    schema = yaml.load(response.content, Loader=yaml.SafeLoader)
    validate_schema(schema)
    assert len(schema['paths']) == 2


@pytest.mark.urls(__name__)
def test_spectacular_view_custom_urlconf(no_warnings):
    response = APIClient().get('/api/v2/schema/')
    assert response.status_code == 200

    schema = yaml.load(response.content, Loader=yaml.SafeLoader)
    validate_schema(schema)
    assert len(schema['paths']) == 3

    response = APIClient().get('/api/v2/pi-fast/')
    assert response.status_code == 200
    assert response.content == b'3.1415'


@pytest.mark.parametrize(['accept', 'format', 'indent'], [
    ('application/vnd.oai.openapi', 'yaml', None),
    ('application/yaml', 'yaml', None),
    ('application/vnd.oai.openapi+json', 'json', 4),
    ('application/json', 'json', 4),
    ('application/json; indent=8', 'json', 8),
])
@pytest.mark.urls(__name__)
def test_spectacular_view_accept(accept, format, indent):
    response = APIClient().get('/api/v1/schema/', HTTP_ACCEPT=accept)
    assert response.status_code == 200
    assert response.accepted_media_type == accept
    if format == 'json':
        assert response.content.startswith(b'{\n' + indent * b' ' + b'"openapi": "3.0.3"')
    if format == 'yaml':
        assert response.content.startswith(b'openapi: 3.0.3\n')


@pytest.mark.urls(__name__)
def test_spectacular_view_accept_unknown(no_warnings):
    response = APIClient().get('/api/v1/schema/', HTTP_ACCEPT='application/unknown')
    assert response.status_code == 406
    assert response.content == (
        b'detail:\n  string: Could not satisfy the request Accept header.\n'
        b'  code: not_acceptable\n'
    )


@pytest.mark.parametrize('ui', ['redoc', 'swagger-ui'])
@pytest.mark.urls(__name__)
def test_spectacular_ui_view(no_warnings, ui):
    from drf_spectacular.settings import spectacular_settings
    response = APIClient().get(f'/api/v2/schema/{ui}/')
    assert response.status_code == 200
    assert response.content.startswith(b'<!DOCTYPE html>')
    if ui == 'redoc':
        assert b'<title>Redoc</title>' in response.content
        assert spectacular_settings.REDOC_DIST.encode() in response.content
        # the default REDOC_DIST is Redoc 3
        assert b'<script type="module" src=' in response.content
    else:
        assert b'<title>Swagger</title>' in response.content
        assert spectacular_settings.SWAGGER_UI_DIST.encode() in response.content
    assert b'"/api/v2/schema/"' in response.content


REDOC_2_DIST = 'https://cdn.jsdelivr.net/npm/redoc@2.5.4'
REDOC_3_DIST = 'https://cdn.jsdelivr.net/npm/redoc@3'
REDOC_FONTS = b'https://fonts.googleapis.com/css2?family=Montserrat'


@pytest.mark.parametrize('redoc_settings, expected', [
    ({'hideDownloadButtons': True}, b'{\n  "hideDownloadButtons": true\n}'),
    ('{hideDownloadButtons: true}', b'{hideDownloadButtons: true}'),
])
@mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_DIST', REDOC_3_DIST)
@pytest.mark.urls(__name__)
def test_spectacular_redoc_module_settings(no_warnings, redoc_settings, expected):
    with mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_UI_SETTINGS', redoc_settings):
        response = APIClient().get('/api/v2/schema/redoc/?lang=en&version=v2')

    assert response.status_code == 200
    assert b'<script type="module">' in response.content
    assert f'import(new URL("{REDOC_3_DIST}/bundles/redoc.standalone.js"'.encode() in response.content
    assert b'const redocSettings = ' + expected + b';' in response.content
    assert b'"/api/v2/schema/?lang\\u003Den\\u0026version\\u003Dv2"' in response.content
    assert b'<script src=' not in response.content
    assert REDOC_FONTS not in response.content


@mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_DIST', REDOC_3_DIST)
@pytest.mark.urls(__name__)
def test_spectacular_redoc_module_without_settings(no_warnings):
    response = APIClient().get('/api/v2/schema/redoc/')
    assert response.status_code == 200
    assert b'<redoc spec-url="/api/v2/schema/"></redoc>' in response.content
    assert (
        f'<script type="module" src="{REDOC_3_DIST}/bundles/redoc.standalone.js"></script>'.encode()
        in response.content
    )
    # no inline script, so that the page works without 'unsafe-inline' in a content security policy.
    assert response.content.count(b'<script') == 1
    assert REDOC_FONTS not in response.content


@pytest.mark.parametrize('redoc_settings', [{}, {'hideDownloadButton': True}])
@mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_DIST', REDOC_2_DIST)
@pytest.mark.urls(__name__)
def test_spectacular_redoc_classic_script(no_warnings, redoc_settings):
    with mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_UI_SETTINGS', redoc_settings):
        response = APIClient().get('/api/v2/schema/redoc/')

    assert response.status_code == 200
    assert f'<script src="{REDOC_2_DIST}/bundles/redoc.standalone.js"></script>'.encode() in response.content
    assert b'type="module"' not in response.content
    assert REDOC_FONTS in response.content
    if redoc_settings:
        assert b'const redocSettings = {\n  "hideDownloadButton": true\n};' in response.content
        assert b'Redoc.init("/api/v2/schema/", redocSettings' in response.content
    else:
        assert b'<redoc spec-url="/api/v2/schema/"></redoc>' in response.content
        assert response.content.count(b'<script') == 1


@pytest.mark.parametrize('dist, is_module', [
    ('https://cdn.jsdelivr.net/npm/redoc@latest', True),
    ('https://cdn.jsdelivr.net/npm/redoc@next', True),
    ('https://cdn.jsdelivr.net/npm/redoc', True),
    ('https://cdn.jsdelivr.net/npm/redoc@3', True),
    ('https://cdn.jsdelivr.net/npm/redoc@3.3.0', True),
    ('https://cdn.jsdelivr.net/npm/redoc@3.0.0-rc.4', True),
    ('https://cdn.jsdelivr.net/npm/redoc@4', True),
    ('https://unpkg.com/redoc@3.3.0', True),
    ('https://unpkg.com/redoc', True),
    ('https://cdn.redoc.ly/redoc/latest', True),
    ('https://cdn.redoc.ly/redoc/v3.x', True),
    ('https://cdn.redoc.ly/redoc/v3.3.0', True),
    ('https://example.com/redoc@3', True),
    ('https://example.com/vendor/redoc/3.3.0', True),
    ('https://cdn.jsdelivr.net/npm/redoc@2', False),
    ('https://cdn.jsdelivr.net/npm/redoc@2.5.4', False),
    ('https://cdn.jsdelivr.net/npm/redoc@2.0.0-rc.40', False),
    ('https://cdn.jsdelivr.net/npm/redoc@^2', False),
    ('https://unpkg.com/redoc@2.1.5', False),
    ('https://cdn.redoc.ly/redoc/v2.x', False),
    ('https://cdn.redoc.ly/redoc/v2.5.4', False),
    # version is unknown, which is treated as Redoc 2
    ('https://example.com/assets/redoc', False),
    ('https://example.com/redoc/3d-party', False),
    ('https://example.com/redoc/2024-assets', False),
    ('https://example.com/redoc/20240101', False),
    ('assets/redoc', False),
    # below STATIC_URL, but the staticfiles finders cannot find the file, so the version decides
    ('/static/unknown/redoc', False),
    ('/static/unknown/redoc@3', True),
])
@pytest.mark.urls(__name__)
def test_spectacular_redoc_module_detection(no_warnings, dist, is_module):
    with mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_DIST', dist):
        response = APIClient().get('/api/v2/schema/redoc/')
    assert (b'<script type="module" src=' in response.content) is is_module


SIDECAR_BUNDLE = 'drf_spectacular_sidecar/redoc/bundles/redoc.standalone.js'
STATIC_BUNDLE = 'vendor/redoc/bundles/redoc.standalone.js'
REDOC_3_BUNDLE_END = b'})();export{RedocStandalone,hydrate,init};'
REDOC_2_BUNDLE_END = b'}()});\n//# sourceMappingURL=redoc.standalone.js.map'


@pytest.mark.parametrize('dist, static_path, bundle, is_module', [
    ('SIDECAR', SIDECAR_BUNDLE, REDOC_3_BUNDLE_END, True),
    ('SIDECAR', SIDECAR_BUNDLE, REDOC_2_BUNDLE_END, False),
    ('/static/vendor/redoc', STATIC_BUNDLE, REDOC_3_BUNDLE_END, True),
    ('/static/vendor/redoc', STATIC_BUNDLE, REDOC_2_BUNDLE_END, False),
    ('/static/vendor/redoc', STATIC_BUNDLE, b'export { a as init };\n//# sourceMappingURL=x.js.map\n', True),
    ('/static/vendor/redoc', STATIC_BUNDLE, b'e.Redoc=t("export{a};")}));\n//# sourceMappingURL=x.js.map', False),
    ('/static/vendor/redoc', STATIC_BUNDLE, b'', False),
])
@pytest.mark.urls(__name__)
def test_spectacular_redoc_module_detection_static_file(no_warnings, tmp_path, dist, static_path, bundle, is_module):
    from drf_spectacular.views import _static_file_is_es_module

    bundle_path = tmp_path / 'redoc.standalone.js'
    bundle_path.write_bytes(b'/* padding */' * 200 + bundle)
    _static_file_is_es_module.cache_clear()
    try:
        with mock.patch('drf_spectacular.settings.spectacular_settings.REDOC_DIST', dist):
            with mock.patch('drf_spectacular.views.finders.find', return_value=str(bundle_path)) as find:
                response = APIClient().get('/api/v2/schema/redoc/')
        find.assert_called_once_with(static_path)
        assert (b'<script type="module" src=' in response.content) is is_module
    finally:
        _static_file_is_es_module.cache_clear()


@pytest.mark.urls(__name__)
def test_spectacular_swagger_ui_alternate(no_warnings):
    # first request for the html
    response = APIClient().get('/api/v2/schema/swagger-ui-alt/')
    assert response.status_code == 200
    assert response.content.startswith(b'<!DOCTYPE html>')
    assert b'"/api/v2/schema/swagger-ui-alt/?script="' in response.content
    # second request to obtain js swagger config (CSP self)
    response = APIClient().get('/api/v2/schema/swagger-ui-alt/?script=')
    assert response.status_code == 200
    assert b'"/api/v2/schema/"' in response.content


@mock.patch(
    'drf_spectacular.settings.spectacular_settings.SWAGGER_UI_SETTINGS',
    '{"deepLinking": true}'
)
@pytest.mark.urls(__name__)
def test_spectacular_ui_with_raw_settings(no_warnings):
    response = APIClient().get('/api/v2/schema/swagger-ui/')
    assert response.status_code == 200
    assert b'const swaggerSettings = {"deepLinking": true};\n' in response.content


@pytest.mark.urls(__name__)
def test_spectacular_ui_coop():
    response = APIClient().get('/api/v2/schema/swagger-ui/')
    assert response.status_code == 200
    assert response["Cross-Origin-Opener-Policy"] == "unsafe-none"


@pytest.mark.urls(__name__)
def test_spectacular_ui_param_passthrough(no_warnings):
    response = APIClient().get('/api/v2/schema/swagger-ui/?foo=bar&lang=jp&version=v2')
    assert response.status_code == 200
    assert b'url: "/api/v2/schema/?lang\\u003Djp\\u0026version\\u003Dv2"' in response.content


@pytest.mark.parametrize('url', ['/api/schema-str1/', '/api/schema-str2/'])
@pytest.mark.urls(__name__)
def test_spectacular_urlconf_module_list_import(no_warnings, url):
    response = APIClient().get(url)
    assert response.status_code == 200
    assert b'/api/v1/pi/' in response.content
    assert b'/api/v2/pi/' in response.content


@pytest.mark.parametrize('url', ['/api/schema-err1/', '/api/schema-err2/'])
@pytest.mark.urls(__name__)
def test_spectacular_urlconf_module_list_import_error(no_warnings, url):
    with pytest.raises(ModuleNotFoundError):
        APIClient().get(url)


@pytest.mark.parametrize('get_params', ['', 'code=foobar123&state=xyz&session_state=hello-world'])
@pytest.mark.urls(__name__)
def test_swagger_oauth_redirect_view(get_params):
    # act
    response = APIClient().get('/api/v1/schema/swagger-ui/oauth2-redirect.html?' + get_params)

    # assert
    assert response.status_code == 302
    if isinstance(response, HttpResponseRedirect):
        # older django versions test client directly returns the response instance
        assert response.url == '/static/drf_spectacular_sidecar/swagger-ui-dist/oauth2-redirect.html?' + get_params
    else:
        assert response.headers['Location'] ==\
               '/static/drf_spectacular_sidecar/swagger-ui-dist/oauth2-redirect.html?' + get_params
