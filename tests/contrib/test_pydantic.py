import sys
from decimal import Decimal
from typing import Generic, List, TypeVar

import pytest
from rest_framework.views import APIView

from drf_spectacular.utils import extend_schema
from tests import assert_schema, generate_schema, get_request_schema, get_response_schema

try:
    from pydantic import BaseModel, computed_field
    from pydantic.dataclasses import dataclass
except ImportError:
    class BaseModel:  # type: ignore
        pass

    def dataclass(f):  # type: ignore[no-redef]
        return f

    def computed_field(f):  # type: ignore[no-redef]
        return f


@dataclass
class C:
    id: int


class B(BaseModel):
    id: int
    c: List[C]


class A(BaseModel):
    id: int
    b: B
    d: Decimal

    @computed_field  # type: ignore[prop-decorator]
    @property
    def x(self) -> int:
        return 42


@pytest.mark.contrib('pydantic')
@pytest.mark.skipif(sys.version_info < (3, 9), reason='python 3.9+ is required by package')
def test_pydantic_decoration(no_warnings):
    class XAPIView(APIView):
        @extend_schema(request=A, responses=B)
        def post(self, request):
            pass  # pragma: no cover

    schema = generate_schema('/x', view=XAPIView)
    assert_schema(schema, 'tests/contrib/test_pydantic.yml')


@pytest.mark.contrib('pydantic')
@pytest.mark.skipif(sys.version_info < (3, 9), reason='python 3.9+ is required by package')
def test_pydantic_generic_component_names(no_warnings) -> None:
    T = TypeVar('T')

    class Envelope(BaseModel, Generic[T]):
        data: T

    class XAPIView(APIView):
        @extend_schema(request=Envelope[int], responses=Envelope[B])
        def post(self, request):
            pass  # pragma: no cover

    schema = generate_schema('/x', view=XAPIView)
    operation = schema['paths']['/x']['post']
    assert get_request_schema(operation) == {'$ref': '#/components/schemas/Envelope_int_'}
    assert get_response_schema(operation) == {'$ref': '#/components/schemas/Envelope_B_'}
    components = schema['components']['schemas']
    assert components['Envelope_int_']['properties']['data']['type'] == 'integer'
    assert components['Envelope_B_']['properties']['data']['$ref'] == '#/components/schemas/B'


@pytest.mark.contrib('pydantic')
@pytest.mark.skipif(sys.version_info < (3, 9), reason='python 3.9+ is required by package')
def test_pydantic_as_query_parameters(no_warnings) -> None:
    class QueryParams(BaseModel):
        foo: int
        bar: str

    class XAPIView(APIView):
        @extend_schema(responses=str, parameters=[QueryParams])  # type: ignore[list-item]
        def get(self, request):
            pass  # pragma: no cover

    schema = generate_schema('/x', view=XAPIView)
    assert schema['paths']['/x']['get']['parameters'] == [
        {'in': 'query', 'name': 'bar', 'required': True, 'schema': {'title': 'Bar', 'type': 'string'}},
        {'in': 'query', 'name': 'foo', 'required': True, 'schema': {'title': 'Foo', 'type': 'integer'}}
    ]
