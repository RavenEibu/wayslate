# Framework learnings

Generic, domain-free engineering and orchestration learnings synthesized from surveying all owner repositories. Each entry gives a single-line rule, a single-line rationale, and its origin (`repo:path`). Work-domain, employer, personal-hostname, and user-specific repository names are normalized to neutral aliases (see [survey.md](batches/survey.md)).

## 1. Context and routing

- **CR-01** **Rule:** Resolve the active project and consult a machine-readable registry (`CONTEXT.toml`) before scanning directories or loading files.
  **Why:** Recursive estate discovery wastes tokens and risks pulling unrelated project rules into scope.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`, `ai-context:DISCOVERY_ROUTING.md`
- **CR-02** **Rule:** Load context progressively across five layers: L0 thin provider shim, L1 startup capsule (`README` + `context`), L2 exact task, L3 on-demand routes/indexes, and L4 history/narrative last.
  **Why:** Separating active working state from deep rationale keeps startup cost bounded as repositories grow.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`
- **CR-03** **Rule:** Treat document links and route tables as navigation only, never as permission to recursively preload referenced targets.
  **Why:** Auto-following every link explodes context windows and dilutes attention on the current question.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`, `personal-notes-repo:AI_BOOTSTRAP.md`
- **CR-04** **Rule:** Give every fact exactly one canonical owner and replace duplicate copies elsewhere with short pointers.
  **Why:** Parallel manually maintained copies drift silently and cause split-brain contradictions.
  **Origin:** `ai-context:SAFE_WRITE.md`, `workspace-control:AI_BOOTSTRAP.md`
- **CR-05** **Rule:** Treat generated indexes, domain shards (capped at ~12 KB), and dashboards as rebuildable navigation layers, never as authoritative truth.
  **Why:** Hand-editing derived artifacts breaks source coherence and hides the real owner of a fact.
  **Origin:** `team-proving-ground:system/policy/context-growth-and-retention.md`, `workspace-control:decisions/ADR-001`
- **CR-06** **Rule:** Keep program/portfolio coordination layers strictly non-authoritative and removable without breaking operational work.
  **Why:** A control-plane registry that duplicates owner state creates a single point of failure and stale truth.
  **Origin:** `ai-framework-control:decisions/ADR-001-director-is-program-control-not-product-authority.md`, `workspace-control:AI_BOOTSTRAP.md`
- **CR-07** **Rule:** Route general knowledge via a manifest and one domain shard to a deterministic shortlist of at most three documents, returning ambiguous instead of guessing.
  **Why:** Bounded shortlists prevent noisy context injection and stop models from hallucinating certainty on unresolved concepts.
  **Origin:** `team-proving-ground:system/routing/retrieval.md`, `ai-framework-control:docs/<27b-floor-notes>`
- **CR-08** **Rule:** Keep compact resume cursors bounded (max 8,192 serialized bytes, 6 core status questions) and replace prior state instead of appending transcripts.
  **Why:** Long-running tasks must stay resumable within a fixed token budget regardless of elapsed history.
  **Origin:** `ai-context:projects/ai-orchestration/durable-learning-and-resume.md`
- **CR-09** **Rule:** Recover interrupted work from canonical durable state and explicit handoff files rather than chat-history reconstruction.
  **Why:** Model sessions and context windows are ephemeral; durable project continuity cannot depend on the previous chat surviving.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`, `agent-hub:skills/handoff/SKILL.md`
- **CR-10** **Rule:** Separate resume state, canonical technical knowledge, explanatory narrative, and raw evidence into distinct storage classes.
  **Why:** Keeping verbose rationale and raw logs out of startup preserves deep auditability without bloating routine turns.
  **Origin:** `ai-context:projects/ai-orchestration/durable-learning-and-resume.md`
- **CR-11** **Rule:** Never persist a repository's own current commit SHA inside versioned files of that same repository.
  **Why:** Committing the update immediately creates a new SHA and makes the recorded value stale by construction.
  **Origin:** `ai-context:framework/README.md`
- **CR-12** **Rule:** Fetch and inspect unmerged remote branches before creating a new task capsule or work branch.
  **Why:** Checking only local checkouts or `main` misses parallel work already started in other sessions or teammate branches.
  **Origin:** `agent-hub:learning/applied/<check-remote-branches-lesson>`
- **CR-13** **Rule:** Query with exact known identifiers before running broad scans, and treat broad-query timeouts as query-shape defects rather than lost capability.
  **Why:** Narrowing query shape preserves proven authentication/network readiness instead of discarding valid routes or inflating timeouts.
  **Origin:** `ai-context:DISCOVERY_ROUTING.md`, `team-proving-ground:system/policy/blocker-resolution.md`
- **CR-14** **Rule:** Treat `BLOCKED` as an active investigation state: exhaust cheap authorized routes first, then emit a validated executable handoff with a copy-ready runner prompt.
  **Why:** Stopping prematurely turns the human operator into a manual data-collection proxy when an authorized route or execution environment exists.
  **Origin:** `team-proving-ground:system/policy/blocker-resolution.md`
- **CR-15** **Rule:** Combine exact deterministic routing rules first with vector fallback only for intent routing, abstaining on narrow margins and logging in shadow mode before activation.
  **Why:** Exact IDs must never be fuzzy-matched, and misrouted modules delivered with false confidence degrade reasoning quality.
  **Origin:** `ai-framework-control:docs/<27b-floor-notes>`
