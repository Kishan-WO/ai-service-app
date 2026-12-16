# AI Service Web App Guide

This guide explains what a signed-in user can do in the web app and how the work from Days 1–22 shows up in the product.

Open the app at **http://localhost:3000**. Sign in, or choose **Create account** to create an account and its organisation. Each organisation sees its own documents and study material.

## Start with the Study Assistant

### Upload and index study material

1. Open **Study materials** from the sidebar, or open **Study** and choose **Upload study material**.
2. Choose a `.pdf`, `.txt`, or `.md` file (up to 20 MB).
3. Optionally enter a course or material title.
4. Click **Upload and index**.
5. Wait for the job status to become **succeeded**. The page then reports how many passages were indexed.
6. Open **Study** and ask a question about that material.

The assistant can search a file after indexing succeeds. If indexing fails, read the error on the upload card and try again after correcting the file or service issue.

> **Important:** the older **Documents** page stores and displays files, but its upload action does not queue indexing. To make a file searchable by Study, upload it through **Study materials**. Re-upload an existing file there if it was only added through Documents.

### Ask a question from study material

1. Open **Study**.
2. Keep **Ask study material** selected.
3. Optionally enter the course name.
4. Type a question that can be answered from the indexed files. For example: “What does the course material say about [topic]?”
5. Choose **Use my question’s language**, **English**, **Hindi**, or **Hinglish**.
6. Click **Ask study assistant**.
7. Read the answer and its **Sources** citations. Use the page numbers to check the source.

If the material does not support an answer, the assistant should say it does not know based on the material. Check that indexing succeeded and that the correct organisation is signed in if it finds no sources.

### Use Study MCP tools

1. Open **MCP Tools** in the sidebar, or choose the **MCP tools** tab on **Study**.
2. Enter a request such as: “Use `search_material` only to find information about [topic]. Do not create a ticket.”
3. Click **Run study tools** and review the result and tool actions.

To request a doubt ticket, describe the ticket clearly. The app displays the exact title and description and pauses. Review them, then choose **Approve ticket** or **Reject**. No ticket is created before approval.

The current demo uses the signed-in account as the approver and keeps tickets in temporary storage. There is no separate teacher role or durable ticket board yet.

## Other pages

| Sidebar page | What it does | Example steps |
|---|---|---|
| **Chat** | General streaming chat with saved conversations. The configured tool source may let Chat search documents. | Type “Explain the difference between a Python list and tuple,” choose a model from the dropdown, and click **Send**. Choose an item in the history to reopen a conversation. |
| **Agent** | Runs a multi-step agent. It shows its steps and pauses for approval before a risky action. | Ask “How do I allow another origin to call my API?” and click **Run**. For a ticket request, inspect the approval card and approve or reject it. |
| **Ask** | Answers from indexed documents and shows citations. This is the general RAG page; **Study** is the Day 22 student-focused experience. | Type a question, choose a model and **Hybrid** or **Meaning only**, then click **Ask**. Check the cited sources below the answer. |
| **Documents** | Stores, lists, previews, and deletes files for the organisation. | Choose a file and click **Upload** to store it, or click **View** on a row to read extracted text. Use **Study materials** when the file must be indexed for study search. |
| **Search** | Finds matching indexed passages without generating an answer. | Enter a phrase or question, choose **Hybrid (meaning + keywords)** or **Meaning only**, choose the result count, and click **Search material**. |
| **Study** | Student-focused answers grounded in study material, with optional course and answer-language controls. | Follow “Ask a question from study material” above. |
| **Study materials** | Uploads and indexes files for the Study Assistant, with background job progress. | Follow “Upload and index study material” above. |
| **MCP Tools** | Day 22 study-specific MCP search and approval-gated doubt-ticket flow. | Use `search_material` for read-only search, or request a ticket and inspect the approval step. |
| **Memories** | Shows facts the assistant has remembered for the signed-in user. | Review each fact; click **Forget** and confirm to remove it. Memory is private to that user. |
| **Summarise** | Summarises selected stored documents in parallel and combines their summaries. | Select one or more documents, choose a model and concurrency limit, then click **Summarise**. Review the overview and per-document results. |
| **Extract** | Converts a student enquiry into structured fields. | Enter a synthetic enquiry such as “I’m interested in an introductory Python course, preferably online,” choose a model, and click **Extract**. Review the fields and call details. |
| **Router** | Chooses an intent-specific response path and reports which model answered. | Enter “Explain the difference between a Python list and tuple in one sentence,” choose a **Small model** and optionally a **Large model**, then click **Route**. |

