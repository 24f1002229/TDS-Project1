import requests
from dotenv import load_dotenv

load_dotenv()
import os, json, httpx, asyncio, base64, re, git, shutil
from git import Actor 
from pydantic import BaseModel
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from starlette.responses import JSONResponse
from generator import generate_app_from_brief

app = FastAPI()

# --- CONFIG ---
STUDENT_SECRET = os.getenv("STUDENT_SECRET")
GITHUB_TOKEN   = os.getenv("GITHUB_TOKEN")
GITHUB_USER    = os.getenv("GITHUB_USERNAME")
AIPIPE_TOKEN = os.getenv("AIPIPE_TOKEN") 

import logging

logging.basicConfig(filename="tasks.log", level=logging.INFO)

import traceback
async def round1_safe(payload):
    print("Starting Round 1 task", flush=True)
    try:
        await round1(payload)
    except Exception:
        print("Round 1 failed:", flush=True)
        traceback.print_exc()

async def round2_safe(payload):
    print("Starting Round 2 task", flush=True)  # Add this for debug
    try:
        await round2(payload)
    except Exception:
        print("Round 2 failed:", flush=True)
        traceback.print_exc()


async def verify_secret(secret: str):
    if secret != os.getenv("STUDENT_SECRET"):
        raise HTTPException(status_code=401, detail="Invalid secret")
    return True

async def notify_evaluation(evaluation_url, payload):
    print(f"Notifying evaluator at: {evaluation_url}")
    print(f"Payload: {payload}")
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
    """Call LLM (through generator.py) and add README/LICENSE."""
    files = await generate_app_from_brief(brief)

    # Confirm that index.html exists
    if "index.html" not in files or not isinstance(files["index.html"], str):
        raise ValueError("generator.py did not return a valid index.html")

    # Add README and LICENSE
    files["README.md"] = f"# {brief}\n\nGenerated automatically.\n\nLicense: MIT"
    files["LICENSE"] = """MIT License
Copyright (c) 2025 {GITHUB_USERNAME}
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files...
"""
    return files

def create_local_repo(task_id, files):
    """Create a local folder and save generated files."""
    os.makedirs(task_id, exist_ok=True)
    for name, content in files.items():
        with open(os.path.join(task_id, name), "w", encoding="utf-8") as f:
            f.write(content)
    return os.path.abspath(task_id)