- **CR-16** **Rule:** Generate derived multi-target outputs from one canonical source and fail CI if committed generated files are stale.
  **Why:** Hand-editing generated targets guarantees drift between the source definition and distributed artifacts.
  **Origin:** `eva-noctis:CONTRIBUTING.md`
- **CR-17** **Rule:** Compact overgrown capsules by deduplicating prose while preserving decision atoms, splitting over-budget files by headings instead of silently truncating.
  **Why:** Blind byte truncation drops critical blockers, caveats, or provenance, breaking cold-start re-entry.
  **Origin:** `team-proving-ground:system/policy/semantic-compactness.md`, `team-proving-ground:system/policy/scc.md`
- **CR-18** **Rule:** Search workspace documentation and any capability index (`need -> documented route -> constraint`) and try each documented alternative once before declaring a route blocked or asking the human for manual data.
  **Why:** Treating one failed command as proof that no route exists turns the human into a manual proxy when a documented working route already exists.
  **Origin:** `agent-hub:skills/diagnose/SKILL.md`, `core/CORE_RULES.md`

## 2. Authority, evidence and freshness

- **AE-01** **Rule:** Enforce `EVIDENCE != AUTHORIZATION`: proving a fact, reading a system, or passing CI never grants permission to edit code, merge, or deploy.
  **Why:** Models routinely conflate diagnostic certainty with permission to perform side effects.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`, `team-proving-ground:system/policy/write-authorization.md`
- **AE-02** **Rule:** Keep factual domains strictly separated: `REQUIREMENT != SOURCE != GIT_BRANCH != DEPLOYMENT != ACTIVE_RUNTIME != OBSERVED_EFFECT`.
  **Why:** Conflating layers turns an administrative report or branch commit into a false claim about live production behavior.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`, `ai-context:framework/evidence-layer-claims.md`
- **AE-03** **Rule:** Gate material claims mechanically so `CLAIM_STRENGTH <= EVIDENCE_STRENGTH`, weakening unsupported wording instead of paraphrasing certainty.
  **Why:** Prose policies alone fail under cold starts when models summarize reports into stronger operational claims.
  **Origin:** `ai-context:framework/evidence-layer-claims.md`, `team-proving-ground:system/policy/claim-calibration.md`
- **AE-04** **Rule:** Never claim a mechanism or gate is adopted merely because helper files or policy prose exist (`MECHANISM_EXISTS != ENFORCED`); require frontdoor wiring and a removal-failing test.
  **Why:** Unwired helpers create an illusion of enforcement while real execution paths silently bypass them.
  **Origin:** `ai-context:framework/evolution.md`, `ai-context:framework/response-checkpoint.md`
- **AE-05** **Rule:** Treat worker exit success and citations as untrusted candidate evidence (`AGENT_SUCCESS != ACCEPTANCE`) until verified against diffs, tests, allowlists, and independent review.
  **Why:** A worker can exit zero and return valid files while solving the wrong problem, exceeding scope, or skipping artifact creation.
  **Origin:** `ai-context:projects/ai-orchestration/decisions.md`, `ai-context:framework/benchmark-evaluation-integrity.md`
- **AE-06** **Rule:** Audit a worker's collection method (query filters, pagination, candidate counts, spot checks) before trusting collected evidence.
  **Why:** An over-broad crawl or flawed filter produces a clean-looking corpus that silently omits or distorts critical facts.
  **Origin:** `ai-context:projects/ai-orchestration/decisions.md`
- **AE-07** **Rule:** Tag durable facts by freshness class (`STABLE`, `REVISION_BOUND`, `RUNTIME_SNAPSHOT`, `VOLATILE`) and fail closed on mutable dependencies without identity-bound current observations.
  **Why:** A previously valid fact is historical provenance, not eternal truth when external authorities or revisions change.
  **Origin:** `ai-context:projects/ai-orchestration/durable-learning-and-resume.md`, `ai-context:framework/work-context-freshness.md`
- **AE-08** **Rule:** Never infer current truth from chronology or local state (`LATEST_MESSAGE_WINS = NO`, `LAST_OBSERVED_REF != LIVE_REF`, local HEAD does not prove remote freshness).
  **Why:** Unreconciled newer messages and stale local checkouts routinely contradict verified authoritative sources.
  **Origin:** `personal-notes-repo:system/policy/authority-and-privacy.md`, `local-llm-benchmark:AI_BOOTSTRAP.md`
- **AE-09** **Rule:** Resolve explicit fetch URLs, push URLs, mirrors, and worktree status before any Git mutation (`REMOTE_NAME != AUTHORITY_ID`).
  **Why:** Split remotes, URL rewrites, and mirrors can cause commands naming `origin` to read one repository and mutate another.
  **Origin:** `ai-context:framework/source-coherence.md`
- **AE-10** **Rule:** Separate object kind (`FACT`, `RULE`, `HYPOTHESIS`) from epistemic state (`CONFIRMED`, `PENDING`, `CONTRADICTED`, `SUPERSEDED`), and preserve unresolved contradictions visibly.
  **Why:** Collapsing contradictory sources into one answer hides active risk and erases minority counterevidence.
  **Origin:** `analyst-context:system/policy/authority-and-ownership.md`, `ai-context:CONVENTIONS.md`
- **AE-11** **Rule:** Maintain distinct status vocabularies for project lifecycle, decision lifecycle, work items, and evidence certainty.
  **Why:** Merging lifecycle states into compound strings creates semantic ambiguity about what is approved versus executed.
  **Origin:** `ai-context:CONVENTIONS.md`
