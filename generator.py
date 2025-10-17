from openai import OpenAI
from config import OPENAI_API_KEY

client = OpenAI(api_key=OPENAI_API_KEY)


def generate_app_from_brief(brief: str) -> dict:
    """
    Generate a complete single-file web app (index.html)
    based entirely on the natural-language `brief`.

    The model is prompted to include:
    - Valid HTML5 structure
    - Embedded <style> and <script> sections
    - Bootstrap 5 styling (CDN)
    - External JS/CSS (like marked.js, chart.js, etc.) if requested
    - No external assets unless required by the brief
    - Ready for static hosting (e.g., GitHub Pages)
    """

    prompt = f"""
You are an expert front-end web developer.
Your job is to **generate a fully functional single-page web app**
based on the following project brief:

---
{brief}
---

### Requirements
1. Output exactly one file called **index.html**.
2. Include everything (HTML, CSS, JS) inside the file.
3. Use standard HTML5 structure with <!DOCTYPE html>, <html>, <head>, and <body>.
4. If the app needs libraries (e.g., Bootstrap, marked.js, highlight.js, Chart.js),
   load them from official public CDNs.
5. Write clean, readable, and minimal inline CSS inside <style>.
6. Write all JavaScript logic inside <script> at the end of <body>.
7. Ensure it runs directly in a browser when opened (no build tools or frameworks).
8. The design should be simple, responsive, and user-friendly.
9. Use descriptive element IDs (like #app, #output, #container, etc.).
10. Do not include explanations, markdown formatting, or code fences — only the HTML code.

Return only the **HTML content**.
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.6,
    )

    html_content = response.choices[0].message.content.strip()

    # Safety: ensure it’s a valid HTML document
    if not html_content.lower().startswith("<!doctype"):
        html_content = f"<!DOCTYPE html>\n{html_content}"

    return {"index.html": html_content}
