import hashlib
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DB_PATH = os.path.join(os.path.dirname(__file__), "users.db")
HTML_PATH = os.path.join(os.path.dirname(__file__), "login.html")


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


class AuthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send_json({"status": "ok"})
            return
        if parsed.path in {"/", "/login.html"}:
            self._serve_file(HTML_PATH)
            return
        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/register":
            self._handle_register()
            return
        if parsed.path == "/api/login":
            self._handle_login()
            return
        if parsed.path == "/api/forgot-password":
            self._handle_forgot_password()
            return
        self._send_json({"error": "Not found"}, status=404)

    def _handle_register(self) -> None:
        try:
            data = self._read_json()
        except ValueError:
            self._send_json({"error": "Invalid JSON body"}, status=400)
            return

        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = (data.get("password") or "").strip()

        if not name or not email or not password:
            self._send_json({"error": "Name, email, and password are required"}, status=400)
            return

        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, hash_password(password)),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            self._send_json({"error": "An account with that email already exists"}, status=409)
            return
        conn.close()
        self._send_json({"message": "Account created successfully", "user": {"name": name, "email": email}})

    def _handle_login(self) -> None:
        try:
            data = self._read_json()
        except ValueError:
            self._send_json({"error": "Invalid JSON body"}, status=400)
            return

        identifier = (data.get("email") or data.get("name") or "").strip().lower()
        password = (data.get("password") or "").strip()

        if not identifier or not password:
            self._send_json({"error": "Name/email and password are required"}, status=400)
            return

        conn = sqlite3.connect(DB_PATH)
        user = conn.execute(
            "SELECT id, name, email FROM users WHERE (lower(email) = ? OR lower(name) = ?) AND password = ?",
            (identifier, identifier, hash_password(password)),
        ).fetchone()
        conn.close()

        if user:
            self._send_json({"message": "Login successful", "user": {"id": user[0], "name": user[1], "email": user[2]}})
        else:
            self._send_json({"error": "Invalid name/email or password"}, status=401)

    def _handle_forgot_password(self) -> None:
        try:
            data = self._read_json()
        except ValueError:
            self._send_json({"error": "Invalid JSON body"}, status=400)
            return

        email = (data.get("email") or "").strip().lower()
        new_password = (data.get("newPassword") or "").strip()

        if not email or not new_password:
            self._send_json({"error": "Email and new password are required"}, status=400)
            return

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.execute(
            "UPDATE users SET password = ? WHERE email = ?",
            (hash_password(new_password), email),
        )
        conn.commit()
        conn.close()

        if cursor.rowcount:
            self._send_json({"message": "Password updated successfully"})
        else:
            self._send_json({"error": "No account found with that email"}, status=404)

    def _read_json(self) -> dict:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length) if content_length else b"{}"
        return json.loads(raw_body.decode("utf-8"))

    def _serve_file(self, path: str) -> None:
        with open(path, "r", encoding="utf-8") as file:
            content = file.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", 8000), AuthHandler)
    print("Auth server running on http://localhost:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Shutting down server")
        server.server_close()
