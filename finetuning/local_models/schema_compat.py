"""Equivalent explicit types for schema features LMFE 0.11.3 cannot infer."""


def compatible_schema(schema):
    if not isinstance(schema, dict):
        return schema
    result = dict(schema)
    for keyword in ('properties', '$defs', 'definitions', 'patternProperties'):
        if keyword in result:
            result[keyword] = {k: compatible_schema(v) for k, v in result[keyword].items()}
    for keyword in ('items', 'additionalProperties'):
        if isinstance(result.get(keyword), dict):
            result[keyword] = compatible_schema(result[keyword])
    for keyword in ('anyOf', 'allOf', 'oneOf', 'prefixItems'):
        if keyword in result:
            result[keyword] = [compatible_schema(v) for v in result[keyword]]
    enum = result.get('enum')
    if enum and None in enum and all(isinstance(x, str) or x is None for x in enum):
        result.pop('enum')
        result['anyOf'] = [{'type': 'string', 'enum': [x for x in enum if x is not None]}, {'type': 'null'}]
    # Description-only schemas permit any JSON value. LMFE needs explicit types.
    annotations = {'description', 'title', '$comment', 'default', 'examples', '$id', '$schema'}
    if not set(result) - annotations:
        result['type'] = ['string', 'number', 'boolean', 'object', 'array', 'null']
    return result
