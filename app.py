#!/usr/bin/env python3
"""
Meeting Notes Web-App
Start: python app.py  →  http://localhost:5000
API-Key setzen: $env:GEMINI_API_KEY = "dein-key"
"""

import os
import tempfile
from datetime import datetime

import google.generativeai as genai
from flask import Flask, jsonify, render_template, request, send_file

from meeting_notes_processor import process_with_gemini, build_pdf

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB

GEMINI_MODELS = [
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/models")
def get_models():
    """Gibt verfügbare Gemini-Modelle und API-Key-Status zurück."""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    has_key = bool(api_key)

    available = GEMINI_MODELS
    if has_key:
        try:
            genai.configure(api_key=api_key)
            fetched = [m.name.replace("models/", "") for m in genai.list_models()
                       if "generateContent" in m.supported_generation_methods
                       and "gemini" in m.name]
            if fetched:
                available = fetched
        except Exception:
            pass

    return jsonify({"models": available, "has_key": has_key})


@app.route("/api/process", methods=["POST"])
def process():
    """Verarbeitet Notizen mit Gemini und gibt strukturierte Daten zurück."""
    body = request.get_json()
    notes = body.get("notes", "").strip()
    model = body.get("model", "gemini-2.0-flash")

    if not notes:
        return jsonify({"error": "Keine Notizen angegeben."}), 400

    if not os.environ.get("GEMINI_API_KEY"):
        return jsonify({"error": "GEMINI_API_KEY nicht gesetzt. Siehe Einrichtungshinweis."}), 401

    try:
        data = process_with_gemini(notes, model)
        return jsonify({"data": data})
    except SystemExit:
        return jsonify({"error": "Gemini-API nicht erreichbar. API-Key prüfen."}), 503
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/pdf", methods=["POST"])
def generate_pdf():
    """Erstellt PDF aus strukturierten Daten und gibt es zurück."""
    body = request.get_json()
    data = body.get("data")

    if not data:
        return jsonify({"error": "Keine Daten angegeben."}), 400

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        build_pdf(data, tmp_path)
        titel = data.get("titel", "Protokoll")
        datum = data.get("datum", datetime.now().strftime("%Y%m%d"))
        filename = f"{datum}_{titel[:30].replace(' ', '_')}.pdf"
        return send_file(
            tmp_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


if __name__ == "__main__":
    import threading
    import time
    import webbrowser

    if not os.environ.get("GEMINI_API_KEY"):
        print("\n  HINWEIS: GEMINI_API_KEY nicht gesetzt!")
        print("  Setze ihn mit: $env:GEMINI_API_KEY = 'dein-key'")
        print("  API-Keys: https://aistudio.google.com/apikey\n")

    def open_browser():
        time.sleep(1.2)
        webbrowser.open("http://localhost:5000")

    threading.Thread(target=open_browser, daemon=True).start()
    print("  Meeting Notes Tool gestartet → http://localhost:5000")
    print("  Beenden: Strg+C\n")
    app.run(debug=False, port=5000)