- **AE-12** **Rule:** Freeze raw benchmark outputs before exposing expectations to evaluators, reclassify any blind case that influenced a repair, and separate `NOT_MEASURED` from `FAIL`.
  **Why:** Contaminating holdout sets or counting unexecuted/blocked runs as 0% accuracy invalidates qualification claims.
  **Origin:** `ai-context:framework/benchmark-evaluation-integrity.md`
- **AE-13** **Rule:** Verify public claims by grepping live source files with `file:line`, and inspect credential directory structure plus live auth rather than assuming purpose from filenames.
  **Why:** Summarizing from chat memory or folder names introduces false claims and misconfigured access paths into plans.
  **Origin:** `agent-hub:learning/applied/20261217T013046Z-f0d0e159-verify-public-claims-before-recording.md`, `agent-hub:learning/applied/<verify-credential-type-lesson>`
- **AE-14** **Rule:** Report performance comparisons only after 5+ alternating A/B runs with production-tuned baselines, a separate bottleneck profile, and confirmation that work ran inside the timed region.
  **Why:** Untuned baselines, background load, timeouts, and stale inventory tables produce misleading speedups and phantom bottlenecks.
  **Origin:** `agent-hub:skills/benchmark-checklist/SKILL.md`, `agent-hub:learning/applied/<live-host-verification-lesson>`
- **AE-15** **Rule:** Diagnose infrastructure and dry-run blind spots first: inspect CI `failure_reason`, treat empty SSH permission responses as invalid tests, and never treat `--check` passes as proof of `command` tasks or handlers.
  **Why:** Runner starvation, closed-stdin races, and dry-run skips mimic or mask real code and privilege failures.
  **Origin:** `agent-hub:learning/applied/<stuck-ci-runner-lesson>`, `agent-hub:learning/applied/<dry-run-handler-blindspot-lesson>`

## 3. Safe writes

