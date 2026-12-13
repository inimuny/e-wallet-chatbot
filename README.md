# EWallet Chatbot

Asynchronous, multimodal AI assistant for e-wallet customer support, in-app navigation, transaction inquiry, and telecom plan consultation, built with FastAPI, Qdrant hybrid search, TypeSafe Jev, and React.

## 1. Architecture

```text
                                 [ User ]
                                    │
                  (1. Submits text query with optional image)
                                    │
               ┌────────────────────┴────────────────────┐
      [ Image Attached ]                          [ Text Query ]
               │                                         │
               ▼                                         │
  [ VLM - Ling-3.0-flash-VL ]                            │
  (Structured OCR, UI inspection,                        │
   and query rewrite)                                    │
               │                                         │
               └────────────────────┬────────────────────┘
                                    │
                                    ▼
             [ History Relevance Scorer - TypeSafe Jev ]
        (Scores up to 10 recent turns via Harmonic Bridge;
         injects turns with u_i >= 0.7 as context)
                                    │
                                    ▼
┌─────────────────── [ LLM Stage 1: Tool Router ] ────────────────────┐
│          (Selects and invokes domain tools concurrently)            │
│                                                                     │
│   ├───> search_general_knowledge  (Policies, fee schedules & FAQs)  │
│   ├───> search_telecom_packages   (Telecom plan catalog filter)     │
│   ├───> guide_app_task            (Task guide & screen graph)       │
│   ├───> get_transaction_history   (Personal transaction lookup)     │
│   └───> resolve_intent            (3-step ambiguity resolution)     │
└───────────────────────────────────┼─────────────────────────────────┘
                                    │
               (Typed ToolResultItem blocks + History Context)
                                    │
                                    ▼
┌────────────── [ LLM Stage 2: Final Response Synthesis ] ────────────┐
│        (Synthesizes grounded Markdown responses for every turn)     │
└───────────────────────────────────┬─────────────────────────────────┘
                                    │
        (Server-Sent Events: thinking, status, token, stats)
                                    │
                                    ▼
                     [ User ] (Receives streamed response)
```

## 2. Key Architecture Decisions

- **Two-Stage LLM Orchestration**: Decouples tool routing (Stage 1) from grounded response synthesis (Stage 2) so structured tool-argument extraction and strict Markdown formatting stay independent. Supports concurrent multi-tool invocation and streams reasoning and answer tokens over SSE.
- **Multimodal Query Grounding**: Vision-Language preprocessing (`Ling-3.0-flash-VL`) performs structured OCR and UI inspection on attached images to rewrite queries before retrieval.
- **Hybrid Retrieval & Reranking**: Runs parallel dense (`google/embeddinggemma-300m`, 768-dim) and sparse (`Qdrant/bm25`) embeddings through Qdrant Reciprocal Rank Fusion, expands hits to full Parent-Child context, and filters with TypeSafe Jev reranking ($\text{score} \ge 0.6$).
- **Harmonic Bridge Memory**: Evaluates up to 10 recent turns in parallel with TypeSafe Jev using positional distance and the Harmonic Bridge formula ($u_i = 0.5 \cdot d_i + 0.5 \cdot \text{avg}(2 d_i r_{ij} / (d_i + r_{ij}))$), injecting turns with $u_i \ge 0.7$.

## 3. Agent Tools

1. `search_general_knowledge`: Hybrid dense + sparse RAG search with Parent-Child expansion and Jev reranking for policies, fee schedules, and FAQs.
2. `search_telecom_packages`: Structured catalog filtering by package code, price range, billing cycle (`7`, `30`, `360` days), and daily data allowance.
3. `guide_app_task`: Combines task-guide retrieval with an in-app screen transition graph to produce step-by-step navigation from the user's current screen.
4. `get_transaction_history`: Retrieves personal transaction history records.
5. `resolve_intent`: Runs a bounded 3-step disambiguation flow (Hypotheses, Evidence Evaluation, Decision) for underspecified prompts.

## 4. Tech Stack

- **Backend**: FastAPI, Uvicorn, LangChain, SSE-Starlette, Pydantic
- **Models**: `Ling-3.0-flash` (LLM), `Ling-3.0-flash-VL` (VLM), `embeddinggemma-300m` (Dense), `Qdrant/bm25` (Sparse), `jev-latest` (Reranker & History Scorer)
- **Vector Search**: Qdrant (hybrid dense + sparse RRF)
- **Frontend**: React 19, Vite 8

## 5. Quick Start

**Prerequisites:** Python 3.11+, `uv`, Node.js 20+, `HF_API_KEY`, `TYPESAFE_API_KEY`.

```bash
# 1. Install dependencies
uv sync
cd frontend && npm install && cd ..

# 2. Configure environment
cp .env.example .env   # Add HF_API_KEY and TYPESAFE_API_KEY

# 3. Prepare knowledge directories and add your documents
mkdir -p docs/{knowledge,faq,telecom,navigation}
# knowledge/*.md | faq/qa.xlsx | telecom/goi_cuoc.xlsx | navigation/{cach_dung_app.md,navigation_map.json}

# 4. Initialize vector index (first run)
./.venv/bin/python index_docs.py --convert
./.venv/bin/python index_docs.py --reset

# 5. Run (Linux / macOS)
./chatbot
```

On Windows (`cmd.exe`), use `copy .env.example .env`, `.venv\Scripts\python.exe index_docs.py --convert` / `--reset`, and `run_app.bat`.
