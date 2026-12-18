"""Validator perintah kendali drone hasil parsing NLP."""

from typing import Any

ALLOWED_ACTIONS = {"takeoff", "move", "rotate", "hover", "land"}
MOVE_DIRECTIONS = {"up", "down", "left", "right", "forward", "backward"}
ROTATE_DIRECTIONS = {"cw", "ccw"}

# Batas aman pengujian laboratorium
MIN_ALTITUDE = 0.5
MAX_ALTITUDE = 2.5
DEFAULT_ALTITUDE = 1.0

MIN_DISTANCE = 0.2
MAX_DISTANCE = 3.0
DEFAULT_DISTANCE = 1.0

MIN_ANGLE = 1
MAX_ANGLE = 360
DEFAULT_ANGLE = 90


def _reject(reason: str) -> dict[str, Any]:
    """Kembalikan struktur penolakan standar agar tidak dieksekusi drone."""
    return {
        "valid": False,
        "action": "rejected",
        "params": {},
        "reply": reason,
    }


def _is_valid_number(value: Any) -> bool:
    """Pastikan nilai bertipe int/float dan bukan bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_takeoff(params: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    altitude = params.get("altitude", DEFAULT_ALTITUDE)
    if not _is_valid_number(altitude):
        return False, {}, "Parameter ketinggian takeoff tidak valid."
    altitude = float(altitude)
    if not (MIN_ALTITUDE <= altitude <= MAX_ALTITUDE):
        return (
            False,
            {},
            f"Ketinggian takeoff harus antara {MIN_ALTITUDE} sampai {MAX_ALTITUDE} meter.",
        )
    return True, {"altitude": altitude}, ""


def _validate_move(params: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    direction = params.get("direction")
    if direction not in MOVE_DIRECTIONS:
        return False, {}, "Arah pergerakan drone tidak dikenali."

    distance = params.get("distance", DEFAULT_DISTANCE)
    if not _is_valid_number(distance):
        return False, {}, "Parameter jarak pergerakan tidak valid."
    distance = float(distance)
    if not (MIN_DISTANCE <= distance <= MAX_DISTANCE):
        return (
            False,
            {},
            f"Jarak pergerakan harus antara {MIN_DISTANCE} sampai {MAX_DISTANCE} meter.",
        )
    return True, {"direction": direction, "distance": distance}, ""


def _validate_rotate(params: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    direction = params.get("direction")
    if direction not in ROTATE_DIRECTIONS:
        return False, {}, "Arah rotasi drone harus searah atau berlawanan jarum jam."

    angle = params.get("angle", DEFAULT_ANGLE)
    if not _is_valid_number(angle):
        return False, {}, "Parameter sudut rotasi tidak valid."
    angle = int(round(angle))
    if not (MIN_ANGLE <= angle <= MAX_ANGLE):
        return (
            False,
            {},
            f"Sudut rotasi harus antara {MIN_ANGLE} sampai {MAX_ANGLE} derajat.",
        )
    return True, {"direction": direction, "angle": angle}, ""


def validate_command(parsed: dict[str, Any]) -> dict[str, Any]:
    """Validasi struktur, aksi, dan batas aman parameter perintah drone."""
    if not isinstance(parsed, dict):
        return _reject("Format perintah tidak valid.")

    action = parsed.get("action")
    if action == "unknown" or action not in ALLOWED_ACTIONS:
        reply = parsed.get("reply") or "Perintah tidak dikenali atau di luar kendali drone."
        return _reject(reply)

    raw_params = parsed.get("params")
    params = raw_params if isinstance(raw_params, dict) else {}
    reply = parsed.get("reply") or f"Perintah {action} diterima."

    if action in ("hover", "land"):
        return {
            "valid": True,
            "action": action,
            "params": {},
            "reply": reply,
        }

    validators = {
        "takeoff": _validate_takeoff,
        "move": _validate_move,
        "rotate": _validate_rotate,
    }
    ok, clean_params, error_msg = validators[action](params)
    if not ok:
        return _reject(error_msg)

    return {
        "valid": True,
        "action": action,
        "params": clean_params,
        "reply": reply,
    }
