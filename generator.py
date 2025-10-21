import os
import httpx

AIPIPE_TOKEN = os.getenv("AIPIPE_TOKEN")  # AI Pipe token
if not AIPIPE_TOKEN:
    raise RuntimeError("AIPIPE_TOKEN not set in environment")

print("Using AI Pipe token:", AIPIPE_TOKEN[:10], "...")  # first 10 chars

async def call_llm_api(prompt: str, model: str = "gpt-4o-mini"):
    """
    Calls AI Pipe (OpenAI-compatible endpoint) and returns text output.
    """
    url = "https://aipipe.org/openai/v1/responses"
    headers = {
        "Authorization": f"Bearer {AIPIPE_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "input": prompt
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            r = await client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            resp_json = r.json()

            # Extract text content safely
            output = ""
            for item in resp_json.get("output", []):
                for c in item.get("content", []):
                    if "text" in c:
                        output += c["text"]

            if not output.strip():
                output = "<!DOCTYPE html><html><body><h1>Empty Output</h1></body></html>"
            return output.strip()

        except Exception as e:
            print("LLM API Error:", e)
            return "<!DOCTYPE html><html><body><h1>Generation Failed</h1></body></html>"


async def generate_app_from_brief(brief: str) -> dict:
    """
    Generate index.html based on the given project brief.
    """
    prompt = f"""
You are an expert front-end web developer.
Generate a *single complete HTML file* named `index.html` that fulfills the following brief:
---
{brief}
---
### Requirements:
1. Entire web app in one HTML file (HTML + CSS + JS).
2. Use modern, responsive, user-friendly design.
3. Inline CSS in <style> and JS in <script>.
4. Use Bootstrap/Chart.js/CDNs if needed.
5. No explanations, markdown, or code fences — just pure HTML.
"""

    html_content = await call_llm_api(prompt, model="gpt-4o-mini")
    return {"index.html": html_content}