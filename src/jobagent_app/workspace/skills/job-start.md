---
name: job-start
description: First setup of the Job Agent, or an update of the user's profile, facts or job preferences. Use when there is no profile yet, when the user uploaded a new CV, says "start", "התחל", or wants to change what they are looking for.
---
# Set up the profile

1. Run `{{TOOL}} status`. No source CV: ask the user to upload it in the app and stop.
2. Run `{{TOOL}} cv-text` and Read the result. If it says the file is a scan, Read the file in `my_cv/` directly.
   If a profile already exists, run `{{TOOL}} profile` too, and update it instead of starting over: keep fact ids, keep
   what the user confirmed, corrected or added, and keep their preferences.
3. Break the CV into facts. One fact is one thing they did, know or hold. Copy what the CV says, with its exact numbers,
   dates and names. Do not improve or guess.
4. Ask the user, in one message, only what you cannot know. Usually:
   - which roles they want (suggest 3 to 6 that really fit their background, including some they may not have thought of)
   - where they can work, and whether remote is fine
   - the most years of experience an ad may ask for (suggest a number from their history)
   - CV language: Hebrew or English
   - 3 to 5 short questions that make a CV stronger: results, numbers, tools or projects the CV does not mention
   - anything that must never appear in a CV
   Use the question tool when it is available. Wait for the answers.
5. Write `work/profile.json` and run `{{TOOL}} save-profile work/profile.json`. Fix what it reports.
6. Tell the user to look at the "הפרופיל שלי" tab, correct anything wrong, and then ask you to search for jobs.

## profile.json
```json
{"name": "Full Name", "headline": "Graphic Designer",
 "contact": {"email": "a@b.com", "phone": "+972 ...", "city": "Haifa", "links": [{"label": "Portfolio", "url": "https://..."}]},
 "languages": ["Hebrew (Native)", "English (Fluent)"],
 "facts": [
   {"id": "acme.rebrand", "kind": "job", "group": "Acme, Graphic Designer, Haifa, 2021-2024",
    "text": "Led the rebrand of 3 product lines, with 40 packaging files", "status": "ok"},
   {"id": "skill.figma", "kind": "skill", "group": "Design tools", "text": "Figma", "status": "ok"}],
 "never_claim": ["Photoshop"],
 "preferences": {"roles": ["Graphic Designer", "Brand Designer"], "locations": ["Haifa", "Krayot"], "remote": "ok",
   "max_years": 4, "companies": [], "exclude_companies": [], "exclude_words": ["Senior"], "cv_language": "he",
   "cv_pages": 1, "notes": "prefers small studios"}}
```
- `kind`: job, education, project, skill, military, volunteer, award, certificate, other
- `group` names the job or school with its dates. Facts of the same job share exactly the same group.
- Each skill is its own fact, written the way it should appear in a CV.
- `status`: "ok" for what the CV or the user says. "ask" for anything you are not sure about: it is not used until the
  user confirms it in the app.
- `remote`: "ok", "only" or "no". `cv_pages`: 1, or 2 only for people with long experience.
- Names of facts and groups can be in Hebrew, `id` is always latin.
