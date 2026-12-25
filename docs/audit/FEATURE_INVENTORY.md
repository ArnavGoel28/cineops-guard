# Feature inventory (before the overhaul)

| Feature | State | Finding |
|---|---|---|
| Compliance check | Works, unsafe edges | Missing wind reads as 0 and passes; unknown stunt types fall back to the most lenient rule |
| Override | Works, unattributed | Client chooses the user id; empty reason accepted by the API |
| Audit log | Works | Deleting a scene erased its history |
| Schedule and scenes | Works | Slow list; status filter ignored |
| Script intake | Works with a Gemini key | Text past 12,000 characters dropped silently; coordinator and medic default to confirmed |
| Storyboards, music, dialogue | Partial | Placeholder output saved as AI output when the model fails |
| VFX concept | Partial | Sends scene text to an unrelated third party, then a drawing labelled "IMAGEN 3" |
| Dailies score | Fake | Always the same sine wave, presented as Lyria |
| Dailies analysis | Partial | Invents transcript, hazards and a score of 94 on failure |
| "Director Take Score: 92 / 100" | Fake | Hardcoded in the page |
| Dashboard Grafana panel | Fake | "100% pushed", latency and timeline are hardcoded text |
| Rehearsal teleprompter | Works | Browser speech synthesis |
| Rehearsal live voice | Broken | Browser sends WebM/Opus; Live API needs 16 kHz PCM. Returned audio is never played |
| Rehearsal summary | Partial | Praise is made up on failure |
| Box office predictor | Misleading | Hand-written formula shown as "ML GBDT" with "SHAP" and constant 87.5% confidence |
| Agent chat | Works with a key | One shared user, write tools with no permission checks, no history |
| Sign-in, roles, permissions | Missing | Roles are stored but never enforced |
| RAG / BigQuery | Stub | DDL text and hash-based mock vectors; no callers |
