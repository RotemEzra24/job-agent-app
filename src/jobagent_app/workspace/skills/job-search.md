---
name: job-search
description: Search the web for new open jobs that fit the user, read the ads, check the fit honestly and save them in the app. Use when the user asks to find, search or scan jobs ("חפש משרות", "יש משרות חדשות?").
---
# Find jobs

1. Run `{{TOOL}} profile` and `{{TOOL}} known`, and Read both results.
2. Search with WebSearch. Aim for 10 to 20 good new jobs, not a long weak list. Vary the searches:
   - each role, with synonyms, in the language of the local market and in English, with each area
   - local job boards and the field's own boards
   - career pages of employers in this field and area, and the companies in `preferences.companies`
   - for fresh ads add the current month and year
   Never put the user's personal details in a search.
3. When a company fits, run `{{TOOL}} board <careers page url> --words "word1,word2"`. It lists all its open jobs when the
   page runs on Greenhouse, Lever, Ashby, Workable, SmartRecruiters or Comeet. Read `work/board.txt`.
4. Drop what `known` already has, and what the preferences rule out: title, area, years, excluded words or companies.
5. Run `{{TOOL}} read-ad <url> <url> ...` with up to 6 links at a time and Read `work/ads.txt`. Judge a job only by the
   text of its own ad. A search result snippet is not enough. Drop closed jobs, lists of many jobs, and ads that ask the
   candidate for money.
   When read-ad fails but WebFetch shows the ad, copy its full text, word for word, into an `ad` field of that job.
   When an ad cannot be read at all but the job is clearly real and relevant, save it without score and verdict. The user can
   paste the ad in the app.
6. Write `work/new_jobs.json` and run `{{TOOL}} add-jobs work/new_jobs.json`:
```json
[{"company": "Acme", "title": "Brand Designer", "location": "Haifa", "url": "https://...", "posted": "2026-01-31",
  "score": 78, "verdict": "good", "summary": "One line: what the job is",
  "reasons": ["3 years in packaging, they ask for 2"], "gaps": ["After Effects, listed as an advantage"]}]
```
7. Tell the user in 3 to 5 lines: how many new jobs, the best two or three and why, and what to do next in the app.
   If you found little, say so and suggest one change to the preferences that would open more jobs.

## Judging the fit
Go over every requirement in the ad and look for a fact that proves it.
- `good`: every must-have is covered. Score 70 to 100.
- `stretch`: a must-have is partly covered, or one can honestly be explained. Score 40 to 69.
- `gap`: a must-have is clearly missing, such as a licence, a degree, or far more years. Score below 40.
Write `summary`, `reasons` and `gaps` in the user's language, short and concrete. Unknown posting date: leave it empty.
