# Battery SOH Chat

Battery SOH Chat is a local battery question-answering and State of Health
(SOH) prediction demo. It combines:

- a Chinese chat frontend with conversation history, CSV upload, prediction
  metrics, generated plots, and literature reference rendering;
- a FastAPI backend that serves both the API and the static frontend;
- a two-stage battery agent flow where an LLM router chooses local tools and an
  answer agent summarizes the tool results;
- a local RAG pipeline over battery PDF papers; and
- an SOH curve fitting module for point predictions and prediction plots.

The project was built for a battery AI interview task. It demonstrates real
frontend/backend integration, literature-grounded question answering, tool
calling, CSV prediction uploads, generated image serving, and MySQL persistence.

## Features

- Ask battery-domain questions and retrieve supporting excerpts from the local
  PDF paper collection.
- Predict SOH for requested cycle indices through the routed `model_predict`
  tool.
- Generate one or more labelled SOH curve plots through the routed `model_plot`
  tool.
- Upload a CSV file and receive a fitted SOH curve plus 500-cycle and
  1000-cycle predictions.
- Persist conversations and detailed agent step logs in MySQL.
- Rehydrate conversation lists in the browser and merge them with server-side
  conversation history.
- Render assistant Markdown, structured prediction blocks, multiple images, and
  traceable RAG references in the frontend.

## UI Preview

CSV upload runs the SOH fitting path and returns structured prediction values
with a generated curve:

![CSV upload prediction result](screenshots/upload_csv.png)

One chat turn can request multiple generated SOH curve images:

![Multiple SOH prediction images in one assistant turn](screenshots/multi-image_display.png)

RAG answers surface the paper title, page locator, and retrieved excerpt in the
frontend reference panel:

![Rendered literature references](screenshots/reference_display.png)

## How It Works

```mermaid
flowchart LR
    Browser["Static chat frontend<br/>front_end/"] --> API["FastAPI app<br/>back_end/app.py"]
    API --> Store["MySQL<br/>conversations + agent_log"]
    API --> Upload["CSV upload fit<br/>SOHModel"]
    API --> Agent["BatteryAgentSystem"]
    Agent --> Router["RouterAgent<br/>tool selection"]
    Router --> RAG["rag_search<br/>Chroma + paper PDFs"]
    Router --> Predict["model_predict<br/>sample SOH model"]
    Router --> Plot["model_plot<br/>generated images"]
    RAG --> Answer["AnswerAgent"]
    Predict --> Answer
    Plot --> Answer
    Answer --> API
    Upload --> API
    Plot --> Images["images/ served at /images"]
    Upload --> Images
    API --> Browser
```

There are two prediction paths:

1. Chat requests go through `BatteryAgentSystem`. `RouterAgent` reads the user
   conversation and asks the LLM to choose zero or more functions from
   `rag_search`, `model_predict`, and `model_plot`. `AnswerAgent` receives the
   tool results and writes the final Chinese answer.
2. CSV uploads call `SOHModel` directly from the backend upload endpoint. The
   backend fits the uploaded data, predicts SOH at cycles 500 and 1000, creates a
   labelled plot, and stores the upload as a conversation step.

## Tech Stack

| Layer | Implementation |
| --- | --- |
| Frontend | Static HTML, CSS, and browser JavaScript |
| Backend | Python 3.12+, FastAPI, Uvicorn |
| LLM | OpenAI Responses API via the `openai` Python package |
| Agent prompts | Local router and answer `SKILL.md` files |
| RAG | LangChain document utilities, Chroma, Hugging Face embeddings, PyMuPDF |
| SOH model | NumPy, scikit-learn linear regression parameter search, Matplotlib |
| Persistence | MySQL through PyMySQL |

## Repository Layout