- **SW-01** **Rule:** Start all technical sessions read-only (`MODE = AUDIT`) and move to `IMPLEMENT` only for an explicitly authorized, bounded target.
  **Why:** Analysis and diagnosis must not mutate files or runtime state while intent and scope are still unverified.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`
- **SW-02** **Rule:** Read the current owner before writing (`ADD_INFORMATION != REWRITE_FROM_MEMORY`), performing `NO-OP` on identical state and failing on duplicate keys.
  **Why:** Regenerating files from chat summaries silently deletes valid unrelated records added by other sessions or teammates.
  **Origin:** `ai-context:SAFE_WRITE.md`
- **SW-03** **Rule:** Normalize and check write authorization deterministically before invoking mutation tools, defaulting ambiguous deliverable requests to inline output (`AMBIGUOUS_WRITE_INTENT = NO WRITE`).
  **Why:** Asking an agent to draft or review a document does not authorize persisting files or overwriting shared artifacts.
  **Origin:** `team-proving-ground:system/policy/write-authorization.md`
- **SW-04** **Rule:** Guard every durable write with expected-revision compare-and-swap (CAS) and exact committed SHA/byte readback, failing closed on mismatch or partial acknowledgement.
  **Why:** Blind overwrites lose concurrent updates, and unverified API/push calls can leave an illusion of persistence after network errors.
  **Origin:** `ai-context:framework/response-checkpoint.md`, `ai-context:framework/work-context-freshness.md`
- **SW-05** **Rule:** Trigger durable checkpoints only on material state changes (zero commits on read-only turns), using append-first write-ahead deltas for crash-recoverable state updates.
  **Why:** Per-message commits pollute history, while append-first WAL events allow deterministic replay if a crash interrupts state materialization.
  **Origin:** `ai-context:framework/response-checkpoint.md`, `ai-context:framework/README.md`
- **SW-06** **Rule:** When strict continuity is required, capture agent output in a non-PTY subprocess and invoke the publish callback only after checkpoint persistence and readback succeed.
  **Why:** Post-emission hooks observe output too late to prevent uncheckpointed claims from reaching the user.
  **Origin:** `ai-context:framework/genx10-predisplay.md`
- **SW-07** **Rule:** Model multi-repository mutations as idempotent sagas with per-owner receipts rather than pretending cross-repo atomicity exists.
  **Why:** Recording partial committed steps prevents silent split-brain and lets recovery reconcile only unfinished owners.
  **Origin:** `ai-context:framework/authority-first-workspace.md`
- **SW-08** **Rule:** Classify dirty checkouts and temporary scratch (`RETAIN_ACTIVE`, `PROMOTE_THEN_DELETE`, `DELETE_NOW`, `UNKNOWN`) and promote durable outputs with readback before deleting exact owned paths.
  **Why:** Uncommitted deltas and scratch outputs are active evidence; automatic `reset --hard` or age-based pruning destroys unique work.
  **Origin:** `ai-context:framework/ephemeral-workspace-lifecycle.md`, `ai-context:framework/source-coherence.md`
- **SW-09** **Rule:** Use absolute paths, chain destructive steps only with `&&` (never `;` or trusting `set -e` in subshells), forbid `-R` on `.`/`~`, dry-run first, and arm automatic rollback timers for access-affecting changes.
  **Why:** A failed `cd` or unguarded wildcard in a shell chain silently executes destructive commands on the working or home directory.
  **Origin:** `agent-hub:skills/plan-change/SKILL.md`, `agent-hub:learning/applied/<cd-destructive-chain-lesson>`
- **SW-10** **Rule:** Require an independent read-only adversarial review of plans and shared-configuration diffs before applying high-risk changes, and re-verify only the repaired fixes afterwards.
  **Why:** Author self-tests validate happy paths while independent reviewers construct edge cases that catch subtle security and logic flaws.
  **Origin:** `agent-hub:learning/applied/20261217T011437Z-a450c9cc-codex-review-before-shared-change.md`, `agent-hub:skills/plan-change/SKILL.md`
- **SW-11** **Rule:** Guard against filesystem and shell traps: `cp -r symlink dest` copies the link instead of contents, `chmod` globs hit directories, named POSIX ACLs (`u:X`) override group write rights, and cross-owner `git clone` needs `GIT_CONFIG_GLOBAL` for `safe.directory`.
  **Why:** Subtle OS and tool semantics silently corrupt permissions, edit live targets through symlinks, or fail mid-script.
  **Origin:** `agent-hub:skills/plan-change/SKILL.md`, `agent-hub:learning/applied/<named-acl-vs-group-lesson>`
- **SW-12** **Rule:** Exclude live telemetry logs from structural patches, gate behavior-changing merges behind disabled flags until verified, and check `git status` after running self-updating apply scripts.
  **Why:** Running an old installed apply script or including mutating runtime logs causes partial commits and merge failures.
  **Origin:** `agent-hub:learning/applied/20261217T011437Z-29742f82-large-hub-change-apply-sequence.md`, `agent-hub:learning/applied/<patch-target-paths-lesson>`
- **SW-13** **Rule:** Enumerate all required human confirmations before starting a gated flow and group them into one clear request; verify remote merge state on the target branch before deleting any feature branch.
  **Why:** Sequential surprise confirmations cause avoidable friction, and deleting an unmerged remote branch automatically closes open pull requests.
  **Origin:** `agent-hub:skills/plan-change/SKILL.md`, `modules/skills-learning/skills/workspace-hygiene/SKILL.md`

## 4. Learning governance

- **LG-01** **Rule:** Keep learning stages strictly distinct (`OBSERVED -> CANDIDATE -> REVIEWED -> ACCEPTED -> IMPLEMENTED -> REPLAY_VERIFIED`) and never auto-promote candidates into active truth.
  **Why:** Unreviewed AI detections contaminate shared memory with speculative or local assumptions.
  **Origin:** `ai-context:EVOLUTION_CAPTURE.md`, `ai-framework-control:architecture/evolution-and-adoption.md`
- **LG-02** **Rule:** Capture a candidate only when it is durable, backed by evidence, and novel (`INTERESTING != LEARNING`), deduplicating exact matches via content hashes or subject keys.
  **Why:** Recording one-off anecdotes or duplicate observations turns learning stores into unsearchable noise.
  **Origin:** `agent-hub:skills/learn/SKILL.md`, `personal-notes-repo:system/policy/learning-feedback-loop.md`
- **LG-03** **Rule:** Triage observations with ephemeral opportunity levels (`LOW` drop, `MEDIUM` keep local, `HIGH` persist and surface) without committing ephemeral scores to the repo.
  **Why:** Filtering low-value noise in memory keeps candidate queues focused on material reusable insights and contradictions.
  **Origin:** `team-proving-ground:system/policy/knowledge-promotion.md`, `analyst-context:system/policy/learning-feedback-loop.md`
- **LG-04** **Rule:** Make lesson capture cheap and non-blocking in daily work, while keeping persisted `HIGH` candidates visible to the human rather than hidden in silent shadow stores.
  **Why:** Friction kills capture, and invisible shadow files prevent humans from auditing or refining what the system thinks it learned.
  **Origin:** `agent-hub:skills/learn/SKILL.md`, `analyst-context:system/policy/learning-feedback-loop.md`
- **LG-05** **Rule:** Route every learning to its smallest correct owner: personal preferences to personal context, project facts to project context, tool/workflow lessons to the hub, and generic mechanics upstream.
  **Why:** Mixing personal habits, domain specifics, and generic rules couples unrelated lifecycles and leaks private or domain data.
  **Origin:** `agent-hub:skills/learn/SKILL.md`, `personal-notes-repo:system/policy/learning-feedback-loop.md`
- **LG-06** **Rule:** Converge all generic framework evolution through the upstream framework repository after sanitization; forbid direct lateral copying between proving grounds.
  **Why:** Lateral copying creates divergent framework forks that cannot be tracked or replayed consistently.
  **Origin:** `ai-framework-control:architecture/evolution-and-adoption.md`
- **LG-07** **Rule:** Observe a dedicated `framework-evolution` ref (never `main`) to check upstream novelty, while keeping each deployment's `adopted_generation` pinned until locally tested.
  **Why:** Observing `main` triggers false novelty claims, whereas silent auto-adoption breaks unvalidated consumers.
  **Origin:** `ai-context:framework/evolution.md`
- **LG-08** **Rule:** Perform epistemic reconciliation on human corrections: classify the correction, propagate invalidated premises to dependent claims/plans, replay the next action, and flag post-acknowledgment recurrence as a regression.
  **Why:** Treating every legitimate unknown as a regression makes agents timid, while merely apologizing in chat leaves stale premises active.
  **Origin:** `ai-context:projects/ai-orchestration/correction-learning-and-epistemic-reconciliation.md`
- **LG-09** **Rule:** Supersede obsolete facts instead of appending forever, archive resolved items (truly deleting on explicit user forget requests), and run periodic knowledge GC.
  **Why:** Unbounded append growth degrades retrieval and leaves contradictory current values side by side.
  **Origin:** `ai-context:projects/ai-orchestration/durable-learning-and-resume.md`, `personal-notes-repo:system/policy/learning-feedback-loop.md`
- **LG-10** **Rule:** Preserve origin-to-replay genealogy and prove every promoted generic change against a sanitized replay of its motivating case.
  **Why:** Passing generic unit tests does not prove the original real-world failure mode is resolved without regressions.
  **Origin:** `ai-framework-control:architecture/evolution-and-adoption.md`, `analyst-context:system/policy/learning-feedback-loop.md`
- **LG-11** **Rule:** Distill raw inbox lessons into skills or routing tables only through batch review proposals (`/improve`) explicitly approved by the human.
  **Why:** Batching lets the human deduplicate patterns and choose the highest-leverage home before changing active agent behavior.
  **Origin:** `agent-hub:skills/improve/SKILL.md`

## 5. Skills lifecycle

- **SL-01** **Rule:** Separate an unlinked reference catalog (with pinned source commits and licenses) from active skills linked into providers.
  **Why:** Inactive catalog skills consume zero context tokens while remaining immediately discoverable for activation.
  **Origin:** `agent-hub:library.md`
- **SL-02** **Rule:** Maintain generic skills in one canonical hub and project skills in their own repositories, syncing into provider directories via symlinks only.
  **Why:** Editing provider-local copies creates silent divergence across Claude, Codex, and Gemini/agy.
  **Origin:** `agent-hub:rules/AGENTS.md`, `agent-hub:bin/hub-sync`
- **SL-03** **Rule:** Measure real skill invocation counts across provider logs to drive activation from the catalog and retirement of skills unused for 60+ days (moving to `retired/`, never deleting).
  **Why:** Telemetry turns skill curation from guesswork into an evidence-backed lifecycle that prevents instruction bloat.
  **Origin:** `agent-hub:library.md`, `agent-hub:skills/skill-forge/SKILL.md`
- **SL-04** **Rule:** Extend an existing skill before forging a new one; forge only when 2+ lessons lack a home or a workflow repeats, never for a single hunch.
  **Why:** Premature skill creation fragments guidance and increases trigger collisions.
  **Origin:** `agent-hub:skills/skill-forge/SKILL.md`
- **SL-05** **Rule:** Keep skill bodies imperative, verifiable, and under ~60 lines (offloading long references to sibling files), testing trigger descriptions against real user phrasings and checking for built-in command clashes.
  **Why:** Concise bodies save context, clear triggers improve recall, and avoiding built-in name collisions ensures predictable invocation.
  **Origin:** `agent-hub:skills/skill-forge/SKILL.md`
- **SL-06** **Rule:** Prove every new skill by executing it once on the motivating real case and retaining the evidence before treating it as active.
  **Why:** An untested skill is a draft whose steps, tools, and edge cases remain unverified.
  **Origin:** `agent-hub:skills/skill-forge/SKILL.md`
- **SL-07** **Rule:** Retire deprecated alias skills after transition while keeping log/CLI parsers backwards-compatible with legacy schemas.
  **Why:** Retaining old aliases confuses trigger selection, while breaking log readers loses historical telemetry.
  **Origin:** `docs/transfer-plan.md`, `agent-hub:bin/hub-routing`
- **SL-08** **Rule:** Never vendor third-party skills unread; audit, adapt to local safety invariants, and keep upstream attribution and license notices (e.g., MIT) attached.
  **Why:** External skills may assume incompatible tools or permissions and require license compliance.
  **Origin:** `agent-hub:skills/skill-forge/SKILL.md`, `docs/transfer-plan.md`

## 6. Team work

- **TW-01** **Rule:** Identify team contributors by authenticated Git provider user (`SEAT = AUTHENTICATED_USER`) and treat private-seat stores or gateways as optional adapters rather than core requirements.
  **Why:** Heavy seat-gateway infrastructure blocks onboarding when platform authentication and Git branches already establish contributor identity.
  **Origin:** `ai-context:framework/cooperative-work-v2.md`, `ai-framework-control:proving-grounds/<team-field-report>`
- **TW-02** **Rule:** Use one persistent branch per human (`<user-branch>/<login>`), shared by all of that human's models and agents, forbidding per-chat, per-model, or per-task branches by default.
  **Why:** Proliferating ephemeral branches fragments work state and creates review and reconciliation sprawl.
  **Origin:** `ai-context:framework/cooperative-work-v2.md`, `external-team-context:AGENTS.md`
- **TW-03** **Rule:** Maintain one primary local checkout per clone with fail-closed mutation guards; permit linked worktrees only ephemerally and clean them only after a verified `git bundle` backup on clean state.
  **Why:** Lingering worktrees cause edits in stale directories, while forced removal risks losing unpushed commits.
  **Origin:** `team-proving-ground:system/policy/single-checkout.md`
- **TW-04** **Rule:** Bind human merge approval to the exact challenged pair (`SOURCE_HEAD + TARGET_BASE`), invalidating approval if either ref moves, forbidding AI-invoked approvals, and verifying merge parentage immediately afterwards.
  **Why:** Advancing either source or target invalidates what the human reviewed, and APIs without atomic target CAS can race.
  **Origin:** `team-proving-ground:system/policy/mr-human-gate.md`
- **TW-05** **Rule:** Never treat branch-naming conventions or local hooks as server-side isolation; verify live platform branch protections and cross-account ACLs or report server enforcement as unverified.
  **Why:** Local hooks can be bypassed with `--no-verify` or direct API calls, and unverified platform settings may leave shared branches unprotected.
  **Origin:** `team-proving-ground:system/policy/cooperative-gitlab.md`
- **TW-06** **Rule:** Inspect peer branches read-only via remote-tracking fetches, classify overlap with `merge-tree` conflict simulations instead of commit counts, and read optional peer receipts at each peer's exact branch tip SHA.
  **Why:** Mutating fetches disrupt dirty worktrees, commit counts do not indicate conflicts, and receipts prove byte integrity rather than truth.
  **Origin:** `team-proving-ground:system/policy/cooperative-gitlab.md`, `external-team-context:AI_BOOTSTRAP.md`
- **TW-07** **Rule:** Use deterministic hash-based IDs (`KP-<12hex>`, `<ts>-<sha8>-<slug>`) rather than shared sequential counters for candidates and lessons.
  **Why:** Sequential counters collide whenever two contributors or sessions propose items concurrently.
  **Origin:** `team-proving-ground:system/policy/knowledge-promotion.md`, `agent-hub:bin/hub-lesson`
- **TW-08** **Rule:** Keep shared task state in the shared repository, never in personal or private-seat repositories.
  **Why:** Teammates must be able to resume shared tasks cleanly without needing access to another user's private store.
  **Origin:** `ai-context:framework/authority-first-workspace.md`
- **TW-09** **Rule:** Enforce multi-agent handoff/ACK/closure gates in deterministic harness tools, and have contributors notify team leads personally rather than automating leader pings.
  **Why:** Model self-reports cannot verify idle or closed work units, and automated leader notifications create spam and authority confusion.
  **Origin:** `herdr-team:README.md`, `ai-context:framework/generation-10-candidate.md`
- **TW-10** **Rule:** Reconcile edits made in temporary worktrees or client machines back into canonical local clones via fast-forward and check coverage with the workspace registry on close.
  **Why:** Leaving canonical local clones behind origin causes future sessions to start from stale local state.
  **Origin:** `agent-hub:learning/applied/<sync-canonical-clones-lesson>`

## 7. Agent instructions

- **AI-01** **Rule:** Enforce mechanical invariants with deterministic checks (lints, hooks, tests, schemas) before writing prose rules; reserve instructions for judgment and navigation.
  **Why:** Deterministic gates block failures reliably, whereas prose rules consume context and still allow drift.
  **Origin:** `agent-hub:skills/agent-retro/SKILL.md`, `README.md`
- **AI-02** **Rule:** Keep provider entry files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) as thin symlinks pointing to one canonical bootstrap file, and isolate workspaces if a tool injects managed blocks.
  **Why:** Duplicating rules across provider files causes drift, and tool-injected blocks corrupt canonical shims.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`, `ai-context:projects/ai-orchestration/decisions.md`, `agent-hub:rules/AGENTS.md`
