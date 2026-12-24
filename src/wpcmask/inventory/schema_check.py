"""Validate catalogue documents against ``schemas/catalogue.schema.json``.

A small validator for the subset of JSON Schema the catalogue schema uses (standard
library only): ``type``, ``enum``, ``const``, ``required``, ``properties``,
``additionalProperties``, ``patternProperties``, ``items``, ``minItems``, ``uniqueItems``,
``pattern``, ``minLength``, ``minimum``, ``maximum``, ``$ref`` (local ``#/$defs/...``),
``anyOf`` and ``oneOf``. Any other keyword in the schema is an error, so the schema cannot
silently rely on something this validator ignores.
"""
import json
import os
import re

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), "schemas", "catalogue.schema.json")
SUPPORTED = frozenset([
    "$schema", "$id", "$defs", "$ref", "$comment", "title", "description", "type", "enum", "const", "required",
    "properties", "additionalProperties", "patternProperties", "items", "minItems", "uniqueItems", "pattern",
    "minLength", "minimum", "maximum", "anyOf", "oneOf", "examples",
])
_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}
_cache = {}


class SchemaError(Exception):
    pass


def load_schema(path=None):
    path = path or SCHEMA_PATH
    if path not in _cache:
        if not os.path.isfile(path):
            raise SchemaError("catalogue schema not found at schemas/catalogue.schema.json")
        with open(path, "r", encoding="utf-8") as handle:
            schema = json.load(handle)
        _check_keywords(schema, "#")
        _cache[path] = schema
    return _cache[path]


def _check_keywords(node, where):
    if isinstance(node, dict):
        for key, value in node.items():
            if key not in SUPPORTED:
                raise SchemaError("unsupported schema keyword %r at %s" % (key, where))
            if key in ("properties", "patternProperties", "$defs"):
                for name, sub in value.items():
                    _check_keywords(sub, "%s/%s/%s" % (where, key, name))
            elif key in ("items", "additionalProperties") and isinstance(value, dict):
                _check_keywords(value, "%s/%s" % (where, key))
            elif key in ("anyOf", "oneOf"):
                for index, sub in enumerate(value):
                    _check_keywords(sub, "%s/%s/%d" % (where, key, index))


def _resolve(root, ref):
    if not ref.startswith("#/"):
        raise SchemaError("only local references are supported: %s" % ref)
    node = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def _validate(value, schema, root, path, errors):
    if "$ref" in schema:
        _validate(value, _resolve(root, schema["$ref"]), root, path, errors)
        return
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPES[t](value) for t in types):
            errors.append("%s: expected %s" % (path, "/".join(types)))
            return
    if "const" in schema and value != schema["const"]:
        errors.append("%s: expected constant %r" % (path, schema["const"]))
    if "enum" in schema and value not in schema["enum"]:
        errors.append("%s: %r is not one of %s" % (path, value, schema["enum"]))
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append("%s: %r does not match %s" % (path, value, schema["pattern"]))
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append("%s: shorter than %d" % (path, schema["minLength"]))
    if _TYPES["number"](value):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append("%s: below %s" % (path, schema["minimum"]))
        if "maximum" in schema and value > schema["maximum"]:
            errors.append("%s: above %s" % (path, schema["maximum"]))
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append("%s: missing %s" % (path, key))
        properties = schema.get("properties", {})
        patterns = schema.get("patternProperties", {})
        for key, item in value.items():
            matched = False
            if key in properties:
                matched = True
                _validate(item, properties[key], root, "%s.%s" % (path, key), errors)
            for pattern, sub in patterns.items():
                if re.search(pattern, key):
                    matched = True
                    _validate(item, sub, root, "%s.%s" % (path, key), errors)
            if not matched:
                extra = schema.get("additionalProperties", True)
                if extra is False:
                    errors.append("%s: unexpected property %s" % (path, key))
                elif isinstance(extra, dict):
                    _validate(item, extra, root, "%s.%s" % (path, key), errors)
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append("%s: fewer than %d items" % (path, schema["minItems"]))
        if schema.get("uniqueItems"):
            seen = set()
            for item in value:
                marker = json.dumps(item, sort_keys=True)
                if marker in seen:
                    errors.append("%s: duplicate item" % path)
                    break
                seen.add(marker)
        if "items" in schema:
            for index, item in enumerate(value):
                _validate(item, schema["items"], root, "%s[%d]" % (path, index), errors)
    for keyword in ("anyOf", "oneOf"):
        if keyword in schema:
            passing = 0
            for sub in schema[keyword]:
                sub_errors = []
                _validate(value, sub, root, path, sub_errors)
                if not sub_errors:
                    passing += 1
            if keyword == "anyOf" and passing == 0:
                errors.append("%s: matches none of anyOf" % path)
            if keyword == "oneOf" and passing != 1:
                errors.append("%s: matches %d of oneOf, expected exactly 1" % (path, passing))


def validate(value, schema, root=None):
    errors = []
    _validate(value, schema, root or schema, "$", errors)
    return errors


def validate_document(document, kind, schema_path=None):
    """Validate one catalogue document of the given kind. Returns a list of error strings."""
    root = load_schema(schema_path)
    definition = root["$defs"].get(kind.replace("-", "_") + "_file")
    if definition is None:
        return ["no schema definition for document kind %r" % kind]
    return validate(document, definition, root)
