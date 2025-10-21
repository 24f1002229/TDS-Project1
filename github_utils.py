import subprocess
import os
from config import GITHUB_TOKEN, GITHUB_USERNAME

def run_push_to_github(folder, repo_name, commit_message="Initial commit"):
    os.chdir(folder)
    subprocess.run(["git", "init"], check=True)
    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(["git", "commit", "-m", commit_message], check=True)
    subprocess.run(["git", "branch", "-M", "main"], check=True)
    subprocess.run(["git", "remote", "add", "origin", f"https://{GITHUB_USERNAME}:{GITHUB_TOKEN}@github.com/{GITHUB_USERNAME}/{repo_name}.git"], check=True)
    subprocess.run(["git", "push", "-u", "origin", "main"], check=True)