```text
.
|-- agents/
|   |-- battery_agent_system.py  # Conversation-scoped orchestration
|   |-- battery_llm.py           # OpenAI client wrapper
|   |-- router_agent.py          # Function router
|   |-- answer_agent.py          # Tool-result answer writer
|   `-- skills/                  # Router and answer prompt instructions
|-- back_end/
|   |-- app.py                   # FastAPI app, API routes, static frontend mount
|   `-- schema.sql               # MySQL database and table creation
|-- data/
|   `-- SOH.csv                  # Sample SOH dataset used by chat prediction tools
|-- front_end/
|   |-- index.html
|   |-- app.js
|   `-- styles.css
|-- papers/                      # Local PDF corpus for RAG indexing
|-- screenshots/                 # Frontend images embedded in this README
|-- images/                      # Runtime and sample SOH plots served by backend
|-- SOH_model.py                 # Curve fitting, point prediction, plot generation
|-- vector_db.py                 # PDF cleaning, chunking, indexing, RAG retrieval
|-- rag_test.py                  # Small retrieval smoke script
|-- get_key.py                   # Reads the local OpenAI key file
`-- pyproject.toml
```

The generated Chroma store lives under `vector_db/papers/`. That directory is
ignored by Git, so a fresh checkout needs to build or restore the vector store
before RAG questions can retrieve paper chunks.

## Requirements

- Python 3.12 or newer.
- `uv` for dependency installation and command execution.
- A running MySQL server and a database user that can access the `battery`
  database.
- An OpenAI API key stored locally for the router and answer agents.
- Enough disk space and network access on first RAG setup for the embedding
  model configured by `EMBEDDING_MODEL_NAME`.

## Quick Start

Run the commands below from the repository root.

### 1. Install dependencies

```bash
uv sync
```

### 2. Create the MySQL schema

The schema file creates the default `battery` database and the two application
tables:

```bash
mysql -u root -p < back_end/schema.sql
```

Use a different MySQL user if your local server is configured differently. The
FastAPI startup hook also checks that the tables exist, but the target database
must be available before the backend can connect to it.

### 3. Configure the OpenAI key

`get_key.py` reads the first line of `openai_key.key` from the repository root:

```bash
printf '%s\n' 'your-openai-api-key' > openai_key.key
```

`openai_key.key` is ignored by Git. The default LLM model name is configured in
`agents/battery_llm.py`.

### 4. Configure database connection variables

```bash
export BATTERY_DB_HOST='localhost'
export BATTERY_DB_PORT='3306'
export BATTERY_DB_USER='admin'
export BATTERY_DB_NAME='battery'
export BATTERY_DB_PASSWORD='your MySQL password'
```

Only `BATTERY_DB_PASSWORD` is required by the current startup path when the
other values match their defaults. `MYSQL_PASSWORD` is accepted as a fallback
password variable by the backend.

### 5. Build the paper vector store

```bash
uv run python vector_db.py
```

This command reads the PDFs in `papers/`, removes common PDF extraction noise,
splits cleaned text into chunks, embeds them, resets the local `papers` Chroma
collection, and writes the persisted store to `vector_db/papers/`.

Re-run it after adding, removing, or replacing PDFs in `papers/`.

### 6. Start the integrated app

```bash
uv run uvicorn back_end.app:app --reload
```

Open the Uvicorn URL in a browser, usually `http://127.0.0.1:8000`. The backend
mounts `front_end/` at `/`, so no separate frontend build or dev server is
needed.

## Configuration

| Setting | Default | Purpose |
| --- | --- | --- |
| `BATTERY_DB_HOST` | `localhost` | MySQL host |
| `BATTERY_DB_PORT` | `3306` | MySQL port |
| `BATTERY_DB_USER` | `admin` | MySQL username |
| `BATTERY_DB_NAME` | `battery` | MySQL database |
| `BATTERY_DB_PASSWORD` | none | Preferred MySQL password variable |
| `MYSQL_PASSWORD` | none | Backend fallback password variable |
| `EMBEDDING_MODEL_NAME` | `sentence-transformers/all-MiniLM-L6-v2` | Hugging Face embedding model used by RAG |

The backend enables permissive CORS for the local demo and serves generated plot
files from `/images`.

## Usage

### Ask literature-grounded battery questions

Example prompts:

```text
What factors affect lithium metal battery SEI stability?
```

```text
Please analyze electrolyte design strategies for a 600 Wh/kg liquid electrolyte lithium metal battery.
```

The router prompt requires RAG search queries to be translated into English even
when the frontend user asks in Chinese. Retrieved chunks are returned with paper
metadata, and the frontend displays reference excerpts with page locators.

### Request SOH tool calls in chat

Example prompts:

```text
Predict the SOH at 300, 500, and 1000 cycles.
```

```text
Plot the SOH prediction curves for 0-50 and 50-100 cycles.
```

Chat-routed SOH tools use `data/SOH.csv` and fit the default model from the
first 100 rows. Generated chat plots are written to `images/` with the
conversation id and requested cycle range in the file name.

### Upload a CSV for SOH prediction

Use the CSV button in the composer or call the upload API. The accepted upload:

- must use the `.csv` extension;
- must not be empty;
- must be no larger than 8 MB; and
- must contain a header row followed by at least two numeric columns.

The model reads the first two numeric columns as cycle index and SOH. The sample
shape is:

```csv
Cycle index,SOH
1,0.9918
2,0.99442
3,0.99555
```

