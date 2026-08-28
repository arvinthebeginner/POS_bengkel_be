from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from models.models import UserModel
from schemas.serializers import to_json_safe

profile_bp = Blueprint("profile", __name__, url_prefix="/profile")

EDITABLE_FIELDS = ["username", "email", "alamat", "notelp"]
FORBIDDEN_FIELDS = ["password", "branch", "_id"]


def _profile_response(user):
    user_safe = to_json_safe(user)
    user_safe.pop("password", None)
    return user_safe


@profile_bp.get("")
@jwt_required()
def get_profile():
    user_id = get_jwt_identity()
    user = UserModel.find_by_id(user_id)
    if not user:
        return jsonify(success=False, message="User tidak ditemukan"), 404

    return jsonify(success=True, data=_profile_response(user))


@profile_bp.put("")
@jwt_required()
def update_profile():
    user_id = get_jwt_identity()
    user = UserModel.find_by_id(user_id)
    if not user:
        return jsonify(success=False, message="User tidak ditemukan"), 404

    body = request.get_json(silent=True) or {}

    ditolak = [k for k in FORBIDDEN_FIELDS if k in body]
    if ditolak:
        return jsonify(
            success=False,
            message=f"Field {', '.join(ditolak)} tidak bisa diubah lewat endpoint ini",
        ), 400

    updated_data = {}
    for field in EDITABLE_FIELDS:
        if field not in body:
            continue
        value = body[field]
        if not isinstance(value, str) or not value.strip():
            return jsonify(success=False, message=f"Field {field} tidak boleh kosong"), 400
        updated_data[field] = value.strip()

    if not updated_data:
        return jsonify(success=False, message="Tidak ada field yang diubah"), 400

    email = updated_data.get("email")
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        return jsonify(success=False, message="Format email tidak valid"), 400

    username = updated_data.get("username")
    if username:
        existing = UserModel.find_by_username(username)
        if existing and str(existing["_id"]) != user_id:
            return jsonify(success=False, message="Username sudah ada"), 400

    UserModel.update_user(user_id, updated_data)

    fresh = UserModel.find_by_id(user_id)
    payload = {"success": True, "data": _profile_response(fresh)}
    if username and username != user.get("username"):
        # Claim "username" di JWT sekarang basi, client perlu login ulang.
        payload["token_stale"] = True

    return jsonify(payload)
