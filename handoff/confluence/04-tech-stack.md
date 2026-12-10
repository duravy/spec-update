# Tech stack and trade-offs

Status: v0.1. The engine stack is Python with lxml. Shell is M365 Copilot over an MCP service. LLM is Azure OpenAI in the bank tenant.

## Key reframe: there are two decisions, not one

The engine is the same in all three options. It covers ingest, resolve, apply, verify, impact and finalize.
The options differ only in the **shell** (where the SME types and reviews) and in **where the LLM runs**.
So the decisions separate:

1. **Shell:** coding-agent skill, M365 Copilot agent, or custom app.
2. **Engine:** document libraries and language. These are needed whatever shell we pick.

Build the engine as a service with one entry point, `amend()`. Expose it through MCP or REST. Then the shell can be replaced without touching the engine.

## Decision 1: Shell

| | (a) Skills in Claude Code / Codex CLI | (b) M365 Copilot agent (Copilot Studio) | (c) Custom app (React + agent framework) |
|---|---|---|---|
| Works for non-technical SMEs | ✗ CLI. Even desktop apps assume dev workflows | ✓ Already in Teams/Word/SharePoint | ✓ If UX is well built; new tool to adopt |
| Identity, SharePoint access, tenant boundary | Manual | ✓ Built in (Entra, Graph, SharePoint knowledge) | Must build: Entra SSO, Graph, storage |
| Can call our deterministic engine | ✓ | ✓ Copilot Studio supports MCP tools (requires generative orchestration) [1] | ✓ |
| Control over the interpret prompt/schema | ✓ Full | ~ Orchestrator is Microsoft's. **Mitigation:** the engine owns `interpret`, and Copilot only passes the request text through | ✓ Full |
| Review UX (redline side-by-side, approve per op) | ✗ | ~ Chat cards plus "open in Word". Per-op approval is clunky | ✓ Purpose-built |
| Incremental cost | Low (dev seats) | Low (license exists); Copilot Studio capacity/messages may apply, so **check** | High: build, host, run, security review |
| Time to pilot | Days | Weeks | 1–3 months |
| Audit / governance story for a bank | Weak | Strong (Purview, tenant logs) plus our audit log | Must build |

**Recommendation:** use **(b) as the SME shell** in front of the **engine as an MCP service** hosted in the bank's Azure.

- Copilot handles identity, SharePoint and conversation.
- Our service owns interpret, resolve, apply, verify and finalize, so behavior stays deterministic and auditable.
- The SME reviews the redline in Word. Word is the strongest review UI available, and they already use it.
- Use **(a) for the dev team only**, to build the engine and run regression evals over a library of past change requests.
- Keep **(c) as the fallback** if the Copilot Studio pilot hits a limit. Likely limits are per-op approval UX, message size and orchestration control. Because the engine is behind MCP, moving to (c) means building a UI, not rewriting the engine.

Optional later addition: a **Word add-in** (Office.js task pane) for per-op approve/reject inside Word. The Word JS API exposes `changeTrackingMode` (off / trackAll / trackMineOnly) [2].

### Agent framework (only matters for c, and partly for the engine)

The pipeline is **deterministic code with a single LLM call** (`interpret`), plus an optional clarifying turn.
It is not an open-ended agent loop.

- **Engine:** plain code, using the LLM's structured outputs (JSON schema of the `ChangeSet`). No framework.
- **LangGraph:** earns its place only in (c), for durable human-in-the-loop interrupts (wait for SME approval, resume later).
- **Claude Agent SDK / OpenAI Agents SDK:** better suited to (a)-style autonomous tooling than to this flow.

## Decision 2: Engine libraries

### DOCX (core path)

| Need | Open-source option | Commercial option | Notes |
|---|---|---|---|
| Read/edit OOXML losslessly | `lxml` directly on `word/document.xml` | Aspose.Words | python-docx has no tracked-changes API (none in its API reference [3]). We write `w:ins`/`w:del` ourselves. The spec is stable and the op set is small |
| Accept all revisions (clean output) | Open XML SDK sample (.NET) [4], or port its logic to lxml | Aspose.Words `AcceptAllRevisions()` [5] | Straightforward either way |
| Update fields (REF/TOC after renumbering) | Hard. Needs a layout engine: LibreOffice headless (fidelity varies) or Word automation | Aspose.Words `UpdateFields()` [6] | Aspose: "does not update all field types" and skips page-layout fields. Check REF and TOC on a real spec |
| Compute list numbers (old→new "3.12") | Must implement `w:numPr`/`numbering.xml` evaluation | Aspose.Words (list labels) | Needed for literal-xref derivation (D7) |
| DOCX → PDF export | LibreOffice headless | Aspose.Words | Only if downstream needs PDF (Q7) |

