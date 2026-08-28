from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from bson.objectid import ObjectId
import bcrypt

from config import (
    PASSWORD_MIN_LENGTH,
    FORGOT_PASSWORD_MAX_PER_EMAIL,
    FORGOT_PASSWORD_EMAIL_WINDOW_MINUTES,
    FORGOT_PASSWORD_MAX_PER_IP,
    FORGOT_PASSWORD_IP_WINDOW_MINUTES,
)
from models.models import UserModel, BranchModel
from schemas.serializers import to_json_safe
from utils.mailer import send_email
from utils.password_reset import issue_token, consume_token, build_reset_link, build_reset_email
from utils import rate_limit

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.post("/login")
def login():
    body = request.get_json(silent=True) or {}
    username = body.get("username")
    password = body.get("password")
    if not username or not password:
        return jsonify(success=False, message="username & password wajib diisi"), 400

    user = UserModel.find_by_username(username)
    if not user or not bcrypt.checkpw(password.encode("utf-8"), user["password"]):
        return jsonify(success=False, message="Username atau password salah"), 401

    token = create_access_token(identity=str(user["_id"]), additional_claims={
        "username": user["username"],
        "branch_id": str(user["branch"]),
    })
    return jsonify(success=True, data={"access_token": token})


@auth_bp.post("/register")
def register():
    body = request.get_json(silent=True) or {}
    required = ["username", "password", "email", "alamat", "notelp", "branch"]
    if not all(body.get(k) for k in required):
        return jsonify(success=False, message="Field tidak lengkap"), 400

    if UserModel.find_by_username(body["username"]):
        return jsonify(success=False, message="Username sudah ada"), 400

    hashed_password = bcrypt.hashpw(body["password"].encode("utf-8"), bcrypt.gensalt())
    data = {
        "username": body["username"],
        "password": hashed_password,
        "email": body["email"],
        "alamat": body["alamat"],
        "notelp": body["notelp"],
        "branch": ObjectId(body["branch"]),
    }
    UserModel.insert_user(data)
    return jsonify(success=True), 201


@auth_bp.get("/me")
@jwt_required()
def me():
    user_id = get_jwt_identity()
    user = UserModel.find_by_id(user_id)
    if not user:
        return jsonify(success=False, message="User tidak ditemukan"), 404

    user_safe = to_json_safe(user)
    user_safe.pop("password", None)
    return jsonify(success=True, data=user_safe)


@auth_bp.post("/logout")
@jwt_required()
def logout():
    # JWT stateless: client cukup hapus token lokal.
    return jsonify(success=True, message="Logout berhasil, hapus token di client")

FORGOT_PASSWORD_MESSAGE = (
    "Kalau email tersebut terdaftar, link reset password sudah kami kirim ke sana"
)

RATE_LIMIT_MESSAGE = (
    "Terlalu banyak permintaan reset password. Coba lagi beberapa saat lagi"
)


@auth_bp.post("/forgot-password")
def forgot_password():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip()
    if not email:
        return jsonify(success=False, message="email wajib diisi"), 400

    # Kuota dicek sebelum user dicari, dan pesannya seragam supaya balasan
    # 429 tidak ikut membocorkan email mana yang terdaftar.
    ip = rate_limit.client_ip()
    email_key = email.lower()

    allowed_email, retry_email = rate_limit.check(
        "forgot_password_email", email_key,
        FORGOT_PASSWORD_MAX_PER_EMAIL, FORGOT_PASSWORD_EMAIL_WINDOW_MINUTES,
    )
    allowed_ip, retry_ip = rate_limit.check(
        "forgot_password_ip", ip,
        FORGOT_PASSWORD_MAX_PER_IP, FORGOT_PASSWORD_IP_WINDOW_MINUTES,
    )
    if not (allowed_email and allowed_ip):
        response = jsonify(success=False, message=RATE_LIMIT_MESSAGE)
        response.headers["Retry-After"] = str(max(retry_email, retry_ip))
        return response, 429

    # Dicatat setelah kedua kuota lolos, supaya permintaan yang ditolak tidak
    # ikut memperpanjang masa tunggu.
    rate_limit.record("forgot_password_email", email_key)
    rate_limit.record("forgot_password_ip", ip)

    user = UserModel.find_by_email(email)
    if user:
        raw_token = issue_token(str(user["_id"]))
        reset_link = build_reset_link(raw_token)
        subject, text_body, html_body = build_reset_email(user["username"], reset_link)
        send_email(user["email"], subject, text_body, html_body)

    return jsonify(success=True, message=FORGOT_PASSWORD_MESSAGE)


@auth_bp.post("/reset-password")
def reset_password():
    body = request.get_json(silent=True) or {}
    token = (body.get("token") or "").strip()
    password = body.get("password") or ""

    if not token or not password:
        return jsonify(success=False, message="token & password wajib diisi"), 400

    if len(password) < PASSWORD_MIN_LENGTH:
        return jsonify(
            success=False,
            message=f"Password minimal {PASSWORD_MIN_LENGTH} karakter",
        ), 400

    user_id = consume_token(token)
    if not user_id:
        return jsonify(success=False, message="Token tidak valid atau sudah kedaluwarsa"), 400

    user = UserModel.find_by_id(user_id)
    if not user:
        return jsonify(success=False, message="User tidak ditemukan"), 404

    hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    UserModel.update_user(user_id, {"password": hashed_password})

    return jsonify(success=True, message="Password berhasil diubah, silakan login ulang")
