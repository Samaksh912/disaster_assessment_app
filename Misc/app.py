from flask import Flask, request, jsonify
from flask_cors import CORS
from google import genai
from google.genai import types
import os
import json
from datetime import datetime, timedelta

app = Flask(__name__)
CORS(app)

GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', 'YOUR_GEMINI_API_KEY_HERE')

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({"status": "healthy", "message": "Server is running"})

@app.route('/assess-disaster', methods=['POST'])
def assess_disaster():
    try:
        data = request.json
        area_name = data.get('areaName', '').strip()

        if not area_name:
            return jsonify({
                "error": "Area name is required"
            }), 400

        assessment = get_disaster_assessment_from_gemini(area_name)
        return jsonify(assessment), 200

    except Exception as e:
        print(f"Error: {str(e)}")
        return jsonify({
            "error": f"Failed to assess disaster: {str(e)}"
        }), 500

def get_disaster_assessment_from_gemini(area_name):
    """
    Query Gemini 2.0 Flash with Google Search grounding
    """
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)

        current_date = datetime.now().strftime('%Y-%m-%d')
        one_week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')

        prompt = f"""
TODAY'S DATE: {current_date}
SEARCH PERIOD: {one_week_ago} to {current_date} (LAST 7 DAYS ONLY)

Search the internet RIGHT NOW for NATURAL DISASTERS that occurred in "{area_name}" ONLY in the LAST 7 DAYS (from {one_week_ago} to {current_date}).

CRITICAL: ONLY report disasters from the LAST 7 DAYS. Ignore any disasters older than 7 days.

IMPORTANT: ONLY search for and report NATURAL DISASTERS. DO NOT include:
- Terrorist attacks
- Wars or conflicts
- Man-made accidents
- Criminal activities
- Political unrest

You MUST use Google Search to find ONLY disasters from the LAST 7 DAYS:
- Earthquakes
- Floods and flash floods
- Cyclones, hurricanes, and typhoons
- Tsunamis
- Wildfires (naturally occurring or weather-related)
- Landslides and avalanches
- Droughts
- Volcanic eruptions
- Tornadoes
- Extreme weather events (heat waves, cold waves, storms)

After searching online, provide your response in this EXACT JSON format:
{{
    "location": "{area_name}",
    "disaster_type": "specific NATURAL disaster type or 'No Natural Disasters in Last 7 Days'",
    "severity": "MUST be exactly one of these: not_affected, minor, major, completely_destroyed",
    "description": "Detailed description of the NATURAL disaster impact from the LAST 7 DAYS (2-4 sentences). If no natural disasters in last 7 days, state that the area has had no natural disasters in the past week.",
    "last_updated": "{current_date}",
    "confidence": "high, medium, or low"
}}

SEVERITY CLASSIFICATION RULES:
- "not_affected": No natural disasters found in the last 7 days
- "minor": Some localized damage, 0-10 casualties, infrastructure mostly intact
- "major": Significant widespread damage, 10-100 casualties, infrastructure severely damaged
- "completely_destroyed": Catastrophic disaster, 100+ casualties, complete infrastructure destruction

Return ONLY valid JSON with no markdown, no backticks, no extra text.
"""

        # Create the google_search tool for Gemini 2.0
        google_search_tool = types.Tool(
            google_search=types.GoogleSearch()
        )

        # Generate content with Google Search grounding
        response = client.models.generate_content(
            model='gemini-2.0-flash-exp',
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.7,
                tools=[google_search_tool]
            )
        )

        response_text = response.text.strip()
        print(f"Raw Gemini Response: {response_text}")

        # Clean up response text
        if '```json' in response_text:
            response_text = response_text.split('```json')[1].split('```')[0].strip()
        elif '```' in response_text:
            response_text = response_text.split('```')[1].split('```')[0].strip()

        assessment = json.loads(response_text)

        # Validate severity value
        valid_severities = ['not_affected', 'minor', 'major', 'completely_destroyed']
        if assessment.get('severity') not in valid_severities:
            print(f"Invalid severity: {assessment.get('severity')}, defaulting to not_affected")
            assessment['severity'] = 'not_affected'

        assessment['assessed_at'] = datetime.now().isoformat()

        return assessment

    except json.JSONDecodeError as e:
        print(f"JSON Parse Error: {e}")
        print(f"Response text: {response_text}")
        return {
            "location": area_name,
            "disaster_type": "Information Unavailable",
            "severity": "not_affected",
            "description": "Unable to parse disaster information response. The area status could not be determined at this time.",
            "last_updated": datetime.now().strftime('%Y-%m-%d'),
            "confidence": "low",
            "assessed_at": datetime.now().isoformat()
        }
    except Exception as e:
        print(f"Gemini API Error: {str(e)}")
        print(f"Full error details: {repr(e)}")
        return get_disaster_assessment_fallback(area_name)

def get_disaster_assessment_fallback(area_name):
    """
    Fallback method using standard Gemini 2.0 Flash without grounding
    """
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)

        prompt = f"""
Based on your knowledge, provide information about NATURAL DISASTERS in "{area_name}" from the LAST 7 DAYS ONLY.

TODAY'S DATE: {datetime.now().strftime('%Y-%m-%d')}

Provide response in this JSON format (no markdown):
{{
    "location": "{area_name}",
    "disaster_type": "No Natural Disasters in Last 7 Days",
    "severity": "not_affected",
    "description": "Real-time search unavailable. Cannot verify disasters from last 7 days. Please check official disaster monitoring websites.",
    "last_updated": "{datetime.now().strftime('%Y-%m-%d')}",
    "confidence": "low"
}}

Return only JSON, no markdown formatting.
"""

        response = client.models.generate_content(
            model='gemini-2.0-flash-exp',
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.7)
        )

        response_text = response.text.strip()

        if '```json' in response_text:
            response_text = response_text.split('```json')[1].split('```')[0].strip()
        elif '```' in response_text:
            response_text = response_text.split('```')[1].split('```')[0].strip()

        assessment = json.loads(response_text)
        assessment['assessed_at'] = datetime.now().isoformat()
        assessment['note'] = "Real-time search unavailable. Information based on training data only."

        return assessment

    except Exception as e:
        print(f"Fallback Error: {str(e)}")
        return {
            "location": area_name,
            "disaster_type": "Unknown",
            "severity": "not_affected",
            "description": f"Unable to retrieve disaster information due to technical error.",
            "last_updated": datetime.now().strftime('%Y-%m-%d'),
            "confidence": "low",
            "assessed_at": datetime.now().isoformat(),
            "error": str(e)
        }

if __name__ == '__main__':
    print("Starting Disaster Assessment API Server...")
    print(f"Using Gemini 2.0 Flash Experimental with Google Search")
    print(f"Gemini API configured: {bool(GEMINI_API_KEY != 'YOUR_GEMINI_API_KEY_HERE')}")
    app.run(host='0.0.0.0', port=5000, debug=True)