- **AI-03** **Rule:** Write all generic rules, skills, lessons, and inter-agent briefs in canonical English while resolving each human's output language via a per-user contract (`language` / `hub-lang`).
  **Why:** Canonical English lets any model and contributor share framework assets while preserving each person's native interaction language.
  **Origin:** `docs/i18n.md`, `agent-hub:rules/AGENTS.md`
- **AI-04** **Rule:** Write rules imperatively with exact verified paths and non-obvious reasons, avoiding volatile dates/SHAs/counts and pruning rules that have no behavioral effect.
  **Why:** Bloated instruction files dilute critical constraints, and hardcoded dates or paths decay into misleading instructions.
  **Origin:** `agent-hub:skills/agent-retro/SKILL.md`
- **AI-05** **Rule:** Never force newcomers or narrow workers to read full policy manuals; encode policies in deterministic routers/contracts and deliver compressed task contracts plus one-line consequences.
  **Why:** Ingesting full framework manuals burns tens of thousands of tokens on narrow worker tasks and slows onboarding.
  **Origin:** `team-proving-ground:system/policy/context-growth-and-retention.md`, `ai-context:projects/ai-orchestration/decisions.md`
- **AI-06** **Rule:** Define long-running objectives as `condition + local read-only check`, verify the check fails before starting, enforce it via provider `Stop` hooks, and exit `BLOCKED` cleanly on `--max` or human gates.
  **Why:** Observable exit-code checks prevent premature completion claims and stop endless quota-burning loops.
  **Origin:** `agent-hub:skills/objective/SKILL.md`, `team-proving-ground:system/skills/<team-objective>/SKILL.md`
