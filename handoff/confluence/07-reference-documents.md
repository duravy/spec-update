# Reference documents (restricted page)

Set page restrictions before you upload anything. Allow only the three developers, the SME, the operator and the product owner. Do not inherit the space's wider access.

Real documents may hold customer or internal data. Redact them first. Record who approved the sharing.

## Naming

- `<docid>_<version>_base.docx` or `.pdf`
- `<CR-id>_request.txt`
- `<CR-id>_expected.docx`, the SME's resulting document, which is the ground truth

## Register

Add one row per file as an attachment to this page.

| File | Document ID and version | Format | Redacted | Sharing approved by | Date | Used by change requests |
|---|---|---|---|---|---|---|
| _(fill in)_ | | | | | | |

## Minimum set before story INT-3

- 1 representative spec, in DOCX and in its legacy PDF form if both exist.
- 3 to 5 real change requests as text.
- For each request, the SME's resulting document.
- 1 legacy PDF-only spec, with the worst case for nested tables and appendices, for the migration story.
