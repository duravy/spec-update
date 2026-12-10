# Handoff: how to load this

Everything here is markdown. Do not mail or upload any code.

## Confluence (`confluence/`)

1. Create a space or parent page "Spec Amendment Engine". Paste `01` as the home page.
2. Create `02` to `06` and `08` as child pages, in order. Check tables and code blocks after you paste.
3. Create `07` as a child page with restrictions, then attach the redacted real documents.

## Jira (`jira/`)

1. Create the Epic from `00-epic.md`. Add the components `track-a`, `track-b`, `track-c` and `integration`.
2. Create one Story per `## heading` in files `01` to `04`. Copy the fields into the form.
3. Add the "is blocked by" links from `05-dependencies.md`.
4. Link each story to the Confluence pages it names.
5. Fill in the owner names in the Epic and in each track file.

## Before developers start

Answer Q13 (who is the SME, who is the operator), and approve the reference documents (Q8).
