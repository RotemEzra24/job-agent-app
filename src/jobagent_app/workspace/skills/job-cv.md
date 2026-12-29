---
name: job-cv
description: Write one tailored CV for one job, from the user's real facts only, check it and save the PDF. Use when the user asks for a CV for a job or a company, or a general CV.
argument-hint: "[job id or general]"
---
# One CV for one job

1. `{{TOOL}} profile` and `{{TOOL}} job <id>`, Read both. No ad text: try `{{TOOL}} read-ad <url>`, and if that fails ask
   the user to paste the ad in the app. For a general CV there is no job: aim at the first roles in the preferences.
2. Decide what this employer needs most, and which facts prove it. Those facts go first. Leave out what does not help.
3. Write `work/cv.json`, then run `{{TOOL}} render <id> work/cv.json` (or `render general work/cv.json`).
4. Fix every error. For every CHECK line, make sure the wording means the same as the fact.
5. Read `work/preview.png` and look at it like a recruiter with ten seconds. Then compare every line with its fact once
   more. Fix and render again until it is right.
6. Tell the user it is in the app, which two or three things you put first and why, and which requirement is not covered.
   Remind them to read it before sending.

## cv.json
```json
{"language": "en", "headline": "Brand Designer", "headline_facts": ["acme.rebrand"],
 "profile": [{"text": "Graphic designer with packaging and rebrand work for 3 product lines.", "facts": ["acme.rebrand"]}],
 "skills": [{"group": "Design", "items": [{"text": "Figma", "facts": ["skill.figma"]}]}],
 "sections": [{"title": "Experience", "items": [
   {"heading": "Acme | Graphic Designer", "sub": "Haifa", "dates": "2021 - 2024", "facts": ["acme.rebrand"],
    "bullets": [{"text": "Led the rebrand of 3 product lines, 40 packaging files", "facts": ["acme.rebrand"]}]}]}],
 "languages": ["Hebrew (Native)", "English (Fluent)"]}
```
Name and contact details are added by the tool. Every text cites the facts it came from.

## Style
- Everything in the CV language, including section titles. Use the words of the ad where they are true for the user.
- Profile: two lines, with proof. No "motivated", "passionate", "team player", "results-driven".
- Bullets: start with the action, one or two printed lines, one idea each. Three or four strong numbers in the whole CV.
- Plain sentences: no semicolons, no long dashes, no bold, nothing that sounds written by a machine.
- The headline is what they are, not a level they never held.
- Dates and employers exactly as in the facts. Do not hide a gap and do not explain it in the CV.
- One page, unless the preferences say two. When it is too long, remove the least relevant bullets.