- **AI-07** **Rule:** Pass user-facing documentation through `unslop` and omit sensitive details silently without copying colloquial chat prose or defensive privacy disclaimers.
  **Why:** Verbatim chat snippets and meta-notes like "details omitted" read unprofessionally and leak context to external readers.
  **Origin:** `agent-hub:learning/applied/<public-prose-unslop-lesson>`
- **AI-08** **Rule:** Verify global rule-loading paths per provider and profile (including `${CODEX_HOME}` and per-profile `HOME`) using unprimed keyword probes rather than trusting documentation alone.
  **Why:** Providers silently read undocumented paths or ignore `~/.codex` when environment overrides are active.
  **Origin:** `agent-hub:learning/applied/<provider-global-rules-probe-lesson>`, `agent-hub:learning/applied/<codex-home-override-lesson>`
- **AI-09** **Rule:** Place a short action-time rules card (at most 10 lines) near the top of the shared bootstrap and re-read it before writes, commits, pushes, external messages, or closing steps; check existing rules before adding duplicate prose.
  **Why:** Rules loaded only at session start decay in long threads across every provider; fixing discoverability and mechanical checks beats piling up duplicate bullets.
  **Origin:** `core/AI_BOOTSTRAP.template.md`, `agent-hub:skills/principles/SKILL.md`
