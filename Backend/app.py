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

def get_video_id(url):
    if "youtu.be" in url:
        return url.split("/")[-1].split("?")[0]
    return url.split("watch?v=")[-1]


def fetch_transcript(video_id):
    try:
        api = YouTubeTranscriptApi()
        return api.fetch(video_id)
    except:
        try:
            return YouTubeTranscriptApi.get_transcript(video_id)
        except:
            return None


def extract_text(transcript):
    try:
        return " ".join([t["text"] for t in transcript])
    except:
        return " ".join([t.text for t in transcript])


@app.route("/", methods=["GET"])
def home():
    return "Hello"

@app.route("/summarize", methods=["POST"])
def summarize():
    try:
        data = request.json
        url = data.get("url")

        if not url:
            return jsonify({"error": "No URL provided"}), 400

        video_id = get_video_id(url)

        if video_id in cache:
            return jsonify(cache[video_id])

        transcript = fetch_transcript(video_id)

        if not transcript:
            return jsonify({"error": "Transcript not available"}), 400

        text = extract_text(transcript)[:6000]

        prompt = f"""
            Return ONLY valid JSON.

            STRICT RULES:
            - No markdown
            - No explanation outside JSON
            - Summary must be VERY detailed (200–300 words minimum)
            - Explain like a teacher (simple + clear)
            - Include examples if possible
            - Break explanation into multiple paragraphs inside the summary
            - Cover: introduction, main concepts, and conclusion
            - Provide clear key learning points
            - Exactly 5 MCQs

            Format:
            {{
            "summary": "... (multi-paragraph, detailed explanation, 200-300 words)",
            "key_points": [
            "important concept 1",
            "important concept 2",
            "important concept 3",
            "important concept 4",
            "important concept 5"
            ],
            "quiz": {{
            "mcq": [
                {{
                "question": "...",
                "options": ["option1","option2","option3","option4"],
                "answer": "option1"
                }}
            ]
            }}
            }}

            Transcript:
            {text}
            """      

        print("PROMPT:", prompt)

        completion = client.chat.completions.create(
            model="meta-llama/Llama-3.1-8B-Instruct",
            messages=[
                {"role": "system", "content": "Return clean JSON only"},
                {"role": "user", "content": prompt}
            ],
            max_tokens=1200,
        )

        result = completion.choices[0].message.content

        # CLEAN RESPONSE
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
    app.run()