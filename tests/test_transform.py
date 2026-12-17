import io
import logging
from unittest import mock
import sys
import unittest
import decimal
import simplejson as json
import singer.messages as messages
from singer import transform
from singer.transform import *

class TestTransform(unittest.TestCase):
    def test_integer_transform(self):
        schema = {'type': 'integer'}
        self.assertEqual(123, transform(123, schema))
        self.assertEqual(123, transform('123', schema))
        self.assertEqual(1234, transform('1,234', schema))

    def test_nested_transform(self):
        schema =  {"type": "object",
                   "properties": {"addrs": {"type": "array",
                                            "items": {"type": "object",
                                                      "properties": {"addr1": {"type": "string"},
                                                                     "city": {"type": "string"},
                                                                     "state": {"type": "string"},
                                                                     'amount': {'type': 'integer'}}}}}}
        data = {'addrs': [{'amount': '123'}, {'amount': '456'}]}
        expected = {'addrs': [{'amount': 123}, {'amount': 456}]}
        self.assertDictEqual(expected, transform(data, schema))

    def test_multi_type_object_transform(self):
        schema =  {"type": ["null", "object", "string"],
                   "properties": {"whatever": {"type": "string",
                                               "format": "date-time"}}}
        data = {"whatever": "2017-01-01"}
        expected = {"whatever": "2017-01-01T00:00:00.000000Z"}
        self.assertDictEqual(expected, transform(data, schema))
        data = "justastring"
        expected = "justastring"
        self.assertEqual(expected, transform(data, schema))

    def test_multi_type_array_transform(self):
        schema =  {"type": ["null", "array", "integer"],
                   "items": {"type": "string", "format": "date-time"}}
        data = ["2017-01-01"]
        expected = ["2017-01-01T00:00:00.000000Z"]
        self.assertEqual(expected, transform(data, schema))
        data = 23
        expected = 23
        self.assertEqual(expected, transform(data, schema))

    def test_null_transform(self):
        self.assertEqual('', transform('', {'type': ['null', 'string']}))
        self.assertEqual('', transform('', {'type': [ 'string', 'null']}))
        self.assertEqual(None, transform(None, {'type': [ 'string', 'null']}))
        self.assertEqual(None, transform('', {'type': ['null']}))
        self.assertEqual(None, transform(None, {'type': ['null']}))

    def test_datetime_transform(self):
        schema = {"type": "string", "format": "date-time"}
        string_datetime = "2017-01-01T00:00:00Z"
        transformed_string_datetime = "2017-01-01T00:00:00.000000Z"
        self.assertEqual(transformed_string_datetime, transform(string_datetime, schema, NO_INTEGER_DATETIME_PARSING))
        self.assertEqual('1970-01-02T00:00:00.000000Z', transform(86400, schema, UNIX_SECONDS_INTEGER_DATETIME_PARSING))
        self.assertEqual(transformed_string_datetime, transform(string_datetime, schema, UNIX_SECONDS_INTEGER_DATETIME_PARSING))
        self.assertEqual('1970-01-01T00:01:26.400000Z', transform(86400, schema, UNIX_MILLISECONDS_INTEGER_DATETIME_PARSING))
        self.assertEqual(transformed_string_datetime, transform(string_datetime, schema, UNIX_MILLISECONDS_INTEGER_DATETIME_PARSING))

        trans = Transformer(NO_INTEGER_DATETIME_PARSING)
        self.assertIsNone(trans._transform_datetime('cat'))
        self.assertIsNone(trans._transform_datetime(0))

        trans.integer_datetime_fmt = UNIX_SECONDS_INTEGER_DATETIME_PARSING
        self.assertIsNone(trans._transform_datetime('cat'))

    def test_datetime_string_with_timezone(self):
        schema = {"type": "string", "format": "date-time"}
        string_datetime = "2017-03-18T07:00:05-0700"
        transformed_string_datetime = "2017-03-18T14:00:05.000000Z"
        self.assertEqual(transformed_string_datetime, transform(string_datetime, schema))

    def test_datetime_fractional_seconds_transform(self):
        schema = {"type": "string", "format": "date-time"}
        string_datetime = "2017-01-01T00:00:00.123000Z"
        self.assertEqual(string_datetime, transform(string_datetime, schema, NO_INTEGER_DATETIME_PARSING))

    def test_anyof_datetime(self):
        schema = {'anyOf': [{'type': 'null'}, {'format': 'date-time', 'type': 'string'}]}
        string_datetime = '2016-03-10T18:47:20Z'
        transformed_string_datetime = '2016-03-10T18:47:20.000000Z'
        self.assertEqual(transformed_string_datetime, transform(string_datetime, schema))
        self.assertIsNone(transform(None, schema))

    def test_error_path(self):
        schema = {"type": "object",
                  "properties": {"foo": {"type": "integer"},
                                 "baz": {"type": "integer"}}}
        data = {"foo": "bar", "baz": 1}
        trans = Transformer(NO_INTEGER_DATETIME_PARSING)
        success, data = trans.transform_recur(data, schema, [])
        self.assertFalse(success)
        self.assertIsNone(data)
        self.assertListEqual([[], ["foo"]], sorted(e.path for e in trans.errors))

    def test_nested_error_path_throws(self):
        schema = {
            "type": "object",
            "properties": {
                "key1": {
                    "type": "object",
                    "properties": {
                        "key2": {
                            "type": "object",
                            "properties": {
                                "key3": {
                                    "type": "object",
                                    "properties": {
                                        "key4": {"type": "integer"},
                                    },
                                },
                            },
                        },
                    },
                },
            },
        }
        data = {"key1": {"key2": {"key3": {"key4": "not an integer"}}}}
        trans = Transformer()
        success, _ = trans.transform_recur(data, schema, [])
        self.assertFalse(success)
        expected = [
            [],
            ['key1'],
            ['key1', 'key2'],
            ['key1', 'key2', 'key3'],
            ['key1', 'key2', 'key3', 'key4'],
        ]
        self.assertListEqual(expected, sorted(e.path for e in trans.errors))

    def test_nested_error_path_no_throw(self):
        schema = {
            "type": "object",
            "properties": {
                "key1": {
                    "type": "object",
                    "properties": {
                        "key2": {
                            "type": "object",
                            "properties": {
                                "key3": {
                                    "type": "object",
                                    "properties": {
                                        "key4": {"type": "string"},
                                        "key5": {"type": "string"},
                                    },
                                },
                            },
                        },
                    },
                },
            },
        }
        data = {"key1": {"key2": {"key3": {"key4": None, "key5": None}}}}
        trans = Transformer()
        success, data = trans.transform_recur(data, schema, [])
        self.assertFalse(success)
        self.assertIsNone(data)
        expected = [
            [],
            ['key1'],
            ['key1', 'key2'],
            ['key1', 'key2', 'key3'],
            ['key1', 'key2', 'key3', 'key4'],
            ['key1', 'key2', 'key3', 'key5'],
        ]
        self.assertListEqual(expected, sorted(e.path for e in trans.errors))

    def test_error_path_array(self):
        schema =  {"type": "object",
                   "properties": {"integers": {"type": "array",
                                               "items": {"type": "integer"}}}}
        data = {"integers": [1, 2, "not an integer", 4, "also not an integer"]}
        trans = Transformer()
        success, data = trans.transform_recur(data, schema, [])
        self.assertFalse(success)
        expected = [
            [],
            ['integers'],
            ['integers', 2],
            ['integers', 4],
        ]
        self.assertListEqual(expected, sorted(e.path for e in trans.errors))

    def test_nested_error_path_array(self):
        schema =  {"type": "object",
                   "properties": {"lists_of_integers": {"type": "array",
                                                        "items": {"type": "array",
                                                                  "items": {"type": "integer"}}}}}
        data = {"lists_of_integers": [[1, "not an integer"], [2, 3], ["also not an integer", 4]]}
        trans = Transformer()
        success, transformed_data = trans.transform_recur(data, schema, [])
        self.assertFalse(success)
        expected = [
            [],
            ['lists_of_integers'],
            ['lists_of_integers', 0],
            ['lists_of_integers', 0, 1],
            ['lists_of_integers', 2],
            ['lists_of_integers', 2, 0],
        ]
        self.assertListEqual(expected, sorted(e.path for e in trans.errors))

    def test_error_path_datetime(self):
        schema = {"type": "object",
                  "properties": {"good_datetime": {"type": "string", "format": "date-time"},
                                 "bad_datetime1": {"type": "string", "format": "date-time"},
                                 "bad_datetime2": {"type": "string", "format": "date-time"}}}
        data = {"good_datetime": "2017-04-11T16:07:00Z",
                "bad_datetime1": "not a datetime",
                "bad_datetime2": 1}
        trans = Transformer()
        success, transformed_data = trans.transform_recur(data, schema, [])
        self.assertFalse(success)
        expected = [
            [],
            ['bad_datetime1'],
            ['bad_datetime2'],
        ]
        self.assertListEqual(expected, sorted(e.path for e in trans.errors))

    def test_unexpected_object_properties(self):
        schema = {"type": "object",
                  "properties": {"good_property": {"type": "string"}}}
        data = {"good_property": "expected data",
                "bad_property": "unexpected data"}
        trans = Transformer()
        success, transformed_data = trans.transform_recur(data, schema, [])
        self.assertTrue(success)
        self.assertDictEqual({"good_property": "expected data"}, transformed_data)
        self.assertSetEqual(set(["bad_property"]), trans.removed)
        self.assertListEqual([], trans.errors)

    def test_unix_seconds_to_datetime(self):
        self.assertEqual(unix_seconds_to_datetime(0), '1970-01-01T00:00:00.000000Z')
        self.assertEqual(unix_seconds_to_datetime(1502722441), '2017-08-14T14:54:01.000000Z')

    def test_unix_seconds_to_datetime(self):
        self.assertEqual(unix_milliseconds_to_datetime(0), '1970-01-01T00:00:00.000000Z')
        self.assertEqual(unix_milliseconds_to_datetime(1502722441000), '2017-08-14T14:54:01.000000Z')


    def test_null_object_transform(self):
        schema =  {"type": "object",
                   "properties": {"addrs": {"type": ["null", "object"],
                                            "properties": {"city": {"type": "string"}}}}}
        none_data = {'addrs': None}
        self.assertDictEqual(none_data, transform(none_data, schema))
        empty_data = {'addrs': {}}
        self.assertDictEqual(empty_data, transform(empty_data, schema))

    def test_decimal_types_transform(self):
        schema =  {"type": "object",
                   "properties": {"percentage": {"type": ["string"],
                                                 "format": "singer.decimal"}}}

        inf = {'percentage': 'Infinity'}
        negative_inf = {'percentage': '-Infinity'}
        root2  = {'percentage': 1.4142135623730951}
        nan = {'percentage': decimal.Decimal('NaN')}
        snan = {'percentage': decimal.Decimal('sNaN')}

        self.assertEqual(inf, transform(inf, schema))
        self.assertEqual(negative_inf, transform(negative_inf, schema))
        self.assertEqual({'percentage': '1.4142135623730951'}, transform(root2, schema))
        self.assertEqual({'percentage': 'NaN'}, transform(nan, schema))
        self.assertEqual({'percentage': 'NaN'}, transform(snan, schema))


        str1 = {'percentage':'0.1'}
        str2 = {'percentage': '0.0000000000001'}
        str3 = {'percentage': '1E+13'}
        str4 = {'percentage': '100'}
        str5 = {'percentage': '-100'}
        self.assertEqual(str1, transform(str1, schema))
        self.assertEqual({'percentage': '1E-13'}, transform(str2, schema))
        self.assertEqual({'percentage': '1E+13'}, transform(str3, schema))
        self.assertEqual({'percentage': '100'}, transform(str4, schema))
        self.assertEqual({'percentage': '-100'}, transform(str5, schema))

        float1 = {'percentage': 12.0000000000000000000000000001234556}
        float2 = {'percentage': 0.0123}
        float3 = {'percentage': 100.0123}
        float4 = {'percentage': -100.0123}
        float5 = {'percentage': 0.000001}
        float6 = {'percentage': 0.0000001}
        self.assertEqual({'percentage':'12.0'}, transform(float1, schema))
        self.assertEqual({'percentage':'0.0123'}, transform(float2, schema))
        self.assertEqual({'percentage':'100.0123'}, transform(float3, schema))
        self.assertEqual({'percentage':'-100.0123'}, transform(float4, schema))
        self.assertEqual({'percentage':'0.000001'}, transform(float5, schema))
        self.assertEqual({'percentage':'1E-7'}, transform(float6, schema))

        int1 = {'percentage': 123}
        int2 = {'percentage': 0}
        int3 = {'percentage': -1000}
        self.assertEqual({'percentage':'123'}, transform(int1, schema))
        self.assertEqual({'percentage':'0'}, transform(int2, schema))
        self.assertEqual({'percentage':'-1000'}, transform(int3, schema))

        dec1 = {'percentage': decimal.Decimal('1.1010101')}
        dec2 = {'percentage': decimal.Decimal('.111111111111111111111111')}
        dec3 = {'percentage': decimal.Decimal('-.111111111111111111111111')}
        dec4 = {'percentage': decimal.Decimal('100')}
        self.assertEqual({'percentage':'1.1010101'}, transform(dec1, schema))
        self.assertEqual({'percentage':'0.111111111111111111111111'}, transform(dec2, schema))
        self.assertEqual({'percentage':'-0.111111111111111111111111'}, transform(dec3, schema))
        self.assertEqual({'percentage':'100'}, transform(dec4, schema))

        bad1 = {'percentage': 'fsdkjl'}
        with self.assertRaises(SchemaMismatch):
            transform(bad1, schema)

        badnull = {'percentage': None}
        with self.assertRaises(SchemaMismatch):
            self.assertEqual({'percentage':None}, transform(badnull, schema))

