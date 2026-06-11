#!/usr/bin/env python3
"""
Meeting Notes Processor
Verarbeitet rohe Meeting-Notizen mit Google Gemini und erstellt ein professionelles PDF.
Verwendung: python meeting_notes_processor.py <notizen.txt> [--model gemini-2.0-flash] [--output protokoll.pdf]
API-Key: Umgebungsvariable GEMINI_API_KEY setzen
"""

import argparse
import json
import os
import sys
import re
from datetime import datetime
from pathlib import Path

import google.generativeai as genai
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, cm
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether
)
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate
from reportlab.pdfgen import canvas as pdfcanvas

# ─── Farben ───────────────────────────────────────────────────────────────────
COLOR_PRIMARY    = colors.HexColor("#1A2B4A")  # Dunkelblau
COLOR_ACCENT     = colors.HexColor("#2E6DA4")  # Mittelblau
COLOR_LIGHT      = colors.HexColor("#EAF1FB")  # Hellblau (Hintergrund)
COLOR_BORDER     = colors.HexColor("#B0C4DE")  # Graubläulich
COLOR_TEXT       = colors.HexColor("#1C1C1C")  # Fast-Schwarz
COLOR_MUTED      = colors.HexColor("#6B7280")  # Grau
COLOR_GREEN      = colors.HexColor("#166534")  # Dunkelgrün für Aktionspunkte
COLOR_GREEN_BG   = colors.HexColor("#DCFCE7")  # Hellgrün Hintergrund

# ─── Gemini ───────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """Du bist ein professioneller Meeting-Protokollant.
Analysiere die folgenden Meeting-Notizen und extrahiere die Informationen in exakt diesem JSON-Format.
Antworte NUR mit dem JSON-Objekt, ohne weitere Erklärungen.

JSON-Schema:
{
  "titel": "Titel/Thema des Meetings",
  "datum": "Datum (DD.MM.YYYY oder wie angegeben)",
  "uhrzeit": "Uhrzeit (HH:MM - HH:MM oder wie angegeben)",
  "ort": "Ort oder Video-Plattform",
  "teilnehmer": ["Name 1", "Name 2"],
  "abwesend": ["Name der fehlenden Person"],
  "zusammenfassung": "Kurze Zusammenfassung des Meetings in 2-3 Sätzen",
  "tagesordnung": [
    {"punkt": "TOP 1", "beschreibung": "Beschreibung"}
  ],
  "beschluesse": [
    "Beschluss 1",
    "Beschluss 2"
  ],
  "aktionspunkte": [
    {"aufgabe": "Was zu tun ist", "verantwortlich": "Name", "frist": "Datum oder offen"}
  ],
  "naechstes_meeting": "Datum und Uhrzeit des nächsten Meetings oder leer",
  "sonstiges": "Weitere wichtige Notizen oder leer"
}

