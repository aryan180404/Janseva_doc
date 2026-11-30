# JanSeva AI

Student-project prototype. Run and test instructions: README.md. Contract: docs/API.md (newest amendments
win). Owner decisions: docs/BRIEF.md.

## Save tokens: use the graph first
`graphify-out/graph.json` indexes the code. Before reading many files run `python -m graphify explain "<symbol
or file>"` or `python -m graphify query "<terms>" --budget 800`. After code changes run
`python -m graphify update .`.

## Rules
- Never print or commit api/.env.
- No real Supabase, WATI or Groq writes or messages, and no model downloads, without the owner's OK.
- Backend tests: `api\.venv\Scripts\python.exe -m pytest -q` from api/. Web: `npm --prefix web run typecheck`.
