"""JSON-only DynamoDB wire values for the moderation schema (no binary or sets)."""
from decimal import Decimal


def encode(value):
    if value is None:
        return {"NULL": True}
    if isinstance(value, bool):
        return {"BOOL": value}
    if isinstance(value, str):
        return {"S": value}
    if isinstance(value, int):
        return {"N": str(value)}
    if isinstance(value, (float, Decimal)):
        return {"N": str(value)}
    if isinstance(value, list):
        return {"L": [encode(item) for item in value]}
    if isinstance(value, dict):
        return {"M": {key: encode(item) for key, item in value.items()}}
    raise TypeError("Moderation data must contain JSON values only.")


def decode(value):
    if "NULL" in value:
        return None
    if "S" in value:
        return value["S"]
    if "BOOL" in value:
        return value["BOOL"]
    if "N" in value:
        number = Decimal(value["N"])
        return int(number) if number == number.to_integral_value() else float(number)
    if "L" in value:
        return [decode(item) for item in value["L"]]
    if "M" in value:
        return {key: decode(item) for key, item in value["M"].items()}
    raise ValueError("Unsupported DynamoDB value in moderation data.")


def encode_item(item):
    return {key: encode(value) for key, value in item.items()}


def decode_item(item):
    return {key: decode(value) for key, value in item.items()}