class TestTransformerErrorState(unittest.TestCase):
    MULTI_TYPE = {"type": "object", "properties": {
        "f": {"type": ["null", "array", "string"], "items": {"type": "integer"}}}}
    ANY_OF = {"type": "object", "properties": {
        "f": {"anyOf": [{"type": "array", "items": {"type": "integer"}},
                        {"type": "string"}]}}}

    def test_no_errors_retained_after_success(self):
        for schema in (self.MULTI_TYPE, self.ANY_OF):
            trans = Transformer()
            for _ in range(3):
                trans.transform({"f": ["a", "b", "c"]}, schema)
                self.assertEqual([], trans.errors)

    def test_schema_mismatch_only_describes_failing_record(self):
        trans = Transformer()
        trans.transform({"f": ["a", "b"]}, self.ANY_OF)
        with self.assertRaises(SchemaMismatch) as ctx:
            trans.transform({"f": None}, {"type": "object", "properties": {
                "f": {"type": "integer"}}})
        self.assertNotIn("f.0", str(ctx.exception))
        self.assertEqual([[], ["f"]], sorted(e.path for e in trans.errors))

    def test_errors_reset_between_failing_records(self):
        trans = Transformer()
        schema = {"type": "object", "properties": {"f": {"type": "integer"}}}
        for _ in range(2):
            with self.assertRaises(SchemaMismatch):
                trans.transform({"f": "x"}, schema)
            self.assertEqual(2, len(trans.errors))

    def test_log_warning_skips_formatting_when_debug_disabled(self):
        trans = Transformer()
        trans.removed.add("a.b")
        logger = logging.getLogger("singer.transform")
        old = logger.level
        logger.setLevel(logging.INFO)
        try:
            with mock.patch("singer.transform.sorted", create=True) as srt:
                trans.log_warning()
            srt.assert_not_called()
        finally:
            logger.setLevel(old)


