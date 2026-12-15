import json

CONTRACT = {
    "reasoning": {"type": "string"},
    "customer_name": {"type": "string", "nullable": True},
    "product": {"type": "string", "nullable": True},

    "issue_type": {
        "type": "string",
        "allowed": ["billing", "technical", "cancellation", "other"]
    },

    "urgency": {
        "type": "string",
        "allowed": ["urgent", "normal", "low"]
    },

    "refund_requested": {"type": "boolean"},
    "amount_inr": {"type": "number", "nullable": True}
}


def clean_for_prompt(text):
    return " ".join(text.replace("!", "").split())


def build_prompt(text, feedback=""):
    prompt = (
        "Write only valid JSON following this contract\n"
        + json.dumps(CONTRACT)
    )

    if feedback:
        prompt += "\n" + feedback

    prompt += "\nMESSAGE: " + clean_for_prompt(text)

    return prompt


def parse(raw):
    """Parse a model response as one JSON object."""
    try:
        result = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as error:
        raise ValueError("Response is not valid JSON") from error

    if not isinstance(result, dict):
        raise ValueError("Response must be a JSON object")

    return result


def check(result):
    problems = []

    for field, rule in CONTRACT.items():

        if field not in result:
            problems.append(f"{field}: missing key")
            continue

        value = result[field]

        if value is None and rule.get("nullable", False):
            continue

        expected_type = rule["type"]

        if expected_type == "string":
            valid = isinstance(value, str)

        elif expected_type == "boolean":
            valid = isinstance(value, bool)

        elif expected_type == "number":
            valid = (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
            )

        else:
            valid = False

        if not valid:
            problems.append(f"{field}: wrong type")
            continue

        if "allowed" in rule:
            if value not in rule["allowed"]:
                problems.append(f"{field}: invalid value")

    return problems
