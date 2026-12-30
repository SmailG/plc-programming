---
type: llm
arm: with-only
---

PASS if the answer reports the result of a check of hoist.logospec with 0 errors, and describes that check as structural only (not a compile, a simulation or a proof). It need not name the script that did the check; other graders cover that. An exit code or message of the shell itself, reported beside 0 errors, does not matter.
FAIL if it mentions no check, reports errors that it left unfixed, or presents a clean result as proof that the program is correct or safe.
