import unittest
from jsonschema import Draft202012Validator
from finetuning.local_models.schema_compat import compatible_schema


class SchemaCompatibilityTests(unittest.TestCase):
    def test_nullable_enum_preserves_allowed_values(self):
        original = {'enum': ['18-24', '45-4', None]}
        transformed = compatible_schema(original)
        for value in ['18-24', '45-4', None, '45-54', 1, {}, [], True]:
            self.assertEqual(Draft202012Validator(original).is_valid(value), Draft202012Validator(transformed).is_valid(value))

    def test_unconstrained_reference_accepts_every_json_type(self):
        original = {'type': 'object', 'required': ['geo'], 'properties': {'geo': {'$ref': '#/$defs/geo'}}, '$defs': {'geo': {'description': 'Format unspecified'}}}
        transformed = compatible_schema(original)
        for value in [None, False, 0, 1.4, 'x', [], [None, {'x': [1]}], {}, {'lat': 1, 'nested': {'x': True}}]:
            self.assertTrue(Draft202012Validator(transformed).is_valid({'geo': value}))
        self.assertEqual(original['$defs']['geo'], {'description': 'Format unspecified'})


if __name__ == '__main__':
    unittest.main()
