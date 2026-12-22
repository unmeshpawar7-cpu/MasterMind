# Release record

- Version released (image tag): squad-app-api:v1.1
- Released by, and when (UTC): the squad's Driver, 2026-12-16 09:10
- Smoke test result: ok (health, login, list)
- Canary steps (10%, 50%, 100%): requests and errors on the new copy at each step: 10%: 20 requests, 0 errors; 50%: 27, 0; 100%: 20, 0
- Result (promoted or rolled back), and how long it took: promoted; green serves 100%; 13 seconds; users saw 0 errors

## Drill: two bad releases

- Bad release 1 (tools/release.py release --image ... --break): what caught it, and what users saw: the smoke test (list: 500) before any traffic; users saw nothing; the live copy kept 100%
- Bad release 2 (... --break --skip-smoke): at which step it was rolled back, and how many errors users saw: rolled back at the 10% step (20 of 20 requests to the new copy failed); users saw 20 errors
- What made the second one worse than the first: without the smoke test, real users were the test; the canary limited the damage to a small share for a short time

## Go / no-go for production

- Go: the release passes smoke and canary, rollback takes seconds, and the backup drill passed today. Release on Day 14 with the same steps.