### PDF

| Need | Options | Notes |
|---|---|---|
| Read structure (headings, tables, reading order) to locate targets | **Docling** (MIT) [7] | "Page layout, reading order, table structure". Exports Markdown/HTML/JSON, **not DOCX**, so it is for reading only |
| One-time PDF→DOCX (PDF-M) | **Adobe PDF Services** Export PDF → DOCX [8]; Aspose.PDF; pdf2docx (MIT) [9] | pdf2docx is **"no longer actively maintained"**, so avoid it for production. The SME certifies every conversion whatever tool is used |
| ~~In-place text patch (PDF-P)~~ **Removed (D5 v0.3): DOCX is the master, and PDF is export-only** | **PyMuPDF** `add_redact_annot(text=…)` + `apply_redactions()` [10]; Aspose.PDF replace text [11] | Aspose documents that replaced text can "overlap existing page contents" and that font size may auto-shrink. This is why PDF-P is limited to same-box ReplaceText. Check PyMuPDF licensing (AGPL/commercial) with legal |

### Language

| | Python | .NET |
|---|---|---|
| PDF read (Docling), PyMuPDF | ✓ Native | ✗ |
| OOXML | lxml (manual) | **Open XML SDK** (first-party, typed) |
| Aspose | Aspose.Words for Python | Aspose.Words for .NET (primary) |
| Azure / M365 hosting | Azure Functions / Container Apps | Same, plus M365 Agents SDK samples |
| LLM structured outputs | All SDKs | All SDKs |

Lean **Python**, because Docling and PyMuPDF only exist there and the team is GenAI-oriented. Revisit if field updating forces Aspose and the team prefers .NET.

### LLM hosting — DECIDED (2026-12-05, user)

The model is Azure OpenAI GPT, deployed in the bank's Azure tenant. The engine and its storage are hosted in the same tenant.
DOCX to PDF export is a required capability, because downstream wants both formats. Check PDF export fidelity in the finalize and export stories.

Previous analysis, for the record — this was set by Q4 (data boundary). Options in order of control:

- the model Copilot uses (the least control over interpret);
- a model deployed in the bank's Azure (Azure OpenAI or Microsoft Foundry; check which models are approved);
- an on-prem model.

The engine's `interpret` only depends on "LLM with JSON-schema structured output", so the choice can be swapped.

## Sources (opened and checked 2026-12-05)

1. https://learn.microsoft.com/en-us/microsoft-copilot-studio/agent-extend-action-mcp
2. https://learn.microsoft.com/en-us/javascript/api/word/word.changetrackingmode
3. https://python-docx.readthedocs.io/en/latest/
4. https://learn.microsoft.com/en-us/office/open-xml/word/how-to-accept-all-revisions-in-a-word-processing-document
5. https://reference.aspose.com/words/net/aspose.words/document/acceptallrevisions/
6. https://reference.aspose.com/words/net/aspose.words/document/updatefields/
7. https://github.com/docling-project/docling
8. https://developer.adobe.com/document-services/docs/overview/pdf-services-api/howtos/export-pdf/
9. https://github.com/ArtifexSoftware/pdf2docx
10. https://pymupdf.readthedocs.io/en/latest/page.html
11. https://docs.aspose.com/pdf/net/replace-text-in-pdf/

## Chosen engine stack (v0.3)

| Need | Choice | Why |
|---|---|---|
| DOCX read and write | Python with `lxml` directly on `word/document.xml` | Only this keeps every untouched part byte-identical (invariant I1). Aspose rewrites all parts and cannot meet I1. |
| Accept-all and reject-all | Own code, file to file | Small and testable. |
| Field and list-number update | Own code for REF, SEQ and TOC entries | A full field refresh would change fields outside the edit, which breaks locality. |
| DOCX to PDF | LibreOffice headless | One external process. TOC page numbers come from its layout and may differ from Word's. Mark the TOC dirty so Word refreshes it. |
| PDF reading | `pypdf` (BSD) | PyMuPDF is AGPL. Using it in the bank's pipeline needs a legal decision. |
| Legacy PDF to DOCX | Word PDF Reflow on the SME desktop, then an automated clean-up, then SME certification | Best structure. The `pdf2docx` path stays disabled until the AGPL decision. |
| LLM | Azure OpenAI GPT in the bank tenant, strict JSON-schema output | Data boundary (Q4). |
