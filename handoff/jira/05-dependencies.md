# Story dependencies

Create these as "is blocked by" links in Jira.

| Story | Blocked by |
|---|---|
| PR-0 | none |
| F1 (B) | PR-0 |
| F2 (A) | PR-0, F1 |
| F3 (C) | PR-0 |
| A1 | F2 |
| A2, A3 | A1 |
| A4 | F2 |
| A5 | A4 |
| A6 | A5, A1 |
| B1 | F2 |
| B2, B3 | B1 |
| B4 | B2, B3 |
| C1 | F2, F3 |
| C2 | F2 |
| C3 | F2, F3 |
| C4 | C3 |
| C5 | F3 |
| INT-1 | A1, B3, C1, C2, C3, C4 |
| INT-2 | INT-1 |
| INT-3 | INT-1, reference documents (Q8) |

Week 1: PR-0, then F1, F2 and F3. After that the three tracks run in parallel. B2 and B3 can be open at the same time. A2, A3 and A4 can run at the same time.
