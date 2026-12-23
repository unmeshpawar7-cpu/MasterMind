"""Authenticated API smoke test on a temporary isolated application database."""
import json
import os,sys
from pathlib import Path
os.environ.pop("TEST_DATABASE_URL",None)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ticket-management-system"/"tests"))
from conftest import engine,client,as_user  # noqa: E402,F401 (pytest fixtures)

def test_csv_model(client,as_user):  # noqa: F811
    headers=as_user("uma")
    base="/api/v1/assistant"
    status=client.get(base+"/health",headers=headers).json()
    assert status.get("online") and status["model"]=="ticketbot-english:csv1",status
    def ask(message,**kw):
        result=client.post(base+"/chat",headers=headers,json={"message":message,**kw})
        result.raise_for_status()
        events=[json.loads(s) for s in result.text.splitlines()]
        assert events[-1]["done"] and not any(e.get("offline") for e in events)
        text=events[0]["result"]["text"]+"".join(e.get("delta","") for e in events)
        assert text and "Note the exact error and time" not in text and "local model is busy" not in text
        print(text[:200],flush=True)
        return text
    assert "Hi!" in ask("hii")
    assert "no change" in ask("Is my ticket resolved if I only saw a preview?")
    ask("My printer shows a paper jam.")
    ask("It still happens after restarting.",issue="My printer shows a paper jam.")
