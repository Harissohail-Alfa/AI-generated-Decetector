from pathlib import Path
import sqlite3
import json
from html import escape
from flask import Flask, jsonify, redirect, request, Response, session
from werkzeug.security import check_password_hash, generate_password_hash
from ai_detector import analyze_text_for_ai
from image_detector import analyze_image_for_ai
import os
from datetime import datetime

import utils.transport
import utils.session
app = Flask(__name__)
app.secret_key = "secretkey123"

BASE_DIR = Path(__file__).resolve().parent
LOGIN_HTML_PATH = BASE_DIR / "login.html"
DASHBOARD_HTML_PATH = BASE_DIR / "dashboard.html"
DATABASE_PATH = BASE_DIR / "database.db"


def get_db():
    return sqlite3.connect(DATABASE_PATH)


def init_db():
    with get_db() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                content TEXT
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                file_name TEXT,
                content_preview TEXT,
                ai_percentage INTEGER,
                human_percentage INTEGER,
                confidence INTEGER,
                uploaded_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS image_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                file_name TEXT NOT NULL,
                analyzed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
            """
        )
        columns = [row[1] for row in db.execute("PRAGMA table_info(users)").fetchall()]
        if "is_admin" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0")
        if "created_at" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN created_at TEXT")
        # Older databases may have gained this column without a default value.
        # Ensure both existing and future accounts always have a join date.
        db.execute("UPDATE users SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL")


init_db()


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identifier = (request.form.get("username", "") or request.form.get("name", "")).strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute(
            "SELECT id, name, email, password FROM users WHERE lower(email) = ? OR lower(name) = ?",
            (identifier, identifier),
        ).fetchone()
        db.close()
        if user and check_password_hash(user[3], password):
            session["user_id"] = user[0]
            return redirect("/dashboard")
    return Response(LOGIN_HTML_PATH.read_text(encoding="utf-8"), mimetype="text/html")


@app.route("/login.html")
def login_page():
    return Response(LOGIN_HTML_PATH.read_text(encoding="utf-8"), mimetype="text/html")


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or request.form
    identifier = (data.get("email") or data.get("username") or data.get("name") or "").strip().lower()
    password = data.get("password", "")
    if not identifier or not password:
        return jsonify({"error": "Name/email and password are required"}), 400

    db = get_db()
    user = db.execute(
        "SELECT id, name, email, password FROM users WHERE lower(email) = ? OR lower(name) = ?",
        (identifier, identifier),
    ).fetchone()
    db.close()

    if user and check_password_hash(user[3], password):
        session["user_id"] = user[0]
        return jsonify({"message": "Login successful", "user": {"id": user[0], "name": user[1], "email": user[2]}})
    return jsonify({"error": "Invalid name/email or password"}), 401


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password", "")
    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required"}), 400

    hashed_password = generate_password_hash(password)
    db = get_db()
    is_admin = db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    try:
        db.execute(
            "INSERT INTO users(name, email, password, is_admin, created_at) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
            (name, email, hashed_password, int(is_admin)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.close()
        return jsonify({"error": "An account with that email already exists"}), 409
    db.close()
    return jsonify({"message": "Account created successfully", "user": {"name": name, "email": email, "is_admin": bool(is_admin)}})


@app.route("/api/forgot-password", methods=["POST"])
def api_forgot_password():
    data = request.get_json(silent=True) or request.form
    email = (data.get("email") or "").strip().lower()
    new_password = data.get("newPassword") or data.get("password") or ""
    if not email or not new_password:
        return jsonify({"error": "Email and new password are required"}), 400

    db = get_db()
    cursor = db.execute("UPDATE users SET password = ? WHERE email = ?", (generate_password_hash(new_password), email))
    db.commit()
    db.close()

    if cursor.rowcount:
        return jsonify({"message": "Password updated successfully"})
    return jsonify({"error": "No account found with that email"}), 404


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        return api_register()
    return Response(LOGIN_HTML_PATH.read_text(encoding="utf-8"), mimetype="text/html")


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/")
    
    db = get_db()
    user = db.execute("SELECT id, name, email, is_admin FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    db.close()
    
    if not user:
        return redirect("/")
    
    html_content = DASHBOARD_HTML_PATH.read_text(encoding="utf-8")
    user_data = json.dumps({"name": user[1], "email": user[2], "is_admin": bool(user[3])})
    html_content = html_content.replace("</head>", f"<script>window.userData = {user_data};</script></head>")
    return Response(html_content, mimetype="text/html")


def _current_user_is_admin():
    if "user_id" not in session:
        return False
    db = get_db()
    row = db.execute("SELECT is_admin FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    db.close()
    return bool(row and row[0] == 1)


@app.route("/api/user-stats")
def user_stats():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    db = get_db()
    doc_count = db.execute("SELECT COUNT(*) FROM documents WHERE user_id = ?", (session["user_id"],)).fetchone()[0]
    text_analysis_count = db.execute(
        "SELECT COUNT(*) FROM analysis_results WHERE user_id = ? AND file_name = ?",
        (session["user_id"], "Pasted text"),
    ).fetchone()[0]
    document_analysis_count = db.execute(
        "SELECT COUNT(*) FROM analysis_results WHERE user_id = ? AND (file_name IS NULL OR file_name != ?)",
        (session["user_id"], "Pasted text"),
    ).fetchone()[0]
    image_analysis_count = db.execute(
        "SELECT COUNT(*) FROM image_analyses WHERE user_id = ?", (session["user_id"],)
    ).fetchone()[0]
    db.close()
    
    uploaded_document_count = max(doc_count, document_analysis_count)
    return jsonify({
        "doc_count": uploaded_document_count,
        "text_analysis_count": text_analysis_count,
        "document_analysis_count": document_analysis_count,
        "image_analysis_count": image_analysis_count,
        "account_usage": text_analysis_count + document_analysis_count + image_analysis_count,
    })


@app.route("/api/delete-activity", methods=["DELETE"])
def delete_activity():
    """Delete the current user's selected activity category."""
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401

    data = request.get_json(silent=True) or {}
    activity_type = data.get("type")
    if activity_type not in {"documents", "text", "images", "all"}:
        return jsonify({"error": "Choose a valid activity type."}), 400

    db = get_db()
    user_id = session["user_id"]
    if activity_type in {"documents", "all"}:
        db.execute("DELETE FROM documents WHERE user_id = ?", (user_id,))
        db.execute(
            "DELETE FROM analysis_results WHERE user_id = ? AND (file_name IS NULL OR file_name != ?)",
            (user_id, "Pasted text"),
        )
    if activity_type in {"text", "all"}:
        db.execute("DELETE FROM analysis_results WHERE user_id = ? AND file_name = ?", (user_id, "Pasted text"))
    if activity_type in {"images", "all"}:
        db.execute("DELETE FROM image_analyses WHERE user_id = ?", (user_id,))
    db.commit()
    db.close()

    labels = {"documents": "document activity", "text": "text-check activity", "images": "image-check activity", "all": "all activity"}
    return jsonify({"message": f"Deleted {labels[activity_type]}."})


