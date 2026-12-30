# Technical debt, ranked (before the overhaul)

## Critical
1. **No authentication or authorization.** Any visitor can approve a blocked stunt as anyone.
2. **Invented safety facts.** `POST /scenes/batch` sets coordinator and medic to confirmed.
3. **Missing data passes.** No wind forecast counts as 0 km/h.
4. **Wrong-scene checks.** Scene lookup falls back to fuzzy text search across every production, and
   "run all" checks by scene number, which is not unique between productions.
5. **Fabricated AI output** in dailies, rehearsal, storyboards and audio.
6. **Production data is lost on restart** (SQLite in `/tmp`).

## High
7. Upload path built from the client's filename; no size or type limit; whole file held in memory.
8. `/api/test-gemini` is public, shows part of the API key, and spends quota.
9. CORS `*` with credentials; `/media` is public.
10. Hard deletes remove audit history; users referenced by checks can be deleted.
11. Unknown or failed stunt-rule lookups use a lenient rule.
12. A failed audit write still returns "approved".
13. Scene content sent to an undisclosed third party (pollinations.ai).

## Medium
14. N+1 query in `GET /scenes`; no foreign-key indexes; SQLite foreign keys not enforced.
15. No migrations; `ALTER TABLE` with swallowed errors.
16. Jobs lost on restart; task references not kept; raw exception text sent to clients.
17. Untyped `dict` request bodies; upstream 4xx reported as 500.
18. Hardcoded `http://localhost:8080` media URLs; uploads in subfolders cannot be played.
19. Sync wrappers start a thread and event loop per agent tool call.
20. 29 ESLint errors; colours repeated as hex values across every page.

## Low
21. About 400 lines of demo data inside `init_db`.
22. Unused: `date-fns`, `recharts`, `pandas`, `scikit-learn`, `lightgbm`, `psycopg2`, BigQuery packages.
23. The README describes v1; setup ports disagree (8000 and 8001).
