# Architecture Decision Records

This file tracks every significant technical decision made in this project, in the order they were made. The goal is that anyone picking this up — including future-me — can understand not just what was decided, but why, and what we considered and rejected.

Format loosely follows [Michael Nygard's ADR template](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions), but written more like a engineering journal than a spec.

---

## ADR-001 — Local-first, zero-cost inference via Ollama

**Date:** 2026-05-10
**Status:** Accepted
**Author:** Project inception

### Context

The original requirement was a decision support system with no ongoing API costs and no data leaving the local machine. The obvious alternative — OpenAI or Anthropic APIs — would give better out-of-the-box quality but creates a hard dependency on external services, introduces per-token costs that compound at scale, and sends potentially sensitive decision data to third-party servers.

### Decision

Use **Ollama** as the local LLM runtime. Ollama wraps llama.cpp under the hood, exposes a simple REST API on `localhost:11434`, and handles model management (pull, list, delete) via CLI. It auto-detects NVIDIA CUDA and Apple Silicon acceleration without any configuration.

### Model assignments

We pull four models and assign them by role rather than using one model for everything:

| Model | Role | Reason |
|---|---|---|
| `llama3` (4.7 GB) | Synthesis agent | Best reasoning quality; used only once per run |
| `mistral` (4.4 GB) | Research + Domain Expert | Strong at summarisation and structured analysis |
| `phi3` (2.2 GB) | Intake, Critic, Confidence | Fast, low memory; good at structured extraction |
| `nomic-embed-text` (274 MB) | Embeddings | Dedicated embedding model; better than using a generalist LLM for this |

This "right model for the job" approach means we're not burning llama3's slower inference on tasks where phi3 is good enough.

### Rejected alternatives

- **OpenAI API** — cost, data privacy, external dependency
- **vLLM** — better throughput but significantly more complex to set up; overkill for single-user local use
- **llama.cpp directly** — Ollama is a thin wrapper around it, so we get the same performance with better DX
- **One model for everything** — simpler, but wastes either speed (using a big model for intake) or quality (using a small model for synthesis)

### Consequences

- Hard dependency on Ollama being installed and running
- Model weights take ~12 GB of disk
- First run is slow (~30s per agent on GPU, much worse on CPU) due to model loading
- VRAM constraints limit which models can be loaded simultaneously — we run agents sequentially to avoid OOM

---

## ADR-002 — LangGraph over plain Python for agent orchestration

**Date:** 2026-05-10
**Status:** Accepted

### Context

Once we decided on multiple agents, we needed something to wire them together and manage shared state. Options were: plain Python functions, LangChain `AgentExecutor`, LangGraph `StateGraph`, or custom async task runner.

### Decision

Use **LangGraph StateGraph**. The core appeal is that it treats the pipeline as an explicit directed graph with typed shared state, which gives us three things we'd otherwise have to build ourselves:

1. **Checkpointing** — built-in ability to save and resume graph runs. Useful for debugging and for long-running sessions.
2. **State management** — `TypedDict` schema for the state that flows between nodes. Every agent reads from and writes to this schema. No passing dicts around by convention.
3. **Conditional edges** — we don't use them heavily yet, but the foundation is there for routing (e.g. "if critique confidence < 0.3, loop back to research").

### GraphState design

The state is defined in `src/graph/state.py` as a `TypedDict`. Fields that accumulate across agents (errors, agent traces, domain analyses) use `Annotated[list, operator.add]` so LangGraph merges them correctly rather than overwriting.

```python
domain_analyses: Annotated[list[str], operator.add]  # accumulates per agent
errors:          Annotated[list[str], operator.add]  # accumulates per agent
```

Everything else is a plain field — last write wins.

### Rejected alternatives

- **Plain Python sequential calls** — simple but no state schema enforcement, no checkpointing, harder to add conditional logic later
- **LangChain AgentExecutor** — designed for tool-use loops, not multi-agent pipelines; state management is implicit
- **Celery / async task queue** — serious overkill for a local single-user system; adds Redis/RabbitMQ dependency

### Consequences

- LangGraph adds a layer of abstraction that can be confusing at first — the "node is a function that takes state and returns state" mental model needs to click
- Checkpointing uses an in-memory `MemorySaver` by default; for production use we'd swap to `SqliteSaver` or `PostgresSaver`
- The `LangChainPendingDeprecationWarning` on startup is a known issue with the LangGraph version we're on; harmless

---

## ADR-003 — ChromaDB for persistent vector memory

**Date:** 2026-05-10
**Status:** Accepted

### Context

We wanted the system to get smarter over time — specifically, for the Research agent to pull context from past decisions rather than always starting from scratch. This requires a vector store that persists to disk, can be queried by semantic similarity, and has no server to run.

### Decision

Use **ChromaDB** in `PersistentClient` mode. It writes to a local directory (`data/chroma/`), requires no separate process, and has a clean Python API. For embeddings, we use `nomic-embed-text` via Ollama — keeping embeddings local and consistent.

### Embedding model choice

We use a dedicated embedding model (`nomic-embed-text`) rather than generating embeddings with one of the chat models. This is important: embedding models and chat models are trained differently. Using a chat model like phi3 for embeddings produces lower-quality vectors. `nomic-embed-text` at 274 MB is tiny and fast.

### Similarity threshold

ChromaDB returns cosine distance (0 = identical, 2 = opposite). We convert to similarity: `1 - (distance / 2)`. The retrieval threshold is set to 0.3 in `config/memory.yaml` — empirically this filters out irrelevant results while keeping loosely related ones. Tune this if retrieval feels too noisy or too sparse.

### What gets stored

After each run, `run.py` calls `mem.store_decision()` which persists:
- The structured problem statement
- The final recommendation
- The research summary

We deliberately don't store the full state — critique, weaknesses, domain analyses — to keep the memory store focused on useful signal rather than noise.

### Rejected alternatives

- **FAISS** — faster for large corpora but no persistence without custom serialization; ChromaDB handles this out of the box
- **Pinecone / Weaviate** — cloud-hosted; violates local-first requirement
- **SQLite full-text search** — no semantic similarity; would only match keywords

### Consequences

- `data/chroma/` grows over time — no automatic pruning yet
- If the chroma directory gets corrupted, delete it and start fresh — the system still works, just without historical context
- Retrieval quality depends heavily on the embedding model; switching models mid-project would require re-embedding all stored documents

---

## ADR-004 — BaseAgent class with tenacity retry and persona injection

**Date:** 2026-05-10
**Status:** Accepted

### Context

With six agents, we needed to avoid duplicating retry logic, logging, timeout handling, and the persona system across every agent file. We also needed a clean interface that makes adding new agents straightforward.

### Decision

All agents inherit from `BaseAgent` in `src/agents/base.py`. Subclasses only implement three things:

1. `AGENT_NAME` — string identifier (matches the key in `config/agents.yaml`)
2. `system_prompt` — property returning the agent's role description
3. `build_prompt(state)` — builds the user-turn message from current state
4. `parse_response(response, state)` — extracts structured data from raw LLM output

Everything else — LLM instantiation, retry logic, timing, logging, persona injection — lives in the base class and runs automatically.

### Retry strategy

We use **tenacity** with exponential backoff: starts at 2s, doubles up to 30s, retries up to `max_retries` times (default 3, configurable per agent in `config/agents.yaml`). Failures are caught, logged, and appended to `state["errors"]` — the run continues rather than crashing.

### Persona injection

The active persona's context string is appended to every agent's system prompt at call time:

```python
system = f"{self.system_prompt}\n\nPERSONA CONTEXT:\n{persona_ctx}"
```

This means personas affect all agents uniformly without any agent needing to know about the persona system.

### Model instantiation

The `ChatOllama` instance is lazy-initialized on first use (`self._llm = None` until `.llm` property is accessed). This avoids hitting Ollama on import, which would slow startup and fail if Ollama isn't running yet.

---

## ADR-005 — Output validation layer for LLM responses

**Date:** 2026-05-12
**Status:** Accepted

### Context

`phi3`, our fast small model, consistently failed to follow structured output format instructions. Specifically, the `ConfidenceAgent` prompt asks for a decimal on the `CONFIDENCE_SCORE:` line, and phi3 routinely outputs prose, percentages, or nothing there. This caused the score to default to 0.0 and log a warning every run.

### Decision

Add `src/graph/validator.py` with purpose-built parsing functions that handle the full range of malformed LLM output:

- `validate_confidence_score()` — handles decimals (`0.72`), percentages (`72%`), integers (`72`), markdown-wrapped values, and prose fallback
- `validate_list_field()` — strips bullet markers, numbering, and blank lines from list responses
- `validate_non_empty()` — catches empty fields and substitutes a generated fallback rather than propagating blanks

The `ConfidenceAgent` was updated to call these validators in `parse_response()`. Other agents will use them as needed.

### Why not use structured outputs / JSON mode?

Ollama supports JSON mode (`format: "json"`) which forces output to be valid JSON. We considered this but rejected it for two reasons:

1. It requires restructuring all prompts to request JSON, which makes them harder to read and debug
2. Phi3's JSON mode output still requires parsing the JSON and extracting fields — we'd just be moving the problem, not eliminating it

The validator approach is more robust because it handles partial compliance — the model gets most of the format right, and the validator fills the gaps.

---

## ADR-006 — Persona system as a config-driven overlay

**Date:** 2026-05-12
**Status:** Accepted

### Context

Different use cases require different reasoning styles. A startup founder asking about hiring decisions wants speed-and-cost framing. A regulated-industry analyst wants risk-and-compliance framing. We wanted this to be switchable without changing any agent code.

### Decision

Personas are named configurations with a `context` string that gets injected into every agent's system prompt. They're stored in `config/personas.json` and managed by `PersonaManager` in `src/personas.py`.

Five built-in personas cover the main use cases. Users can create custom ones interactively via the CLI (`persona new`). Custom personas persist to `config/personas.json` and survive restarts.

Built-ins are hardcoded in `personas.py` and cannot be deleted — they're always available as a fallback. User-created personas are stored only in the JSON file.

The active persona is also persisted in `personas.json` so it survives restarts. If you set `startup_cto` as active and close the terminal, it's still active next time.

### What a persona doesn't do

A persona doesn't change which model runs, which agents run, or how outputs are parsed. It only changes the system prompt context. This is intentional — personas are a soft nudge, not a hard reroute.

---

## ADR-007 — Modular pipeline modes

**Date:** 2026-05-12
**Status:** Accepted

### Context

The full 6-agent pipeline takes 3 minutes on a mid-range GPU. For quick sanity checks or exploratory questions, that's too slow. We needed a way to run subsets of the pipeline without maintaining separate codebases.

### Decision

Modes are defined in `src/graph/builder.py` as named lists of node names:

```python
MODES = {
    "full":     ["intake", "research", "domain_expert", "critic", "synthesis", "confidence"],
    "quick":    ["intake", "synthesis", "confidence"],
    "research": ["intake", "research"],
    "critical": ["intake", "research", "critic", "synthesis"],
}
```

`build_graph(mode="quick")` builds a graph with only those nodes wired in sequence. The `GraphState` schema is the same regardless of mode — fields that would have been populated by skipped agents simply stay at their default empty values.

This means `synthesis` in `quick` mode runs with less context (no research summary, no domain analyses) — it falls back to LLM base knowledge. That's an acceptable trade-off for speed in non-critical queries.

### Consequences

- Adding a new mode is a one-line change to the `MODES` dict
- Modes are set per-session in the interactive CLI via the `mode` command
- The `run.py` single-shot CLI defaults to `full` mode; pass `--mode quick` to override (not yet implemented — Phase 6 work)

---

## ADR-008 — Docker architecture: Ollama as a sidecar service

**Date:** 2026-05-13
**Status:** Accepted

### Context

Containerizing the app is straightforward, but Ollama is unusual — it needs GPU passthrough, manages its own model weights (~12 GB), and runs as a persistent background service. Bundling it inside the app container would make the image enormous and complicate GPU configuration.

### Decision

`docker-compose.yml` runs three services:

1. **`ollama`** — the official `ollama/ollama` image with GPU passthrough via the `deploy.resources.reservations` key. Model weights live in a named Docker volume (`ollama-models`) so they survive `docker compose down`.

2. **`model-puller`** — a one-shot container that waits for Ollama to be healthy, then pulls all four models. Only runs once; subsequent starts skip it because the models are already in the volume.

3. **`app`** — the Python application. Connects to Ollama via `http://ollama:11434` (Docker internal DNS). Mounts `./data`, `./logs`, and `./config` as bind mounts so persistent state lives on the host, not inside the container.

### GPU passthrough

The `deploy.resources.reservations.devices` block in `docker-compose.yml` enables NVIDIA GPU access. This requires the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) to be installed on the host. Users without a GPU can remove those four lines — it falls back to CPU.

### Why not a single container?

Bundling Ollama into the app image would mean:
- 12+ GB image size (model weights baked in)
- Rebuilding the image to update models
- Complex entrypoint scripts to start both processes
- GPU passthrough is easier to configure at the service level

The sidecar pattern keeps each concern separate and matches how Ollama is designed to be deployed.

---

## Open questions / future decisions

These are things we know we'll need to decide but haven't yet:

- **Checkpointing backend**: Currently using `MemorySaver` (in-memory, lost on restart). Should move to `SqliteSaver` for persistent checkpoints. Blocked on deciding where to store the SQLite file.

- **Parallel agent execution**: LangGraph supports parallel node execution. The Domain Expert and Critic could potentially run in parallel since they don't depend on each other. Not implemented yet — needs profiling to see if the GPU throughput gain justifies the complexity.

- **Memory pruning**: The ChromaDB store grows unboundedly. Need a strategy — time-based TTL, max document count, or explicit user-managed deletion.

- **FastAPI / Gradio / Streamlit interfaces**: Phase 6. The ports are already exposed in `docker-compose.yml` (8000, 7860, 8501).

- **Authentication**: Not relevant for local single-user use, but needed before exposing the FastAPI endpoint to a network.