@app.route("/api/admin/users")
def admin_users():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    if not _current_user_is_admin():
        return jsonify({"error": "Admin access required"}), 403
    
    db = get_db()
    rows = db.execute("SELECT id, name, email, is_admin FROM users ORDER BY id ASC").fetchall()
    db.close()
    return jsonify({
        "users": [
            {"id": row[0], "name": row[1], "email": row[2], "is_admin": bool(row[3])}
            for row in rows
        ]
    })


@app.route("/api/admin/delete-user/<int:user_id>", methods=["DELETE"])
def admin_delete_user(user_id):
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    if not _current_user_is_admin():
        return jsonify({"error": "Admin access required"}), 403
    if user_id == session["user_id"]:
        return jsonify({"error": "Administrators cannot delete their own account"}), 400

    db = get_db()
    target = db.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
    if not target:
        db.close()
        return jsonify({"error": "User not found"}), 404

    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.execute("DELETE FROM documents WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM analysis_results WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM image_analyses WHERE user_id = ?", (user_id,))
    db.commit()
    db.close()
    return jsonify({"message": "User deleted successfully"})


@app.route("/analyze", methods=["GET", "POST"])
def analyze():
    if "user_id" not in session:
        return redirect("/")
    
    if request.method == "POST":
        return api_analyze()
    
    return Response(get_analyze_page(), mimetype="text/html")


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    try:
        file = request.files.get("file")
        if not file:
            return jsonify({"error": "No file uploaded"}), 400
        
        # Read file content
        content = file.read().decode("utf-8", errors="ignore")
        if not content or len(content.strip()) < 20:
            return jsonify({"error": "File content is too short or empty"}), 400
        
        # Analyze content
        analysis = analyze_text_for_ai(content)
        
        # Store analysis in database
        db = get_db()
        db.execute(
            "INSERT INTO documents(user_id, content) VALUES (?, ?)",
            (session["user_id"], content),
        )
        db.execute(
            """
            INSERT INTO analysis_results 
            (user_id, file_name, content_preview, ai_percentage, human_percentage, confidence, uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                file.filename,
                content[:200],
                analysis["ai_percentage"],
                analysis["human_percentage"],
                analysis["confidence"],
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
        )
        db.commit()
        
        # Get the inserted ID
        result_id = db.execute(
            "SELECT id FROM analysis_results WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (session["user_id"],)
        ).fetchone()[0]
        db.close()
        
        return jsonify({
            "success": True,
            "result_id": result_id,
            "file_name": file.filename,
            **analysis
        })
    
    except Exception as e:
        return jsonify({"error": f"Analysis failed: {str(e)}"}), 500


@app.route("/api/analyze-text", methods=["POST"])
def api_analyze_text():
    """Analyze text pasted directly from the dashboard."""
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401

    data = request.get_json(silent=True) or request.form
    content = (data.get("text") or "").strip()
    if len(content) < 20:
        return jsonify({"error": "Please paste at least 20 characters to analyze."}), 400

    try:
        analysis = analyze_text_for_ai(content)
        db = get_db()
        cursor = db.execute(
            """
            INSERT INTO analysis_results
            (user_id, file_name, content_preview, ai_percentage, human_percentage, confidence, uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                "Pasted text",
                content[:200],
                analysis["ai_percentage"],
                analysis["human_percentage"],
                analysis["confidence"],
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        db.commit()
        result_id = cursor.lastrowid
        db.close()
        return jsonify({"success": True, "result_id": result_id, **analysis})
    except Exception as e:
        return jsonify({"error": f"Analysis failed: {str(e)}"}), 500


@app.route("/api/analyze-image", methods=["POST"])
def api_analyze_image():
    """Analyze image provenance without retaining the uploaded image."""
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401

    image_file = request.files.get("image")
    if not image_file or not image_file.filename:
        return jsonify({"error": "Please choose an image."}), 400

    try:
        analysis = analyze_image_for_ai(image_file.read())
        db = get_db()
        db.execute(
            "INSERT INTO image_analyses(user_id, file_name) VALUES (?, ?)",
            (session["user_id"], image_file.filename),
        )
        db.commit()
        db.close()
        return jsonify({"success": True, "file_name": image_file.filename, **analysis})
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception:
        app.logger.exception("Image analysis failed")
        return jsonify({"error": "Image analysis failed. Please try another image."}), 500


@app.route("/analysis/<int:result_id>")
def view_analysis(result_id):
    if "user_id" not in session:
        return redirect("/")
    
    db = get_db()
    result = db.execute(
        "SELECT id, file_name, ai_percentage, human_percentage, confidence, content_preview, uploaded_at FROM analysis_results WHERE id = ? AND user_id = ?",
        (result_id, session["user_id"])
    ).fetchone()
    db.close()
    
    if not result:
        return redirect("/analyze")
    
    return Response(get_results_page(result), mimetype="text/html")


@app.route("/api/analysis-history")
def analysis_history():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    db = get_db()
    results = db.execute(
        """
        SELECT id, file_name, ai_percentage, human_percentage, confidence, uploaded_at 
        FROM analysis_results 
        WHERE user_id = ? 
        ORDER BY uploaded_at DESC 
        LIMIT 20
        """,
        (session["user_id"],)
    ).fetchall()
    db.close()
    
    return jsonify({
        "results": [
            {
                "id": r[0],
                "file_name": r[1],
                "ai_percentage": r[2],
                "human_percentage": r[3],
                "confidence": r[4],
                "uploaded_at": r[5]
            }
            for r in results
        ]
    })


@app.route("/api/delete-analysis/<int:result_id>", methods=["DELETE"])
def delete_analysis(result_id):
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    db = get_db()
    # Verify the analysis result belongs to the current user
    result = db.execute(
        "SELECT user_id FROM analysis_results WHERE id = ?",
        (result_id,)
    ).fetchone()
    
    if not result or result[0] != session["user_id"]:
        db.close()
        return jsonify({"error": "Unauthorized"}), 403
    
    db.execute("DELETE FROM analysis_results WHERE id = ?", (result_id,))
    db.commit()
    db.close()
    return jsonify({"message": "Analysis deleted successfully"})


@app.route("/api/clear-all-history", methods=["DELETE"])
def clear_all_history():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    db = get_db()
    db.execute("DELETE FROM analysis_results WHERE user_id = ?", (session["user_id"],))
    db.commit()
    db.close()
    return jsonify({"message": "All analysis history cleared"})


def get_analyze_page():
    return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Analyze Content</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;700&display=swap" rel="stylesheet">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Montserrat', sans-serif; }
        body { background: linear-gradient(135deg, #f0f2f5, #eaf7f4); min-height: 100vh; padding: 20px; }
        .navbar { background: linear-gradient(135deg, #24c6a4 0%, #179f82 100%); padding: 20px 40px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1); display: flex; justify-content: space-between; align-items: center; border-radius: 10px; margin-bottom: 40px; }
        .navbar h1 { color: white; font-size: 28px; }
        .navbar a { color: white; text-decoration: none; font-weight: 600; padding: 10px 16px; background: rgba(255,255,255,0.2); border-radius: 6px; transition: background 0.2s; }
        .navbar a:hover { background: rgba(255,255,255,0.3); }
        .container { max-width: 900px; margin: 0 auto; }
        .card { background: white; padding: 40px; border-radius: 12px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08); margin-bottom: 30px; }
        .card h2 { color: #222; margin-bottom: 20px; font-size: 28px; }
        .upload-zone { border: 2px dashed #1bbc9b; border-radius: 8px; padding: 40px; text-align: center; cursor: pointer; transition: all 0.3s; background: #f9fdfb; }
        .upload-zone:hover { background: #f0fdf9; border-color: #16a085; }
        .upload-zone input { display: none; }
        .upload-icon { font-size: 48px; color: #1bbc9b; margin-bottom: 15px; }
        .upload-zone p { color: #777; font-size: 16px; margin: 10px 0; }
        .upload-zone .hint { color: #999; font-size: 13px; }
        .file-name { color: #1bbc9b; font-weight: 600; margin-top: 10px; }
        .btn { padding: 12px 32px; background: #1bbc9b; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; transition: background 0.2s; margin-top: 20px; }
        .btn:hover { background: #16a085; }
        .message { padding: 15px; border-radius: 6px; margin-top: 20px; display: none; }
        .message.success { background: #d4f4e8; color: #1bbc9b; }
        .message.error { background: #fde4e4; color: #e74c3c; }
        .history { margin-top: 40px; }
        .history h3 { color: #222; margin-bottom: 15px; font-size: 20px; }
        .history-item { background: #f9fdfb; padding: 15px; border-radius: 6px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
        .history-item-info { flex: 1; }
        .history-item-name { font-weight: 600; color: #222; margin-bottom: 5px; }
        .history-item-date { font-size: 12px; color: #999; }
        .history-item-actions { display: flex; gap: 10px; align-items: center; }
        .history-item-result { background: white; padding: 10px 15px; border-radius: 4px; }
        .history-item-result a { color: #1bbc9b; text-decoration: none; font-weight: 600; }
        .btn-delete { background: #e74c3c; color: white; border: none; padding: 8px 12px; border-radius: 4px; cursor: pointer; font-size: 12px; font-weight: 600; transition: background 0.2s; }
        .btn-delete:hover { background: #c0392b; }
        .btn-clear-all { background: #e74c3c; color: white; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer; font-weight: 600; margin-bottom: 15px; transition: background 0.2s; }
        .btn-clear-all:hover { background: #c0392b; }
        @media (max-width: 768px) { .navbar { flex-direction: column; gap: 15px; } .upload-zone { padding: 20px; } .history-item { flex-direction: column; align-items: flex-start; gap: 10px; } .history-item-actions { width: 100%; } }
    </style>
</head>
<body>
    <div class="navbar">
        <h1>AI Content Analyzer</h1>
        <div>
            <a href="/dashboard"><i class="fas fa-arrow-left"></i> Back</a>
            <a href="/logout">Logout</a>
        </div>
    </div>
    <div class="container">
        <div class="card">
            <h2><i class="fas fa-upload"></i> Upload File to Analyze</h2>
            <form id="uploadForm">
                <div class="upload-zone" id="uploadZone">
                    <div class="upload-icon"><i class="fas fa-cloud-upload-alt"></i></div>
                    <p>Click to upload or drag & drop</p>
                    <p class="hint">TXT, PDF, DOCX or paste content directly</p>
                    <input type="file" id="fileInput" accept=".txt,.pdf,.docx" />
                    <div class="file-name" id="fileName"></div>
                </div>
                <button type="submit" class="btn"><i class="fas fa-magic"></i> Analyze Content</button>
                <div class="message" id="message"></div>
            </form>
        </div>
        <div class="history">
            <h3><i class="fas fa-history"></i> Analysis History</h3>
            <button class="btn-clear-all" onclick="clearAllHistory()">Clear All History</button>
            <div id="historyContainer">Loading...</div>
        </div>
    </div>
    <script>
        const uploadZone = document.getElementById('uploadZone');
        const fileInput = document.getElementById('fileInput');
        const fileName = document.getElementById('fileName');
        const uploadForm = document.getElementById('uploadForm');
        const messageDiv = document.getElementById('message');
        
        uploadZone.addEventListener('click', () => fileInput.click());
        uploadZone.addEventListener('dragover', (e) => { e.preventDefault(); uploadZone.style.background = '#e8f9f5'; });
        uploadZone.addEventListener('dragleave', () => { uploadZone.style.background = '#f9fdfb'; });
        uploadZone.addEventListener('drop', (e) => { e.preventDefault(); uploadZone.style.background = '#f9fdfb'; fileInput.files = e.dataTransfer.files; fileName.textContent = e.dataTransfer.files[0]?.name || ''; });
        
        fileInput.addEventListener('change', (e) => {
            fileName.textContent = e.target.files[0]?.name || '';
        });
        
        uploadForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            if (!fileInput.files[0]) {
                showMessage('Please select a file', 'error');
                return;
            }
            
            const formData = new FormData();
            formData.append('file', fileInput.files[0]);
            
            try {
                const response = await fetch('/api/analyze', {
                    method: 'POST',
                    body: formData
                });
                const data = await response.json();
                if (data.success) {
                    window.location.href = '/analysis/' + data.result_id;
                } else {
                    showMessage(data.error || 'Analysis failed', 'error');
                }
            } catch (err) {
                showMessage('Upload failed: ' + err.message, 'error');
            }
        });
        
        function showMessage(msg, type) {
            messageDiv.textContent = msg;
            messageDiv.className = 'message ' + type;
            messageDiv.style.display = 'block';
        }
        
        // Load history
        function loadHistory() {
            fetch('/api/analysis-history')
                .then(r => r.json())
                .then(data => {
                    const container = document.getElementById('historyContainer');
                    if (!data.results || data.results.length === 0) {
                        container.innerHTML = '<p style="color: #999;">No analysis history yet</p>';
                        return;
                    }
                    container.innerHTML = data.results.map(r => `
                        <div class="history-item">
                            <div class="history-item-info">
                                <div class="history-item-name">${r.file_name}</div>
                                <div class="history-item-date">${new Date(r.uploaded_at).toLocaleString()}</div>
                            </div>
                            <div class="history-item-actions">
                                <div class="history-item-result">
                                    <a href="/analysis/${r.id}">View Result (${r.ai_percentage}% AI)</a>
                                </div>
                                <button class="btn-delete" onclick="deleteAnalysis(${r.id})">Delete</button>
                            </div>
                        </div>
                    `).join('');
                });
        }
        
        function deleteAnalysis(resultId) {
            if (confirm('Are you sure you want to delete this analysis?')) {
                fetch(`/api/delete-analysis/${resultId}`, { method: 'DELETE' })
                    .then(r => r.json())
                    .then(data => {
                        loadHistory();
                        showMessage('Analysis deleted', 'success');
                    })
                    .catch(err => showMessage('Delete failed: ' + err.message, 'error'));
            }
        }
        
        function clearAllHistory() {
            if (confirm('Are you sure you want to delete ALL analysis history? This cannot be undone.')) {
                fetch('/api/clear-all-history', { method: 'DELETE' })
                    .then(r => r.json())
                    .then(data => {
                        loadHistory();
                        showMessage('All history cleared', 'success');
                    })
                    .catch(err => showMessage('Clear failed: ' + err.message, 'error'));
            }
        }
        
        loadHistory();
    </script>
</body>
</html>"""


def get_results_page(result):
    result_id, file_name, ai_perc, human_perc, confidence, preview, uploaded_at = result
    
    # Determine AI status color
    if ai_perc >= 70:
        status_color = "#e74c3c"
        status_text = "🤖 AI-Generated"
    elif ai_perc >= 40:
        status_color = "#f39c12"
        status_text = "⚖️ Mixed Content"
    else:
        status_color = "#1bbc9b"
        status_text = "✍️ Human-Written"
    
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Analysis Results</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;700&display=swap" rel="stylesheet">
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; font-family: 'Montserrat', sans-serif; }}
        body {{ background: linear-gradient(135deg, #f0f2f5, #eaf7f4); min-height: 100vh; padding: 20px; }}
        .navbar {{ background: linear-gradient(135deg, #24c6a4 0%, #179f82 100%); padding: 20px 40px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1); display: flex; justify-content: space-between; align-items: center; border-radius: 10px; margin-bottom: 40px; }}
        .navbar h1 {{ color: white; font-size: 28px; }}
        .navbar a {{ color: white; text-decoration: none; font-weight: 600; padding: 10px 16px; background: rgba(255,255,255,0.2); border-radius: 6px; transition: background 0.2s; margin-left: 10px; }}
        .navbar a:hover {{ background: rgba(255,255,255,0.3); }}
        .container {{ max-width: 900px; margin: 0 auto; }}
        .card {{ background: white; padding: 40px; border-radius: 12px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08); margin-bottom: 30px; }}
        .card h2 {{ color: #222; margin-bottom: 10px; font-size: 24px; }}
        .file-info {{ color: #777; font-size: 14px; margin-bottom: 20px; }}
        .result-badge {{ display: inline-block; padding: 10px 20px; background: {status_color}; color: white; border-radius: 6px; font-weight: 600; margin-bottom: 20px; }}
        .analysis-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin: 20px 0; }}
        .stat-box {{ background: #f9fdfb; padding: 20px; border-radius: 8px; text-align: center; }}
        .stat-number {{ font-size: 48px; font-weight: 700; color: #1bbc9b; }}
        .stat-label {{ color: #777; font-size: 14px; margin-top: 5px; }}
        .chart-container {{ width: 100%; margin: 20px 0; }}
        .progress-bar {{ width: 100%; height: 30px; background: #e8e8e8; border-radius: 15px; overflow: hidden; margin-bottom: 10px; }}
        .progress-fill {{ height: 100%; background: {status_color}; display: flex; align-items: center; justify-content: center; color: white; font-weight: 600; font-size: 12px; }}
        .confidence-box {{ background: #f0f9f7; padding: 15px; border-left: 4px solid #1bbc9b; border-radius: 4px; margin-top: 20px; }}
        .buttons {{ display: flex; gap: 10px; margin-top: 20px; }}
        .btn {{ padding: 12px 24px; background: #1bbc9b; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; text-decoration: none; display: inline-block; transition: background 0.2s; }}
        .btn:hover {{ background: #16a085; }}
        .btn-secondary {{ background: #777; }}
        .btn-secondary:hover {{ background: #555; }}
        @media (max-width: 768px) {{ .navbar {{ flex-direction: column; gap: 15px; }} .analysis-grid {{ grid-template-columns: 1fr; }} }}
    </style>
</head>
<body>
    <div class="navbar">
        <h1>Analysis Results</h1>
        <div>
            <a href="/analyze">New Analysis</a>
            <a href="/dashboard">Dashboard</a>
            <a href="/logout">Logout</a>
        </div>
    </div>
    <div class="container">
        <div class="card">
            <h2>{file_name}</h2>
            <div class="file-info">Analyzed on {uploaded_at}</div>
            <div class="result-badge">{status_text}</div>
            
            <div class="analysis-grid">
                <div class="stat-box">
                    <div class="stat-number" style="color: #e74c3c;">{ai_perc}%</div>
                    <div class="stat-label">🤖 AI-Generated</div>
                </div>
                <div class="stat-box">
                    <div class="stat-number" style="color: #1bbc9b;">{human_perc}%</div>
                    <div class="stat-label">✍️ Human-Written</div>
                </div>
            </div>
            
            <div class="chart-container">
                <h3 style="margin-bottom: 10px;">Content Analysis</h3>
                <div>AI Score</div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width: {ai_perc}%; background: linear-gradient(90deg, #e74c3c, #c0392b);">{ai_perc}%</div>
                </div>
                <div style="text-align: right; color: #999; font-size: 12px;">Human Score: {human_perc}%</div>
            </div>
            
            <div class="confidence-box">
                <strong>Analysis Confidence:</strong> {confidence}%<br>
                <small style="color: #777;">Based on text patterns, vocabulary, and linguistic markers</small>
            </div>
            
            <div style="background: #f9fdfb; padding: 15px; border-radius: 6px; margin-top: 20px;">
                <h3 style="margin-bottom: 10px; color: #222;">Content Preview</h3>
                <p style="color: #666; font-size: 14px; line-height: 1.6;">"{preview}..."</p>
            </div>
            
            <div class="buttons">
                <a href="/analyze" class="btn"><i class="fas fa-plus"></i> Analyze Another File</a>
                <a href="/dashboard" class="btn btn-secondary"><i class="fas fa-arrow-left"></i> Back to Dashboard</a>
            </div>
        </div>
    </div>
</body>
</html>"""





@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session:
        return redirect("/")
    
    if request.method == "POST":
        return api_update_profile()
    
    db = get_db()
    user = db.execute(
        "SELECT name, email, created_at FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()
    db.close()
    
    return Response(get_profile_page(user), mimetype="text/html")


@app.route("/api/update-profile", methods=["POST"])
def api_update_profile():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    
    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password", "").strip()
    
    if not name:
        return jsonify({"error": "Name is required"}), 400
    if not email or "@" not in email or email.startswith("@") or email.endswith("@"):
        return jsonify({"error": "Please enter a valid email address"}), 400
    
    db = get_db()
    try:
        if password:
            db.execute(
                "UPDATE users SET name = ?, email = ?, password = ? WHERE id = ?",
                (name, email, generate_password_hash(password), session["user_id"]),
            )
        else:
            db.execute(
                "UPDATE users SET name = ?, email = ? WHERE id = ?",
                (name, email, session["user_id"]),
            )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({"error": "An account with that email already exists"}), 409
    finally:
        db.close()
    
    return jsonify({"message": "Profile updated successfully", "user": {"name": name, "email": email}})


def get_profile_page(user):
    name, email, created_at = user if user else ("User", "user@example.com", None)
    name = escape(name, quote=True)
    email = escape(email, quote=True)
    member_since = created_at[:10] if created_at else "Not available"
    
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Profile Settings</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;700&display=swap" rel="stylesheet">
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; font-family: 'Montserrat', sans-serif; }}
        body {{ background: linear-gradient(135deg, #f0f2f5, #eaf7f4); min-height: 100vh; padding: 20px; }}
        .navbar {{ background: linear-gradient(135deg, #24c6a4 0%, #179f82 100%); padding: 20px 40px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1); display: flex; justify-content: space-between; align-items: center; border-radius: 10px; margin-bottom: 40px; }}
        .navbar h1 {{ color: white; font-size: 28px; }}
        .navbar a {{ color: white; text-decoration: none; font-weight: 600; padding: 10px 16px; background: rgba(255,255,255,0.2); border-radius: 6px; transition: background 0.2s; margin-left: 10px; }}
        .navbar a:hover {{ background: rgba(255,255,255,0.3); }}
        .container {{ max-width: 600px; margin: 0 auto; }}
        .card {{ background: white; padding: 40px; border-radius: 12px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08); }}
        .card h2 {{ color: #222; margin-bottom: 30px; font-size: 28px; }}
        .account-card {{ background: white; padding: 30px 40px; border-radius: 12px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08); margin-bottom: 25px; }}
        .account-card h2 {{ color: #222; font-size: 23px; margin-bottom: 18px; }}
        .account-row {{ display: flex; justify-content: space-between; gap: 20px; padding: 16px 0; border-bottom: 1px solid #edf0f2; }}
        .account-row:last-child {{ border-bottom: 0; padding-bottom: 0; }}
        .account-label {{ color: #667085; font-weight: 600; }}
        .account-value {{ color: #172b4d; text-align: right; overflow-wrap: anywhere; }}
        .form-group {{ margin-bottom: 25px; }}
        label {{ display: block; color: #222; font-weight: 600; margin-bottom: 8px; }}
        input {{ width: 100%; padding: 12px 16px; background: #f9fdfb; border: 1px solid #e0e0e0; border-radius: 6px; font-size: 14px; outline: none; transition: border-color 0.2s; }}
        input:focus {{ border-color: #1bbc9b; }}
        input:disabled {{ background: #f0f2f5; color: #999; cursor: not-allowed; }}
        .help-text {{ font-size: 12px; color: #999; margin-top: 5px; }}
        .btn {{ width: 100%; padding: 12px 24px; background: #1bbc9b; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; transition: background 0.2s; margin-top: 10px; }}
        .btn:hover {{ background: #16a085; }}
        .message {{ padding: 15px; border-radius: 6px; margin-bottom: 20px; display: none; }}
        .message.success {{ background: #d4f4e8; color: #1bbc9b; }}
        .message.error {{ background: #fde4e4; color: #e74c3c; }}
        .back-link {{ color: #1bbc9b; text-decoration: none; font-weight: 600; display: inline-block; margin-bottom: 20px; }}
        .back-link:hover {{ text-decoration: underline; }}
        @media (max-width: 768px) {{ .navbar {{ flex-direction: column; gap: 15px; }} }}
    </style>
</head>
<body>
    <div class="navbar">
        <h1>Profile Settings</h1>
        <div>
            <a href="/dashboard"><i class="fas fa-arrow-left"></i> Back to Dashboard</a>
            <a href="/logout">Logout</a>
        </div>
    </div>
    <div class="container">
        <div class="card">
            <h2><i class="fas fa-user-cog"></i> Edit Your Profile</h2>
            
            <div class="message" id="message"></div>
            
            <form id="profileForm">
                <div class="form-group">
                    <label for="name">Full Name</label>
                    <input type="text" id="name" name="name" value="{name}" required>
                    <div class="help-text">Your display name</div>
                </div>
                
                <div class="form-group">
                    <label for="email">Email Address</label>
                    <input type="email" id="email" name="email" value="{email}" required>
                    <div class="help-text">Use an email address that is not already registered.</div>
                </div>
                
                <div class="form-group">
                    <label for="password">New Password (Optional)</label>
                    <input type="password" id="password" name="password" placeholder="Leave blank to keep current password">
                    <div class="help-text">Leave empty if you don't want to change your password</div>
                </div>
                
                <div class="form-group">
                    <label for="confirm">Confirm Password</label>
                    <input type="password" id="confirm" name="confirm" placeholder="Confirm new password">
                </div>
                
                <button type="submit" class="btn"><i class="fas fa-save"></i> Save Changes</button>
            </form>
        </div>

        <section class="account-card" aria-labelledby="account-information-title">
            <h2 id="account-information-title">Account Information</h2>
            <div class="account-row">
                <span class="account-label">Full Name</span>
                <span class="account-value" id="account-name">{name}</span>
            </div>
            <div class="account-row">
                <span class="account-label">Email Address</span>
                <span class="account-value" id="account-email">{email}</span>
            </div>
            <div class="account-row">
                <span class="account-label">Member Since</span>
                <span class="account-value">{member_since}</span>
            </div>
        </section>
    </div>
    
    <script>
        const form = document.getElementById('profileForm');
        const message = document.getElementById('message');
        
        form.addEventListener('submit', async (e) => {{
            e.preventDefault();
            
            const name = document.getElementById('name').value;
            const email = document.getElementById('email').value;
            const password = document.getElementById('password').value;
            const confirm = document.getElementById('confirm').value;
            
            if (password && password !== confirm) {{
                showMessage('Passwords do not match', 'error');
                return;
            }}
            
            if (!name.trim()) {{
                showMessage('Name is required', 'error');
                return;
            }}
            if (!email.trim()) {{
                showMessage('Email is required', 'error');
                return;
            }}
            
            try {{
                const response = await fetch('/api/update-profile', {{
                    method: 'POST',
                    headers: {{'Content-Type': 'application/json'}},
                    body: JSON.stringify({{ name, email, password: password || undefined }})
                }});
                const data = await response.json();
                
                if (response.ok) {{
                    showMessage(data.message, 'success');
                    document.getElementById('account-name').textContent = data.user.name;
                    document.getElementById('account-email').textContent = data.user.email;
                    document.getElementById('password').value = '';
                    document.getElementById('confirm').value = '';
                }} else {{
                    showMessage(data.error || 'Failed to update profile', 'error');
                }}
            }} catch (err) {{
                showMessage('Error: ' + err.message, 'error');
            }}
        }});
        
        function showMessage(msg, type) {{
            message.textContent = msg;
            message.className = 'message ' + type;
            message.style.display = 'block';
            setTimeout(() => {{
                message.style.display = 'none';
            }}, 4000);
        }}
    </script>
</body>
</html>"""


@app.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "POST":
        text = request.form.get("text", "")
        db = get_db()
        db.execute("INSERT INTO documents(user_id, content) VALUES (?, ?)", (session.get("user_id"), text))
        db.commit()
        db.close()
        return Response("<h1>Upload received</h1>", mimetype="text/html")
    return Response("<h1>Upload page</h1>", mimetype="text/html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
