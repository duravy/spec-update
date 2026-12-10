# Agent tools

Status: DRAFT v0.1. Reference page. Companion to the Architecture and Decisions pages.

## Goal

Four kinds of host must run the same amendment engine through the same tools:

- Microsoft 365 Copilot (Copilot Studio agent)
- Claude Code
- Codex CLI
- a custom agent flow that we write

The tools expose the engine. They add no behavior. Every rule in the Architecture page (D1 to D8, I1 to I8) still holds, whichever host calls them.

## Decisions

- **T1: one tool per pipeline stage, plus one for the whole run.** A stage tool is a thin wrapper over the stage function in `contracts/stages.py`. *Why:* the track that owns a stage owns its tool, so no track edits another track's files.
- **T2: one tool registry, three transports.** The registry holds each tool's name, input model and output model. The CLI, the MCP stdio server and the MCP HTTP server are generated from it. *Why:* a host sees the same tools however it connects.
- **T3: documents travel by reference.** A tool never takes document bytes as an argument. It takes a `DocRef`. *Why:* a remote Copilot Studio agent cannot read local paths, and a local agent should not paste a 10-page DOCX into its context.
- **T4: a host model may write the ChangeSet.** `amend_interpret` calls our Azure OpenAI deployment. A host that has its own strong model (Claude Code, Codex CLI) may skip it, write a ChangeSet, and pass it to `amend_resolve`. Both paths use the same schema and the same resolve gate. *Why:* D1 says the model's only output is data. It does not matter which model wrote that data.
- **T5: Copilot Studio gets tools only.** Copilot Studio supports MCP tools and, today, nothing else from MCP ([Microsoft docs](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agent-extend-action-mcp)). It accepts only the Streamable HTTP transport ([connect guide](https://learn.microsoft.com/microsoft-copilot-studio/mcp-add-existing-server-to-agent)). So we expose no MCP resources or prompts, and the HTTP server uses Streamable HTTP, not SSE.
- **T6: a human confirms, never the agent.** Fuzzy matches (D4) and derived cross-reference ops (D7) need an SME. The tools accept confirmations only as an input from the host. The agent instructions (see below) forbid the model from creating one.

## Data shapes

All inputs and outputs are JSON. The JSON Schemas are exported from the pydantic models in `src/specamend/contracts/` to `schemas/tools/<tool>.input.json` and `schemas/tools/<tool>.output.json`.

```text
DocRef     = { kind: "path" | "url", value: string }      # "path" works on stdio and CLI only
             version: VersionId                           # sha256 of the DOCX bytes; set on every returned DocRef
ToolResult = { ok: true,  data: <tool output> }
           | { ok: false, blocked: Blocked }              # Blocked is defined in story PR-0, file result.py
```

- `kind: "url"` is a SharePoint or Azure Blob URL. The server fetches it with its own identity. Where the store lives is still open (Open questions page, Q9), so v0.1 supports `path` fully and `url` as a stub that returns `Blocked(Malformed, "url store not configured")`.
- A `Blocked` result is a normal result, not a protocol error (D8). A tool returns an MCP `isError` or a non-zero CLI exit code only when the engine itself crashes.
- Output files are written to the `out` folder the caller names, and returned as `DocRef` values.

## Tools

| Tool | Input | Output | Stage function | Owner |
|---|---|---|---|---|
| `amend_outline` | `doc: DocRef` | `DocOutline` | `outline` | Track A |
| `amend_interpret` | `doc: DocRef`, `request: string`, `request_id: string` | `ChangeSet` | `interpret` | Track A |
| `amend_resolve` | `doc: DocRef`, `changeset: ChangeSet`, `confirmations: {OpId: SmeId}` | `ResolvedChangeSet` | `resolve_all` | Track A |
| `amend_apply` | `doc: DocRef`, `resolved: ResolvedChangeSet`, `author: string`, `out: string` | `tracked: DocRef` | `apply` | Track B |
| `amend_verify` | `base: DocRef`, `tracked: DocRef` | `VerifyReport` | `verify` | Track C |
| `amend_derive_xrefs` | `base: DocRef`, `tracked: DocRef`, `request_id: string` | `ChangeSet` of literal cross-reference edits | `derive_xref_ops` | Track C |
| `amend_finalize` | `tracked: DocRef`, `out: string` | `CleanOutput` (clean DOCX and PDF as `DocRef`) | `finalize`, `to_pdf` | Track C |
| `amend_run` | `doc: DocRef`, `changeset: ChangeSet`, `confirmations`, `author`, `out` | `Amended` | `amend` | INT-1 |
| `amend_migrate_pdf` | `pdf: DocRef`, `out: string` | `docx: DocRef` for SME certification | `pdf_to_docx` | Track C |

Rules for every tool:

- A tool is idempotent. The same inputs give byte-identical output files (I6).
- A tool never edits a file it was given. It writes new files in `out`.
- `amend_run` takes a ChangeSet, not a request. A host that wants the engine's LLM calls `amend_interpret` first. This keeps `amend_run` free of network calls and testable offline.
- The tool descriptions that a host shows to its model are the first sentence of each row's purpose plus its `Blocked` reason codes. They are stored in the registry, not written separately for each host.

## Transports

| Transport | Command | Used by |
|---|---|---|
| CLI | `specamend <tool> --json < input.json` | custom flows, scripts, Codex CLI and Claude Code through the shell |
| MCP over stdio | `specamend mcp` | Claude Code, Codex CLI, custom flows on the same machine |
| MCP over Streamable HTTP | `specamend mcp --http --port 8080` | Copilot Studio, any remote host |

The CLI subcommand name is the tool name without the `amend_` prefix. The HTTP server runs in the bank's Azure tenant (Q4) and authenticates callers with Entra. Authentication setup is outside this spec.

## Wiring each host

These are the minimum steps. The host's own documentation wins when it differs.

**Claude Code**

```text
claude mcp add specamend -- specamend mcp
```

To share the setup with the team, commit a `.mcp.json` that holds the same server entry.

**Codex CLI.** Add a server entry to `~/.codex/config.toml`:

```toml
[mcp_servers.specamend]
command = "specamend"
args = ["mcp"]
```

**Microsoft 365 Copilot.** In Copilot Studio, add an MCP server by URL and point it at the HTTP endpoint. Turn on generative orchestration. Each tool in the table appears in the agent automatically. Open compliance question: the Copilot Studio orchestration model sees the chat but not the document (architecture Q4).

**Custom flow.** Import `specamend.tools.registry` and call a tool as a Python function, or call the CLI. Both return `ToolResult`.

## Agent instructions

Paste this text into `AGENTS.md` (Codex CLI), `CLAUDE.md` (Claude Code), or the agent instructions field (Copilot Studio). The text is the same for every host.

```markdown
You amend banking spec documents with the `amend_*` tools. Follow this order.

1. Call `amend_outline`, then write or request a ChangeSet. Use `amend_interpret` when you have no model of your own for this.
2. Call `amend_resolve`. If it returns `Blocked`, show the reasons to the user. Do not guess a fix.
3. If a reason is `Unconfirmed`, show the candidate text to the user and ask them to confirm. Never create a confirmation yourself.
4. Call `amend_apply`, then `amend_verify`. If verify returns `Blocked`, stop and report it.
5. Call `amend_derive_xrefs`. Show the derived edits to the user. Apply them only after the user approves them.
6. Call `amend_finalize` only after the user has reviewed the tracked file in Word.

Never edit a document any other way. Never change a ChangeSet after the user approves it.
```

## Landing

The tools land without a new track.

- **PR-0 (lead)** adds `src/specamend/tools/registry.py`, the schema export to `schemas/tools/`, and `specamend mcp`. The registry loads each tool by module name, the way `cli.py` loads subcommands.
- **Each track** adds one file per tool it owns, in `src/specamend/tools/<stage>.py`, in the same PR as the stage. The file has about 15 lines: the tool name, the input model, the output model and a call to the stage function.
- **INT-1** adds `amend_run` and the conformance test.

### Conformance test

`tests/e2e/test_tools.py` runs each reference change request through each transport and compares outputs:

- The CLI, MCP stdio and MCP HTTP give byte-identical output files.
- `amend_run` gives the same files as `specamend amend`.
- Every tool's output validates against its exported schema.
- A change request that deletes a bookmarked target without fixing its reference returns `ok: false` with reason `DanglingRef` through every transport.

## Open questions

- Q9: where does `url` storage live (SharePoint through Graph, or Azure Blob)? Blocks Copilot Studio use, not the other three hosts.
- Q10: does Copilot Studio accept a tool result that carries a file reference, and can the SME open it? Test in a pilot before INT-3.
- Q11: does the compliance team accept the Copilot Studio orchestration model (same as Q4)?
