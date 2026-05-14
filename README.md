# Decision Support Framework

A local multi-agent system that thinks through hard problems with you. You ask a question, six specialized AI agents collaborate on it — one structures the problem, one researches it, one analyses it from domain angles, one pokes holes in the logic, one synthesizes a recommendation, and one rates how confident the whole thing is. Everything runs on your machine. No API keys. No usage fees. No data leaving your network.

Built on [LangGraph](https://github.com/langchain-ai/langgraph) for agent orchestration and [Ollama](https://ollama.com) for local LLM inference.

---

## What it actually does

You give it a question like *"Should we rewrite the payment service or patch it?"* and it returns:

- A structured recommendation with full reasoning
- The strongest argument *against* that recommendation (so you're not blindsided)
- A confidence score (0–100%) based on how much uncertainty remains
- The key weaknesses and assumptions in the analysis

It also remembers past decisions. Run it enough times and the Research agent starts pulling relevant context from previous sessions automatically.

---

## Quick start

### Option A — Docker (recommended, no setup required)

```bash
git clone https://github.com/Kiinitix/parallax
cd parallax
docker compose up
```

That's it. First run pulls the models (~12 GB total), which takes a while depending on your connection. Subsequent starts are instant.

Then in another terminal:

```bash
docker compose exec app python -m src.interfaces.cli.interactive
```

### Option B — Local install (Windows / macOS / Linux)

**Prerequisites:**
- Python 3.11+
- [Ollama](https://ollama.com/download) installed and running
- An NVIDIA GPU (recommended) or at least 16 GB RAM for CPU-only

```bash
git clone https://github.com/Kiinitix/parallax
cd parallax

# Pull the models (do this once)
ollama pull llama3
ollama pull mistral
ollama pull phi3
ollama pull nomic-embed-text

# Set up Python environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -e .

# Run
python -m src.interfaces.cli.interactive
```

---

## Using it

Launch the interactive CLI:

```bash
python -m src.interfaces.cli.interactive
```

You'll get a prompt. Just type your question directly — no special syntax needed:

```
> Should I use Postgres or MongoDB for this project?
> What are the risks of migrating to microservices right now?
> We have 6 months of runway. Should we raise or cut costs first?
```

### Switching modes

Not every question needs all six agents. Use `mode` to pick:

```
> mode
```

| Mode | Agents | Time | Use when |
|---|---|---|---|
| `full` | All 6 | ~3 min | High-stakes decisions |
| `quick` | Intake + Synthesis + Confidence | ~60s | Fast gut-check |
| `research` | Intake + Research | ~45s | Just need context |
| `critical` | Intake + Research + Critic + Synthesis | ~2 min | Want weaknesses surfaced |

### Personas

Personas change the lens every agent uses. A `startup_cto` persona will push toward speed and pragmatism. A `risk_analyst` persona will flag failure modes first.

```
> persona
```

Built-in personas:

| ID | What it does |
|---|---|
| `balanced` | Default — no particular bias |
| `startup_cto` | Speed-first, lean, small-team assumptions |
| `risk_analyst` | Evidence-driven, conservative, failure-mode-first |
| `vc_investor` | ROI and scalability lens |
| `senior_engineer` | Maintainability, technical debt, boring-tech bias |

Create your own:

```
> persona new
```

You'll be prompted for an ID, name, description, and a context paragraph. It saves to `config/personas.json` and persists across sessions.

### Memory

The system remembers past decisions using a local vector database (ChromaDB). The Research agent automatically retrieves relevant context from previous runs.

```
> memory          # browse and search what's stored
> history         # see recent sessions with confidence scores
```

---

## Project structure

```
parallax/
├── config/
│   ├── agents.yaml        # model assignment and parameters per agent
│   ├── graph.yaml         # execution settings and timeouts
│   ├── memory.yaml        # ChromaDB and embedding config
│   └── personas.json      # saved custom personas (auto-generated)
├── data/
│   ├── chroma/            # vector store (persistent across runs)
│   ├── documents/         # drop files here for the FileReader tool
│   └── history.jsonl      # session history log
├── logs/                  # daily JSON log files
├── src/
│   ├── agents/            # one file per agent
│   ├── graph/             # LangGraph state, builder, validator
│   ├── interfaces/cli/    # interactive CLI
│   ├── memory/            # ChromaDB store
│   ├── tools/             # calculator, file reader, summariser
│   ├── config.py          # central config loader
│   ├── logger.py          # structured logging
│   └── personas.py        # persona manager
└── run.py                 # single-question CLI (non-interactive)
```

---

## Configuring agents

Every agent's model and parameters live in `config/agents.yaml`. You can swap models without touching any Python:

```yaml
agents:
  synthesis:
    model: llama3        # change this to mistral, phi3, etc.
    temperature: 0.4
```

Each agent can run a different model. The defaults are:
- `phi3` for fast structural tasks (intake, critic, confidence)
- `mistral` for research and domain analysis
- `llama3` for the final synthesis where reasoning quality matters most

---

## Adding a new agent

1. Create `src/agents/my_agent.py` inheriting `BaseAgent`
2. Implement `AGENT_NAME`, `system_prompt`, `build_prompt()`, `parse_response()`
3. Add it to `src/graph/builder.py` in the relevant mode's node list
4. Add its config to `config/agents.yaml`

The base class handles retries, logging, timeout, and persona injection automatically.

---

## Adding a new tool

Tools are callable from any agent prompt. To add one:

1. Create a class in `src/tools/registry.py` inheriting `BaseTool`
2. Implement `NAME`, `DESCRIPTION`, and `run(**kwargs)`
3. Register it: `registry.register(MyTool())`

Built-in tools: `calculator`, `file_reader`, `summariser`.

---

## Hardware requirements

| Setup | Minimum | Recommended |
|---|---|---|
| GPU VRAM | 6 GB | 12 GB+ |
| RAM | 16 GB | 32 GB |
| Disk | 15 GB | 25 GB |
| GPU | Any NVIDIA (CUDA) | RTX 3070+ |

CPU-only works but each run takes 10–20 minutes instead of 3.

---

## Troubleshooting

**`ollama list` shows no models after restart**

Ollama isn't reading your custom model path. Set the env var and restart:

```powershell
# Windows
[System.Environment]::SetEnvironmentVariable("OLLAMA_MODELS", "D:\your-path\ollama-models", "User")
taskkill /F /IM ollama.exe
# Then restart Ollama from Start menu
```

**Confidence score shows 50% with no explanation**

This is a known `phi3` formatting quirk — it sometimes ignores structured output instructions. The validator catches it and defaults to 0.5. The fix is in `src/agents/confidence.py` — the updated version resolves this.

**First run is slow**

Normal. The first time a model is called it loads into GPU memory (~10–30s). Subsequent agents in the same run are faster because the model stays loaded.

**ChromaDB error on startup**

Delete `data/chroma/` and restart. The vector store will rebuild from future runs.

---

## License

MIT

---

## Customising the system

This section covers everything you'd want to change to make this work for your specific use case — your data, your personas, your agents, your models.

---

### Adding your own data

The Research agent automatically searches past decisions and any documents you ingest. The more relevant context you feed in, the better its answers get.

Use the `ingest.py` script at the project root:

```bash
# Ingest a single file (txt, md, pdf supported)
python ingest.py --file path/to/document.txt
python ingest.py --file path/to/report.pdf

# Ingest an entire folder
python ingest.py --folder data/documents/

# Ingest a webpage
python ingest.py --url https://yourcompany.com/docs/architecture

# Ingest raw text with a label
python ingest.py --text "Our engineering rule: never deploy on Fridays." --source "team-rules"

# See what's currently stored
python ingest.py --list

# Clear everything and start fresh
python ingest.py --clear
```

For PDFs you need one extra package:
```bash
pip install pypdf
```

**What to ingest for best results:**
- Internal docs, runbooks, decision logs
- Competitor analysis or market research
- Technical specs, RFCs, architecture docs
- Past postmortems or lessons-learned notes
- Industry reports or whitepapers

Documents you drop into `data/documents/` are also readable by the `file_reader` tool that agents can call. Anything in ChromaDB (ingested via `ingest.py`) is what the Research agent retrieves automatically.

**Connecting external sources:**

If you want to pull from a live source (Notion, Confluence, Google Drive, a database), the pattern is the same — get the text, call `MemoryStore().add()`:

```python
from src.memory.store import MemoryStore

mem = MemoryStore()
mem.add(
    text="Your content here",
    source="notion-page-123",
    metadata={"type": "runbook", "team": "platform"},
)
```

You can write a small script that pulls from your source on a schedule and calls `mem.add()` for each document. The store uses `upsert` with a content hash as the ID, so re-ingesting the same document doesn't create duplicates.

---

### Creating custom personas

A persona is a named expert role that changes how every agent reasons. The built-in ones cover common cases, but your domain probably needs something more specific.

**Option 1 — interactively in the CLI (easiest):**

```
> persona new
```

You'll be asked for:
- An ID (e.g. `legal_advisor`, no spaces)
- A display name (e.g. `Legal Advisor`)
- A one-sentence description
- A context paragraph — this is the important one

The context paragraph is what gets injected into every agent's system prompt. Write it as if you're briefing a consultant before a meeting. Be specific about what the persona prioritises, what it worries about, and any domain-specific rules it follows.

**Good context paragraph examples:**

```
# For a regulated-industry analyst:
You are advising a financial services company operating under FCA and GDPR
regulations. Always flag compliance implications first. Flag any decision that
could create audit risk or require board-level sign-off. Prefer reversible,
documented decisions over fast-moving ones. Assume the worst-case regulatory
interpretation when uncertain.

# For a product manager:
You are a senior product manager at a B2B SaaS company with 50k MAU. Always
frame decisions in terms of user impact, retention, and NPS. Flag anything
that adds user-facing complexity. Prioritise decisions that unblock the largest
customer segments first. Think in quarters, not sprints.

# For a data scientist:
You are a senior ML engineer. Flag statistical validity issues, data leakage
risks, and evaluation methodology problems. Always ask whether the baseline
is fair. Prefer simple, explainable models over complex ones unless the
performance gap justifies the complexity. Cite sample size requirements.
```

**Option 2 — edit the JSON directly:**

Open `config/personas.json` (auto-created after first run) and add an entry:

```json
{
  "active": "balanced",
  "personas": {
    "legal_advisor": {
      "name": "Legal Advisor",
      "description": "Compliance-first, risk-averse, contract-aware.",
      "context": "You are advising a company with significant legal exposure...",
      "style": "cautious"
    }
  }
}
```

Restart the CLI and your persona appears in the list.

**Option 3 — add it as a built-in (permanent):**

Open `src/personas.py` and add to the `DEFAULT_PERSONAS` dict at the top. Built-ins can't be deleted from the CLI, which is useful for team-wide standard personas you don't want anyone accidentally removing.

```python
DEFAULT_PERSONAS = {
    # ... existing personas ...
    "your_persona_id": {
        "name": "Your Persona Name",
        "description": "One sentence description.",
        "context": "Full context paragraph...",
        "style": "neutral",
    },
}
```

---

### Changing which model each agent uses

Every agent's model is set in `config/agents.yaml`. No code changes needed:

```yaml
agents:
  synthesis:
    model: llama3       # change to mistral, phi3, or any ollama model
    temperature: 0.4    # 0.0 = deterministic, 1.0 = creative

  research:
    model: mistral
    temperature: 0.5
```

To use a model you haven't pulled yet:
```bash
ollama pull codellama    # or gemma2, qwen2, deepseek-r1, etc.
```

Then update `agents.yaml` to reference it. The agent picks it up on the next run — no restart needed.

**Model recommendations by agent role:**

| Agent | Default | Good alternatives | Why |
|---|---|---|---|
| Intake | phi3 | gemma2:2b | Just needs structured extraction — keep it fast |
| Research | mistral | qwen2:7b | Good at summarisation |
| Domain expert | mistral | mixtral | Benefits from more parameters |
| Critic | phi3 | gemma2 | Adversarial reasoning works well with smaller models |
| Synthesis | llama3 | mixtral, qwen2:14b | This is the most important agent — give it your best model |
| Confidence | phi3 | gemma2:2b | Just scoring — a small fast model is fine |

---

### Adding a new agent

1. Create `src/agents/my_agent.py`:

```python
from src.agents.base import BaseAgent
from src.graph.state import GraphState

class MyAgent(BaseAgent):
    AGENT_NAME = "my_agent"   # must match key in agents.yaml

    @property
    def system_prompt(self) -> str:
        return "You are a specialist in X. Your job is to..."

    def build_prompt(self, state: GraphState) -> str:
        return f"""Analyse the following from an X perspective.

PROBLEM: {state["problem_statement"]}
RESEARCH: {state["research_summary"]}

MY_ANALYSIS:
"""

    def parse_response(self, response: str, state: GraphState) -> dict:
        analysis = self._safe_extract(response, "MY_ANALYSIS:")
        # Return only the fields you're adding or updating
        return {"domain_analyses": [analysis or response.strip()]}
```

2. Add it to `config/agents.yaml`:

```yaml
agents:
  my_agent:
    model: mistral
    temperature: 0.6
    description: "Analyses from X perspective"
```

3. Add it to `src/graph/builder.py` in the relevant mode:

```python
from src.agents.my_agent import MyAgent

all_agents = {
    # ... existing agents ...
    "my_agent": MyAgent(),
}

MODES = {
    "full": ["intake", "research", "my_agent", "domain_expert", "critic", "synthesis", "confidence"],
    # ...
}
```

The base class handles retries, logging, timeout, and persona injection automatically. You only write the three methods above.

---

### Adding a new tool

Tools are callable functions that agents can use — calculators, API callers, database queries, anything that returns a string.

Add to `src/tools/registry.py`:

```python
class MyTool(BaseTool):
    NAME = "my_tool"
    DESCRIPTION = "Does X. Input: query (str)."

    def run(self, query: str = "", **kwargs) -> str:
        # Do your thing — hit an API, query a DB, run a calculation
        result = call_my_api(query)
        return str(result)

# Register it (at the bottom of registry.py)
registry.register(MyTool())
```

To let an agent use it, reference it in the agent's `build_prompt`:

```python
from src.tools.registry import registry

def build_prompt(self, state):
    tool_result = registry.run("my_tool", query=state["problem_statement"])
    return f"Context from external source:\n{tool_result}\n\nNow analyse..."
```

---

### Changing pipeline modes

Modes live in `src/graph/builder.py` as simple lists. Add your own:

```python
MODES = {
    "full":     ["intake", "research", "domain_expert", "critic", "synthesis", "confidence"],
    "quick":    ["intake", "synthesis", "confidence"],
    "research": ["intake", "research"],
    "critical": ["intake", "research", "critic", "synthesis"],
    # Add your own:
    "finance":  ["intake", "research", "my_finance_agent", "critic", "synthesis", "confidence"],
}
```

Also add it to the `MODES` dict in `src/interfaces/cli/interactive.py` so it shows up in the `mode` command:

```python
MODES = {
    # ... existing ...
    "finance": {
        "label": "Finance Review",
        "description": "Specialised pipeline for financial decisions",
        "nodes": ["intake", "research", "my_finance_agent", "critic", "synthesis", "confidence"],
    },
}
```

---

### Adjusting retrieval behaviour

Edit `config/memory.yaml`:

```yaml
retrieval:
  top_k: 5              # how many documents to retrieve per query
  score_threshold: 0.3  # minimum similarity score (0.0-1.0)
                        # lower = more results but less relevant
                        # higher = fewer results but more focused
```

If you find the Research agent pulling irrelevant past decisions, raise the threshold to 0.5 or 0.6. If it's not finding things you've ingested, lower it to 0.2.

---

### Tuning agent behaviour without touching code

Everything in `config/agents.yaml` is hot-reloaded on each run:

```yaml
defaults:
  temperature: 0.7       # global default
  timeout_seconds: 120   # per-agent timeout before retry
  max_retries: 3         # how many times to retry on failure

agents:
  synthesis:
    temperature: 0.4     # lower = more focused, less creative
    timeout_seconds: 180 # give the synthesis agent more time
    max_retries: 2
```

`temperature` is the most useful knob. For agents doing structured extraction (Intake, Confidence) keep it at 0.2-0.3. For agents doing creative synthesis keep it at 0.5-0.7. Above 0.8 outputs get unpredictable.

---

### Name and inspiration

Parallax is a technique in astronomy and physics for measuring the distance to an object by observing it from two or more different positions. The object itself doesn't move — but by shifting your vantage point and measuring the apparent displacement, you can determine something about it that no single observation could tell you alone.

That's the idea behind this framework. A single AI model asked a question gives you one answer from one position. It has no way to challenge its own assumptions, no mechanism to surface what it doesn't know, and no honest accounting of how confident it actually is. You get a response, not a deliberation.

Parallax runs the same problem through six agents, each observing from a different position, structural, empirical, domain-specific, adversarial, synthetic, and evaluative. The recommendation that emerges isn't the output of one model's best guess. It's the result of triangulation: multiple vantage points, measured displacement, a clearer fix on the truth.

The name also felt right for another reason. Parallax is a local measurement. You don't need to phone anyone. You just need to move, look again, and do the geometry yourself.

That's what this software does and it does it entirely on your own machine.
