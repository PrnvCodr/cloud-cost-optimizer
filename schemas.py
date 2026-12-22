"""JSON Schema contracts for the model responses."""

from jsonschema import Draft202012Validator

DRAFT = "https://json-schema.org/draft/2020-12/schema"
SERVICES = ("Compute", "Database", "Storage", "Networking", "Monitoring")
LEVELS = ("low", "medium", "high")
TEXT = {"type": "string", "pattern": r"\S"}
NONNEGATIVE = {"type": "number", "minimum": 0}
POSITIVE = {"type": "number", "exclusiveMinimum": 0}
TEXT_LIST = {"type": "array", "items": TEXT}
NONEMPTY_TEXT_LIST = {**TEXT_LIST, "minItems": 1}


def object_schema(properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


PROFILE_SCHEMA = object_schema({
    "name": TEXT,
    "description": TEXT,
    "budget_inr_per_month": POSITIVE,
    "tech_stack": {"type": "object", "propertyNames": TEXT, "additionalProperties": TEXT},
    "non_functional_requirements": TEXT_LIST,
})
PROFILE_SCHEMA["$schema"] = DRAFT

BILLING_RECORD = object_schema({
    "month": {"type": "string", "pattern": r"^[0-9]{4}-(0[1-9]|1[0-2])$"},
    "service": {"enum": list(SERVICES)},
    "resource_id": TEXT,
    "region": TEXT,
    "usage_type": TEXT,
    "usage_quantity": POSITIVE,
    "unit": TEXT,
    "cost_inr": NONNEGATIVE,
    "desc": TEXT,
    "synthetic": {"const": True},
})
BILLING_RECORD["properties"].update({
    "cloud_provider": {"enum": ["Azure", "GCP"]},
    "cloud_product": TEXT,
})
BILLING_RECORD["dependentRequired"] = {
    "cloud_provider": ["cloud_product"],
    "cloud_product": ["cloud_provider"],
}
BILLING_SCHEMA = {
    "$schema": DRAFT, "type": "array", "minItems": 12, "maxItems": 20, "items": BILLING_RECORD,
}

RECOMMENDATIONS_SCHEMA = {
    "$schema": DRAFT, "type": "array", "minItems": 6, "maxItems": 10,
    "items": object_schema({
        "title": TEXT,
        "service": {"enum": list(SERVICES)},
        "current_cost": NONNEGATIVE,
        "potential_savings": POSITIVE,
        "recommendation_type": TEXT,
        "description": TEXT,
        "implementation_effort": {"enum": list(LEVELS)},
        "risk_level": {"enum": list(LEVELS)},
        "steps": NONEMPTY_TEXT_LIST,
        "cloud_providers": NONEMPTY_TEXT_LIST,
        "affected_resource_ids": NONEMPTY_TEXT_LIST,
    }),
}


def check_schema(value, schema, label):
    validator = Draft202012Validator(schema)
    error = next(validator.iter_errors(value), None)
    if error is None:
        return
    parts = list(error.absolute_path)
    depth = 2 if isinstance(value, list) else 1
    path = ".".join(map(str, parts[:depth])) or "root"
    if error.validator == "required":
        missing = [field for field in error.validator_value if field not in error.instance]
        detail = "missing required field(s): " + ", ".join(missing)
    else:
        detail = f"failed the {error.validator} constraint"
    # Keep model-provided values and nested object keys out of retry prompts.
    raise ValueError(f"{label} at {path}: {detail}")
