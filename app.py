"""
Flask signup/login app connected to a MySQL database.

Before running, create the database table with schema.sql and configure
database credentials in a .env file. See WEB_APP_README.md for details.
"""

from __future__ import annotations

import base64
import os
import sqlite3
import webbrowser
from functools import wraps
from threading import Lock, Timer
from typing import Any, Callable

import cv2
import mysql.connector
import numpy as np
from dotenv import load_dotenv
from flask import Flask, Response, flash, jsonify, redirect, render_template, request, session, url_for
from mysql.connector import Error
from werkzeug.security import check_password_hash, generate_password_hash

from drowsiness_detector import DrowsinessFrameProcessor


load_dotenv()


app = Flask(__name__, template_folder='frontend/templates', static_folder='frontend/static')
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-key")
web_frame_processor = DrowsinessFrameProcessor(play_sound=True)
web_frame_processor_lock = Lock()
db_schema_lock = Lock()
DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").strip().lower()
SQLITE_PATH = os.getenv("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "app.db"))


class SQLiteCursorWrapper:
    """Adapter so existing MySQL-style queries work with sqlite."""

    def __init__(self, cursor: sqlite3.Cursor, dictionary: bool) -> None:
        self._cursor = cursor
        self._dictionary = dictionary

    @staticmethod
    def _normalize_query(query: str) -> str:
        return query.replace("%s", "?")

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        self._cursor.execute(self._normalize_query(query), params)

    def fetchone(self) -> dict[str, Any] | tuple[Any, ...] | None:
        row = self._cursor.fetchone()
        if row is None:
            return None
        if self._dictionary:
            return dict(row)
        return tuple(row)

    def close(self) -> None:
        self._cursor.close()


class SQLiteConnectionWrapper:
    """Adapter that provides the methods used in route handlers."""

    def __init__(self, db_path: str) -> None:
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

    def cursor(self, dictionary: bool = False) -> SQLiteCursorWrapper:
        return SQLiteCursorWrapper(self._conn.cursor(), dictionary=dictionary)

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def is_connected(self) -> bool:
        return True


def ensure_sqlite_schema(connection: SQLiteConnectionWrapper) -> None:
    """Create users table for sqlite deployments when missing."""

    with db_schema_lock:
        cursor = connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.commit()
        finally:
            cursor.close()


def get_db_connection() -> Any:
    """Create and return a database connection."""

    if DB_ENGINE == "sqlite":
        connection = SQLiteConnectionWrapper(SQLITE_PATH)
        ensure_sqlite_schema(connection)
        return connection

    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "login_system"),
        use_pure=True,
    )


def generate_drowsiness_stream() -> Any:
    """Yield annotated webcam frames as an MJPEG stream."""

    camera_index = int(os.getenv("CAMERA_INDEX", "0"))
    processor = DrowsinessFrameProcessor(play_sound=True)
    camera = cv2.VideoCapture(camera_index)

    try:
        if not camera.isOpened():
            raise RuntimeError(f"Could not open webcam index {camera_index}.")

        while True:
            ok, frame = camera.read()
            if not ok:
                break

            annotated_frame = processor.process(frame)
            encoded, buffer = cv2.imencode(".jpg", annotated_frame)
            if not encoded:
                continue

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + buffer.tobytes()
                + b"\r\n"
            )
    finally:
        camera.release()
        processor.close()


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Redirect anonymous users to the login page."""

    @wraps(view)
    def wrapped_view(*args: Any, **kwargs: Any) -> Any:
        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


@app.route("/")
def home() -> Any:
    """Show the landing page or dashboard link based on session state."""

    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/signup", methods=["GET", "POST"])
def signup() -> Any:
    """Create a new account with a hashed password."""

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("All fields are required.", "error")
            return render_template("signup.html", name=name, email=email)

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("signup.html", name=name, email=email)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("signup.html", name=name, email=email)

        password_hash = generate_password_hash(password)

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            existing_user = cursor.fetchone()

            if existing_user:
                flash("An account with this email already exists.", "error")
                return render_template("signup.html", name=name, email=email)

            cursor.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (%s, %s, %s)",
                (name, email, password_hash),
            )
            connection.commit()

            flash("Account created successfully. Please log in.", "success")
            return redirect(url_for("login"))
        except (Error, sqlite3.Error) as exc:
            flash(f"Database error: {exc}", "error")
        finally:
            if "cursor" in locals():
                cursor.close()
            if "connection" in locals() and connection.is_connected():
                connection.close()

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login() -> Any:
    """Authenticate an existing user."""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email and password are required.", "error")
            return render_template("login.html", email=email)

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = %s",
                (email,),
            )
            user = cursor.fetchone()

            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]
                session["user_email"] = user["email"]
                flash("Logged in successfully.", "success")
                return redirect(url_for("dashboard"))

            flash("Invalid email or password.", "error")
        except (Error, sqlite3.Error) as exc:
            flash(f"Database error: {exc}", "error")
        finally:
            if "cursor" in locals():
                cursor.close()
            if "connection" in locals() and connection.is_connected():
                connection.close()

    return render_template("login.html")


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password() -> Any:
    """Reset an existing user's password after confirming their email."""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not email or not password:
            flash("Email and new password are required.", "error")
            return render_template("forgot_password.html", email=email)

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("forgot_password.html", email=email)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("forgot_password.html", email=email)

        password_hash = generate_password_hash(password)

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()

            if not user:
                flash("No account was found with that email address.", "error")
                return render_template("forgot_password.html", email=email)

            cursor.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (password_hash, user["id"]),
            )
            connection.commit()

            flash("Password updated successfully. Please log in.", "success")
            return redirect(url_for("login"))
        except (Error, sqlite3.Error) as exc:
            flash(f"Database error: {exc}", "error")
        finally:
            if "cursor" in locals():
                cursor.close()
            if "connection" in locals() and connection.is_connected():
                connection.close()

    return render_template("forgot_password.html")