class TestTransformsWithMetadata(unittest.TestCase):

    def test_drops_no_data_when_not_dict(self):
        schema = {"type": "string"}
        metadata = {}
        string_value = "hello"
        self.assertEqual(string_value, transform(string_value, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

    def test_keeps_selected_data_from_dicts(self):
        schema = {"type": "object",
                  "properties": { "name": {"type": "string"}}}
        metadata = {('properties','name'): {"selected": True}}
        dict_value = {"name": "chicken"}
        self.assertEqual({"name": "chicken"}, transform(dict_value, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

    def test_keeps_automatic_data_from_dicts(self):
        schema = {"type": "object",
                  "properties": { "name": {"type": "string"}}}
        metadata = {('properties','name'): {"inclusion": "automatic"}}
        dict_value = {"name": "chicken"}
        self.assertEqual({"name": "chicken"}, transform(dict_value, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

    def test_keeps_fields_without_metadata(self):
        schema = {"type": "object",
                  "properties": { "name": {"type": "string"}}}
        metadata = {('properties','age'): {"inclusion": "automatic"}}
        dict_value = {"name": "chicken"}
        self.assertEqual({"name": "chicken"}, transform(dict_value, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

    def test_drops_fields_which_are_unselected(self):
        schema = {"type": "object",
                  "properties": { "name": {"type": "string"}}}
        metadata = {('properties','name'): {"selected": False}}
        dict_value = {"name": "chicken"}
        self.assertEqual({}, transform(dict_value, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

    def test_drops_fields_which_are_unsupported(self):
        schema = {"type": "object",
                  "properties": { "name": {"type": "string"}}}
        metadata = {('properties','name'): {"inclusion": "unsupported"}}
        dict_value = {"name": "chicken"}
        self.assertEqual({}, transform(dict_value, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

    def test_drops_nested_object_fields_which_are_unselected(self):
        schema = {"type": "object",
                   "properties": {"addr": {"type": "object",
                                            "properties": {"addr1": {"type": "string"},
                                                           "city": {"type": "string"},
                                                           "state": {"type": "string"},
                                                           'amount': {'type': 'integer'}}}}}
        metadata = {
            ('properties','addr'): {"selected": True},
            ('properties','addr', 'properties','amount'): {"selected": False}
        }
        data = {'addr':
            {'addr1': 'address_1', 'city': 'city_1', 'state': 'state_1', 'amount': '123'}
        }
        expected = {'addr':
            {'addr1': 'address_1', 'city': 'city_1', 'state': 'state_1'},
        }
        self.assertDictEqual(expected, transform(data, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

    def test_drops_nested_array_fields_which_are_unselected(self):
        schema = {"type": "object",
                   "properties": {"addrs": {"type": "array",
                                            "items": {"type": "object",
                                                      "properties": {"addr1": {"type": "string"},
                                                                     "city": {"type": "string"},
                                                                     "state": {"type": "string"},
                                                                     'amount': {'type': 'integer'}}}}}}
        metadata = {
            ('properties','addrs'): {"selected": True},
            ('properties','addrs','items','properties','amount'): {"selected": False}
        }
        data = {'addrs': [
                {'addr1': 'address_1', 'city': 'city_1', 'state': 'state_1', 'amount': '123'},
                {'addr1': 'address_2', 'city': 'city_2', 'state': 'state_2', 'amount': '456'}
            ]
        }
        expected = {'addrs': [
                {'addr1': 'address_1', 'city': 'city_1', 'state': 'state_1'},
                {'addr1': 'address_2', 'city': 'city_2', 'state': 'state_2'}
            ]
        }
        self.assertDictEqual(expected, transform(data, schema, NO_INTEGER_DATETIME_PARSING, metadata=metadata))

class TestResolveSchemaReferences(unittest.TestCase):
    def test_internal_refs_resolve(self):
        schema =  {"type": "object",
                   "definitions": { "string_type": {"type": "string"}},
                   "properties": { "name": {"$ref": "#/definitions/string_type"}}}
        result = resolve_schema_references(schema)
        self.assertEqual(result['properties']['name']['type'], "string")

    def test_external_refs_resolve(self):
        schema =  {"type": "object",
                   "properties": { "name": {"$ref": "references.json#/definitions/string_type"}}}
        refs =  {"references.json": {"definitions": { "string_type": {"type": "string"}}}}
        result = resolve_schema_references(schema, refs)
        self.assertEqual(result['properties']['name']['type'], "string")

    def test_refs_resolve_pattern_properties(self):
        schema =  {"type": "object",
                   "definitions": { "string_type": {"type": "string"}},
                   "patternProperties": {".+": {"$ref": "#/definitions/string_type"}}}
        result = resolve_schema_references(schema)
        self.assertEqual(result["patternProperties"][".+"]["type"], "string")

    def test_refs_resolve_items(self):
        schema =  {"type": "object",
                   "properties": { "dogs":
                                   {"type": "array",
                                    "items": {"$ref": "doggie.json#/dogs"}}}}
        refs =  {"doggie.json": {"dogs": {
                                   "type": "object",
                                   "properties": {
                                     "breed": {
                                       "type": "string"
                                     },
                                     "name": {
                                       "type": "string"}}}}}
        result = resolve_schema_references(schema, refs)
        self.assertEqual(result['properties']['dogs']['items']['properties']['breed'], {"type": "string"})

    def test_refs_resolve_nested(self):
        schema = {"type": "object",
                   "properties": {
                       "thing": {
                           "type": "object",
                           "properties": {
                               "name": {"$ref": "references.json#/definitions/string_type"}}}}}
        refs = {"references.json": {"definitions": { "string_type": {"type": "string"}}}}
        result = resolve_schema_references(schema, refs)
        self.assertEqual(result['properties']['thing']['properties']['name']['type'], "string")

    def test_indirect_reference(self):
        schema =  {"type": "object",
                   "properties": { "name": {"$ref": "references.json#/definitions/string_type"}}}
        refs =  {"references.json": {"definitions": { "string_type": {"$ref": "second_reference.json"}}},
                 "second_reference.json": {"type": "string"}}
        result = resolve_schema_references(schema, refs)
        self.assertEqual(result['properties']['name']['type'], "string")

    def test_refs_resolve_preserves_existing_fields(self):
        schema =  {"type": "object",
                   "properties": { "name": {"$ref": "references.json#/definitions/string_type",
                                            "still_here": "yep"}}}
        refs =  {"references.json": {"definitions": { "string_type": {"type": "string"}}}}
        result = resolve_schema_references(schema, refs)
        self.assertEqual(result['properties']['name']['type'], "string")
        self.assertEqual(result['properties']['name']['still_here'], "yep")

class TestPatternProperties(unittest.TestCase):
    def test_pattern_properties_match(self):
        schema = {"type": "object",
                  "patternProperties": { ".+": {"type": "string"}}}
        dict_value = {"name": "chicken", "unit_cost": '1.45', "SKU": '123456'}
        expected = dict(dict_value)
        self.assertEqual(expected, transform(dict_value, schema))

    def test_pattern_properties_match_multiple(self):
        schema = {"type": "object",
                  "patternProperties": { ".+?cost": {"type": "number"},
                                         ".+(?<!cost)$": {"type": "string"}}}
        dict_value = {"name": "chicken", "unit_cost": 1.45, "SKU": '123456'}
        expected = dict(dict_value)
        self.assertEqual(expected, transform(dict_value, schema))

class DummyMessage:
    """A dummy message object with an asdict() method."""
    def __init__(self, value):
        self.value = value

    def asdict(self):
        return {"value": self.value}


class TestAllowNan(unittest.TestCase):
    """Unit tests for allow_nan support in singer.messages."""

    def test_format_message_allow_nan_true(self):
        """Should serialize NaN successfully when allow_nan=True."""
        msg = DummyMessage(float("nan"))
        result = messages.format_message(msg, allow_nan=True)

        # The output JSON should contain NaN literal (not quoted)
        self.assertIn("NaN", result)

        # Replace NaN with null to make it valid JSON for parsing check
        json.loads(result.replace("NaN", "null"))

    def test_format_message_allow_nan_false(self):
        """Should raise ValueError when allow_nan=False and value is NaN."""
        msg = DummyMessage(float("nan"))
        with self.assertRaises(ValueError):
            messages.format_message(msg, allow_nan=False)

    def test_write_message_allow_nan_true(self):
        """Should write to stdout successfully when allow_nan=True."""
        msg = DummyMessage(float("nan"))
        fake_stdout = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = fake_stdout
        try:
            messages.write_message(msg, allow_nan=True)
            output = fake_stdout.getvalue()
            self.assertIn("NaN", output)
            self.assertTrue(output.endswith("\n"))
        finally:
            sys.stdout = original_stdout

    def test_write_message_allow_nan_false(self):
        """Should raise ValueError when allow_nan=False and message has NaN."""
        msg = DummyMessage(float("nan"))
        fake_stdout = io.StringIO()
        original_stdout = sys.stdout
        sys.stdout = fake_stdout
        try:
            with self.assertRaises(ValueError):
                messages.write_message(msg, allow_nan=False)
        finally:
            sys.stdout = original_stdout
