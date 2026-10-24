# Working agreements

How the LogWhisperer team works together. Every team member approves this document by approving its pull request (#13). To change it, open a pull request and get the whole team's approval again.

## Meetings

- **When:** every Monday, Wednesday and Friday at 5:00 pm Pacific time, about 30 minutes.
- **Where:** online, on Google Meet or Zoom, with cameras on.
- **Who runs them:** the Scrum Master for the current sprint. The rotation is in the [README team table](../README.md#team).

## Communication

- **Main channels:** Slack and iMessage.

## Missed stand-ups

There is no formal penalty for missing a stand-up.

## Branches and pull requests

We follow [AGENTS.md → How we work](../AGENTS.md#how-we-work). In short:

- One issue per branch, from the latest `main`: `feature/<issue-number>-<short-name>` (spikes: `spike/<issue-number>-<short-name>`).
- Small pull requests with `Closes #<n>` in the description and the Definition of Done ticked.
- At least one teammate approves before merging, and CI must pass. Nobody merges their own pull request without an approval.
- Never push to `main` directly, never force-push shared branches, never commit secrets, `.env`, datasets or model files.

## Code style

- **Backend:** Python 3.11+, type hints, `ruff check .` passes.
- **Frontend:** TypeScript in strict mode, `npm run lint` and `npm run build` pass.
- Prefer simple, readable code. Public functions and API endpoints are documented.

We'll add rules here as the team agrees on them.

## AI tool use

- Any AI coding tool is allowed.
- Every agent follows [AGENTS.md](../AGENTS.md), including its contracts and its rules for AI agents.

## Definition of Done

### Task

A task is done when its pull request meets the checklist in the [pull request template](../.github/pull_request_template.md):

- [ ] Code is on a branch and the PR targets `main`
- [ ] Reviewed and approved by at least one teammate
- [ ] Follows the team code style; lint passes
- [ ] Unit tests added or updated, and all tests pass in CI
- [ ] Public functions and API endpoints are documented
- [ ] No secrets or API keys committed

### Story

A user story is done when:

- [ ] All of its tasks are done and their issues are closed
- [ ] Every acceptance criterion in the story's issue is met
- [ ] It works end to end with Docker Compose on `main`
- [ ] All tests pass in CI
- [ ] Results and docs are updated where relevant (for example `docs/results.md`)
- [ ] It has been demoed to the Product Owner and reviewed by the whole team
