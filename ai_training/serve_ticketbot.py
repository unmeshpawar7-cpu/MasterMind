"""Launch the application without altering the saved model configuration."""
import os,subprocess,sys,argparse,json,urllib.request
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("--original",action="store_true")
p.add_argument("--port",default=8000,type=int)
opt=p.parse_args()
tag="llama3.2:3b" if opt.original else "ticketbot-english:csv1"
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open("http://127.0.0.1:11434/api/tags",timeout=5) as res:
    if not any(t["name"]==tag and not t.get("remote_host") for t in json.load(res)["models"]):
        sys.exit("Missing local model "+tag)
app=Path(__file__).resolve().parents[1]/"ticket-management-system"
print("Local model",tag,flush=True)
sys.exit(subprocess.call([str(app/".venv/Scripts/python.exe"),"-m","uvicorn","app.api.main:app","--app-dir","src","--host","127.0.0.1","--port",str(opt.port)],env=dict(os.environ,OLLAMA_MODEL=tag,OLLAMA_BASE_URL="http://127.0.0.1:11434"),cwd=app))
