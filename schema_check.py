
SCHEMA = {
    "subscriber_id": {"type": "str", "required": True},
    "plan_id": {"type": "str", "required": True, "allowed": ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08"]},
    "contract": {"type": "str", "required": True, "allowed": ["month-to-month", "one-year", "two-year"]},
    "tenure_months": {"type": "int", "required": True, "min": 1, "max": 72},
    "monthly_charges_inr": {"type": "float", "required": True, "min": 1, "max": 3000},
    "support_calls_30d": {"type": "int", "required": True, "min": 0, "max": 20},
    "autopay": {"type": "str", "required": True, "allowed": ["Yes", "No"]},
}


def is_missing(value):
    return str(value).strip().lower() in ("", "na", "null", "none")


def safe_int(value):
    try:
        return int(value)
    except (ValueError, TypeError, OverflowError):
        return None


def safe_float(value):
    try:
        return float(value)
    except (ValueError, TypeError, OverflowError):
        return None


def validate_record(record, schema=SCHEMA):
    violations = []

    for field, rules in schema.items():
        value = record.get(field, "")

        # Missing values stop further checks on this field.
        if is_missing(value):
            if rules.get("required"):
                violations.append((field, "required"))
            continue

        field_type = rules.get("type")

        # Type validation.
        if field_type == "int":
            converted = safe_int(value)
        elif field_type == "float":
            converted = safe_float(value)
        elif field_type == "str":
            converted = value if isinstance(value, str) else None
        else:
            converted = value

        if converted is None:
            violations.append((field, "type"))
            continue

        # Minimum validation.
        if "min" in rules and converted < rules["min"]:
            violations.append((field, "min"))

        # Maximum validation.
        if "max" in rules and converted > rules["max"]:
            violations.append((field, "max"))

        # Allowed values validation.
        if "allowed" in rules and converted not in rules["allowed"]:
            violations.append((field, "allowed"))

    return violations
