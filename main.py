import requests
import os, json, httpx, asyncio, base64, re, git, shutil
from pydantic import BaseModel
from fastapi import FastAPI, Request, HTTPException
from starlette.responses import JSONResponse
from generator import generate_app_from_brief
from dotenv import load_dotenv

load_dotenv()
app = FastAPI()

# --- CONFIG ---
STUDENT_SECRET = os.getenv("STUDENT_SECRET")
GITHUB_TOKEN   = os.getenv("GITHUB_TOKEN")
GITHUB_USER    = os.getenv("GITHUB_USERNAME")
GEMINI_KEY     = os.getenv("GEMINI_API_KEY")

async def verify_secret(secret: str):
    if secret != os.getenv("STUDENT_SECRET"):
        raise HTTPException(status_code=401, detail="Invalid secret")
    return True


async def notify_evaluation(evaluation_url, payload):
    """POST repo info back to evaluation server."""
    for i in range(3):
        try:
            async with httpx.AsyncClient() as client:
                r = await client.post(evaluation_url, json=payload)
                if r.status_code == 200:
                    print("Evaluation notified")
                    return True
        except Exception as e:
            print("Retry notify:", e)
        await asyncio.sleep(2 ** i)
    print("Failed to notify evaluator.")
    return False

from generator import generate_app_from_brief

async def call_llm(brief):
    """Call GPT/OpenAI via generator.py to produce app files."""
    files = generate_app_from_brief(brief)
    files["index.html"] = files.get("index.html", "")
    # Add README.md automatically
    files["README.md"] = f"# {brief}\nGenerated automatically.\nLicense: MIT"
    # Add LICENSE automatically
    files["LICENSE"] = """MIT License

Copyright (c) 2025 {GITHUB_USERNAME}
Permission is hereby granted..."""
    return files

def create_local_repo(task_id, files):
    """Create a local folder and save generated files."""
    os.makedirs(task_id, exist_ok=True)
    for name, content in files.items():
        with open(os.path.join(task_id, name), "w", encoding="utf-8") as f:
            f.write(content)
    return os.path.abspath(task_id)

def create_github_repo(repo_name):
    url = "https://api.github.com/user/repos"
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
    data = {"name": repo_name, "private": False, "auto_init": True, "license_template": "mit"}
    r = requests.post(url, json=data, headers=headers)
    if r.status_code in [201, 422]:  # 422 if repo already exists
        print(f"Repo {repo_name} ready")
        return True
    else:
        raise Exception(f"Failed to create repo: {r.status_code}, {r.text}")

def push_to_github(task_id, round_no):
    """Create or update GitHub repo using GitPython."""
    repo_name = task_id.lower()
    repo_path = os.path.abspath(task_id)
    repo_url_auth = f"https://{GITHUB_USER}:{GITHUB_TOKEN}@github.com/{GITHUB_USER}/{repo_name}.git"
    repo_url_http = f"https://github.com/{GITHUB_USER}/{repo_name}"
    pages_url = f"https://{GITHUB_USER}.github.io/{repo_name}/"

    if round_no == 1:
        create_github_repo(repo_name)
        # Clone the initialized GitHub repo (so LICENSE and README exist locally)
        repo = git.Repo.clone_from(repo_url_auth, repo_path)
    else:
        if os.path.abspath(repo_path).startswith(os.getcwd()):
            shutil.rmtree(repo_path, ignore_errors=True)
        repo = git.Repo.clone_from(repo_url_auth, repo_path)

    repo.git.add(A=True)
    repo.index.commit(f"Round {round_no} commit")
    repo.git.branch('-M', 'main')
    repo.git.push('--set-upstream', 'origin', 'main')
    sha = repo.head.object.hexsha
    return repo_url_http, sha, pages_url

# --- ROUND FUNCTIONS ---

