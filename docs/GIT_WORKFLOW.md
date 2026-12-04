# Git workflow
M4 creates initial commit with docs, contracts, fixtures and folder placeholders, then pushes main to a private GitHub repository and invites collaborators. Each member clones and switches to their assigned remote branch. Do not create independent repositories.
```powershell
git clone <repository-url>
cd TrafficGrid-AI
git fetch origin
git switch --track origin/feature/perception
```
Replace branch for your role. If already local, use git switch branch. Before committing: git status; git diff; run tests; stage only owned folder (`git add backend/perception` for M1). Commit descriptive message and `git push -u origin HEAD`. Open PR to main. M4 reviews scope, tests, contracts and merges. Synchronize via `git fetch origin` and `git merge origin/main` on own branch; ask M4 if conflicts involve shared files. No force push, reset --hard, secrets, generated data or direct main commits by M1–3. M4 may use main for initial scaffold only; subsequent work through PR. Separate directories reduce conflicts but contracts prevent integration mismatches. Use module-local dependency files. M4 coordinates any shared contract revision and distributes updated fixtures before further implementation.
