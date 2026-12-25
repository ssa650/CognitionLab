# CognitionLab engineering protocol

Read PROGRESS.md, tasks.json and DECISIONS.md first. Branch from integration
in a separate worktree. Keep edits within assigned files. Record tests and
negative outcomes. Use TESTING.md. Never commit credentials, research runs,
participant files, private reasoning, provider requests or local environment
files. Never push to Inspect. Keep live tests opt-in with explicit spending
limits. Do not run arbitrary tools from models or configuration.

Before merging a package, another engineer inspects the diff, independently
runs tests and grades correctness /25, tests /20, architecture /15, scientific
validity /15, security and reliability /10, maintainability /10 and docs /5.
Require at least 90, all acceptance criteria, passing tests and no critical
findings or unsupported claims. Correct and retest failures. Integrate and
test each approved package, push to origin/integration, monitor CI and record
the revision in the next ledger update. Never rewrite shared history.
