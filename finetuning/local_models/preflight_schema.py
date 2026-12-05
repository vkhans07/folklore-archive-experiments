"""Exercise every character of valid archive examples before model generation."""
import json
from pathlib import Path
from jsonschema import Draft202012Validator
from lmformatenforcer import JsonSchemaParser
from schema_compat import compatible_schema


def main():
    root = Path(__file__).resolve().parent
    bundle = json.loads((root / 'ablations-thinking/requests.json').read_text())
    schema = next(t['schema'] for t in bundle['tasks'] if t['target'] == 'archive')
    path = next((root / 'ablations-thinking/results/C_think_bf16/archive').glob('*/response.txt'))
    sample = json.loads(path.read_text())
    for value in [None, 1.5, True, 'unknown', [], [None, {'x': 2}], {'lat': 37, 'nested': {'x': True}}]:
        sample['location_collected']['geolocation'] = value
        Draft202012Validator(schema).validate(sample)
        parser = JsonSchemaParser(compatible_schema(schema))
        for index, c in enumerate(json.dumps(sample, ensure_ascii=True)):
            if c not in parser.get_allowed_characters():
                raise ValueError(f'Decoder rejected char={c!r} index={index} geolocation_type={type(value).__name__}')
            parser = parser.add_character(c)
        if not parser.can_end():
            raise ValueError('Decoder cannot end a schema-valid example')
    print('Schema decoder preflight passed for seven geolocation JSON types')


if __name__ == '__main__':
    main()
