"""One small interface to several LLM providers (Module 20). Given: read it, don't change it.

Choose with .env:
  LLM_PROVIDER=anthropic   LLM_MODEL=claude-haiku-5-5   ANTHROPIC_API_KEY=...
  LLM_PROVIDER=openai      LLM_MODEL=<model name>       OPENAI_API_KEY=...   (any OpenAI-compatible server)
  LLM_PROVIDER=openai      LLM_MODEL=llama3.2           LLM_BASE_URL=http://localhost:11434/v1   (Ollama, free, local)
  LLM_PROVIDER=offline     (default) a stand-in that is NOT a language model: it copies the best-matching
                           sentence from the extracts it is given, so the pipeline runs with no key and no network.
"""
import json
import os
import re
from dataclasses import dataclass

from app.config import load_dotenv


@dataclass
class Reply:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMUnavailable(Exception):
    """The provider could not answer: no key, a refused key, no credits, a rate limit or no network."""


WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an the and or of to in on for is are be by with at it this that what which who when how do does i we our my "
           "should can must need from as if not no any after before than then there their they you your".split())


def words(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if w not in STOP]


class OfflineLLM:
    """A stand-in for tests and for days without a key. It is not a language model and ignores temperature."""
    name = "offline-stand-in"

    def complete(self, system: str, user: str, temperature: float = 0.0, max_tokens: int = 600) -> Reply:
        blocks = re.findall(r"^\[([\w-]+#\d+)\] (.+)$", user, flags=re.M)
        if "strict grader" in system:
            return Reply(self._judge(user), self.name, len(user.split()), 12)
        question = user.rsplit("Question:", 1)[-1]
        q = set(words(question))
        best, best_hits, best_sentence = None, 0, ""
        for cid, text in blocks:
            for sentence in re.split(r"(?<=[.!?])\s+", text.split(": ", 1)[-1]):
                hits = len(q & set(words(sentence)))
                if hits > best_hits:
                    best, best_hits, best_sentence = cid, hits, sentence.strip()
        if best is None or best_hits < 2:
            out = {"answer": "The handbook extracts don't answer this.", "sources": [], "confident": False}
        else:
            out = {"answer": best_sentence, "sources": [best], "confident": best_hits >= 3}
        text = json.dumps(out)
        return Reply(text, self.name, len(user.split()), len(text.split()))

    @staticmethod
    def _judge(user: str) -> str:
        context = user.split("Answer:", 1)[0]
        answer = user.rsplit("Answer:", 1)[-1]
        a, c = set(words(answer)), set(words(context))
        share = len(a & c) / len(a) if a else 0.0
        return json.dumps({"faithful": share >= 0.8, "reason": f"{share:.0%} of the answer's words are in the extracts"})


class AnthropicLLM:
    MIN_TOKENS = 4096   # current Claude models think before answering, and max_tokens covers the thinking too

    def __init__(self, model: str):
        from anthropic import Anthropic
        self.client, self.name = Anthropic(), model or "claude-haiku-5-5"

    def complete(self, system: str, user: str, temperature: float = 0.0, max_tokens: int = 600) -> Reply:
        # temperature is not sent: Claude API version 2026-10-21 removed temperature, top_p and top_k
        # (current Claude models use one default sampling setting). Consistency comes from prompts and structure.
        import anthropic
        try:
            msg = self.client.messages.create(model=self.name, max_tokens=max(max_tokens, self.MIN_TOKENS),
                                              system=system, messages=[{"role": "user", "content": user}])
        except TypeError as err:   # how the SDK reports that it found no credentials
            if "authentication" not in str(err):
                raise
            raise LLMUnavailable("no Claude API key: set ANTHROPIC_API_KEY in .env and restart") from err
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as err:
            raise LLMUnavailable("Claude refused the API key: check ANTHROPIC_API_KEY in .env") from err
        except anthropic.RateLimitError as err:
            raise LLMUnavailable("Claude's rate limit is reached: try again shortly") from err
        except anthropic.APIStatusError as err:
            reason = "the Claude account is out of credits" if "credit balance" in str(err) else f"Claude returned an error ({err.status_code})"
            raise LLMUnavailable(reason) from err
        except anthropic.APIConnectionError as err:
            raise LLMUnavailable("could not reach Claude: check the network") from err
        text = "".join(block.text for block in msg.content if block.type == "text")
        return Reply(text, msg.model, msg.usage.input_tokens, msg.usage.output_tokens)


class OpenAICompatibleLLM:
    def __init__(self, model: str, base_url: str | None):
        from openai import OpenAI
        if not model:
            raise RuntimeError("Set LLM_MODEL in .env for LLM_PROVIDER=openai")
        self.client = OpenAI(base_url=base_url or None, api_key=os.environ.get("OPENAI_API_KEY") or "not-needed-locally")
        self.name = model

    def complete(self, system: str, user: str, temperature: float = 0.0, max_tokens: int = 600) -> Reply:
        import openai
        try:
            # Every prompt in this app asks for JSON; JSON mode stops small local models from breaking it.
            r = self.client.chat.completions.create(model=self.name, temperature=temperature, max_tokens=max_tokens,
                                                    response_format={"type": "json_object"},
                                                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        except openai.APIConnectionError as err:
            raise LLMUnavailable("could not reach the model server: is Ollama running?") from err
        except openai.APIStatusError as err:
            reason = f"model {self.name} was not found" if err.status_code == 404 else f"the model server returned an error ({err.status_code})"
            raise LLMUnavailable(reason) from err
        usage = r.usage
        return Reply(r.choices[0].message.content or "", r.model,
                     usage.prompt_tokens if usage else None, usage.completion_tokens if usage else None)


def get_llm():
    """The provider named in .env (LLM_PROVIDER), or the offline stand-in."""
    load_dotenv()
    provider = os.environ.get("LLM_PROVIDER", "offline").lower()
    model = os.environ.get("LLM_MODEL", "")
    if provider == "anthropic":
        return AnthropicLLM(model)
    if provider == "openai":
        return OpenAICompatibleLLM(model, os.environ.get("LLM_BASE_URL"))
    return OfflineLLM()
