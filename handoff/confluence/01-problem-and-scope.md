# Spec Amendment Engine: problem and scope

Home page. Child pages: Architecture, Decisions and invariants, Tech stack, Agent tools, Test strategy, Reference documents (restricted), Open questions.

## Problem

The bank keeps operations specs as DOCX files, and some only as legacy PDF. A change request arrives as free text. Today an SME edits the document by hand.

We build an engine that applies each change request to the spec. Each change must land at exactly the right place. Every part of the document outside the declared targets must stay unchanged. The SME's job changes from editing the document to approving changes.

## Users

- **SME.** Writes the change request and reviews the redline in Word. Approves each change. Certifies a migrated legacy PDF.
- **Operator.** Owns the interpret prompt and the Azure OpenAI deployment.
- **Developer.** Builds and tests the engine from these pages and the Jira stories.

## In scope

- Apply a change request to a DOCX as tracked changes, so the SME can review it in Word.
- Verify that nothing outside the edit changed (invariants I1 to I3).
- Produce a clean DOCX and a PDF after the SME approves.
- Propose edits to literal cross-references such as "see Section 3.12" after a renumbering. The SME approves them separately.
- Migrate legacy PDF specs to DOCX once, with SME certification.
- Offer all of this as tools for M365 Copilot, Claude Code, Codex CLI and custom agent flows.

## Out of scope

- Editing a PDF in place. DOCX is the master, and PDF is only exported (D5).
- Two change requests on one document at the same time (Q3). They run one at a time.
- Hosting in the Azure tenant, the Copilot Studio front end, and the document store. Each gets its own plan once Q4 and Q9 are answered.

## Success measures

- No wrong edit is applied silently. A change that cannot be placed exactly is blocked with a reason.
- On the reference documents, every change request either passes all invariants or is blocked with a correct reason.
- The same inputs give byte-identical output files (I6).
- The SME opens every tracked and clean file in Word without a repair prompt.
- Apply plus finalize without PDF export takes under 1 second per change request on a typical spec. Check the exact limit against the first baseline measured on real documents.

## How the work is organized

One Jira Epic with about 20 stories in three tracks. Each track belongs to one developer. Tracks meet only at the shared contracts (story PR-0) and at files on disk.
