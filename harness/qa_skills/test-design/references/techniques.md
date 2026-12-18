# Test design techniques

| Technique | Derive cases | Evidence / oracle |
|---|---|---|
| Equivalence partitioning | Partition accepted/rejected inputs, choose one representative per distinct outcome | exact accepted/rejected state plus relevant message, not message alone |
| Boundary value | For inclusive n..m test n-1,n,n+1,m-1,m,m+1; for time establish inclusive/exclusive rule and controllable clock | actual input/time and resulting state |
| Decision table | Enumerate feasible combinations of conditions, expected action per row; merge only identical effects | each selected condition and specific resulting state |
| State transitions | Enumerate initial states, event, guard, next state; include disallowed transitions and repeat events | before/after state, valid/invalid transition |
| Error guessing | Use applicable historical bugs; change one factor at a time | symptom evidence and rule reference |
| Concurrency/idempotency | Repeat same request, rapid taps, parallel sessions if fixture supports them | independent count/request ID and resulting state |
| Data integrity | Save/edit/delete/reopen with synthetic records; check related views | actual persisted value and related entity state |
| Security/privacy | Only authorized QA accounts/fixtures, wrong role or access boundary | denied action and no disclosure/state mutation |
| Performance | Define workload, device, time threshold and repetitions | measured duration/distribution, not subjective speed |

## Worked boundary example
Current rule: password length 8–16 characters inclusive. Candidate input lengths: 7, 8, 9, 15, 16, 17, empty. If the current gateway cannot type a required character or length, preserve that test as a gap. Do not silently truncate input. A case with two invalid partitions and identical action may be parameterized outside this runner; do not pretend parameters are supported in its present JSON schema.

## Worked decision table
Rule supplied: non-premium users can be shown an ad only after consent permits it and an ad is ready. Consider premium/standard × allowed/denied × ready/not-ready. Use a mock or test-ad fixture. Validate display and request/reward state independently; lack of ad on one run does not prove suppression rule.

## State example
Draft -> saving -> saved, or saving -> error -> retry -> saved. Inspect cancellation while saving and repeat save. Verify number of records with fixture if testing duplication. Relaunch and inspect state to distinguish a transient screen from persistence.

## Risk weighting and trace
Use impact × likelihood qualitatively; do not generate fake probabilities. Document exclusions and risk IDs. Count distinct applicable risk items covered, not just number of categories or generated cases.

## Sources
- ISTQB CTFL v4.0.1, sections 4.2.1–4.2.4, 4.4, 5.1–5.2: https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf
- Android testing fundamentals: https://developer.android.com/training/testing/fundamentals
- OWASP mobile testing (authorized scope only): https://mas.owasp.org/MASTG/0x04b-Mobile-App-Security-Testing/
- Original mobile adaptation of standard test-design methods. Do not claim formal ISTQB certification or full OWASP coverage.