Uploaded CSV prediction fits all rows present in the upload, returns 500-cycle
and 1000-cycle prediction values, and plots through at least cycle 1000. The
curve fitting logic is a prototype extrapolation model; inspect unusual values
and fit quality before treating long-horizon predictions as physically valid.

## SOH Model Notes

`SOHModel` smooths observed SOH with a rolling median window of five points, then
searches nonlinear shape parameters and fits the linear coefficients with
positive linear regression. Its prediction form combines:

- a saturation term for the early-cycle rise; and
- a power degradation term for later decline.

For the interview coding exercise, the standalone model script can regenerate
the root-level plots from the sample CSV:

```bash
uv run python SOH_model.py
```

It produces:

- `soh_first_100_cycles.png`;
- `soh_first_100_model_comparison.png`; and
- `soh_prediction.png`.

## RAG Notes

`vector_db.py` is both the index builder and retrieval module.

- PDF text is extracted with PyMuPDF.
- Repeated lines, likely footers, captions, DOI or URL fragments, and reference
  sections are cleaned before indexing.
- Text is grouped into section-aware chunks with source, page range, topic, and
  retrieval-noise metadata.
- Retrieval loads a persisted Chroma collection, asks for embedding candidates,
  reranks for more coherent body text, and returns the top paper chunks.
- `back_end/app.py` converts retrieved chunks into frontend references with
  stable ids, filenames, locators, and excerpts.

After building the store, retrieval can be smoke-tested with:

```bash
uv run python rag_test.py
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Check MySQL connectivity |
| `GET` | `/api/conversations` | List saved conversation summaries |
| `POST` | `/api/conversations` | Create an empty conversation |
| `GET` | `/api/conversations/{conversation_id}` | Load a conversation and frontend-ready messages |
| `DELETE` | `/api/conversations/{conversation_id}` | Delete a conversation and its agent logs |
| `POST` | `/api/chat` | Run one LLM-routed text turn |
| `POST` | `/api/upload` | Fit an uploaded CSV and append a prediction turn |

Create a conversation:

```bash
curl -X POST http://127.0.0.1:8000/api/conversations
```

Send a chat turn:

```bash
curl -X POST http://127.0.0.1:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "conversation_id": "conv_replace_me",
    "content": "Explain battery SOH estimation using the local papers."
  }'
```

Upload the sample CSV:

```bash
curl -X POST http://127.0.0.1:8000/api/upload \
  -F 'conversation_id=conv_replace_me' \
  -F 'file=@data/SOH.csv'
```

Assistant messages can contain plain answer text plus any combination of:

- `prediction` metrics from point SOH tools;
- `images` for generated SOH plots; and
- `references` for RAG paper excerpts.

## Persistence and Runtime Files

MySQL stores two tables:

| Table | Contents |
| --- | --- |
| `conversations` | Conversation id, serialized messages, model answers, image paths, step logs, timestamps |
| `agent_log` | One detailed step record per conversation turn, including router input/output, function results, and answer output |

The frontend also uses browser local storage to keep an active conversation id
and local conversation copies. If the API is unavailable, the UI can still show
a local session state, but LLM calls, uploads, remote persistence, and RAG
retrieval require the backend.

Generated prediction images are written under `images/` and exposed by the
backend under `/images`.

## Troubleshooting

### Backend cannot start or `/api/health` returns 503

- Confirm MySQL is running.
- Confirm the `battery` database exists or run `back_end/schema.sql`.
- Check `BATTERY_DB_HOST`, `BATTERY_DB_PORT`, `BATTERY_DB_USER`,
  `BATTERY_DB_NAME`, and the password variable.

### Chat turn fails before an answer appears

- Confirm `openai_key.key` exists in the repository root and contains a usable
  first-line API key.
- Confirm the model configured in `agents/battery_llm.py` is available to that
  key.
- Check backend logs for router JSON parsing or tool execution errors.

### RAG questions return poor or missing references

- Build the Chroma store with `uv run python vector_db.py`.
- Rebuild the store after changing the PDFs in `papers/`.
- Confirm the configured embedding model can be loaded locally.

### Uploaded CSV fails

- Check that the file is a non-empty `.csv` under 8 MB.
- Keep a header row and at least two numeric columns.
- Put cycle index in the first numeric column and SOH in the second.

## Current Scope

- This is a local demo backend with MySQL persistence, not a hardened
  multi-tenant deployment.
- There is no automated test suite in the repository yet; use the health route,
  RAG smoke script, standalone SOH model script, and frontend flows as manual
  checks.
- Long-horizon SOH extrapolation is model-dependent and should be validated
  against battery-domain constraints before production use.
