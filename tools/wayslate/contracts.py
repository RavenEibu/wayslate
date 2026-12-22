"""Checks for the subset of JSON Schema used by the lifecycle commands."""
import json
import re
from functools import cache

from .common import kit_root


@cache
def schema(name):
    path = kit_root() / "contracts" / f"{name}.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def validate(name, data):
    root = schema(name)

    def check(rule, value, key):
        def require(condition):
            if not condition:
                raise ValueError(f"invalid {key}")

        if "$ref" in rule:
            check(root["$defs"][rule["$ref"].split("/")[-1]], value, key)
        if "oneOf" in rule:
            count = 0
            for option in rule["oneOf"]:
                try:
                    check(option, value, key)
                    count += 1
                except ValueError:
                    pass
            require(count == 1)
        if "const" in rule:
            require(type(value) is type(rule["const"]) and value == rule["const"])
        if "enum" in rule:
            require(value in rule["enum"])
        kind = rule.get("type")
        if kind == "object":
            require(isinstance(value, dict))
            required = set(rule.get("required", ()))
            properties = rule.get("properties", {})
            require(required <= value.keys())
            additional = rule.get("additionalProperties", True)
            if additional is False:
                require(value.keys() <= properties.keys())
            for field, item in value.items():
                if field in properties:
                    check(properties[field], item, f"{key}.{field}")
                elif isinstance(additional, dict):
                    check(additional, item, f"{key}.{field}")
        elif kind == "array":
            require(isinstance(value, list))
            require(rule.get("minItems", 0) <= len(value) <= rule.get("maxItems", len(value)))
            if rule.get("uniqueItems"):
                require(len({json.dumps(x, sort_keys=True) for x in value}) == len(value))
            for i, item in enumerate(value):
                check(rule["items"], item, f"{key}[{i}]")
        elif kind == "string":
            require(isinstance(value, str))
            require(rule.get("minLength", 0) <= len(value) <= rule.get("maxLength", len(value)))
            if "pattern" in rule:
                require(re.search(rule["pattern"], value) and not value.endswith("\n"))
        elif kind == "boolean":
            require(type(value) is bool)
        elif kind == "integer":
            require(type(value) is int)
            if "minimum" in rule:
                require(value >= rule["minimum"])
            if "maximum" in rule:
                require(value <= rule["maximum"])

    check(root, data, name)
    if name == "deployment-v2" and ("coordination" in data) != (data["mode"] == "GIT_REVIEWED_TEAM"):
        raise ValueError("coordination must match deployment mode")
    return data


def encoded(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()
