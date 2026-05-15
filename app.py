from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import requests
import jwt
import datetime
import uuid
import os
import base64
from urllib.parse import quote

app = Flask(__name__)
CORS(app)

# ================= CONFIG =================

SUPABASE_URL = "https://jgvmpvsvrjsmltpyxjcg.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Impndm1wdnN2cmpzbWx0cHl4amNnIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc3ODcwNjgxOSwiZXhwIjoyMDk0MjgyODE5fQ.obM0dOsjvWyUprE_qVm3ekLvmoBVOKtWZn2J3NNVPw4"

SECRET_KEY = "akp_secret"

BUCKET = "photos"

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json"
}

# ================= HELPERS =================

def auth_user():

    auth = request.headers.get("Authorization")

    if not auth:
        return None

    token = auth.replace("Bearer ", "")

    try:
        decoded = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=["HS256"]
        )

        return decoded["user_id"]

    except:
        return None


def sb_get(table, query=""):

    return requests.get(
        f"{SUPABASE_URL}/rest/v1/{table}?{query}",
        headers=HEADERS
    )


def sb_post(table, data):

    h = {
        **HEADERS,
        "Prefer": "return=representation"
    }

    return requests.post(
        f"{SUPABASE_URL}/rest/v1/{table}",
        json=data,
        headers=h
    )


def sb_delete(table, query=""):

    return requests.delete(
        f"{SUPABASE_URL}/rest/v1/{table}?{query}",
        headers=HEADERS
    )


def upload_storage(filename, data, ctype):

    url = f"{SUPABASE_URL}/storage/v1/object/{BUCKET}/{filename}"

    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": ctype
    }

    return requests.post(
        url,
        headers=headers,
        data=data
    )


def public_url(filename):

    return f"{SUPABASE_URL}/storage/v1/object/public/{BUCKET}/{filename}"

# ================= HOME =================

@app.route("/")
def home():

    return jsonify({
        "message": "AKP ShaadiScan Backend Running ✅"
    })

# ================= REGISTER =================

@app.route("/api/register", methods=["POST"])
def register():

    try:

        data = request.get_json()

        name = data.get("name", "").strip()
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        if not name or not email or not password:

            return jsonify({
                "error": "All fields required"
            }), 400

        safe_email = quote(email)

        check = sb_get(
            "users",
            f"email=eq.{safe_email}"
        )

        if check.ok and len(check.json()) > 0:

            return jsonify({
                "error": "Email already exists"
            }), 409

        hashed = generate_password_hash(password)

        user_data = {
            "id": str(uuid.uuid4()),
            "name": name,
            "email": email,
            "password": hashed
        }

        res = sb_post("users", user_data)

        if not res.ok:

            return jsonify({
                "error": res.text
            }), 500

        return jsonify({
            "message": "Registered successfully"
        })

    except Exception as e:

        return jsonify({
            "error": str(e)
        }), 500

# ================= LOGIN =================

@app.route("/api/login", methods=["POST"])
def login():

    try:

        data = request.get_json()

        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        safe_email = quote(email)

        res = sb_get(
            "users",
            f"email=eq.{safe_email}"
        )

        if not res.ok or len(res.json()) == 0:

            return jsonify({
                "error": "Invalid credentials"
            }), 401

        user = res.json()[0]

        if not check_password_hash(
            user["password"],
            password
        ):

            return jsonify({
                "error": "Invalid credentials"
            }), 401

        token = jwt.encode({
            "user_id": user["id"],
            "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
        }, SECRET_KEY, algorithm="HS256")

        return jsonify({
            "token": token,
            "user": {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"]
            }
        })

    except Exception as e:

        return jsonify({
            "error": str(e)
        }), 500

# ================= PROFILE =================

@app.route("/api/profile")
def profile():

    user_id = auth_user()

    if not user_id:

        return jsonify({
            "error": "Unauthorized"
        }), 401

    res = sb_get(
        "photos",
        f"uploaded_by=eq.{user_id}"
    )

    photos = res.json() if res.ok else []

    return jsonify({
        "photo_count": len(photos),
        "joined": "2026"
    })

# ================= UPLOAD =================

@app.route("/api/upload", methods=["POST"])
def upload():

    user_id = auth_user()

    if not user_id:

        return jsonify({
            "error": "Unauthorized"
        }), 401

    if "photo" not in request.files:

        return jsonify({
            "error": "No file"
        }), 400

    file = request.files["photo"]

    ext = file.filename.split(".")[-1]

    filename = f"{uuid.uuid4().hex}.{ext}"

    upload = upload_storage(
        filename,
        file.read(),
        file.content_type
    )

    if not upload.ok:

        return jsonify({
            "error": upload.text
        }), 500

    url = public_url(filename)

    db = sb_post("photos", {
        "id": str(uuid.uuid4()),
        "filename": filename,
        "storage_url": url,
        "uploaded_by": user_id,
        "label": file.filename
    })

    if not db.ok:

        return jsonify({
            "error": db.text
        }), 500

    return jsonify({
        "url": url
    })

# ================= CAMERA =================

@app.route("/api/upload-camera", methods=["POST"])
def upload_camera():

    user_id = auth_user()

    if not user_id:

        return jsonify({
            "error": "Unauthorized"
        }), 401

    data = request.get_json()

    image = data.get("image")
    label = data.get("label", "Camera")

    if not image:

        return jsonify({
            "error": "No image"
        }), 400

    image = image.split(",")[1]

    binary = base64.b64decode(image)

    filename = f"{uuid.uuid4().hex}.jpg"

    upload = upload_storage(
        filename,
        binary,
        "image/jpeg"
    )

    if not upload.ok:

        return jsonify({
            "error": upload.text
        }), 500

    url = public_url(filename)

    db = sb_post("photos", {
        "id": str(uuid.uuid4()),
        "filename": filename,
        "storage_url": url,
        "uploaded_by": user_id,
        "label": label
    })

    return jsonify({
        "url": url
    })

# ================= MY PHOTOS =================

@app.route("/api/my-photos")
def my_photos():

    user_id = auth_user()

    if not user_id:

        return jsonify({
            "error": "Unauthorized"
        }), 401

    res = sb_get(
        "photos",
        f"uploaded_by=eq.{user_id}&order=uploaded_at.desc"
    )

    data = []

    if res.ok:

        for p in res.json():

            data.append({
                "id": p["id"],
                "url": p["storage_url"],
                "label": p.get("label", "Photo"),
                "uploaded_at": "Uploaded"
            })

    return jsonify({
        "photos": data
    })

# ================= ALL GALLERY =================

@app.route("/api/gallery")
def gallery():

    user_id = auth_user()

    if not user_id:

        return jsonify({
            "error": "Unauthorized"
        }), 401

    res = sb_get(
        "photos",
        "order=uploaded_at.desc"
    )

    data = []

    if res.ok:

        for p in res.json():

            data.append({
                "id": p["id"],
                "url": p["storage_url"],
                "label": p.get("label", "Photo"),
                "uploaded_at": "Wedding Upload"
            })

    return jsonify({
        "photos": data
    })

# ================= DELETE =================

@app.route("/api/photo/<pid>", methods=["DELETE"])
def delete_photo(pid):

    user_id = auth_user()

    if not user_id:

        return jsonify({
            "error": "Unauthorized"
        }), 401

    sb_delete(
        "photos",
        f"id=eq.{pid}&uploaded_by=eq.{user_id}"
    )

    return jsonify({
        "message": "Deleted"
    })

# ================= RUN =================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port
    )