@app.route("/dashboard")
@login_required
def dashboard() -> Any:
    """Show a protected page after successful login."""

    return render_template("dashboard.html")


@app.route("/video_feed")
@login_required
def video_feed() -> Response:
    """Stream the live drowsiness detection camera feed."""

    return Response(
        generate_drowsiness_stream(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/detect_frame", methods=["POST"])
@login_required
def detect_frame() -> Response:
    """Process a browser camera frame and return an annotated detection image."""

    payload = request.get_json(silent=True) or {}
    image_data = payload.get("image", "")

    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    if not image_data:
        return jsonify({"error": "No camera frame was received."}), 400

    try:
        frame_bytes = base64.b64decode(image_data)
        frame_array = np.frombuffer(frame_bytes, dtype=np.uint8)
        frame = cv2.imdecode(frame_array, cv2.IMREAD_COLOR)

        if frame is None:
            return jsonify({"error": "Camera frame could not be decoded."}), 400

        with web_frame_processor_lock:
            annotated_frame = web_frame_processor.process(frame)
            drowsy = web_frame_processor.state.alarm_active

        encoded, buffer = cv2.imencode(".jpg", annotated_frame)
        if not encoded:
            return jsonify({"error": "Detection frame could not be encoded."}), 500

        encoded_image = base64.b64encode(buffer).decode("ascii")
        return jsonify(
            {
                "image": f"data:image/jpeg;base64,{encoded_image}",
                "drowsy": drowsy,
            }
        )
    except (ValueError, cv2.error) as exc:
        return jsonify({"error": f"Detection failed: {exc}"}), 400


@app.route("/camera_status")
@login_required
def camera_status() -> Response:
    """Check whether the configured laptop camera can be opened."""

    camera_index = int(os.getenv("CAMERA_INDEX", "0"))
    camera = cv2.VideoCapture(camera_index)

    try:
        available = camera.isOpened()
    finally:
        camera.release()

    return jsonify(
        {
            "available": available,
            "camera_index": camera_index,
            "label": f"Laptop camera {camera_index}",
        }
    )


@app.route("/logout", methods=["POST"])
def logout() -> Any:
    """End the current user session."""

    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


if __name__ == "__main__":
    host = os.getenv("FLASK_RUN_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_RUN_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "1") == "1"
    should_open_browser = os.getenv("OPEN_BROWSER_ON_START", "1") == "1"

    # In debug mode, Werkzeug starts a reloader process. Open the browser only once.
    is_reloader_process = os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    if should_open_browser and (not debug or is_reloader_process):
        Timer(1.0, lambda: webbrowser.open(f"http://{host}:{port}/login")).start()

    app.run(host=host, port=port, debug=debug)
