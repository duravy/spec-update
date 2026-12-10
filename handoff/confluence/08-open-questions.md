# Open questions

| ID | Question | Owner | Blocks | State |
|---|---|---|---|---|
| Q3 | Can two change requests target the same base at the same time? Current answer: run one at a time per document (I5). | Product owner | nothing now | open |
| Q4a | Does compliance accept the Copilot Studio orchestration model, which sees the chat but not the document? | Compliance | Copilot Studio rollout | open |
| Q8 | Representative redacted specs, 3 to 5 real change requests and the SME's resulting documents. | Product owner, SME | INT-3 | open |
| Q9 | Where does URL storage live: SharePoint through Graph, or Azure Blob? | Architect | Copilot Studio use | open |
| Q10 | Does Copilot Studio accept a tool result that carries a file reference, and can the SME open it? | Architect | Copilot Studio use | open, test in a pilot |
| Q12 | Is PyMuPDF (AGPL) allowed in the delivery pipeline? | Legal | the `pdf2docx` path in story C5 | open |
| Q13 | Who is the SME who opens the tracked files in Word, and who is the operator? | Product owner | stories marked with a human gate | open |

Answered and closed: Q1 (both DOCX and PDF exist), Q2 (downstream needs clean documents), Q4 (Azure OpenAI GPT in the bank tenant), Q5 (both field and literal cross-references exist), Q6 (the original DOCX is hard to find), Q7 (downstream needs DOCX and PDF).