- **AI-10** **Rule:** Write status updates and summaries for the actual reader's vocabulary, and validate every documented check command with both a valid fixture and a deliberately invalid copy.
  **Why:** Engineering identifiers confuse non-technical readers, and exit-code-only smoke tests pass silently on files that never validated anything.
  **Origin:** `agent-hub:skills/unslop/SKILL.md`, `agent-hub:skills/tdd/SKILL.md`

## 8. Small local models

- **LM-01** **Rule:** Target a 27B model floor with a compact P0 core (~4.8k tokens) plus situational modules rather than preloading full policy corpora.
  **Why:** Small local models degrade in retrieval accuracy well before reaching their advertised context limit when fed irrelevant fragments.
  **Origin:** `ai-framework-control:docs/<27b-floor-notes>`
- **LM-02** **Rule:** Keep identical semantic and authority contracts across frontier and 27B profiles, enforcing safety boundaries in deterministic tools rather than model memory.
  **Why:** Smaller models are more likely to miss subtle contradictions or policy constraints unless tools enforce them mechanically.
  **Origin:** `ai-framework-control:docs/<27b-floor-notes>`
- **LM-03** **Rule:** Orchestrate small local models via a gate-driven adaptive cascade with early exit on 100% test pass, invoking multi-agent councils only when specs are ambiguous or math/crypto invariants are hidden.
  **Why:** Running deliberative councils unconditionally adds 4–5x latency without helping well-specified tasks that a single model + pytest loop solves immediately.
  **Origin:** `local-agent-council-lab:docs/OPTIMAL_COUNCIL_ARCHITECTURE.md`
- **LM-04** **Rule:** Cap small-model blind self-repair at one traceback cycle before escalating, and pair it with an anti-regression checkpoint rollback manager.
  **Why:** Allowing two or more blind repair attempts triggers destructive whole-file rewrites that break previously passing partial solutions.
  **Origin:** `local-agent-council-lab:docs/OPTIMAL_COUNCIL_ARCHITECTURE.md`
- **LM-05** **Rule:** Clear intermediate conversation state between local-model roles and repair cycles, passing only the immutable spec, current diff, and structured failure report.
  **Why:** Carrying noisy failed reasoning across turns bloats context and biases small models toward repeating errors.
  **Origin:** `local-agent-council-lab:docs/OPTIMAL_COUNCIL_ARCHITECTURE.md`
- **LM-06** **Rule:** Budget local VRAM for `weights + KV cache + runtime buffers + OS margin` (counting all MoE experts), and define practical context as the max size staying 100% GPU before the CPU-offload cliff.
  **Why:** GGUF file size, active MoE parameter count, and advertised 256K context vastly understate real VRAM usage and offload latency collapse.
  **Origin:** `personal-notes-repo:personal-notes/llm-quantization-learnings.md`, `ai-context:projects/local-llm-ollama/sources.md`
- **LM-07** **Rule:** Measure local models with their actual tokenizer, continuous background VRAM polling, and explicit reasoning-token budgets, separating `finish_reason=length` truncation from quantization quality.
  **Why:** End-of-turn VRAM snapshots miss peaks, and unclosed thinking loops can exhaust output budgets while mimicking model failure.
  **Origin:** `infra-ansible:docs/<gpu-dense-vs-moe-comparison>`, `local-agent-council-lab:docs/RESULTS.md`
- **LM-08** **Rule:** Run untrusted local-model code and hidden holdout suites inside network-isolated rootless sandboxes (`bwrap --unshare-all`) with read-only workspaces, unmounted holdout paths, and symlink/TOCTOU guards.
  **Why:** Local code-editing agents can otherwise inspect holdout tests, import reference solutions, or escape workspace boundaries.
  **Origin:** `local-agent-council-lab:README.md`

## 9. Multi-provider triage

- **MP-01** **Rule:** Keep abstract roles (`DIRECTOR`, `SPECIALIST`, `WORKER`, `CLASSIFIER`, `EXTRACTOR`, `EVALUATOR`) independent of provider/model names so models, providers, and devices remain swappable.
  **Why:** Hardcoding vendor names into framework policy causes lock-in and conflates model intelligence with systemic authority.
  **Origin:** `ai-context:framework/user-configurable-provider-agnostic-topology.md`, `ai-framework-control:decisions/ADR-004-user-owned-context-replaceable-providers.md`
- **MP-02** **Rule:** Route every subtask to the lowest sufficient execution layer (`LOWEST_SUFFICIENT_LAYER_WINS`): deterministic code (L0/L1) before small/cheap models (L2), reserving frontier models (L3) for ambiguous design or review.
  **Why:** Using frontier reasoning for mechanical work wastes scarce quota and latency without improving deterministic correctness.
  **Origin:** `ai-context:framework/user-configurable-provider-agnostic-topology.md`
