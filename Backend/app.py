from flask import Flask, request, jsonify
from flask_cors import CORS
from youtube_transcript_api import YouTubeTranscriptApi
from openai import OpenAI
import os, json, re

app = Flask(__name__)
CORS(app)

client = OpenAI(
    base_url="https://router.huggingface.co/v1",
    api_key=os.getenv("HF_TOKEN"),
)

cache = {}

# ✅ FIXED VIDEO ID EXTRACTION
def get_video_id(url):
    if not url:
        return None

    if "youtu.be" in url:
        return url.split("/")[-1].split("?")[0]

    if "watch?v=" in url:
        return url.split("watch?v=")[-1].split("&")[0]

    return None


def fetch_transcript(video_id):
    try:
        return YouTubeTranscriptApi.get_transcript(video_id)
    except:
        try:
            api = YouTubeTranscriptApi()
            return api.fetch(video_id)
        except:
            return None


def extract_text(transcript):
    try:
        return " ".join([t["text"] for t in transcript])
    except:
        return " ".join([t.text for t in transcript])


@app.route("/", methods=["GET"])
def home():
    return "Backend Running ✅"


@app.route("/summarize", methods=["POST"])
def summarize():
    try:
        data = request.get_json()
        url = data.get("url")

        print("URL RECEIVED:", url)

        if not url:
            return jsonify({"error": "No URL provided"}), 400

        video_id = get_video_id(url)

        if not video_id:
            return jsonify({"error": "Invalid YouTube URL"}), 400

        print("VIDEO ID:", video_id)

        if video_id in cache:
            return jsonify(cache[video_id])

        transcript = fetch_transcript(video_id)

        if not transcript:
            return jsonify({
                "error": "Transcript not available for this video"
            }), 200   # ✅ changed from 400

        text = extract_text(transcript)[:6000]

        prompt = f"""
Return ONLY valid JSON.

STRICT RULES:
- No markdown
- No explanation outside JSON
- Summary must be VERY detailed (200–300 words minimum)
- Explain like a teacher
- Include examples
- Provide key learning points
- Exactly 5 MCQs

Format:
{{
"summary": "...",
"key_points": ["...", "...", "...", "...", "..."],
"quiz": {{
    "mcq": [
        {{
        "question": "...",
        "options": ["a","b","c","d"],
        "answer": "a"
        }}
    ]
}}
}}

Transcript:
{text}
"""

        completion = client.chat.completions.create(
            model="meta-llama/Llama-3.1-8B-Instruct",
            messages=[
                {"role": "system", "content": "Return clean JSON only"},
                {"role": "user", "content": prompt}
            ],
            max_tokens=1200,
        )

        result = completion.choices[0].message.content

        # ✅ CLEAN RESPONSE
        result = result.replace("```json", "").replace("```", "").strip()
        result = re.sub(r"\*\*", "", result)

        print("RAW AI RESPONSE:", result)

        try:
            parsed = json.loads(result)
        except Exception as e:
            print("JSON ERROR:", e)
            return jsonify({"error": "AI returned invalid JSON"}), 500

        cache[video_id] = parsed
        return jsonify(parsed)

    except Exception as e:
        print("SERVER ERROR:", str(e))
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True)