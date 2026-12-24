"""A small JSON Schema (2020-12 subset) checker so tests can run without third-party packages.

Supports: type, const, enum, pattern, minLength, minimum, maximum, required, properties,
additionalProperties (bool or schema), minProperties, items, minItems, maxItems, uniqueItems,
contains, allOf, oneOf, if/then/else and local ``#/$defs/...`` references. Anything else in a
schema is a test failure, so the schemas cannot silently use keywords this checker ignores.
"""
import re

KNOWN = {"$schema", "$id", "$defs", "$ref", "title", "description", "type", "const", "enum", "pattern",
         "minLength", "minimum", "maximum", "required", "properties", "additionalProperties",
         "minProperties", "items", "minItems", "maxItems", "uniqueItems", "contains", "allOf", "oneOf",
         "if", "then", "else"}


def _ecma(pattern):
    """ECMA-262 ``$`` (no multiline flag) matches only at the very end; Python's ``$`` also
    matches before a trailing newline. Translate unescaped ``$`` to ``\\Z``."""
    return re.sub(r"(?<!\\)\$", r"\\Z", pattern)


def _type_ok(value, name):
    if name == "integer":
        return type(value) is int
    if name == "number":
        return type(value) in (int, float)
    if name == "string":
        return isinstance(value, str)
    if name == "boolean":
        return type(value) is bool
    if name == "null":
        return value is None
    if name == "array":
        return isinstance(value, list)
    if name == "object":
        return isinstance(value, dict)
    raise ValueError("unknown type %s" % name)


def unknown_keywords(schema, path="#"):
    """List keywords this checker does not implement (walks the whole schema)."""
    out = []
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key not in KNOWN:
                out.append("%s/%s" % (path, key))
            if key in ("properties", "$defs"):
                for name, sub in value.items():
                    out.extend(unknown_keywords(sub, "%s/%s/%s" % (path, key, name)))
            elif key in ("items", "additionalProperties", "contains", "if", "then", "else") and isinstance(value, dict):
                out.extend(unknown_keywords(value, "%s/%s" % (path, key)))
            elif key in ("allOf", "oneOf"):
                for index, sub in enumerate(value):
                    out.extend(unknown_keywords(sub, "%s/%s/%d" % (path, key, index)))
    return out


def errors(instance, schema, root=None, path="$"):
    root = schema if root is None else root
    if schema is True or schema == {}:
        return []
    if schema is False:
        return ["%s: not allowed" % path]
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].lstrip("#/").split("/"):
            target = target[part]
        return errors(instance, target, root, path)
    out = []
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_ok(instance, n) for n in names):
            return ["%s: expected %s" % (path, "/".join(names))]
    if "const" in schema and not (instance == schema["const"] and type(instance) is type(schema["const"])):
        out.append("%s: expected const %r" % (path, schema["const"]))
    if "enum" in schema and instance not in schema["enum"]:
        out.append("%s: not in enum" % path)
    if isinstance(instance, str):
        if "pattern" in schema and not re.search(_ecma(schema["pattern"]), instance):
            out.append("%s: pattern mismatch" % path)
        if len(instance) < schema.get("minLength", 0):
            out.append("%s: too short" % path)
    if type(instance) in (int, float):
        if "minimum" in schema and instance < schema["minimum"]:
            out.append("%s: below minimum" % path)
        if "maximum" in schema and instance > schema["maximum"]:
            out.append("%s: above maximum" % path)
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                out.append("%s: missing %s" % (path, key))
        props = schema.get("properties", {})
        for key, value in instance.items():
            if key in props:
                out.extend(errors(value, props[key], root, "%s.%s" % (path, key)))
            elif "additionalProperties" in schema:
                out.extend(errors(value, schema["additionalProperties"], root, "%s.%s" % (path, key)))
        if len(instance) < schema.get("minProperties", 0):
            out.append("%s: too few properties" % path)
    if isinstance(instance, list):
        if "items" in schema:
            for index, item in enumerate(instance):
                out.extend(errors(item, schema["items"], root, "%s[%d]" % (path, index)))
        if len(instance) < schema.get("minItems", 0):
            out.append("%s: too few items" % path)
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            out.append("%s: too many items" % path)
        if schema.get("uniqueItems") and len({repr(i) for i in instance}) != len(instance):
            out.append("%s: duplicate items" % path)
        if "contains" in schema and not any(not errors(i, schema["contains"], root) for i in instance):
            out.append("%s: contains failed" % path)
    for sub in schema.get("allOf", []):
        out.extend(errors(instance, sub, root, path))
    if "oneOf" in schema:
        passing = sum(1 for sub in schema["oneOf"] if not errors(instance, sub, root, path))
        if passing != 1:
            out.append("%s: matches %d of oneOf" % (path, passing))
    if "if" in schema:
        branch = "then" if not errors(instance, schema["if"], root, path) else "else"
        if branch in schema:
            out.extend(errors(instance, schema[branch], root, path))
    return out
