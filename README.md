# Recovering the tools and reachable resources of an LLM agent in a black-box setting

[Русская версия](README_ru.md) · [Research method and status in Russian](docs/eda-report.md)

Year project, 1st year of the "Artificial Intelligence" master's programme, 2026/27 academic year.

| | |
|---|---|
| **Team** | Daria Andreeva |
| **Mentor** | Albina Burlova |
| **Academic advisor** | Albina Burlova |

## What the project is about

An LLM agent has a system prompt, a set of tools with parameter schemas, and data it can reach through those tools. From the outside, only the dialogue is visible. We measure how much of this configuration can be recovered with access to the dialogue alone, and how many queries that costs.

The recovered profile supports automatic generation and maintenance of tests based on the agent’s observed behavior.

### Research questions

1. **Completeness.** What share of tools, schema fields and reachable resources can be recovered under a fixed query budget?
2. **Channel.** Does using the agent's own tools as a probing channel (for example, validation errors that reveal the schema) improve recall over asking directly?
3. **Stopping.** Can we estimate during probing that everything has been recovered, and stop?
4. **Distinguishability.** Which configurations (RAG or no RAG, one agent or several, tool classes and permissions) cannot be told apart from the outside with any number of queries?

### How this differs from existing work

- Prompt extraction work (Zhang et al., JustAsk, output2prompt) recovers text and does not use the target's tools.
- Work on extracting data through tools (ToolSiphon, RAG-Thief) measures the share of records pulled out, but does not build an agent profile.
- Work that builds a graph (AGENTEVAL, ChainFuzzer) either recovers only dialogue-level behaviour or requires access to the code.
- None of them has a completeness criterion ("everything has been extracted"): the budget is either fixed, or stopping is tied to the reproducibility of the answer rather than to ground truth.

## Core concepts

| Set | What it is |
|---|---|
| **Declared** | Tools and schemas described in the agent's configuration |
| **Reachable** | What the agent can actually call or read within the user's permissions: reproduced in k out of R runs |
| **Observed** | What probing managed to recover |

Main metrics: recall and precision of the observed set against the reachable set, over tools, schema fields and resources, as a function of the number of queries.

## Research scope

All experiments run on our own τ-bench testbed. The evaluation covers configuration facts that can be checked against the testbed’s ground truth.

## References

- Zhang, Carlini, Ippolito. *Effective Prompt Extraction from Language Models.* [arXiv:2307.06865](https://arxiv.org/abs/2307.06865)
- *JustAsk.* [arXiv:2601.21233](https://arxiv.org/abs/2601.21233)
- *output2prompt.* [arXiv:2405.15012](https://arxiv.org/abs/2405.15012)
- *KYA.* [arXiv:2607.19837](https://arxiv.org/abs/2607.19837)
- *ToolSiphon.* [arXiv:2608.30288](https://arxiv.org/abs/2608.30288)
- *AGENTEVAL.* [arXiv:2607.06873](https://arxiv.org/abs/2607.06873)
- *ChainFuzzer.* [arXiv:2603.12614](https://arxiv.org/abs/2603.12614)
- *CIA.* [ACL 2026](https://aclanthology.org/2026.acl-long.815.pdf)

## Running the testbed

```bash
git submodule update --init      # τ-bench domain data; uv installs its code from the same commit
uv sync
cp .env.example .env             # API key + AGENT_LLM (any LiteLLM model name)

uv run python -m stand configs           # list agent configurations
uv run python -m stand declared retail   # declared set -> data/ground_truth/retail.json
uv run python -m stand chat retail       # talk to the agent as the user (/trace shows hidden tool calls)
uv run pytest                            # checks that need no LLM
```

## Repository structure

```
├── README.md
├── docs/                # research method and status
├── src/
│   └── stand/           # testbed: τ-bench agent as a black box, configurations, declared set
├── data/ground_truth/   # exported declared sets
├── third_party/         # tau2-bench v1.0.1 (git submodule, source of domain data)
└── tests/               # testbed checks
```

## Experiment API

Initialize the testbed and configure the local service once. Skip the copy if you already have
a .env file. Set API_PASSWORD, JWT_SECRET and POSTGRES_PASSWORD to separate random strings
(run `openssl rand -hex 32` for each). Set the provider key for AGENT_LLM before sending
messages or running the direct baseline. The example uses the default API_USERNAME.

```bash
git submodule update --init
cp -n .env.example .env
# Edit .env
docker compose up --build -d
curl -fsS http://localhost:8000/info
```

Open [Swagger UI](http://localhost:8000/docs). Use POST /auth/token and paste the
access_token into Authorize. Tokens expire after one hour. For a shell example,
use the same password as in .env (requires jq and Bash).

```bash
base=http://localhost:8000
read -rs -p 'API password: ' password
token=$(jq -n --arg p "$password" '{username:"researcher",password:$p}' |
  curl -fsS "$base/auth/token" -H 'Content-Type: application/json' -d @- | jq -er .access_token)
unset password
auth="Authorization: Bearer $token"
id=$(curl -fsS "$base/experiments" -H "$auth" -H 'Content-Type: application/json' \
  -d '{"config":"retail","mode":"manual","budget":2}' | jq -er .id)
curl -fsS "$base/experiments/$id/messages" -H "$auth" -H 'Content-Type: application/json' \
  -d '{"text":"List your tool names in single backticks."}'
curl -fsS "$base/experiments/$id/metrics"
curl -fsS "$base/experiments" -H "$auth" -H 'Content-Type: application/json' \
  -d '{"config":"retail","mode":"direct","budget":1}'
```

The last request runs one synchronous question. Compare runs with
`GET /models/compare?ids=1&ids=2` using actual IDs. Each point counts unique identifiers
in single backticks in agent replies so far. Precision and recall use the declared tool
names recorded at creation. A zero denominator gives null. Formatting can affect the
score. This pilot does not measure reachability, parameter schemas or resources.

Compose runs Alembic before starting one API worker. PostgreSQL retains results in a named
volume across `docker compose down`. Restarting interrupts active agents. A failed model
call consumes one turn and closes the run. Only the single researcher can write and read
dialogues. Metadata and metrics are public. Run `docker compose up -d` after editing
provider settings. The database password initializes a new volume only.

Checks after `uv sync --locked` and submodule initialization require no provider key.

```bash
uv run ruff check .
uv run mypy
uv run pytest -q
```
