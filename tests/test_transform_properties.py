import copy
import unittest

from hypothesis import given
from hypothesis import strategies as st

from singer import transform
from singer.transform import SchemaMismatch

TYPES = ["boolean", "integer", "number", "string", "object", "array"]


@st.composite
def leaf_schemas(draw, nullable, first=None):
    """A schema with one or more types; `first` is the first type that is not null."""
    types = draw(st.lists(st.sampled_from(TYPES), min_size=1, unique=True))
    if first:
        types = [first] + [typ for typ in types if typ != first]
    if nullable:
        types.insert(draw(st.integers(0, len(types))), "null")
    schema = {"type": types, "items": {"type": "string"}}
    string_format = draw(st.sampled_from([None, "date-time", "singer.decimal"]))
    if string_format:
        schema["format"] = string_format
    return schema


def nested(cases):
    """Put each (schema, data) case at any depth inside the schema keywords that hold a subschema."""
    def wrap(inner):
        return st.one_of(
            inner.map(lambda case: ({"type": ["null", "object"], "properties": {"a": case[0]}},
                                    {"a": case[1]})),
            inner.map(lambda case: ({"type": ["null", "object"], "patternProperties": {"^a": case[0]}},
                                    {"a1": case[1]})),
            inner.map(lambda case: ({"type": ["null", "array"], "items": case[0]},
                                    [case[1], case[1]])),
            inner.map(lambda case: ({"anyOf": [{"type": "null"}, case[0]]}, case[1])),
            inner.map(lambda case: ({"anyOf": [case[0], {"type": "null"}]}, case[1])),
        )
    return st.recursive(cases, wrap, max_leaves=4)


def with_data(schemas, data):
    return st.tuples(schemas, data)


class TestTransformProperties(unittest.TestCase):
    @given(nested(with_data(leaf_schemas(nullable=True), st.none())))
    def test_null_stays_null_for_every_nullable_type(self, case):
        schema, data = case
        self.assertEqual(data, transform(copy.deepcopy(data), schema))

    @given(leaf_schemas(nullable=False))
    def test_null_is_rejected_by_every_type_that_is_not_nullable(self, schema):
        with self.assertRaises(SchemaMismatch):
            transform(None, schema)

    @given(nested(with_data(st.booleans().flatmap(lambda nullable: leaf_schemas(nullable, first="boolean")),
                            st.booleans())))
    def test_booleans_are_unchanged(self, case):
        schema, data = case
        # repr tells False from 0 and True from 1
        self.assertEqual(repr(data), repr(transform(copy.deepcopy(data), schema)))