Wenn eine Information nicht vorhanden ist, verwende einen leeren String "" oder leeres Array [].
Extrahiere alle verfügbaren Informationen so präzise wie möglich."""


def process_with_ollama(notes: str, model: str) -> dict:
    """Alias für Rückwärtskompatibilität – ruft Gemini auf."""
    return process_with_gemini(notes, model)


def process_with_gemini(notes: str, model: str) -> dict:
    """Sendet Notizen an Google Gemini und gibt strukturiertes JSON zurück."""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        print("FEHLER: Umgebungsvariable GEMINI_API_KEY nicht gesetzt.")
        print("  Setze sie mit: $env:GEMINI_API_KEY = 'dein-key'")
        sys.exit(1)

    print(f"  Sende Notizen an Gemini (Modell: {model})...")
    genai.configure(api_key=api_key)

    gemini_model = genai.GenerativeModel(
        model_name=model,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
            temperature=0.1,
        ),
        system_instruction=SYSTEM_PROMPT,
    )

    try:
        response = gemini_model.generate_content(
            f"---MEETING-NOTIZEN---\n{notes}\n---ENDE---"
        )
        raw = response.text
    except Exception as e:
        print(f"FEHLER: Gemini-Anfrage fehlgeschlagen: {e}")
        sys.exit(1)

    json_match = re.search(r'\{.*\}', raw, re.DOTALL)
    if json_match:
        raw = json_match.group()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"WARNUNG: JSON konnte nicht geparst werden: {e}")
        return {
            "titel": "Meeting-Protokoll",
            "datum": datetime.now().strftime("%d.%m.%Y"),
            "uhrzeit": "",
            "ort": "",
            "teilnehmer": [],
            "abwesend": [],
            "zusammenfassung": notes[:500],
            "tagesordnung": [],
            "beschluesse": [],
            "aktionspunkte": [],
            "naechstes_meeting": "",
            "sonstiges": ""
        }


# ─── PDF Seitenlayout ─────────────────────────────────────────────────────────
class MeetingPDFCanvas:
    """Zeichnet Kopf- und Fußzeilen auf jede Seite."""

    def __init__(self, titel: str, datum: str):
        self.titel = titel
        self.datum = datum

    def __call__(self, canv: pdfcanvas.Canvas, doc):
        canv.saveState()
        w, h = A4

        # ── Kopfzeile: farbiger Balken ──
        canv.setFillColor(COLOR_PRIMARY)
        canv.rect(0, h - 18*mm, w, 18*mm, fill=1, stroke=0)

        canv.setFont("Helvetica-Bold", 10)
        canv.setFillColor(colors.white)
        canv.drawString(15*mm, h - 12*mm, "MEETING-PROTOKOLL")

        canv.setFont("Helvetica", 9)
        canv.drawRightString(w - 15*mm, h - 12*mm, self.datum)

        # ── Fußzeile ──
        canv.setFillColor(COLOR_BORDER)
        canv.rect(0, 0, w, 10*mm, fill=1, stroke=0)

        canv.setFont("Helvetica", 8)
        canv.setFillColor(COLOR_MUTED)
        canv.drawString(15*mm, 3.5*mm, self.titel[:80])
        canv.drawRightString(w - 15*mm, 3.5*mm, f"Seite {doc.page}")

        canv.restoreState()


def make_styles() -> dict:
    """Erstellt alle benötigten Paragraph-Styles."""
    base = getSampleStyleSheet()

    styles = {
        "titel": ParagraphStyle(
            "Titel",
            fontName="Helvetica-Bold",
            fontSize=22,
            textColor=COLOR_PRIMARY,
            spaceAfter=4*mm,
            leading=26,
        ),
        "untertitel": ParagraphStyle(
            "Untertitel",
            fontName="Helvetica",
            fontSize=11,
            textColor=COLOR_MUTED,
            spaceAfter=8*mm,
        ),
        "section": ParagraphStyle(
            "Section",
            fontName="Helvetica-Bold",
            fontSize=12,
            textColor=COLOR_PRIMARY,
            spaceBefore=6*mm,
            spaceAfter=2*mm,
            borderPad=(0, 0, 1, 0),
        ),
        "body": ParagraphStyle(
            "Body",
            fontName="Helvetica",
            fontSize=10,
            textColor=COLOR_TEXT,
            leading=14,
            spaceAfter=2*mm,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            fontName="Helvetica",
            fontSize=10,
            textColor=COLOR_TEXT,
            leading=14,
            leftIndent=8*mm,
            spaceAfter=1*mm,
            bulletIndent=2*mm,
        ),
        "label": ParagraphStyle(
            "Label",
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=COLOR_MUTED,
            spaceAfter=0,
        ),
        "value": ParagraphStyle(
            "Value",
            fontName="Helvetica",
            fontSize=10,
            textColor=COLOR_TEXT,
            spaceAfter=0,
        ),
        "action_aufgabe": ParagraphStyle(
            "ActionAufgabe",
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=COLOR_GREEN,
        ),
        "action_meta": ParagraphStyle(
            "ActionMeta",
            fontName="Helvetica",
            fontSize=9,
            textColor=COLOR_MUTED,
        ),
        "beschluss": ParagraphStyle(
            "Beschluss",
            fontName="Helvetica",
            fontSize=10,
            textColor=COLOR_TEXT,
            leading=14,
            leftIndent=6*mm,
            spaceAfter=2*mm,
        ),
        "zusammenfassung": ParagraphStyle(
            "Zusammenfassung",
            fontName="Helvetica-Oblique",
            fontSize=10,
            textColor=COLOR_TEXT,
            leading=15,
            leftIndent=4*mm,
            rightIndent=4*mm,
        ),
    }
    return styles


def section_header(text: str, styles: dict) -> list:
    """Gibt einen Abschnitts-Header zurück."""
    return [
        HRFlowable(width="100%", thickness=1.5, color=COLOR_ACCENT, spaceAfter=2*mm),
        Paragraph(text.upper(), styles["section"]),
    ]


def meta_table(data: dict, styles: dict):
    """Erstellt die Metadaten-Tabelle oben im Dokument."""
    rows = []
    fields = [
        ("Datum", data.get("datum", "")),
        ("Uhrzeit", data.get("uhrzeit", "")),
        ("Ort / Plattform", data.get("ort", "")),
    ]
    # Filter leere Felder
    fields = [(k, v) for k, v in fields if v]

    for label, value in fields:
        rows.append([
            Paragraph(label, styles["label"]),
            Paragraph(value, styles["value"]),
        ])

    if not rows:
        return []

    t = Table(rows, colWidths=[35*mm, 130*mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), COLOR_LIGHT),
        ("GRID", (0, 0), (-1, -1), 0.5, COLOR_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return [t, Spacer(1, 4*mm)]


def teilnehmer_section(data: dict, styles: dict) -> list:
    """Teilnehmer-Kacheln."""
    elems = []
    tn = data.get("teilnehmer", [])
    abw = data.get("abwesend", [])

    if tn:
        elems += section_header("Teilnehmer", styles)
        # Als komma-getrennte Liste mit Avatarkreisen (simuliert als Bullet)
        names = "  ·  ".join(tn)
        elems.append(Paragraph(names, styles["body"]))

    if abw:
        elems.append(Spacer(1, 2*mm))
        elems.append(Paragraph(
            f"<font color='#6B7280'><i>Entschuldigt abwesend: {', '.join(abw)}</i></font>",
            styles["body"]
        ))

    return elems


def action_table(aktionspunkte: list, styles: dict):
    """Erstellt die Aktionspunkte-Tabelle."""
    if not aktionspunkte:
        return []

    header = [
        Paragraph("AUFGABE", styles["label"]),
        Paragraph("VERANTWORTLICH", styles["label"]),
        Paragraph("FRIST", styles["label"]),
    ]
    rows = [header]

    for i, ap in enumerate(aktionspunkte):
        aufgabe = ap.get("aufgabe", "")
        verant = ap.get("verantwortlich", "—")
        frist = ap.get("frist", "offen")
        rows.append([
            Paragraph(aufgabe, styles["action_aufgabe"]),
            Paragraph(verant, styles["body"]),
            Paragraph(frist, styles["body"]),
        ])

    t = Table(rows, colWidths=[90*mm, 45*mm, 30*mm])
    row_bg = [
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_PRIMARY),
        ("FONTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, COLOR_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    # Zebra-Streifen
    for i in range(1, len(rows)):
        if i % 2 == 0:
            row_bg.append(("BACKGROUND", (0, i), (-1, i), COLOR_GREEN_BG))

    t.setStyle(TableStyle(row_bg))
    return [t]


def build_pdf(data: dict, output_path: str):
    """Baut das vollständige PDF aus den strukturierten Daten."""
    titel = data.get("titel", "Meeting-Protokoll")
    datum = data.get("datum", datetime.now().strftime("%d.%m.%Y"))

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        topMargin=25*mm,
        bottomMargin=18*mm,
        leftMargin=15*mm,
        rightMargin=15*mm,
        title=titel,
        author="Meeting Notes Processor",
    )

    on_page = MeetingPDFCanvas(titel, datum)
    styles = make_styles()
    story = []

    # ── Titel-Block ──
    story.append(Spacer(1, 4*mm))
    story.append(Paragraph(titel, styles["titel"]))

    untertitel_parts = [p for p in [datum, data.get("ort", ""), data.get("uhrzeit", "")] if p]
    if untertitel_parts:
        story.append(Paragraph("  |  ".join(untertitel_parts), styles["untertitel"]))

    # ── Meta-Tabelle ──
    story += meta_table(data, styles)

    # ── Zusammenfassung ──
    zusammenfassung = data.get("zusammenfassung", "")
    if zusammenfassung:
        story += section_header("Zusammenfassung", styles)
        # Hellblauer Hintergrund-Block
        zf_table = Table(
            [[Paragraph(zusammenfassung, styles["zusammenfassung"])]],
            colWidths=[165*mm]
        )
        zf_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), COLOR_LIGHT),
            ("BOX", (0, 0), (-1, -1), 1, COLOR_ACCENT),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(zf_table)
        story.append(Spacer(1, 3*mm))

    # ── Teilnehmer ──
    story += teilnehmer_section(data, styles)

    # ── Tagesordnung ──
    tagesordnung = data.get("tagesordnung", [])
    if tagesordnung:
        story += section_header("Tagesordnung", styles)
        for i, top in enumerate(tagesordnung, 1):
            punkt = top.get("punkt", f"TOP {i}")
            beschr = top.get("beschreibung", "")
            story.append(Paragraph(
                f"<b>{punkt}</b>{'  –  ' + beschr if beschr else ''}",
                styles["bullet"]
            ))

    # ── Beschlüsse ──
    beschluesse = data.get("beschluesse", [])
    if beschluesse:
        story += section_header("Beschlüsse", styles)
        for b in beschluesse:
            story.append(Paragraph(f"✓  {b}", styles["beschluss"]))

    # ── Aktionspunkte ──
    aktionspunkte = data.get("aktionspunkte", [])
    if aktionspunkte:
        story += section_header("Aktionspunkte", styles)
        story += action_table(aktionspunkte, styles)

    # ── Nächstes Meeting ──
    naechstes = data.get("naechstes_meeting", "")
    if naechstes:
        story += section_header("Nächstes Meeting", styles)
        story.append(Paragraph(naechstes, styles["body"]))

    # ── Sonstiges ──
    sonstiges = data.get("sonstiges", "")
    if sonstiges:
        story += section_header("Sonstiges / Notizen", styles)
        story.append(Paragraph(sonstiges, styles["body"]))

    # ── Fußzeile Unterschrift ──
    story.append(Spacer(1, 10*mm))
    sign_table = Table(
        [
            [
                Paragraph("Protokollführer/in", styles["label"]),
                Paragraph("Datum / Unterschrift", styles["label"]),
            ],
            [
                HRFlowable(width="100%", thickness=0.5, color=COLOR_BORDER),
                HRFlowable(width="100%", thickness=0.5, color=COLOR_BORDER),
            ],
        ],
        colWidths=[82*mm, 82*mm],
        spaceBefore=5*mm,
    )
    sign_table.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(sign_table)

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Meeting-Notizen mit Ollama aufbereiten und als PDF exportieren"
    )
    parser.add_argument("input", help="Textdatei mit Meeting-Notizen (oder '-' für stdin)")
    parser.add_argument("--model", default="gemini-2.0-flash", help="Gemini-Modell (Standard: gemini-2.0-flash)")
    parser.add_argument("--output", default="", help="Ausgabe-PDF (Standard: <eingabe>_protokoll.pdf)")
    parser.add_argument("--no-ai", action="store_true", help="KI überspringen, nur Vorlage testen")
    args = parser.parse_args()

    # Notizen lesen
    if args.input == "-":
        print("Lese Meeting-Notizen von stdin...")
        notes = sys.stdin.read()
    else:
        path = Path(args.input)
        if not path.exists():
            print(f"FEHLER: Datei nicht gefunden: {args.input}")
            sys.exit(1)
        notes = path.read_text(encoding="utf-8")

    print(f"\nMeeting Notes Processor")
    print(f"{'─' * 40}")

    # Ausgabepfad bestimmen
    if args.output:
        output_path = args.output
    elif args.input != "-":
        output_path = str(Path(args.input).with_suffix("")) + "_protokoll.pdf"
    else:
        output_path = f"protokoll_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

    # KI-Verarbeitung
    if args.no_ai:
        print("  KI übersprungen (--no-ai), verwende Beispieldaten...")
        data = {
            "titel": "Test Meeting-Protokoll",
            "datum": datetime.now().strftime("%d.%m.%Y"),
            "uhrzeit": "10:00 - 11:30",
            "ort": "Konferenzraum A",
            "teilnehmer": ["Max Mustermann", "Anna Schmidt", "Thomas Müller"],
            "abwesend": [],
            "zusammenfassung": notes[:300] if notes else "Keine Zusammenfassung verfügbar.",
            "tagesordnung": [{"punkt": "TOP 1", "beschreibung": "Projektstand"}],
            "beschluesse": ["Das Projekt wird wie geplant fortgeführt."],
            "aktionspunkte": [
                {"aufgabe": "Bericht erstellen", "verantwortlich": "Max Mustermann", "frist": "20.06.2026"}
            ],
            "naechstes_meeting": "25.06.2026, 10:00 Uhr",
            "sonstiges": ""
        }
    else:
        data = process_with_ollama(notes, args.model)

    # PDF erstellen
    print(f"  Erstelle PDF: {output_path}")
    build_pdf(data, output_path)
    print(f"\n  Fertig! PDF gespeichert: {output_path}")
    print(f"{'─' * 40}")


if __name__ == "__main__":
    main()
