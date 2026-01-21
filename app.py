import io, asyncio, re
from flask import Flask, render_template, request, jsonify, send_file
from google import genai
from google.genai import types
from html import escape

# ReportLab Layout
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch

app = Flask(__name__)

# --- CONFIGURATION ---
GEMINI_KEY = ""
client = genai.Client(api_key=GEMINI_KEY)
MODEL_ID = "gemini-3-flash-preview"

async def ask_gemini_single_pass(user_query):
    """Reduces 5 calls to 1 call to save quota."""
    prompt = f"""
    Act as a luxury travel concierge. Create a travel dossier for: {user_query}.
    1. Identify the city.
    2. Suggest 3 landmarks and 1 hotel.
    3. Describe the weather for the trip.
    4. Provide a 4-line budget breakdown using exactly this format: Item | Cost
    
    Format the output clearly with headers starting with '##'.
    """
    try:
        response = await client.aio.models.generate_content(
            model=MODEL_ID,
            contents=prompt,
            config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(include_thoughts=True))
        )
        return response.text.strip()
    except Exception as e:
        print(f"API Error: {e}")
        return None

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/plan', methods=['POST'])
async def plan():
    query = request.json.get('query', '')
    itinerary = await ask_gemini_single_pass(query)
    
    if not itinerary:
        return jsonify({"error": "Quota full. Please wait 60 seconds."}), 429
    
    # Extract budget lines for the PDF table
    budget_lines = [line for line in itinerary.split('\n') if '|' in line]
    budget_raw = "\n".join(budget_lines)

    return jsonify({"itinerary": itinerary, "budget_raw": budget_raw})

@app.route('/download', methods=['POST'])
def download():
    data = request.json
    raw_text = data.get('text', '')
    budget_raw = data.get('budget', '')
    
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=50, leftMargin=50, topMargin=50, bottomMargin=50)
    styles = getSampleStyleSheet()
    
    # Professional Styles
    title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=24, textColor=colors.HexColor("#1A237E"), spaceAfter=20)
    body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14, spaceAfter=10)

    elements = [
        Paragraph("PREMIUM TRAVEL DOSSIER", title_style),
        HRFlowable(width="100%", thickness=1, color=colors.gold, spaceAfter=20)
    ]

    # Clean and add text
    for line in raw_text.split('\n'):
        clean = line.replace('**', '').replace('#', '').strip()
        if clean:
            elements.append(Paragraph(escape(clean), body_style))

    # Add Budget Table
    if budget_raw:
        elements.append(Spacer(1, 20))
        elements.append(Paragraph("ESTIMATED FINANCIAL SUMMARY", styles['Heading3']))
        table_data = [['Expense Category', 'Estimated Cost']]
        for line in budget_raw.split('\n'):
            if '|' in line:
                table_data.append([escape(c.strip()) for c in line.split('|')])

        if len(table_data) > 1:
            t = Table(table_data, colWidths=[3.5*inch, 1.5*inch])
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1A237E")),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ]))
            elements.append(t)

    doc.build(elements)
    buffer.seek(0)
    return send_file(buffer, mimetype='application/pdf', as_attachment=True, download_name="Travel_Dossier.pdf")

if __name__ == '__main__':
    app.run(debug=True)