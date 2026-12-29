---
name: job-go
description: Do every task the user requested with buttons in the Job Agent app, such as tailored CVs and fit checks. Use when the user says "go", "קדימה", "תטפל בבקשות", or comes from the app.
---
# Do what is waiting

1. Run `{{TOOL}} queue`. Nothing waiting: say so, and suggest a search if the open list is short.
2. First the `check` tasks. For each: `{{TOOL}} job <id>`, Read `work/job.txt`, judge the fit by the rules in the
   job-search skill, then write `work/checks.json` and run `{{TOOL}} check work/checks.json`:
```json
[{"id": "J1A2B3", "score": 64, "verdict": "stretch", "summary": "...", "reasons": ["..."], "gaps": ["..."]}]
```
3. Then the `cv` tasks, one at a time, by the job-cv skill. Finish each one completely before the next.
4. Report in a few lines: what is ready, and what they should read closely before sending.