async def round1(data):
    print(f"=== ROUND 1: {data['task']} ===")
    files = await call_llm(data["brief"])
    repo_name = data["task"].lower()
    repo_url_auth = f"https://{GITHUB_USER}:{GITHUB_TOKEN}@github.com/{GITHUB_USER}/{repo_name}.git"
    repo_path = os.path.abspath(repo_name)
    create_github_repo(repo_name)
    repo = git.Repo.clone_from(repo_url_auth, repo_path)
    # Clone repo locally
    if os.path.exists(repo_path):
        shutil.rmtree(repo_path, ignore_errors=True)
    repo = git.Repo.clone_from(repo_url_auth, repo_path)

    # Write only index.html (embed CSS/JS inside it)
    index_content = files.get("index.html", "")
    readme_content = files.get("README.md", f"# {data['task']}\nGenerated automatically.")
    license_content = files.get("LICENSE", "MIT License")

    with open(os.path.join(repo_path, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_content)
    with open(os.path.join(repo_path, "README.md"), "w", encoding="utf-8") as f:
        f.write(readme_content)
    with open(os.path.join(repo_path, "LICENSE"), "w", encoding="utf-8") as f:
        f.write(license_content)

    repo.git.add(A=True)
    repo.index.commit("Round 1 commit")
    repo.git.branch('-M', 'main')
    repo.git.push('--set-upstream', 'origin', 'main')

    sha = repo.head.object.hexsha
    repo_url_http = f"https://github.com/{GITHUB_USER}/{repo_name}"
    pages_url = f"https://{GITHUB_USER}.github.io/{repo_name}/"

    await notify_evaluation(data["evaluation_url"], {
        "email": data["email"], "task": data["task"], "round": 1,
        "nonce": data["nonce"], "repo_url": repo_url_http,
        "commit_sha": sha, "pages_url": pages_url
    })

async def round2(data):
    print(f"=== ROUND 2: {data['task']} ===")
    files = await call_llm("Modify: " + data["brief"])  # GPT generates updated index.html
    repo_name = data["task"].lower()
    repo_path = os.path.abspath(repo_name)
    repo_url_auth = f"https://{GITHUB_USER}:{GITHUB_TOKEN}@github.com/{GITHUB_USER}/{repo_name}.git"

    # Remove old local repo if exists
    if os.path.exists(repo_path):
        shutil.rmtree(repo_path, ignore_errors=True)

    # Clone repo
    repo = git.Repo.clone_from(repo_url_auth, repo_path)

    # Write only the updated index.html
    with open(os.path.join(repo_path, "index.html"), "w", encoding="utf-8") as f:
        f.write(files.get("index.html", ""))

    # Optionally update README.md and LICENSE
    if "README.md" in files:
        with open(os.path.join(repo_path, "README.md"), "w", encoding="utf-8") as f:
            f.write(files["README.md"])
    if "LICENSE" in files:
        with open(os.path.join(repo_path, "LICENSE"), "w", encoding="utf-8") as f:
            f.write(files["LICENSE"])

    # Commit & push changes
    repo.git.add(A=True)
    repo.index.commit("Round 2 commit - modified files")
    repo.git.push('origin', 'main')
    sha = repo.head.object.hexsha

    pages_url = f"https://{GITHUB_USER}.github.io/{repo_name}/"
    repo_url_http = f"https://github.com/{GITHUB_USER}/{repo_name}"

    # Notify evaluator
    await notify_evaluation(data["evaluation_url"], {
        "email": data["email"], 
        "task": data["task"], 
        "round": 2,
        "nonce": data["nonce"], 
        "repo_url": repo_url_http,
        "commit_sha": sha, 
        "pages_url": pages_url
    })

# --- FASTAPI ENDPOINTS ---

# Add a request model
class ReadyRequest(BaseModel):
    secret: str
    round: int
    task: str
    brief: str
    evaluation_url: str
    email: str
    nonce: str

@app.get("/")
async def root():
    return {"status": "running"}

@app.post("/ready")
async def ready(data: ReadyRequest):
    # validate secret (verify_secret is async so await)
    await verify_secret(data.secret)

    round_no = int(data.round)
    payload = data.model_dump()
    if round_no == 1:
        asyncio.create_task(round1(payload))
    else:
        asyncio.create_task(round2(payload))
    return JSONResponse({"status": "accepted"})

@app.post("/evaluate")
async def evaluate(request: Request):
    data = await request.json()
    print(f"Received evaluation callback: {data}")
    with open("evaluation_log.json", "a") as f:
        f.write(json.dumps(data) + "\n")

    return JSONResponse({"status": "ok"})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000)