- **MP-03** **Rule:** Log a one-line triage (`type · risk · current → ok | down | up | split`) before non-trivial tasks, ask before escalating upward, and recalibrate the triage table from logged `hub-routing` outcomes.
  **Why:** Evidence-based routing feedback prevents chronic over-provisioning while protecting high-risk tasks from silent under-sizing.
  **Origin:** `agent-hub:skills/providers/SKILL.md`, `agent-hub:bin/hub-routing`
- **MP-04** **Rule:** Assign final review to a provider different from the author, verify every reviewer finding against real code (filtering false positives), and avoid leaking prior verdicts into supposedly independent judges.
  **Why:** Cross-provider review catches blind spots, yet different models are not truly independent if prompted with shared conclusions.
  **Origin:** `agent-hub:skills/providers/SKILL.md`, `ai-context:framework/benchmark-evaluation-integrity.md`
- **MP-05** **Rule:** Forecast quota by task context/output size rather than model tier alone, treat exhaustion as recoverable `WAIT_CAPACITY`, and handle provider CLI constraints explicitly (e.g., `--no-daemon`, sandbox lock/network limits, TUI hook approval screens, profile-scoped `HOME`).
  **Why:** Small models on verbose tasks can out-spend higher tiers, and unhandled provider CLI quirks stall unattended subagents silently.
  **Origin:** `ai-context:projects/ai-orchestration/decisions.md`, `ai-context:framework/persistent-execution-continuity.md`, `agent-hub:skills/providers/SKILL.md`
- **MP-06** **Rule:** Verify host execution capabilities (`hub-where`, live bus/VPN/GPU access) before running environment-dependent work, and decouple persistent execution nodes from ephemeral GUI/chat surfaces.
  **Why:** Control surfaces disconnect and cloud sandboxes lack local session buses or hardware; execution must route to a qualified host without losing workflow state.
  **Origin:** `ai-context:AI_BOOTSTRAP.md`, `ai-context:framework/persistent-execution-continuity.md`, `gnome-scale-duel:CONTEXT.md`

## 10. Privacy

- **PR-01** **Rule:** Never store plaintext passwords, tokens, private keys, or credentials in Git, even inside private repositories (`PRIVATE != SECRET`); persist only safe logical references to authorized credential stores.
  **Why:** Private repository history is shared across clones, backups, and collaborators and cannot be treated as a secret vault.
  **Origin:** `personal-notes-repo:system/policy/authority-and-privacy.md`, `ai-context:DISCOVERY_ROUTING.md`
- **PR-02** **Rule:** Keep work, personal, and framework repositories strictly segregated; never copy employer, customer, ticket, or work-system data into personal repos or generic kits.
  **Why:** Boundary mixing creates confidentiality leaks and couples generic framework rules to proprietary operational domains.
  **Origin:** `personal-notes-repo:AI_BOOTSTRAP.md`, `docs/transfer-plan.md`
- **PR-03** **Rule:** Apply typed privacy projection instead of blind global substring replacement (`PRIVACY_REDACTION != PROVENANCE_CORRUPTION`).
  **Why:** Global replacement of low-entropy protected strings accidentally rewrites immutable hashes, identifiers, and evidence paths.
  **Origin:** `ai-context:framework/provenance-preserving-privacy.md`
- **PR-04** **Rule:** Compute the union of protected-value registries across all combined sources before rendering, fail closed before persisting rejected payloads, and never echo matched secret values to stderr.
  **Why:** Split source contexts can miss cross-source secrets, and echoing rejected matches leaks the secret into logs or terminals.
  **Origin:** `ai-context:framework/provenance-preserving-privacy.md`, `agent-hub:bin/hub-lesson`
- **PR-05** **Rule:** Match secret-like values (assignments, key headers, token prefixes) rather than bare keywords, reporting only line numbers so users can rephrase false positives safely.
  **Why:** Keyword-only filters reject legitimate security lessons, while silent overrides risk leaking real credentials.
  **Origin:** `agent-hub:bin/hub-lesson`, `agent-hub:learning/applied/<lesson-secret-filter-lesson>`
- **PR-06** **Rule:** Run automated private-marker checks (`manifest_check`, context lint) before commits and mask user, host, and home paths in diagnostic reports (`doctor --report`), treating regex scans as defense-in-depth rather than semantic certification.
  **Why:** Automated scanners catch accidental regressions early while acknowledging that heuristics alone cannot guarantee semantic privacy.
  **Origin:** `tools/manifest_check.py`, `sony-inzone-buds-linux:CONTRIBUTING.md`, `ai-context:SAFE_WRITE.md`
- **PR-07** **Rule:** Enforce owner-private file checks uniformly across OSes (`O_NOFOLLOW` + `0600` + owner on POSIX; protected owner-only DACL on Windows), failing closed on unprovable ACLs, reparse points, or shared permissions.
  **Why:** OS-default permissions (such as Windows inherited administrator/system DACLs) silently expose exported secrets or checkpoints unless verified and narrowed.
  **Origin:** `team-proving-ground:system/policy/cross-os-tooling.md`
- **PR-08** **Rule:** Scan the full outgoing diff and commit messages against any declared do-not-mention or boundary list before pushing, opening a PR, or sharing externally.
  **Why:** Reviewing only what a change adds functionally misses stray sentences mentioning restricted topics or internal systems.
  **Origin:** `agent-hub:skills/plan-change/SKILL.md`, `modules/skills-learning/skills/privacy-gate/SKILL.md`
