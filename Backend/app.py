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


# ✅ ROBUST TRANSCRIPT FETCH (MAIN FIX 🔥)
def fetch_transcript(video_id):
    try:
        # Try English captions
        return YouTubeTranscriptApi.get_transcript(video_id, languages=['en'])
    except:
        try:
            # Try all available transcripts (including auto-generated)
            transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)

            for transcript in transcript_list:
                try:
                    return transcript.fetch()
                except:
                    continue

        except Exception as e:
            print("TRANSCRIPT ERROR:", str(e))
            return None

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

        print("URL:", url)

        if not url:
            return jsonify({"error": "No URL provided"}), 400

        video_id = get_video_id(url)

        if not video_id:
            return jsonify({"error": "Invalid YouTube URL"}), 400

        print("VIDEO ID:", video_id)

        if video_id in cache:
            return jsonify(cache[video_id])

        transcript = fetch_transcript(video_id)

        print("TRANSCRIPT:", "FOUND" if transcript else "NOT FOUND")

        if not transcript:
            return jsonify({
                "error": "No captions available for this video"
            })

        text = extract_text(transcript)[:6000]

        prompt = f"""
Return ONLY valid JSON.

STRICT RULES:
- No markdown
- No explanation outside JSON
- Summary must be detailed
- Provide key points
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

        # ✅ SAFE JSON PARSE (NO CRASH)
        try:
            parsed = json.loads(result)
        except:
            parsed = {
                "summary": result,
                "key_points": [],
                "quiz": {"mcq": []}
            }

        cache[video_id] = parsed
        return jsonify(parsed)

    except Exception as e:
        print("SERVER ERROR:", str(e))
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True)