async def create_github_repo(repo_name):
    url = "https://api.github.com/user/repos"
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
    data = {"name": repo_name, "private": False, "auto_init": True, "license_template": "mit"}

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            r = await client.post(url, json=data, headers=headers)
            r.raise_for_status()
            print(f"Repo {repo_name} created or already exists")
            return r.json()
        except httpx.ConnectTimeout:
            print(f"Timeout connecting to GitHub API for repo {repo_name}")
        except httpx.HTTPStatusError as e:
            print(f"HTTP error: {e.response.status_code} - {e.response.text}")
        except Exception as e:
            print(f"Unexpected error: {e}")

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
    repo_path = os.path.abspath(repo_name)
    repo_url_auth = f"https://{GITHUB_USER}:{GITHUB_TOKEN}@github.com/{GITHUB_USER}/{repo_name}.git"

    # Create repo if not exists
    await create_github_repo(repo_name)

    # Clone repo locally
    if os.path.exists(repo_path):
        shutil.rmtree(repo_path, ignore_errors=True)
    repo = git.Repo.clone_from(repo_url_auth, repo_path)

    print(f"Repo cloned at {repo_path}", flush=True)
    
    # Save files
    for name in ["index.html", "README.md", "LICENSE"]:
        content = files.get(name, "")
        with open(os.path.join(repo_path, name), "w", encoding="utf-8") as f:
            f.write(content)

    repo.git.add(A=True)
    author = Actor("Automated Bot", "bot@example.com")
    repo.index.commit("Round 1 commit", author=author, committer=author)
    repo.git.branch('-M', 'main')
    repo.git.push('--set-upstream', 'origin', 'main')

    # Enable Pages
    pages_url_api = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/pages"
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
    data_pages = {"source": {"branch": "main", "path": "/"}}

    async with httpx.AsyncClient() as client:
        try:
            r = await client.post(pages_url_api, headers=headers, json=data_pages)
            if r.status_code in [201, 204]:
                print(f"GitHub Pages enabled for {repo_name}")
            elif r.status_code == 409:
                print(f"GitHub Pages already enabled for {repo_name}")
            else:
                print(f"GitHub Pages not enabled: {r.status_code} - {r.text}")
        except Exception as e:
            print("GitHub Pages enable error:", e)

    # Notify evaluator
    sha = repo.head.object.hexsha
    repo_url_http = f"https://github.com/{GITHUB_USER}/{repo_name}"
    pages_url = f"https://{GITHUB_USER}.github.io/{repo_name}/"

    eval_url = data.get("evaluation_url")
    if not eval_url:
        print("Skipping evaluator notification: missing evaluation_url")
        return

    await notify_evaluation(eval_url, {
        "email": data.get("email"),
        "task": data.get("task"),
        "round": 1,
        "nonce": data.get("nonce"),
        "repo_url": repo_url_http,
        "commit_sha": sha,
        "pages_url": pages_url
    })
    print(f"Repo cloned at {repo_path}", flush=True)
    print(f"GitHub repo URL: {repo_url_http}", flush=True)
    print(f"GitHub Pages URL: {pages_url}", flush=True)
    
    logging.info(f"Repo cloned at {repo_path}")
    logging.info(f"GitHub repo URL: {repo_url_http}")
    logging.info(f"GitHub Pages URL: {pages_url}")

    # await notify_evaluation(data.get("evaluation_url"), {
    # "email": data.get("email"),
    # "task": data.get("task"),
    # "round": 1,
    # "nonce": data.get("nonce"),
    # "repo_url": repo_url_http,
    # "commit_sha": sha,
    # "pages_url": pages_url
    # })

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

    print(f"Repo cloned at {repo_path}", flush=True)
    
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
    author = Actor("Automated Bot", "bot@example.com")
    repo.index.commit("Round 2 commit - modified files", author=author, committer=author)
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

    print(f"Repo cloned at {repo_path}", flush=True)
    print(f"GitHub repo URL: {repo_url_http}", flush=True)
    print(f"GitHub Pages URL: {pages_url}", flush=True)
    
    logging.info(f"Repo cloned at {repo_path}")
    logging.info(f"GitHub repo URL: {repo_url_http}")
    logging.info(f"GitHub Pages URL: {pages_url}")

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

# @app.post("/ready")
# async def ready(data: ReadyRequest, background_tasks: BackgroundTasks):
#     await verify_secret(data.secret)

#     # Construct payload explicitly
#     payload = {
#         "secret": data.secret,
#         "round": data.round,
#         "task": data.task,
#         "brief": data.brief,
#         "evaluation_url": data.evaluation_url,
#         "email": data.email,
#         "nonce": data.nonce,
#         "attachments": getattr(data, "attachments", None)  # optional
#     }
#     round_no = int(data.round)
#     if round_no == 1:
#         asyncio.create_task(round1(payload))
#     else:
#         asyncio.create_task(round2(payload))

#     return JSONResponse({"status": "accepted"})

@app.post("/ready")
async def ready(data: ReadyRequest):
    # Verify secret
    await verify_secret(data.secret)

    # Convert Pydantic model to dict
    payload = data.dict()

    round_no = int(data.round)
    if round_no == 1:
        asyncio.create_task(round1_safe(payload))
    else:
        asyncio.create_task(round2_safe(payload))

    print(f"Scheduled Round {round_no} task for {data.task}")
    return {"status": "accepted"}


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