### Model dropdown choices

Where a page shows a model dropdown, options may include **hosted (Gemini small)**, **hosted_large**, **local (Ollama)**, and **anthropic**. Availability depends on the service configuration: for example, local requires Ollama to be running and a hosted provider requires its API key. If a choice fails, switch to a configured backend or contact the service administrator.

### Search modes

- **Hybrid** combines semantic meaning with keyword matching. It is the default on the retrieval pages.
- **Meaning only** uses vector similarity without the keyword merge.

The optional re-ranker and query transformation are server settings; they do not have separate user controls in this app.

## Day 1–22 feature map

This is a user-interface map, not a claim that every learning day added a page. Several days are foundations or backend work with no direct control in the web app.

| Day | Work from the plan | Where to use it in this app |
|---:|---|---|
| 1 | Python core language and the `docstore` exercise. | Learning/code foundation; no web-app control. |
| 2 | Pythonic features, typing, tooling, tests, and async fetcher. | Learning/code foundation; no web-app control. |
| 3 | FastAPI service, accounts, organisation isolation, documents, errors, and Docker. | **Create account / Sign in** and **Documents**. |
| 4 | LLM fundamentals and terminal experiments. | Concepts used by the model features; no dedicated web page. |
| 5 | Streaming chat and structured extraction. | **Chat** and **Extract**. |
| 6 | Providers, retries, fallback, usage/cost accounting, and robust extraction. | Model dropdowns on **Chat**, **Extract**, **Ask**, and **Router**; reliability and accounting happen behind the scenes. |
| 7 | Versioned prompts and measured prompt improvements. | Used internally by **Chat**, **Extract**, **Ask**, **Router**, and **Study**; no prompt editor in the UI. |
| 8 | Intent router and orchestration. | **Router**. |
| 9 | Embeddings and semantic search over a corpus. | Used by **Search**, **Ask**, **Chat** tools, and **Study** after material is indexed; no embedding control in the UI. |
| 10 | Tenant-isolated vector database search. | **Search** and the retrieval used by **Ask** and **Study**. |
| 11 | File ingestion, parsing, cleaning, chunking, and background jobs. | **Study materials** uploads and their queued/running/succeeded/failed status. |
| 12 | Grounded answers with citations. | **Ask** and **Study**; inspect the source list and page numbers. |
| 13 | Hybrid search, optional reranking, and query transformation. | **Search**, **Ask**, and **Study** retrieval. Select hybrid or meaning-only where offered; other stages are configured by the administrator. |
| 14 | Golden-set evaluation and retrieval/generation metrics. | Developer evaluation scripts and reports; no user-facing page. |
| 15 | Langfuse tracing, latency, and cost observability. | Administrator/engineering observability, not a student page. Langfuse needs configuration. |
| 16 | Tool calling, validation, and recovery. | Tool-enabled **Chat** and the **Agent** experience. |
| 17 | MCP server and client for document search. | Used by configured tool flows. The visible **MCP Tools** page is the Day 22 study MCP experience, not a general MCP settings page. |
| 18 | Agents with limits and human approval. | **Agent**; risky actions pause for a review and approval decision. |
| 19 | User-scoped memory across sessions and contradiction handling. | **Memories** to review or forget facts; memory is also used by chat/study flows when enabled. |
| 20 | Context budgeting for prompt, history, retrieval, memory, and tools. | Runs behind **Chat** and **Ask** under server configuration; no token-budget control is exposed to students. |
| 21 | Production safeguards: caching, health/degradation, and tenant quotas. | Mostly administrator/backend behavior; quotas and health checks are not student controls. |
| 22 | Study Material Assistant for a coaching institute. | **Study materials**, **Study**, and **MCP Tools**. |

## Practical notes

- Sign in to the organisation that owns the material. Search, documents, memories, and study data are scoped to the authenticated account or organisation according to the feature.
- An upload is not ready for questions until its ingestion job succeeds.
- Ask questions about what the uploaded sources contain. A successful model response without a matching source is not evidence that the material was indexed.
- Avoid putting real student contact details into hosted model pages unless your institute has approved that provider and data flow.
- **Documents > Delete** and **Memories > Forget** remove data; read the confirmation prompt before proceeding.
