/* ============================================================================
   WAYSLATE DOCUMENTATION CORPUS
   Grounded in Wayslate 0.17.1 (CLI, MCP server, wayslate.pyz) + BYO-Storage Connectors.
   ============================================================================ */

window.WAYSLATE_DOCS_NAV = [
  {
    group: "GETTING STARTED",
    items: [
      { id: "start-with-ai", title: "Get started in a chat" },
      { id: "first-answer", title: "Verify your first answer" },
      { id: "quickstart", title: "CLI quickstart" },
      { id: "installation", title: "Installation & Home Layout" },
      { id: "examples", title: "Example Workspaces & Templates" },
      { id: "troubleshooting", title: "Troubleshooting" },
      { id: "about", title: "About & Origin" }
    ]
  },
  {
    group: "CORE CONCEPTS",
    items: [
      { id: "proactive-loop", title: "Per-Turn Loop & Auto-Skills" },
      { id: "execution-modes", title: "Execution Modes & Privacy" },
      { id: "core-rules", title: "Core Rules vs. User Rules" },
      { id: "routing", title: "Deterministic Routing" },
      { id: "gates", title: "Authority, Evidence & Gates" },
      { id: "learning", title: "Self-Learning & Promotion" }
    ]
  },
  {
    group: "SKILLS SYSTEM",
    items: [
      { id: "skills-overview", title: "How Skills Work" },
      { id: "skills-active", title: "Active Skills Guide (35)" },
      { id: "skills-catalog", title: "Inactive MIT Catalog (99)" }
    ]
  },
  {
    group: "STORAGE CONNECTORS",
    items: [
      { id: "storage-overview", title: "BYO-Storage Overview" },
      { id: "storage-git", title: "Git Backend (Reference)" },
      { id: "storage-gdrive", title: "Google Drive (Finance & Docs)" },
      { id: "storage-local", title: "Local Folders, NAS & S3" }
    ]
  },
  {
    group: "MODULES & ARCHITECTURE",
    items: [
      { id: "knowledge", title: "Cited Retrieval (wayslate ask)" },
      { id: "gen11-compiler", title: "Gen11 Compiler & Slicing" },
      { id: "team-mode", title: "Team Cooperative Mode" },
      { id: "privacy", title: "Private State & Privacy" },
      { id: "threads-handoffs", title: "Threads, Handoffs & Replay" },
      { id: "fleet-rollout", title: "Host Awareness, Fleet & Rollout" },
      { id: "i18n", title: "Multi-Language (i18n)" }
    ]
  },
  {
    group: "REFERENCE",
    items: [
      { id: "cli-reference", title: "CLI Command Reference (35)" },
      { id: "mcp-integration", title: "MCP Server & AI Clients" },
      { id: "tools-reference", title: "Deterministic Tools & Guards" },
      { id: "configuration", title: "Configuration Files" },
      { id: "schemas", title: "JSON Schemas & Contracts (24)" },
      { id: "brand", title: "Brand & Visual Identity" }
    ]
  }
];

window.WAYSLATE_DOCS_PAGES = {
  "start-with-ai": {
    group: "GETTING STARTED",
    title: "Get started in a chat",
    lead: "Give your AI a folder for project rules, decisions and next steps. You can pick up the work in a different chat without copying the conversation.",
    html: `
      <p>Already have a workspace? <a href="#first-answer">Verify an answer</a>, <a href="#skills-active">find a skill</a>, <a href="#mcp-integration">connect an editor</a> or <a href="#troubleshooting">troubleshoot a problem</a>.</p>
      <h2 data-slug="step-1-paste-the-general-purpose-5-url-prompt-in-your-language">1. Paste the setup prompt</h2>
      <p>Choose a chat that can open the five public links below. They point to Wayslate’s instructions and list of skills. You can start without installing anything.</p>
      <div class="setup-prompt"></div>
      <p>If your assistant cannot open a link, download the files in the prompt and attach them. Ask it to list which ones it actually read before it proposes changes. A chat with file uploads alone can draft edits. You still need to save them in your folder.</p>

      <h2 data-slug="step-2-full-framework-read-minimal-questions">2. Choose where to save your work</h2>
      <p>Tell the assistant your project’s name and where to keep the files. Give it access to that folder or share the files manually. If it can’t write to the folder, save the suggested changes yourself.</p>

      <h2 data-slug="step-3-the-ai-creates-5-populated-native-items-no-empty-stubs">3. Check your workspace</h2>
      <p>Look for these five items in your folder. Depending on your storage, they may be files, pages or folders.</p>
      <ul>
        <li><code>AI_BOOTSTRAP</code> tells the next assistant where to begin.</li>
        <li><code>RULES</code> holds the preferences you’ve approved.</li>
        <li><code>CONTEXT</code> records decisions, open questions and next steps.</li>
        <li><code>SKILLS</code> describes how to repeat a task.</li>
        <li><code>PROPOSALS</code> keeps suggested changes for your review.</li>
      </ul>

      <h2 data-slug="step-4-continue-from-any-chat-or-ai-later">4. Resume in a new chat</h2>
      <p>Share the same workspace with the assistant you choose. Try asking it to pick up the project.</p>
      <div class="code-block prompt-block">
        <div class="code-head"><span>Resume work</span><button class="copy-mini" data-copy aria-live="polite">Copy prompt</button></div>
        <pre><code>Read AI_BOOTSTRAP in my project folder and follow its instructions. What did we decide last time, and what should we do next?</code></pre>
      </div>

      <h2>Test a handoff without sharing your chat</h2>
      <p>Try this with an empty rehearsal folder. The first assistant should put the date and open task in <code>CONTEXT</code>. They belong to this project only.</p>
      <div class="code-block">
        <div class="code-head"><span>First chat</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>We chose Friday for the lanternfish rehearsal. We still need a room. Record both facts in CONTEXT. Show me the saved text or give me the exact edit to save.</code></pre>
      </div>
      <p>Open the saved item yourself. Then start a fresh chat with access to the folder and use the resume prompt above. Expect “Friday” and “choose a room”. If it invents a venue, ask it to quote the supporting line. If it cannot find Friday, check the folder and revision before copying more conversation.</p>
      <p>For a reproducible test with local files, try <a href="#first-answer">the same handoff with citations</a>. To choose a procedure, browse the <a href="#skills-active">skill examples</a>.</p>

      <h2>Growing to multiple tasks and teammates</h2>
      <ul>
        <li>Keep separate notes for each task and link the active ones from <code>CONTEXT</code>.</li>
        <li>Keep personal notes separate from shared files. Ask your team to review changes to shared rules before adopting them. See the <a href="#team-mode">team guide</a>.</li>
      </ul>

      <h2 data-slug="when-you-want-more-optional">Optional tools</h2>
      <p>For offline search and checks, use the <a href="#quickstart">command-line tools</a>, the portable <code>wayslate.pyz</code> file or an MCP client with the same workspace.</p>
      <ul>
        <li><strong>Level 2 (CLI):</strong> Run <code>wayslate start</code> to add local offline search (<code>wayslate ask</code>), secret scanning on lessons (<code>wayslate learn</code>), and 35 active skills + 99 catalog skills.</li>
        <li><strong>Level 3 (Power &amp; Teams):</strong> Enable deterministic <code>CONTEXT.toml</code> routing, cooperative Git branches, privacy projection, and 8 replay invariants.</li>
      </ul>
    `
  },

  "first-answer": {
    group: "GETTING STARTED",
    title: "Verify your first answer",
    lead: "Save a decision, cite it in an answer, then change the source and watch the old citation fail. You can run this exercise without an AI account.",
    html: `
      <h2>1. Create an isolated workspace</h2>
      <p>Use a fresh Bash or Zsh terminal with <a href="#quickstart">Wayslate installed</a>, Python 3.11+ and Git. Run all steps in that terminal. This example uses temporary files, leaves client directories alone and disables optional embedding requests for this shell.</p>
      <div class="code-block" data-example="demo">
        <div class="code-head"><span>Create the demo folder</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>demo=$(mktemp -d) &amp;&amp; printf '%s\\n' "$demo"</code></pre>
      </div>
      <p>Continue only if you see a new directory path. Keep it for cleanup. The next command puts your personal settings in <code>home</code> and the project files in <code>atlas</code>.</p>
      <div class="code-block" data-example="setup">
        <div class="code-head"><span>Set up Atlas</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>export WAYSLATE_HOME="$demo/home"
unset WAYSLATE_EMBED_URL
wayslate start "$demo/atlas" --name Atlas --owner Sam --yes --no-sync --minimal</code></pre>
      </div>
      <p>Look for <code>WAYSLATE_CHECK=PASS</code> and a project entry point ending in <code>atlas/AI_BOOTSTRAP.md</code>. The minimal layout skips deployment metadata and templates. The wizard registers Atlas as a shared search root. Use only the sample data here.</p>
      <h2>2. Find one decision</h2>
      <div class="code-block" data-example="query">
        <div class="code-head"><span>Write a source and retrieve it</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>printf '%s\\n' 'The lanternfish rehearsal is on Friday.' &gt; "$demo/atlas/schedule.md"
wayslate index update
wayslate ask lanternfish --shared --json</code></pre>
      </div>
      <p>Look inside <code>chunks</code> for <code>schedule.md</code>, status <code>CURRENT</code> and the sentence about Friday. <code>ask</code> returns source passages. You or your assistant write the answer. The file is outside Git, so its citation identifies the file bytes.</p>
      <h2>3. Check the answer</h2>
      <p>Each claim ends with a bracketed citation before the period. The example uses the unique <code>short_ref</code> for the exact line above, including its final newline. If yours differs, use the full <code>citation</code> from your result. Keep <code>answer.md</code> outside the indexed folder so it cannot become its own evidence.</p>
      <div class="code-block" data-example="check">
        <div class="code-head"><span>Validate against the last shared result</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>printf '%s\\n' 'The rehearsal is on Friday [atlas:schedule.md:L1-L1@wt-c8acaf31].' &gt; "$demo/answer.md"
wayslate ask --shared --check "$demo/answer.md"</code></pre>
      </div>
      <p>Expect <code>"citations_valid": true</code> and <code>"semantic_support": "NOT_EVALUATED"</code>. Try substituting “Sunday” in the answer while keeping the reference. The check can still pass. Compare every claim with the actual passage before relying on it.</p>
      <h2>4. Invalidate the evidence</h2>
      <div class="code-block" data-example="stale">
        <div class="code-head"><span>Expected failure after an edit</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>printf '%s\\n' 'The lanternfish rehearsal is on Monday.' &gt; "$demo/atlas/schedule.md"
wayslate ask --shared --check "$demo/answer.md"</code></pre>
      </div>
      <p>Expect <code>citations_valid</code> to be false and exit code 1. The checker reads the source again even before an index update. Refresh, then ask again.</p>
      <div class="code-block" data-example="recover">
        <div class="code-head"><span>Recover the new evidence</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate index update
wayslate ask lanternfish --shared --json</code></pre>
      </div>
      <p>Replace Friday with Monday and replace the bracketed value with the new citation. Run <code>wayslate ask --shared --check "$demo/answer.md"</code> again. Both the new date and a passing check matter.</p>
      <h2>Finish the exercise</h2>
      <p>Close this terminal to restore your usual environment. The demo files remain in the temporary directory you printed. Remove just that directory when you finish. Next, <a href="#knowledge">register your own sources</a> or <a href="#troubleshooting">diagnose missing results</a>.</p>
    `
  },

  troubleshooting: {
    group: "GETTING STARTED",
    title: "Troubleshooting",
    lead: "Start with the symptom. Keep the original files and the exact error until you know which workspace, account and settings produced it.",
    html: `
      <h2>Command not found or unrecognized arguments</h2>
      <p>Run <code>command -v wayslate</code> in your shell and <code>wayslate --version</code>. From a checkout, compare <code>./tools/bin/wayslate --version</code>. If they differ, inspect the help for the executable you actually run, down to the subcommand, for example <code>wayslate thread start --help</code>. An IDE can inherit a different PATH. See <a href="#mcp-integration">client setup</a>.</p>
      <h2>My project looks empty</h2>
      <p>Find the “Project entry point” printed by <code>start</code>. For a code project the files may be in a sibling directory ending in <code>-context</code>. Open that folder, read <code>AI_BOOTSTRAP.md</code> and run the following checks there before initializing a second workspace.</p>
      <div class="code-block">
        <div class="code-head"><span>Inspect the selected context folder</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate check . --json
wayslate doctor . --home
wayslate route --root . --check</code></pre>
      </div>
      <p>If routing returns exit 3 for your question, use the exact project ID from <a href="#configuration">CONTEXT.toml</a> with <code>--project</code>. Check for duplicate aliases before trying a wider query. A successful route tells you where to read. Search has its own source list.</p>
      <h2>No chunks or missing results</h2>
      <ol>
        <li>Check <code>wayslate index stats</code>. If the index is missing, run <code>wayslate index build</code>. After editing files or root settings run <code>wayslate index update</code>.</li>
        <li>Inspect <code>config/knowledge.toml</code> in the active home. Resolve relative paths from that home. Check filename case, include and exclude patterns, symlinks and the owner of any nested root.</li>
        <li>Try one distinctive word and <code>--budget 8192 --json</code>. An entire chunk, including metadata, must fit. A shared query also excludes private passages and references to unknown or restricted roots. Keep that filter for exports.</li>
        <li>If a plain sentence disappears, check for text that looks like a qualified file reference. Even a time such as <code>14:00</code> can be interpreted as a root and path. Test a separate synthetic line with “2 pm” before changing your source.</li>
      </ol>
      <h2>STALE or citations_valid is false</h2>
      <p>Confirm the original login, home and audience. Each new question replaces the latest receipt for that login and audience. Re-run the original query, review the current text and copy the citation exactly. Keep <code>--shared</code> on both commands if you used it on the first. See the <a href="#first-answer">failure and recovery exercise</a>.</p>
      <h2>A skill is missing or a patch failed</h2>
      <p>Check <code>wayslate skills list</code> before testing the provider. A catalog entry or pending proposal does not install a skill. If active, inspect <code>wayslate sync --dry-run</code> for conflicting paths. A local entry at the destination is preserved. Review it before making any changes.</p>
      <p>If <code>apply</code> exits 4, inspect tracked edits with <code>git status</code> in the Wayslate home. Finish that work independently. If the approved digest changed, review the new patch. If sync warned after a successful commit, repair the links instead of applying the patch again. See <a href="#skills-overview">skill management</a>.</p>
      <h2>What to include in a bug report</h2>
      <p>Include the version, OS, layout, smallest synthetic input, exact command, expected result, exit code and sanitized output. Remove credentials, machine paths, client config, private source excerpts and pack receipts. If possible, reproduce with <a href="#first-answer">Atlas</a> first.</p>
    `
  },

  about: {
    group: "GETTING STARTED",
    title: "About & Origin",
    lead: "Wayslate is a provider-neutral, storage-agnostic context and learning framework built so value accumulates in your system instead of disappearing when a chat ends.",
    html: `
      <div class="callout invariant">
        <div class="callout-title">MOTTO // TUA SCIENTIA &middot; TUAE LEGES &middot; QUAVIS MENTE</div>
        <p><strong>Your knowledge &middot; Your laws &middot; With any mind.</strong> The value accumulates in your durable system, never inside a single model session.</p>
      </div>

      <h2>The original problem Wayslate solved</h2>
      <p>Wayslate started from a concrete recurring failure in day-to-day AI work: using chat history as project memory breaks as soon as you switch threads, models, or devices. New chats forgot active state, reopened already-resolved decisions, scanned whole repositories blindly, and mixed unverified guesses with live facts.</p>
      <p>The first solution was simple context compression: one compact index and a handful of structured files per project with an explicit source priority (<code>LIVE_SOURCE &gt; NOTES &gt; SUMMARY &gt; CHAT_HISTORY</code>). Over real pressure-testing across engineering operations, non-developer analysis, creative projects, personal organization, and local 27B models, those simple files evolved into a full set of deterministic invariants:</p>
      <div class="code-block">
        <div class="code-head"><span>LINEAGE // CORE INVARIANTS</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>MODEL_MEMORY != PROJECT_MEMORY
CHAT_HISTORY != CURRENT_WORK_STATE
EVIDENCE != AUTHORIZATION
CAPABILITY != AUTHORITY
STATED_BY_OWNER != INFERRED
SHADOW != HIDDEN
AUTOLEARNING != ACCUMULATE_DATA</code></pre>
      </div>

      <h2>One framework across every domain</h2>
      <ul>
        <li><strong>Personal &amp; everyday life:</strong> Budgets, study notes, and life projects where owner statements become <code>CURRENT</code> and AI inferences stay <code>CANDIDATE</code> until confirmed in natural conversation.</li>
        <li><strong>Analysis &amp; business work:</strong> Data, reconciliation, and stakeholder requirements where source records outrank chat memory and learning stays transparent (<code>INTERESTING != LEARNING</code>).</li>
        <li><strong>Creative &amp; authorial projects:</strong> Writing, music, and design where authorial decisions outrank AI drafts (<code>EXPERIMENT != ACCEPTED_CANON</code>).</li>
        <li><strong>Software, infrastructure &amp; teams:</strong> Deterministic routing, cooperative branches, privacy projection, local executors, and verified readback.</li>
      </ul>

      <h2>Team safeguards in 0.17.0</h2>
      <p>Wayslate is the primary generic framework. Its predecessor ai-context is historical. Work deployments may import reviewed releases internally. No work content, metadata or lessons flow back.</p>
      <p>Use <a href="#cli-reference">wayslate rules explain</a> to check private methods such as report order. The project must permit each choice. The catalog covers report tone, length, detail level, step order, clarifying questions and language, and a project may declare its own closed-list methods. Project rules always win. Keep warnings private and require human review before promoting a method.</p>
      <p>For read-only products, use <code>wayslate gate</code> through a trusted broker. Confirm branch and operation separately. Each approval expires in five minutes and covers one scoped action. Keep direct write access away from the agent. <code>wayslate gate guard</code> is an optional pre-tool hook that denies agent edits to approval state, Git hooks and workspace settings, and <code>gate approve</code> refuses to run inside an agent session. Commit footers such as "Generated with" are blocked even after an emoji or link. <a href="https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard">Hook setup</a></p>

      <h2>Status and licensing</h2>
      <p>Wayslate is at <strong><code>0.17.1</code> (CLI with companion <code>&lt;project&gt;-context</code> layout for code repos, workstation-path privacy lint, passive update detection, <code>wayslate rollout</code>, hardened MCP <code>2025-03-26</code> server, executable BYO-Storage drivers, and portable <code>wayslate.pyz</code>)</strong>, published under the <strong>Apache License 2.0</strong> (<code>LICENSE</code> / <code>NOTICE.md</code>). Commercial team/enterprise support and curated domain skill packs are offered separately.</p>

      <h2>Support and enterprise contact</h2>
      <ul>
        <li><strong>Support development:</strong> <a class="inline-link" href="https://ko-fi.com/raveneibu" target="_blank" rel="noopener">Ko-fi (USD / International)</a> and <a class="inline-link" href="https://cafecito.app/raveneibu" target="_blank" rel="noopener">Cafecito (ARS / Argentina)</a>.</li>
        <li><strong>Enterprise and team licensing:</strong> For commercial licensing, custom storage connectors, team rollout, or domain skill packs, email <a class="inline-link" href="mailto:arcemartinez.agustin@gmail.com?subject=Wayslate%20Enterprise%20Inquiry">arcemartinez.agustin@gmail.com</a>.</li>
      </ul>
    `
  },

  quickstart: {
    group: "GETTING STARTED",
    title: "CLI quickstart",
    lead: "One command sets up your personal home, universal core rules, personal rules file, skills, and project adapters.",
    html: `
      <h2>Prerequisites</h2>
      <ul>
        <li><strong>Python 3.11+:</strong> The CLI, governance tools, and retrieval index use only the Python standard library.</li>
        <li><strong>Git:</strong> Optional for local-only or Google Drive workflows; required for applying patches and PR-reviewed team mode.</li>
      </ul>

      <h2>1. Install the CLI</h2>
      <p>Install directly from PyPI with zero runtime dependencies (no cloning required):</p>
      <div class="code-block">
        <div class="code-head"><span>PIPX (RECOMMENDED)</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>pipx install wayslate</code></pre>
      </div>
      <div class="code-block">
        <div class="code-head"><span>UV TOOL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>uv tool install wayslate</code></pre>
      </div>
      <div class="code-block">
        <div class="code-head"><span>EDITABLE / DIRECT FROM CHECKOUT</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>pip install -e .
./tools/bin/wayslate --help</code></pre>
      </div>

      <h2>2. Run the guided wizard</h2>
      <p>For a trial without provider changes, use the <a href="#first-answer">isolated exercise</a>. For your own project, choose the target folder first. By default the wizard connects skills to providers and registers the context folder with <code>visibility = "shared"</code> in the local index. This makes its Markdown eligible for shared packs. Review the contents before exporting one.</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>wayslate start ~/my-project</code></pre>
      </div>
      <p>The wizard asks up to five questions: your name, your preferred language (<code>auto</code> replies in the language you write), your project name, solo or team mode, and (when a new code workspace is detected) whether to keep context in a separate <code>&lt;project&gt;-context</code> folder or inline. In one pass it performs four steps:</p>
      <ol>
        <li>Creates <code>~/.wayslate</code> with universal <code>rules/core.md</code>, your personal <code>rules/user.md</code>, 35 active skills, and a 99-skill MIT catalog.</li>
        <li>Symlinks active skills into your configured AI clients (customizable in <code>config/providers.toml</code>).</li>
        <li>Writes <code>AI_BOOTSTRAP.md</code>, provider adapters (<code>AGENTS.md</code>, <code>CLAUDE.md</code>, <code>GEMINI.md</code>), <code>CONTEXT.toml</code>, <code>context.md</code>, and <code>deployment.json</code> into the target context workspace (a separate sibling <code>&lt;project&gt;-context</code> folder for code repositories, or inline for personal/non-code folders).</li>
        <li>Builds the local SQLite FTS5 knowledge index and verifies the layout with <code>wayslate check</code>.</li>
      </ol>

      <p>Open the printed project entry point. Use <code>--layout inline</code> to keep the files together or <code>--context-repo PATH</code> for a separate folder outside the source tree. Add <code>--no-sync</code> to defer provider changes or <code>--minimal</code> to omit templates and deployment metadata.</p>
      <h2>Non-interactive setup</h2>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>wayslate start ~/my-project --yes --owner "Sam" --name "My Project" --language auto --mode solo</code></pre>
      </div>

      <h2>The four daily commands</h2>
      <p>Open your preferred AI client or local model in your project folder after setup. Day-to-day work uses four commands:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Command</th><th>What it does</th></tr></thead>
          <tbody>
            <tr><td><code>wayslate start [DIR]</code></td><td>Initialize your personal home and attach Wayslate to a project or folder.</td></tr>
            <tr><td><code>wayslate ask "question"</code></td><td>Build a cited, freshness-checked context pack from your storage.</td></tr>
            <tr><td><code>wayslate learn slug &lt; note.md</code></td><td>Save a verified lesson into <code>learning/inbox/</code> without auto-applying it.</td></tr>
            <tr><td><code>wayslate check [DIR]</code></td><td>Run read-only manifest, routing, lint, and semantic doctor checks.</td></tr>
          </tbody>
        </table>
      </div>
    `
  },

  installation: {
    group: "GETTING STARTED",
    title: "Installation & Home Layout",
    lead: "Where Wayslate stores rules, active skills, the inactive catalog, lessons, and rebuildable caches.",
    html: `
      <h2>Setting WAYSLATE_HOME</h2>
      <p>Install the stdlib-only package directly from PyPI with <code>pipx install wayslate</code> or <code>uv tool install wayslate</code> (bundles core rules, contracts, templates, skills, and replay fixtures), or run <code>pip install -e .</code> inside a local clone for development. Your personal hub defaults to <code>~/.wayslate</code>; point <code>WAYSLATE_HOME</code> to any directory (Git repo, NAS mount, or cloud-synced folder).</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>export WAYSLATE_HOME="$HOME/.wayslate"
wayslate init-home
wayslate sync --dry-run
wayslate doctor . --home</code></pre>
      </div>

      <p>When Git is available, initialization attempts to commit newly created home files. If you see a warning, inspect the home with <code>git status</code> before using <code>apply</code>. Use a dedicated private directory. A synced folder can expose indexed text and receipts even when Git ignores them.</p>
      <h2>Home directory structure</h2>
      <div class="code-block">
        <div class="code-head"><span>LAYOUT</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>~/.wayslate/
├── config/
│   ├── humans.toml          # Optional language override (default: auto)
│   ├── providers.toml       # Skill directories and session log paths
│   └── knowledge.toml       # Registered source roots / storage caches
├── rules/
│   ├── core.md              # Universal baseline (portable across updates)
│   ├── user.md              # Personal rules evolved from approved lessons
│   └── AGENTS.md            # Entry adapter referencing core.md + user.md
├── skills/                  # 35 active skills linked into AI providers
├── catalog/                 # 99 inactive MIT skills (activate on demand)
├── learning/
│   ├── inbox/               # Unreviewed lessons from wayslate learn
│   ├── proposals/           # Patches waiting for human approval
│   ├── decisions/           # Review history
│   ├── applied/             # Approved and applied history
│   └── routing.jsonl        # Model routing audit log
└── .wayslate-state/         # Index, pack receipts, locks and goal state</code></pre>
      </div>

      <div class="callout tip">
        <div class="callout-title">IDEMPOTENT RE-RUNS</div>
        <p>Re-running <code>wayslate init-home</code> preserves your customized <code>rules/user.md</code> and custom skills. It creates only missing files.</p>
      </div>
    `
  },

  "proactive-loop": {
    group: "CORE CONCEPTS",
    title: "Per-Turn Loop & Auto-Skills",
    lead: "Continue tomorrow in any AI provider, with per-turn context updates, automatic language detection, proactive self-learning, and auto-skills active by default.",
    html: `
      <div class="callout invariant">
        <div class="callout-title">What a saved update looks like</div>
        <p>After a decision, ask the assistant to read back the changed lines in <code>CONTEXT</code>. The instructions guide an assistant with access to your files. If the chat is read-only, save the proposed edit yourself. Installing the CLI alone does not run a background recorder.</p>
      </div>

      <h2>How every turn works</h2>
      <div class="code-block">
        <div class="code-head"><span>LOOP // PER-TURN CONTINUITY</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>1. ENTRY       Read AI_BOOTSTRAP + RULES + CONTEXT (only the active scope)
2. LANGUAGE    Detect your language automatically (default: auto); global rules stay in English
3. WORK        Answer or execute using live storage with citations
4. TURN DELTA  Check CONTEXT freshness and update status/blockers/next-step in place.
               If storage is read-only (CHAT_ONLY), emit a copy-ready delta (TASK_CHECKPOINT_BLOCKED).
               If trivial read-only Q&amp;A -&gt; write nothing (NO-OP).
5. PROACTIVE   Notice a correction, preference, or repeated workflow (2+ times)?
   IMPROVE     Offer in plain language to save it to RULES or forge/update a SKILL.</code></pre>
      </div>

      <h2>Real user cases</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Case</th><th>Setup</th><th>How Wayslate behaves</th></tr></thead>
          <tbody>
            <tr><td><strong>Single provider</strong></td><td>One web chat, one IDE assistant, or one local Ollama model</td><td>When a thread hits its limit or you return tomorrow, a new chat reads yesterday&rsquo;s last turn delta from <code>CONTEXT</code> and continues immediately.</td></tr>
            <tr><td><strong>Multiple providers</strong></td><td>Web chat + OpenCode + Copilot + OpenRouter + local 27B model</td><td>Switch providers between morning and afternoon or switch models per task. Give each assistant access to the same <code>AI_BOOTSTRAP</code>, <code>CONTEXT</code>, <code>RULES</code>, and <code>SKILLS</code>.</td></tr>
            <tr><td><strong>Any language</strong></td><td>English, Spanish, Chinese, Japanese, French, or multilingual teams</td><td>Global core rules stay in English. Write in Spanish and the agent works in Spanish; write in Chinese and it works in Chinese, with zero manual setup.</td></tr>
            <tr><td><strong>Easy solo default</strong></td><td>Everyday personal or solo work</td><td>Self-learning and auto-skills run proactively in plain conversation. After approval, verify the saved file or copy the proposed text into it.</td></tr>
            <tr><td><strong>Advanced &amp; teams</strong></td><td>Power users, shared repos, or regulated teams</td><td>Turn on promotion gates: candidates enter <code>learning/inbox/</code>, pass steward review or PR (<code>wayslate review</code> / <code>wayslate apply</code>), and can promote into shared or upstream repositories.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Proactive auto-skills</h2>
      <ul>
        <li><strong>Detect repetition:</strong> When a multi-step task repeats twice (monthly reconciliation, release checks, report formatting), the agent offers to activate a catalog skill or forge a new one.</li>
        <li><strong>Improve on friction:</strong> Right after a skill misses a step or needs a correction, the agent offers to patch that skill so the fix sticks.</li>
        <li><strong>Retire bloat:</strong> Unused skills are proposed for retirement to <code>catalog/retired/</code> so context stays lean.</li>
      </ul>
    `
  },

  "execution-modes": {
    group: "CORE CONCEPTS",
    title: "Execution Modes & Privacy Presets",
    lead: "Wayslate adapts to chat-only users, cloud API routers, local executors, and air-gapped local LLMs under one consistent model.",
    html: `
      <h2>Supported execution modes</h2>
      <p>Every person has a different hardware setup, technical background, and privacy boundary. Wayslate separates durable context from execution backends (<code>core/EXECUTION_TOPOLOGY.md</code>) so the same rules run across all six modes:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Mode</th><th>How it runs</th><th>Best fit</th></tr></thead>
          <tbody>
            <tr><td><code>CHAT_ONLY</code></td><td>Web or app chat with connectors or file upload, zero terminal.</td><td>Everyday personal work, budgets, study notes, Google Docs, Notion.</td></tr>
            <tr><td><code>CLOUD_ONLY</code></td><td>Hosted cloud models or routers (OpenRouter, web chats, IDE agents).</td><td>Fast cloud reasoning with no local GPU required.</td></tr>
            <tr><td><code>CLI_AND_IDE</code></td><td>Local agent CLIs or IDE extensions (OpenCode, Copilot, custom CLIs).</td><td>Code, scripts, and local repository verification.</td></tr>
            <tr><td><code>LOCAL_EXECUTOR</code></td><td>Local deterministic scripts and sandboxes paired with local or cloud reasoning.</td><td>Verified tests, private network checks, and strict execution bounds.</td></tr>
            <tr><td><code>LOCAL_ONLY</code></td><td>Local runtimes (<code>llama.cpp</code>, Ollama, vLLM) tested down to a 27B quantized floor.</td><td>Offline, air-gapped, or zero-cloud-retention environments.</td></tr>
            <tr><td><code>HYBRID</code></td><td>Mix local scripts, small local triage, specialist cloud reasoning, and cross-review.</td><td>Cost-controlled engineering and multi-domain teams.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Privacy and cost presets</h2>
      <ul>
        <li><code>PRIVACY_FIRST</code>: Zero cloud exposure for sensitive scopes; forces local or air-gapped execution.</li>
        <li><code>LOCAL_FIRST</code>: Prefers local scripts and local models; cloud fallback requires explicit approval.</li>
        <li><code>COST_FIRST</code>: Maximizes deterministic code, local models, and flat-rate tools while capping metered API spend.</li>
        <li><code>BALANCED</code>: Fast/local models for classification and extraction (<code>L2</code>), larger models for complex synthesis (<code>L3</code>).</li>
        <li><code>QUALITY_FIRST</code>: Routes complex <code>L3</code> reasoning to top-tier models regardless of cost plane.</li>
        <li><code>CLOUD_FIRST</code>: Offloads inference completely when local compute is unavailable.</li>
      </ul>

      <h2>Five execution layers</h2>
      <p>Wayslate applies <code>LOWEST_SUFFICIENT_LAYER_WINS</code> so deterministic checks run before invoking larger models:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Layer</th><th>Executor</th><th>Examples</th></tr></thead>
          <tbody>
            <tr><td><strong>L0</strong></td><td>Deterministic code</td><td>Schema checks, hashing, Git, linters, arithmetic, privacy projection.</td></tr>
            <tr><td><strong>L1</strong></td><td>Deterministic scaffold</td><td>Templates, <code>CONTEXT.toml</code> routing, structured generators.</td></tr>
            <tr><td><strong>L2</strong></td><td>Bounded semantics</td><td>Small/local models handling triage, extraction, or scoped edits.</td></tr>
            <tr><td><strong>L3</strong></td><td>Semantic specialist</td><td>Larger reasoning models handling design, synthesis, or hard debugging.</td></tr>
            <tr><td><strong>L4</strong></td><td>Human authority</td><td><code>HUMAN_GATE</code> approvals, rule promotions, canonical merges, releases.</td></tr>
          </tbody>
        </table>
      </div>
    `
  },

  "core-rules": {
    group: "CORE CONCEPTS",
    title: "Core Rules vs. User Rules",
    lead: "A compact universal baseline ships out of the box, while your personal working rules accumulate from approved lessons.",
    html: `
      <h2>Three-tier rule precedence</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Layer</th><th>File</th><th>Owner</th><th>Scope</th></tr></thead>
          <tbody>
            <tr><td><strong>1. Core Rules</strong></td><td><code>$WAYSLATE_HOME/rules/core.md</code></td><td>Wayslate baseline</td><td>Universal invariants for any person, domain, and model.</td></tr>
            <tr><td><strong>2. User Rules</strong></td><td><code>$WAYSLATE_HOME/rules/user.md</code></td><td>You</td><td>Standing habits distilled from verified lessons and approved by you.</td></tr>
            <tr><td><strong>3. Project Rules</strong></td><td><code>AI_BOOTSTRAP.md</code></td><td>Each workspace</td><td>Domain or team constraints. Stricter project rules override lower tiers.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>The 9 universal core rules</h2>
      <ol>
        <li><strong>Language:</strong> Global rules, skills, and inter-agent briefs stay in English. Default to <code>auto</code> language detection so the AI replies in whatever language you write. Leave workspace files in their declared language.</li>
        <li><strong>Route before loading:</strong> Read <code>AI_BOOTSTRAP.md</code> and <code>CONTEXT.toml</code> (or <code>CONTEXT</code>) first, then load the smallest sufficient scope.</li>
        <li><strong>Evidence vs. authorization:</strong> Start technical tasks in <code>MODE = AUDIT</code>. Enter <code>MODE = IMPLEMENT</code> only with bounded human approval, and keep <code>CLAIM_STRENGTH &lt;= EVIDENCE_STRENGTH</code>.</li>
        <li><strong>Plan before state changes:</strong> Verify facts, classify risk, dry-run when possible, and ask for human approval before high-risk or irreversible mutations.</li>
        <li><strong>Proactive turn-by-turn continuity:</strong> On every material turn (decision, status, blocker, artifact, next step), update <code>CONTEXT</code> before closing so tomorrow&rsquo;s chat in any AI resumes cleanly. Write nothing on trivial Q&amp;A.</li>
        <li><strong>Proactive self-learning and auto-skills:</strong> Surface lessons, preferences, and repeated workflows (2+ times) directly in conversation (<code>SHADOW != HIDDEN</code>). In easy solo default, confirm in plain language; in advanced or team mode, stage proposals and apply via <code>wayslate apply</code> or PR.</li>
        <li><strong>Privacy and secret hygiene:</strong> Keep credentials and personal identifiers out of shared or public storage. Run <code>wayslate privacy-check</code> before exporting evidence.</li>
        <li><strong>Independent verification:</strong> Run deterministic tools (<code>wayslate check</code>, <code>wayslate replay</code>, project tests) first, and cross-review changes with an independent model when risk justifies it.</li>
        <li><strong>Model routing discipline:</strong> Pick the lowest sufficient layer and model (<code>wayslate plan</code>). Ask before escalating to a more expensive tier.</li>
      </ol>
    `
  },

  routing: {
    group: "CORE CONCEPTS",
    title: "Deterministic Routing",
    lead: "Resolve projects, storage mounts, and task files offline before an AI starts searching.",
    html: `
      <h2>CONTEXT.toml as an offline router</h2>
      <p>Wayslate uses a declarative <code>CONTEXT.toml</code> registry validated by <code>tools/route_context.py</code> so agents load exact entry files instead of scanning entire trees.</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code># From the root of the Wayslate checkout
wayslate route --root examples/team --check
wayslate route --root examples/team --project billing-api
wayslate route --root examples/team --query "invoice-idempotency"</code></pre>
      </div>

      <h2>Fail-closed exit codes</h2>
      <div class="callout invariant">
        <div class="callout-title">INVARIANT // NO GUESSING ON UNKNOWN OR AMBIGUOUS NAMES</div>
        <p>When a project ID is unknown or a query matches multiple entries, <code>wayslate route</code> exits with code <code>3</code> and lists the matching candidates.</p>
      </div>

      <h2>Multiple tasks inside one project</h2>
      <p>Each project can declare <code>task_glob</code> (for example <code>projects/ops/tasks/*.md</code> or self-contained <code>projects/ops/tasks/*/current.md</code>). <code>wayslate route</code> matches both numeric tickets (<code>#11208</code>) and alphanumeric task slugs (<code>dns-migration</code>) from frontmatter and loads only that task&rsquo;s canonical capsule, never all tasks at once. For parallel, paused, forked, or merged tasks within one project, use <code>wayslate thread</code> (<code>start</code>, <code>pause</code>, <code>resume</code>, <code>fork</code>, <code>join</code>, <code>block</code>, <code>supersede</code>, <code>list</code>).</p>

      <h2>Bounded discovery</h2>
      <p><code>wayslate discover --root PATH --max-depth 3 --max-files 200</code> scans within explicit limits and emits enrollment candidates only. It never modifies <code>CONTEXT.toml</code> automatically.</p>

      <h2>The 5-level discovery ladder</h2>
      <p>Specified in <code>core/DISCOVERY_ROUTING.md</code>, Wayslate follows <code>ROUTE BEFORE SEARCH &rarr; KNOWN ROUTE BEFORE DISCOVERY &rarr; NARROW BEFORE BROAD &rarr; RUNTIME LAST</code>:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Level</th><th>Scope</th><th>Stop Condition</th></tr></thead>
          <tbody>
            <tr><td><strong>Level 0</strong></td><td>Fact already grounded in current context</td><td>Identity and authority are already proven.</td></tr>
            <tr><td><strong>Level 1</strong></td><td>Exact registered document, route, or index</td><td><code>CONTEXT.toml</code> route answers the question.</td></tr>
            <tr><td><strong>Level 2</strong></td><td>Exact-key search inside the owning surface</td><td>Symbol, config key, or exact ID found.</td></tr>
            <tr><td><strong>Level 3</strong></td><td>Narrow structural discovery</td><td>Directory, include chain, or config relation resolved.</td></tr>
            <tr><td><strong>Level 4</strong></td><td>Bounded read-only runtime/source corroboration</td><td>Used only when static source cannot answer runtime state.</td></tr>
            <tr><td><strong>Level 5</strong></td><td>Broad discovery</td><td>Last resort when Levels 0-4 cannot resolve the question.</td></tr>
          </tbody>
        </table>
      </div>
    `
  },

  gates: {
    group: "CORE CONCEPTS",
    title: "Evidence & Freshness Gates",
    lead: "Deterministic checks that block stale writes, ungrounded claims, and silent cost escalation.",
    html: `
      <h2>Invariants enforced in code</h2>
      <div class="code-block">
        <div class="code-head"><span>INVARIANTS</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>MODEL_MEMORY != PROJECT_MEMORY
CHAT_HISTORY != CURRENT_WORK_STATE
CLAIM_STRENGTH &lt;= EVIDENCE_STRENGTH
CANDIDATE != ACCEPTED
PUBLISHED != ADOPTED != REPLAY_VERIFIED</code></pre>
      </div>

      <h2>Freshness gate &amp; freshness classes</h2>
      <p>Before applying a change or declaring current state, Wayslate compares the expected revision token (<code>git_commit_sha</code>, <code>drive_revision_id</code>, <code>http_etag</code>, <code>s3_version_id</code>, or <code>content_sha256</code>) against live storage. Any mismatch returns <code>STALE_EXTERNAL_AUTHORITY</code> and blocks the write. Durable facts are tagged into four freshness classes:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Class</th><th>Examples</th><th>Verification Rule</th></tr></thead>
          <tbody>
            <tr><td><code>STABLE</code></td><td>Standing rules, architecture contracts, JSON schemas</td><td>Valid until explicitly superseded.</td></tr>
            <tr><td><code>REVISION_BOUND</code></td><td>Code behavior, docs, index chunks</td><td>Bound to exact commit SHA or <code>@worktree-&lt;sha256&gt;</code>.</td></tr>
            <tr><td><code>RUNTIME_SNAPSHOT</code></td><td>Process state, deployment version, service health</td><td>Valid only for the observed timestamp and host.</td></tr>
            <tr><td><code>VOLATILE</code></td><td>Mutable queues, live balances, external APIs</td><td>Fails closed without a current identity-bound observation.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Evidence claim gate &amp; factual domain separation</h2>
      <p>Wayslate enforces strict separation across six factual domains: <code>REQUIREMENT != SOURCE != GIT_BRANCH != DEPLOYMENT != ACTIVE_RUNTIME != OBSERVED_EFFECT</code>. It blocks promoting a weaker claim (such as an administrative deployment report) to a stronger claim (such as active runtime verification) until direct readback evidence exists. Missing evidence layers are listed explicitly. See <a class="inline-link" href="#threads-handoffs">Threads, Handoffs &amp; Replay</a> for all 8 replay invariants.</p>

      <h2>Behavioral replay harness</h2>
      <p><code>wayslate replay</code> executes 8 canonical adversarial cases: authority separation, stale external freshness, evidence claim gate, privacy boundary compaction, terminal safety stop handoff, silent expensive fallback block, optimistic reconcile conflict, and cross-user ACL isolation.</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>wayslate replay --json</code></pre>
      </div>
    `
  },

  learning: {
    group: "CORE CONCEPTS",
    title: "Self-Learning & Promotion",
    lead: "Proactive self-learning and auto-skills are on by default for easy everyday use, with opt-in promotion gates for advanced users and teams.",
    html: `
      <h2>Easy default vs. advanced promotion</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Mode</th><th>How learning applies</th><th>Who uses it</th></tr></thead>
          <tbody>
            <tr><td><strong>Default (Easy / Solo)</strong></td><td>Proactive in natural conversation (<code>SHADOW != HIDDEN</code>). The agent spots a lesson, preference, or repeated task and asks in plain language; saying &ldquo;yes&rdquo; saves it to <code>RULES</code> or <code>SKILLS</code>.</td><td>Everyday users, chat-only setups, solo workspaces.</td></tr>
            <tr><td><strong>Advanced / Team (Promotion)</strong></td><td><code>wayslate learn</code> writes to <code>learning/inbox/</code>, <code>wayslate review</code> triages inbox lessons into <code>learning/decisions/</code>, distilled patches enter <code>learning/proposals/*.patch</code>, humans apply via <code>wayslate apply</code> or PR merge, and steward review promotes reusable findings upward.</td><td>Power users, multi-user teams, shared repositories.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>The CLI promotion lifecycle (Advanced)</h2>
      <div class="code-block">
        <div class="code-head"><span>FLOW</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>Work &rarr; wayslate learn &rarr; learning/inbox/
     &rarr; review / distill &rarr; learning/proposals/*.patch
     &rarr; human approval &rarr; wayslate apply &rarr; rules/user.md or skills/
     &rarr; optional promotion &rarr; shared team repo or upstream framework
     &rarr; wayslate skills usage &rarr; retire unused skills to catalog/retired/</code></pre>
      </div>

      <h2>Capture and review a lesson</h2>
      <p>A schedule change belongs in the project. A repeatable check for stale schedules may deserve a lesson. Run this in an initialized home. It saves the note and attempts a local Git commit.</p>
      <div class="code-block">
        <div class="code-head"><span>Capture a reusable check</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>printf '%s\\n' 'After a schedule edit, refresh the index and verify the new citation.' | wayslate learn schedule-check</code></pre>
      </div>
      <p>Copy just the filename from the printed inbox path, including <code>.md</code>. Identical content returns <code>NOOP</code>. The inbox holds raw lessons, while <code>review list</code> shows nominated candidates.</p>
      <div class="code-block">
        <div class="code-head"><span>Nominate for project review</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>lesson="REPLACE_WITH_INBOX_FILENAME.md"
wayslate review nominate "$lesson" --origin HUMAN_NOMINATED --ownership-level PROJECT --severity LOW
wayslate review list</code></pre>
      </div>
      <p>Use the returned <code>candidate_id</code> with <code>wayslate review history ID</code>. Nomination and decisions leave the lesson in place. A maintainer prepares a patch separately. To bind a promotion decision to its bytes, use <code>wayslate review decide ID APPROVE_FOR_PROMOTION --patch PATCH --reason "Verified against both schedules"</code>, then <code>wayslate apply PATCH --candidate ID</code> after review. Replace ID and PATCH with the actual values. An edited patch needs fresh approval.</p>
      <p>For a worked example of proposing and applying a skill, see <a href="#skills-overview">skill management</a>.</p>

      <h2>Secret scanning on lesson capture</h2>
      <p><code>wayslate learn</code> scans stdin before writing to <code>learning/inbox/</code>. Suspected tokens, API keys, or private keys fail closed with exit code <code>3</code> and line numbers.</p>
    `
  },

  "storage-overview": {
    group: "STORAGE CONNECTORS",
    title: "BYO-Storage Overview",
    lead: "Store Wayslate context, documents, spreadsheets, and rules in any backend supported by a storage connector.",
    html: `
      <div class="callout invariant">
        <div class="callout-title">ARCHITECTURAL PRINCIPLE // BYO-STORAGE</div>
        <p>Git is Wayslate&rsquo;s reference backend for code and pull requests. Personal finance on Google Drive, CAD folders on a local NAS, Obsidian vaults, Dropbox, SharePoint, Notion, Confluence, Airtable, and S3 buckets plug into the same Wayslate core.</p>
      </div>

      <h2>What works with the included drivers?</h2>
      <p>The Python <code>open_connector</code> function handles <code>local_fs</code>, <code>obsidian_vault</code> and checked-out <code>git</code> folders as local files. It also supports <code>nextcloud_webdav</code>. A Git URL can describe the project, but the local driver needs a directory on disk. For Drive, S3 and other services, connect your own client or provide an export.</p>
      <p>A manifest describes intended behavior. Saving one does not sign you in, grant file access or sync documents. Test with a synthetic document first. Read its current revision, propose an edit and check that the original stays unchanged until approval. If the source changed in the meantime, read it again before applying anything.</p>
      <h2>Six connector primitives</h2>
      <p>Every storage backend is declared with <code>contracts/storage-connector.schema.json</code> (<code>wayslate-storage-connector/v1</code>) and maps six deterministic operations:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Primitive</th><th>Responsibility</th><th>Guarantee</th></tr></thead>
          <tbody>
            <tr><td><code>list(root, filter)</code></td><td>Enumerate declared surfaces within explicit bounds.</td><td>No unbounded whole-drive scans.</td></tr>
            <tr><td><code>read(locator)</code></td><td>Read Markdown or structured exports (CSV/Sheet view) with exact locator.</td><td>Citations include locator and revision token.</td></tr>
            <tr><td><code>stat_revision(locator)</code></td><td>Return backend revision token (<code>SHA</code>, <code>revisionId</code>, <code>ETag</code>, <code>sha256</code>).</td><td>Freshness gate blocks stale writes.</td></tr>
            <tr><td><code>stage_proposal(proposal)</code></td><td>Write candidate edits or lessons into a staging surface.</td><td>Live files stay untouched until approved.</td></tr>
            <tr><td><code>commit_approved(id, rev)</code></td><td>Apply a human-approved change with expected revision check and readback.</td><td><code>CLAIM_STRENGTH &lt;= EVIDENCE_STRENGTH</code>.</td></tr>
            <tr><td><code>sync_cache(dir)</code></td><td>Mirror read-only exports into <code>.wayslate-state/</code> for local FTS5 search.</td><td>Derived index stays rebuildable.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>MCP convergence and storage analogues</h2>
      <p>Many modern AI clients (OpenCode, GitHub Copilot, OpenRouter agents, web/desktop chats, IDE assistants, and local MCP hosts) support the <strong>Model Context Protocol (MCP)</strong> alongside local filesystem tools (exact transport and authentication depend on the client and connector). Wayslate uses those existing connectors instead of bundling custom cloud SDKs. Any storage works as long as it maps these workspace roles:</p>

      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Wayslate Surface</th><th>Git (Reference)</th><th>Cloud Drives (Drive / Dropbox / SharePoint)</th><th>Wikis (Notion / Confluence)</th><th>Tables (Airtable)</th></tr></thead>
          <tbody>
            <tr><td><strong>Entry</strong></td><td><code>AI_BOOTSTRAP.md</code></td><td><code>AI_BOOTSTRAP.md</code> / pinned Doc</td><td>Pinned root page</td><td><code>meta</code> table</td></tr>
            <tr><td><strong>Router</strong></td><td><code>CONTEXT.toml</code></td><td>Folder index / <code>CONTEXT.toml</code></td><td>Root database / page tree</td><td>Registry table</td></tr>
            <tr><td><strong>Freshness</strong></td><td><code>git_commit_sha</code></td><td><code>drive_revision_id</code> / <code>ETag</code></td><td><code>wiki_page_version</code></td><td><code>record_modified_time</code></td></tr>
            <tr><td><strong>Staging</strong></td><td>Branch + PR / <code>proposals/</code></td><td><code>proposals/</code> folder or draft copy</td><td>Draft page (<code>Candidate</code>)</td><td><code>proposals</code> table</td></tr>
            <tr><td><strong>Human apply</strong></td><td>Merge PR / <code>wayslate apply</code></td><td>Accept or move into live file</td><td>Flip <code>Candidate &rarr; Canonical</code></td><td>Approve row to live table</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Standard connector bindings</h2>
      <ul>
        <li><code>git</code>: Native <code>git</code> CLI and GitHub/GitLab MCP across any client.</li>
        <li><code>google_drive</code>: Official Drive MCP (<code>drivemcp.googleapis.com/mcp/v1</code>) or hosted/stdio Drive connectors.</li>
        <li><code>dropbox</code> and <code>sharepoint_onedrive</code>: Vendor MCP/app connectors (<code>mcp.dropbox.com/mcp</code>, SharePoint connector).</li>
        <li><code>notion</code>, <code>confluence</code>, and <code>airtable</code>: Vendor Streamable HTTP MCP endpoints (<code>mcp.notion.com/mcp</code>, <code>mcp.atlassian.com</code>, <code>mcp.airtable.com/mcp</code>).</li>
        <li><code>local_fs</code>, <code>obsidian_vault</code>, <code>nextcloud_webdav</code>, <code>s3_compatible</code>: Local filesystem tools or stdio MCP servers with SHA-256, ETag, or VersionId checks.</li>
      </ul>
    `
  },

  "storage-git": {
    group: "STORAGE CONNECTORS",
    title: "Git Backend (Reference)",
    lead: "Git storage with commit SHA provenance, companion vs. inline layouts, patch proposals, cooperative user branches, and human PR merges.",
    html: `
      <h2>When to use Git</h2>
      <p>Use the <code>git</code> backend for software repositories, infrastructure-as-code, technical specs, and multi-user team documentation where line-by-line diffs, branches, hooks, and pull requests fit naturally.</p>

      <h2>Companion vs. Inline layout</h2>
      <p>When you run <code>wayslate start ~/my-repo</code> on a code repository (detected via <code>src/</code>, <code>package.json</code>, <code>pyproject.toml</code>, <code>Cargo.toml</code>, <code>go.mod</code>, etc.), Wayslate offers two layouts:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Layout</th><th>Structure</th><th>Best for</th></tr></thead>
          <tbody>
            <tr><td><strong>Companion (default for code)</strong></td><td>Separate <code>&lt;project&gt;-context</code> repository linked via <code>[[sources]]</code> in <code>CONTEXT.toml</code>.</td><td>Keeping application Git history clean while evolving decisions, tasks, and notes freely.</td></tr>
            <tr><td><strong>Inline (default for non-code)</strong></td><td><code>AI_BOOTSTRAP.md</code>, thin adapters (<code>AGENTS.md</code>, <code>CLAUDE.md</code>, <code>GEMINI.md</code>), <code>CONTEXT.toml</code>, and <code>context.md</code> inside the same repo.</td><td>Personal repos, docs-only repos, or teams that want context versioned atomically with code.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Example connector manifest</h2>
      <div class="code-block">
        <div class="code-head"><span>JSON // storage-connector.json</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>{
  "schema_version": "wayslate-storage-connector/v1",
  "connector_id": "core-git",
  "backend_type": "git",
  "domain": "software",
  "root_locator": "git@example.org:team/project.git",
  "approval_mode": "git_pr",
  "write_policy": "propose_only",
  "freshness_token_kind": "git_commit_sha",
  "capabilities": {
    "versioning": true,
    "atomic_cas": true,
    "offline_cache": true,
    "branch_review": true,
    "binary_attachments": false
  },
  "auth": { "mode": "ssh_agent" }
}</code></pre>
      </div>

      <h2>Git safety &amp; team workflow</h2>
      <ul>
        <li><strong>Thin provider adapters:</strong> <code>AGENTS.md</code>, <code>CLAUDE.md</code>, and <code>GEMINI.md</code> each contain one line pointing to <code>AI_BOOTSTRAP.md</code> so rules never duplicate or drift across providers.</li>
        <li><strong>Revision-bound citations:</strong> Committed files cite <code>repo:path:L4-L6@&lt;commit&gt;</code>; dirty or untracked files cite <code>@worktree-&lt;sha256&gt;</code> so stale reads fail closed.</li>
        <li><strong>Cooperative branches:</strong> In team mode, each contributor works on <code>user/&lt;login&gt;</code> guarded by <code>modules/team/tools/cooperative_branch_guard.py</code> and clone-local hooks. See <a class="inline-link" href="#team-mode">Team Cooperative Mode</a>.</li>
      </ul>
    `
  },

  "storage-gdrive": {
    group: "STORAGE CONNECTORS",
    title: "Google Drive (Finance & Docs)",
    lead: "Attach Wayslate to Google Drive for personal finance, spreadsheets, receipts, and documents without Git.",
    html: `
      <h2>Personal finance on Google Drive</h2>
      <p>Monthly budgets, expense sheets, bank CSV exports, tax PDFs, and spending rules usually live in Google Drive so you can edit them from phone or desktop. Use a client with an authorized Drive connector. Check that it can read the intended folder and expose revisions. If it cannot, upload a dated export and review changes manually.</p>

      <h2>Example finance connector manifest</h2>
      <div class="code-block">
        <div class="code-head"><span>JSON // finance-gdrive.connector.json</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>{
  "schema_version": "wayslate-storage-connector/v1",
  "connector_id": "finance-gdrive",
  "backend_type": "google_drive",
  "display_name": "Personal Finance (Google Drive)",
  "domain": "finance",
  "root_locator": "gdrive://folder/personal-finance-root",
  "local_cache_dir": "~/.wayslate/.wayslate-state/cache/finance-gdrive",
  "connector_driver": "mcp:google-drive",
  "provider_bindings": {
    "opencode": "mcp:google-drive",
    "copilot": "mcp:google-drive",
    "generic_mcp": "https://drivemcp.googleapis.com/mcp/v1"
  },
  "approval_mode": "proposal_folder",
  "write_policy": "propose_only",
  "freshness_token_kind": "drive_revision_id",
  "capabilities": {
    "versioning": true,
    "atomic_cas": false,
    "offline_cache": true,
    "branch_review": false,
    "binary_attachments": true,
    "change_feed": true
  },
  "auth": {
    "mode": "oauth_external_connector",
    "credential_ref": "keyring:wayslate/finance-gdrive"
  },
  "mounts": [
    { "surface": "bootstrap",      "path": "AI_BOOTSTRAP.md" },
    { "surface": "data_artifacts", "path": "ledgers/", "read_only": true },
    { "surface": "proposals",      "path": "proposals/" }
  ]
}</code></pre>
      </div>

      <h2>Safety without Git branches</h2>
      <ul>
        <li>OAuth tokens stay inside the external Drive MCP runtime or OS keyring (<code>oauth_external_connector</code>). Inline tokens fail schema validation and <code>wayslate doctor</code>.</li>
        <li>Before citing or staging an update, ask the connector for the current revision. Treat an unavailable revision as unverified.</li>
        <li>Agents write suggested budget changes, category rules, or lessons into <code>proposals/</code> (or <code>PROPOSALS.md</code>) instead of mutating live spreadsheets directly.</li>
        <li>For local search, keep reviewed exports in a separate folder and <a href="#knowledge">register it as a root</a>. Include <code>*.csv</code> explicitly for plain text CSV files. Local citations identify the exported bytes. Check the live revision in Drive before acting.</li>
      </ul>

      <h2>Runnable synthetic example</h2>
      <p>Inspect <code>examples/personal-gdrive/</code> for a complete non-Git workspace with the 5 starter files, a self-contained <code>Tasks/2026-q4-tax-prep/</code> folder, and a validated <code>storage-connector.json</code>:</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>wayslate doctor examples/personal-gdrive
wayslate slice examples/personal-gdrive/CONTEXT.md --outline</code></pre>
      </div>
    `
  },

  "storage-local": {
    group: "STORAGE CONNECTORS",
    title: "Local Folders, NAS & S3",
    lead: "Run Wayslate over plain local directories, Obsidian vaults, CAD studios, Nextcloud/WebDAV, or versioned S3 buckets without Git.",
    html: `
      <h2>Choosing a non-Git storage backend</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Backend Type</th><th>Freshness Token</th><th>Approval Mode</th><th>Best For</th></tr></thead>
          <tbody>
            <tr><td><code>local_fs</code> / <code>obsidian_vault</code></td><td><code>mtime_and_sha256</code></td><td><code>human_diff_review</code></td><td>Local writing folders, Obsidian vaults, CAD/architecture studios, air-gapped hosts.</td></tr>
            <tr><td><code>nextcloud_webdav</code></td><td><code>http_etag</code></td><td><code>versioned_snapshot</code></td><td>Self-hosted NAS or family/team Nextcloud servers.</td></tr>
            <tr><td><code>s3_compatible</code></td><td><code>s3_version_id</code></td><td><code>proposal_folder</code></td><td>AWS S3, MinIO, or Cloudflare R2 buckets with object versioning enabled.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Example: Local folder or Obsidian vault</h2>
      <p>Single-user folders and Obsidian vaults need zero authentication (<code>auth.mode: "none"</code>). Wayslate hashes file bytes with SHA-256 so stale reads are still detected without Git:</p>
      <div class="code-block">
        <div class="code-head"><span>JSON // studio-local.connector.json</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>{
  "schema_version": "wayslate-storage-connector/v1",
  "connector_id": "studio-local",
  "backend_type": "local_fs",
  "domain": "architecture",
  "root_locator": "~/Documents/studio-context",
  "approval_mode": "human_diff_review",
  "write_policy": "propose_only",
  "freshness_token_kind": "mtime_and_sha256",
  "capabilities": {
    "versioning": false,
    "atomic_cas": false,
    "offline_cache": true,
    "branch_review": false,
    "binary_attachments": true
  },
  "auth": { "mode": "none" }
}</code></pre>
      </div>

      <h2>Validating any connector manifest</h2>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code># Save the JSON above as storage-connector.json in the studio-context folder
wayslate doctor ~/Documents/studio-context</code></pre>
      </div>
      <p><strong>Security note:</strong> Never embed passwords, WebDAV tokens, or S3 secret keys inside <code>storage-connector.json</code>. Reference an OS keyring entry or environment variable via <code>auth.credential_ref</code>; inline secrets fail <code>wayslate doctor</code> automatically.</p>
    `
  },

  knowledge: {
    group: "MODULES & ARCHITECTURE",
    title: "Cited Retrieval (wayslate ask)",
    lead: "Find passages you can cite and verify. By default, search runs locally and returns evidence for you or your model to interpret.",
    html: `
      <p>New to citations? <a href="#first-answer">Try a complete example</a>. If you used <code>start</code>, inspect the existing project root before adding another one. Relative paths below start at the Wayslate home. Replace <code>seat-a</code> with the private owner’s OS login.</p>
      <h2>1. Configure source roots (<code>knowledge.toml</code>)</h2>
      <p>Run <code>wayslate init-home</code> and edit <code>$WAYSLATE_HOME/config/knowledge.toml</code>. Give each repository a stable name for citations and declare its visibility policy (<code>shared</code> vs. <code>private</code>):</p>
      <div class="code-block">
        <div class="code-head"><span>TOML // ~/.wayslate/config/knowledge.toml</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>[roots.manual]
path = "../manual"
visibility = "shared"
include = ["*.md", "specs/*.txt"]
exclude = ["drafts/*"]

[roots.notes]
path = "../notes"
visibility = "private"
owner = "seat-a"</code></pre>
      </div>
      <p>Wayslate takes identity from the OS login running the CLI (session display names and model prompts cannot grant access). The built-in private root automatically indexes <code>skills/</code>, <code>learning/applied/</code>, and <code>library.md</code> under <code>$WAYSLATE_HOME</code>.</p>

      <h2>2. Build, query, and check answers</h2>
      <div class="code-block">
        <div class="code-head"><span>SHELL // Complete retrieval workflow</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code># Build or incrementally refresh the disposable SQLite FTS5 index
wayslate index build
wayslate index stats
wayslate index update

# Assemble a byte-budgeted context pack (text or JSON, local by default)
wayslate ask "How are references checked?" --budget 4096
wayslate ask "How are references checked?" --shared --json &gt; pack.json

# Verify that an answer's citations match the latest pack receipt and are not STALE
wayslate ask --shared --check answer.txt

# Record a retrieval miss into the secret-filtered learning inbox
wayslate ask --feedback miss "Where are the reference rules?"</code></pre>
      </div>

      <p>Before checking, write <code>answer.txt</code> from the returned passages. Keep both files outside indexed roots. A failed check alone does not capture a lesson. Add <code>--record-gap</code> to the check to save the original question on failure, or use <code>--feedback miss</code> for an explicit miss.</p>
      <h2>What leaves your computer?</h2>
      <p>With <code>WAYSLATE_EMBED_URL</code> unset, retrieval uses local ranking. Setting it enables semantic ranking and can send the question and up to 1,000 characters from each of up to 128 eligible chunks to that endpoint, even when the final pack is small. Review the destination before enabling it. A failed embedding request can fall back to lexical results.</p>
      <p>Use <code>--shared</code> for exports and inspect the prose. A visibility filter cannot redact a private fact copied into a shared document. Protect the index and receipts like the source files.</p>
      <h2>3. How chunking, ranking, and 1-hop expansion work</h2>
      <ul>
        <li><strong>Disposable index:</strong> Stored in gitignored <code>.wayslate-state/index.sqlite</code>. Delete it anytime and run <code>wayslate index build</code> to reconstruct it atomically.</li>
        <li><strong>Chunking rules:</strong> Hidden paths, symlinks, binary files, and files over 2,000,000 bytes are skipped. Headings and blank lines delimit chunks; each chunk carries a 1-based line range, mtime, base Git commit, visibility, and evidence class.</li>
        <li><strong>Ranker &amp; 1-hop graph expansion:</strong> Uses SQLite FTS5 BM25 (with a stdlib Python BM25 fallback). Restricted searches build a temporary visible FTS corpus so private term frequencies never leak into shared rankings. For up to 20 lexical hits, expansion follows explicit outgoing Markdown links, file paths, and line citations by one hop (<code>relation: EXPLICIT</code>).</li>
        <li><strong>Byte budget:</strong> Charges 1 unit per UTF-8 byte of each serialized chunk (including citation and provenance), working deterministically without a model tokenizer. <code>--tokens N</code> overrides <code>--budget</code> with an estimate of four bytes per token.</li>
      </ul>

      <h2>4. Citations, staleness, and answer checking</h2>
      <p>Committed files produce citations like <code>manual:guide.md:L4-L6@&lt;commit&gt;</code>. Dirty, untracked, or non-Git files use <code>@worktree-&lt;sha256&gt;</code>. If a file changes on disk or its base commit becomes unreachable, the chunk is marked <code>STALE</code>. When checking an answer with <code>--check</code>, write one claim per sentence with its exact citation in square brackets before the period, or <code>UNKNOWN</code> alone when evidence is insufficient.</p>
    `
  },

  "gen11-compiler": {
    group: "MODULES & ARCHITECTURE",
    title: "Gen11 Compiler & Slicing",
    lead: "Pure, non-authorizing adaptive context compiler (tools/context_compiler.py), Context Epochs, and deterministic Markdown slicing (wayslate slice) built for 27B local models up to cloud models.",
    html: `
      <h2>1. Gen11 Adaptive Context Compiler (<code>tools/context_compiler.py</code>)</h2>
      <p>Specified in <code>core/CONTEXT_COMPILER.md</code>, the Gen11 Context Compiler is a pure, side-effect-free context planner over host-bound snapshots (zero filesystem I/O, network calls, or subprocesses). It takes logical source handles (<code>scope</code>, <code>key</code>, <code>revision</code>, <code>sha256</code>) and compiles an immutable <code>ContextPlan</code>:</p>
      <ul>
        <li><strong>Mandatory closure:</strong> Closes <code>registry.kernel</code>, <code>intent.required</code>, and <code>explicit</code> modules in deterministic topological order. Any missing, stale, digest-mismatched, or out-of-scope required source fails closed with <code>status="BLOCKED"</code>.</li>
        <li><strong>Atomic optional selection:</strong> Optional dependency groups are evaluated atomically; if a group exceeds the budget or fails scope checks, the entire group is deferred with a diagnostic reason.</li>
        <li><strong>Budget envelope:</strong> Supports exact UTF-8 framed byte mode (<code>utf8-framed-v1</code>) or host-supplied token counters, bounded by local safety caps (<code>MAX_BYTES = 2,000,000</code>, <code>MAX_CONTEXT_BYTES = 8,000,000</code>).</li>
        <li><strong>Contextual Rule Cards &amp; Rules-Only Recovery:</strong> Declarative <code>RuleCard</code> constraints are filtered by intent and ordered by <code>(priority, id)</code>. If mandatory context overflows the budget, the compiler still returns <code>BLOCKED</code> (<code>BUDGET_INSUFFICIENT</code>) and can render <code>recovery_rule_cards</code> via <code>materialize_recovery()</code> to guide narrowing without ever advancing a blocked operation.</li>
      </ul>

      <h2>2. Deterministic Markdown Slicing (<code>wayslate slice</code>)</h2>
      <p>When working with long specs or on a 27B local model with a tight context window, never dump an entire file into the prompt. <code>wayslate slice</code> gives you a read-only outline first, then extracts exact literal sections or line ranges with SHA-256 digests. If <code>--max-bytes</code> is exceeded, it fails closed (exit code <code>3</code>) with a sub-outline instead of silently truncating:</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL // Outline and slice a long document</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code># 1. Inspect headings, line ranges, and byte sizes
wayslate slice START_WITH_AI.md --outline

# 2. Extract exact literal sections by title, slug, 'Parent &gt; Child', or #index
wayslate slice examples/personal-gdrive/CONTEXT.md --section GOAL --section NEXT
wayslate slice START_WITH_AI.md --section "#3" --shallow --max-bytes 2000

# 3. Extract an exact 1-based line range or stop before child subheadings
wayslate slice examples/personal-gdrive/CONTEXT.md --lines 9:17
wayslate slice docs/cli.md --section "Installation" --shallow --json</code></pre>
      </div>

      <h2>3. Context Epochs (<code>tools/context_epoch.py</code>)</h2>
      <p><code>tools/context_epoch.py</code> stamps active <code>WorkContext</code> snapshots with a monotonic <code>uint64</code> semantic epoch. Subagent outputs or stale chat summaries generated against an earlier epoch are flagged before they can overwrite newer decisions.</p>
    `
  },

  "team-mode": {
    group: "MODULES & ARCHITECTURE",
    title: "Team Cooperative Mode",
    lead: "Multi-user, multi-task coordination without central seat servers: separated authority surfaces, one persistent branch per human, self-contained task capsules, and human-approved merges.",
    html: `
      <h2>Four separated authority surfaces</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Surface</th><th>Layout</th><th>Rule</th></tr></thead>
          <tbody>
            <tr><td><strong>Shared accepted truth</strong></td><td><code>system/</code> + <code>general/</code> (or shared <code>RULES</code> + <code>CONTEXT</code>)</td><td>Team rules and accepted reusable knowledge; updated only via human review (PR/MR or steward gate).</td></tr>
            <tr><td><strong>Shared task continuity</strong></td><td><code>tasks/&lt;id&gt;/</code> (<code>current.md</code>, <code>evidence/</code>, <code>history/</code>, <code>candidates/</code>)</td><td>Self-contained per-task capsule with one named owner. Generated indexes are navigation only, never authority.</td></tr>
            <tr><td><strong>Bounded shared evidence</strong></td><td><code>reference/</code></td><td>Catalogs, snapshots, and backlogs. Never overrides live source or deployed runtime.</td></tr>
            <tr><td><strong>Owner-private state</strong></td><td>Separate private repo or folder (<code>modules/private-state/</code>)</td><td>Personal agenda, device setup, and private receipts. Never required to read shared context and never a competing technical authority.</td></tr>
          </tbody>
        </table>
      </div>

      <div class="code-block">
        <div class="code-head"><span>MULTI-USER INVARIANTS</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>TASK FINDING != GENERAL KNOWLEDGE
PRIVATE NOTE != SHARED TECHNICAL AUTHORITY
REFERENCE != CANONICAL TRUTH
GIT / STORAGE ACCESS != RUNTIME AUTHORIZATION</code></pre>
      </div>

      <h2>Prepare a team checkout</h2>
      <p><code>wayslate start --mode team</code> records the intended workflow in the standard deployment file. Hook installation and remote branch protections are separate steps. Use a primary Git checkout with the team module committed, Python 3.11+, POSIX shell hooks and a filesystem that supports hard links.</p>
      <ol>
        <li>Copy <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/config.example.toml">the configuration example</a> into <code>.git/wayslate-team.toml</code>. Set the repository, exact fetch and push URLs, integration branch, reviewers and policy paths. Keep the credential in the configured environment variable.</li>
        <li>Check whether your contributor branch already exists on the remote. Use the branch matching your authenticated login. For a new contributor, start from the current integration tip.</li>
        <li>From the root, check identity and preview the hooks. The guard contacts the provider. If it reports another account or an unexpected remote, resolve that mismatch first.</li>
      </ol>
      <div class="code-block">
        <div class="code-head"><span>Check identity and preview hooks</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>python3 modules/team/tools/cooperative_branch_guard.py --action startup
python3 modules/team/tools/install_cooperative_hooks.py --dry-run</code></pre>
      </div>
      <p>Review any existing hooks or custom hooks path with the maintainer. After approval, run <code>python3 modules/team/tools/install_cooperative_hooks.py --install</code>. The hooks use a snapshot of committed tools. Run <code>wayslate doctor .</code> and check the provider rules separately.</p>
      <h2>Cooperative workflow</h2>
      <p><code>modules/team/</code> coordinates shared work using native Git or connector identities (no central seat server required):</p>
      <ul>
        <li>Each contributor works on their persistent <code>user/&lt;login&gt;</code> branch, enforced by <code>cooperative_branch_guard.py</code>. Their agents act inside that contributor&rsquo;s branch and task scope.</li>
        <li><code>single_checkout.py</code> checks for one registered primary checkout. Coordinate concurrent edits separately.</li>
        <li><code>modules/team/tools/pre_push_check.py</code> verifies the proposed push and reports task and receipt advisories. Use <code>team_receipt.py</code> separately for optional activity records.</li>
        <li>Reusable task findings land in <code>tasks/&lt;id&gt;/candidates/</code> (or <code>learning/inbox/</code>) and promote to shared guidance only after human review.</li>
        <li>Designated maintainers integrate changes through draft PRs or MRs after verifying exact head and base SHAs. Agents never merge protected branches.</li>
      </ul>

      <h2>Hand off a draft for review</h2>
      <p>After publishing your contributor branch, run <code>python3 modules/team/tools/cooperative_mr.py preview --title "Handle duplicate invoices" --description "Replay matching requests."</code> Inspect the source and target revisions. Submit with the same title and description using <code>submit --head HEAD_SHA --base BASE_SHA</code> and the actual preview values. If either branch moved, preview again. If submission times out, look for an existing draft before retrying.</p>
      <p>The designated reviewer checks the diff and CI, then posts the generated approval text as a top-level comment. For request 42 and comment 81, run <code>python3 modules/team/tools/cooperative_mr.py review 42 --comment 81</code>. Verify the current head and base immediately before human integration. See the <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/README.md">team setup and review procedure</a>.</p>
      <h2>Verify real cross-user isolation</h2>
      <div class="callout invariant">
        <div class="callout-title">SECURITY REALITY CHECK</div>
        <p>A protected branch or green CI alone does not prove cross-user isolation. Verify provider ACLs and branch permissions using a second non-owner identity before enabling shared multi-user writes, and keep runtime/production credentials independent of context storage permissions.</p>
      </div>

      <h2>Steward review, diagnostics, and handoffs</h2>
      <p><code>wayslate doctor .</code> automatically detects <code>.git/wayslate-team.toml</code> and verifies installed cooperative hooks, contributor branch prefix, and stray extra Git worktrees. <code>wayslate review</code> triages nominated learning candidates with recorded steward decisions, and <code>wayslate handoff-check</code> verifies four-part blocker handoff manifests (<code>F-036</code>) before delegating work to another machine or contributor.</p>
      <p>Try the runnable multi-task example under <code>examples/team/</code> (<code>tasks/invoice-idempotency/</code> and <code>tasks/webhook-backoff/</code>):</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>wayslate route --root examples/team --query "invoice-idempotency"
wayslate doctor examples/team</code></pre>
      </div>
    `
  },

  privacy: {
    group: "MODULES & ARCHITECTURE",
    title: "Private State & Privacy Projection",
    lead: "Keep personal state isolated from shared roots, enforce OS-login ACLs, record append-only WAL receipts, and redact sensitive locators while preserving cryptographic hashes.",
    html: `
      <h2>1. Optional private-state adapter (<code>modules/private-state/</code>)</h2>
      <p>Default <code>INDIVIDUAL_WORK</code> and <code>GIT_REVIEWED_TEAM</code> modes do not require a private-state server. When you want isolated per-user working state (personal agenda pointers, local host references, private promotion candidates), <code>modules/private-state/</code> provides three optional building blocks:</p>
      <ul>
        <li><code>seat-context.schema.json</code>: JSON Schema (Draft 2020-12) for a user's private <code>SeatContext</code> snapshot.</li>
        <li><code>reconcile.py</code> (<code>F-021</code>): Optimistic multi-writer reconciliation (<code>STALE_BASE</code> -&gt; disjoint auto-reconcile or explicit <code>STALE_BASE_CONFLICT</code>).</li>
        <li><code>acl_gateway.py</code> (<code>F-022</code>): Provider-neutral Identity/ACL/Gateway interface enforcing <code>CROSS_USER_PRIVATE_ISOLATION</code>.</li>
      </ul>
      <p>Every material transition in private seat state follows a strict write-ahead log (WAL) order under <code>seat/wal/</code>: <code>validate delta -&gt; append receipt -&gt; fsync -&gt; atomically replace snapshot</code>. Unavailability of private state never blocks reading shared project context.</p>

      <h2>2. Provenance-preserving privacy projection (<code>wayslate privacy-check</code>)</h2>
      <p>When exporting evidence from private environments to shared or public repositories, blind redaction destroys auditability. <code>wayslate privacy-check</code> (powered by <code>tools/privacy_project.py</code>) keeps immutable commit SHAs and content digests intact while aliasing private hostnames, local paths, and credentials:</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>wayslate privacy-check evidence.json --registry protected.json --salt-file private-salt.txt --scope atlas</code></pre>
      </div>

      <p>Prepare <code>evidence.json</code> with a record such as <code>{"evidence_id":"demo-1","path":"notes.md","text":"draft"}</code>. Use a JSON array of protected strings such as <code>["internal-only"]</code> for the registry. Keep the private, nonempty salt file outside shared storage. You can repeat <code>--registry</code> to combine lists.</p>
      <p>Inspect the output before sharing. Expect the original ID, a path starting with <code>loc-</code>, and <code>[REDACTED]</code> for the text. Unknown fields cause rejection. A summary still needs human review.</p>
      <h2>3. Shared retrieval &amp; commit-time secret scanning</h2>
      <ul>
        <li><strong><code>wayslate ask --shared</code>:</strong> Strips private roots and any chunk referencing inaccessible roots, using a temporary visible FTS corpus so private term frequencies never affect shared ranking.</li>
        <li><strong><code>wayslate learn</code>:</strong> Scans stdin for API keys, tokens, and private markers; fails closed with exit code <code>3</code> and line numbers.</li>
        <li><strong><code>python3 tools/manifest_check.py</code>:</strong> Scans the entire repository tree for secrets or private markers before every commit.</li>
      </ul>
    `
  },

  i18n: {
    group: "MODULES & ARCHITECTURE",
    title: "Multi-Language (Auto-Detect)",
    lead: "Global English core rules, automatic per-user language detection, CLI resolution order, and untouched project languages.",
    html: `
      <h2>1. Three-layer language separation</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Layer</th><th>Language Rule</th><th>Why</th></tr></thead>
          <tbody>
            <tr><td><strong>Framework Core</strong></td><td>Always English (<code>core/</code>, <code>contracts/</code>, <code>skills/</code>, CLI messages)</td><td>Updates, skills, and schemas remain 100% portable across people, teams, and AI models.</td></tr>
            <tr><td><strong>Human Conversation</strong></td><td>Defaults to <code>auto</code> (reply in whatever language the human writes)</td><td>Zero configuration required; works in Spanish, English, Chinese, Japanese, French, Portuguese, German, etc.</td></tr>
            <tr><td><strong>Project Files</strong></td><td>Project's own language (declared in <code>CONTEXT.toml</code> / <code>deployment.json</code>)</td><td>Wayslate never forces a repository to translate its documentation or notes.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>2. Configuring per-user preferences (<code>humans.toml</code>)</h2>
      <p>Set any BCP 47 tag (such as <code>en-US</code>, <code>es-AR</code>, <code>zh-CN</code>, <code>ja</code>) or keep <code>auto</code> in <code>$WAYSLATE_HOME/config/humans.toml</code>:</p>
      <div class="code-block">
        <div class="code-head"><span>TOML // ~/.wayslate/config/humans.toml</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>[default]
language = "auto"

[humans.sam]
name = "Sam"
language = "es-AR"</code></pre>
      </div>

      <h2>3. CLI resolution precedence (<code>wayslate lang</code>)</h2>
      <p><code>wayslate lang [--human LOGIN] [--json]</code> resolves the active human in strict order:</p>
      <ol>
        <li>Explicit <code>--human LOGIN</code> flag</li>
        <li><code>WAYSLATE_HUMAN</code> environment variable</li>
        <li><code>AGENT_HUMAN</code> environment variable</li>
        <li>Current OS login</li>
        <li>Fallback to <code>[default].language</code> in <code>humans.toml</code>, and finally <code>auto</code></li>
      </ol>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>wayslate lang
wayslate lang --human sam --json</code></pre>
      </div>
    `
  },

  "cli-reference": {
    group: "REFERENCE",
    title: "CLI & MCP Reference (35 Commands)",
    lead: "All 35 top-level CLI commands and the built-in MCP server.",
    html: `
      <p>These are independent examples. Substitute your own paths, project IDs and configuration files. Run project checks from the context folder. Append <code>--help</code> at any level to see accepted options, for example <code>wayslate skills install --help</code>. For working examples start with <a href="#first-answer">retrieval</a>, <a href="#threads-handoffs">task threads</a> or <a href="#mcp-integration">client setup</a>.</p>
      <h2>Daily &amp; MCP commands</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Command</th><th>Purpose</th></tr></thead>
          <tbody>
            <tr data-entry="start">
              <td><code>wayslate start</code></td>
              <td>Guided one-command setup for a new user and project or folder. Creates a home and project. Follow the printed entry point.<br><code class="cli-example">wayslate start ./atlas --no-sync --minimal</code></td>
            </tr>
            <tr data-entry="rules"><td><code>wayslate rules</code></td><td>Validate personal methodology against accepted project choices. Keep the explanation private. Project restrictions always win.<br><code class="cli-example">wayslate rules explain --project CONTEXT.toml --private ../seat/rules/personal.toml</code></td></tr>
            <tr data-entry="ask">
              <td><code>wayslate ask</code></td>
              <td>Assemble a cited context pack from indexed sources (or <code>--check FILE</code>). Inspect CURRENT passages before sharing.<br><code class="cli-example">wayslate ask "lanternfish" --shared --json</code></td>
            </tr>
            <tr data-entry="learn">
              <td><code>wayslate learn</code></td>
              <td>Save a verified Markdown lesson from stdin (secret-checked). Supply the lesson on stdin. Check the printed inbox path or duplicate notice.<br><code class="cli-example">wayslate learn schedule-check</code></td>
            </tr>
            <tr data-entry="check">
              <td><code>wayslate check</code></td>
              <td>Unified read-only check: manifest, routing, lint, and semantic doctor. Inspect each applicable check and its exit code.<br><code class="cli-example">wayslate check . --json</code></td>
            </tr>
            <tr data-entry="mcp">
              <td><code>wayslate mcp</code></td>
              <td>Stdlib MCP server (stdio or Streamable HTTP with <code>--token-env</code>) exposing deterministic tools and canonical resources to any MCP client. Review the private preview before writing.<br><code class="cli-example">wayslate mcp --install vscode --dry-run</code></td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2>Home, skills, and rule governance</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Command</th><th>Purpose</th></tr></thead>
          <tbody>
            <tr data-entry="init-home">
              <td><code>wayslate init-home</code></td>
              <td>Create <code>$WAYSLATE_HOME</code> layout and seed core rules, user rules, skills, and catalog. Creates missing files and attempts a baseline Git commit.<br><code class="cli-example">wayslate init-home</code></td>
            </tr>
            <tr data-entry="init">
              <td><code>wayslate init</code></td>
              <td>Attach <code>AI_BOOTSTRAP.md</code>, provider adapters, and <code>CONTEXT.toml</code> to a project. Adds project files without registering a search root.<br><code class="cli-example">wayslate init ./atlas --name Atlas --owner Sam</code></td>
            </tr>
            <tr data-entry="upgrade">
              <td><code>wayslate upgrade</code></td>
              <td>Refresh managed content. Preview changes with <code>--dry-run</code>. Review changes to your home before updating.<br><code class="cli-example">wayslate upgrade --dry-run</code></td>
            </tr>
            <tr data-entry="rollout">
              <td><code>wayslate rollout</code></td>
              <td>Propagate a Wayslate release across allowlisted consumer repositories (<code>--registry</code>, <code>--dry-run</code>, <code>--update-registry</code>). Inspect one workspace without propagating changes.<br><code class="cli-example">wayslate rollout --check-update .</code></td>
            </tr>
            <tr data-entry="gov">
              <td><code>wayslate gov</code></td>
              <td>Run a governance command such as <code>gov replay</code>. The grouped and direct forms run the same fixtures.<br><code class="cli-example">wayslate gov replay --json</code></td>
            </tr>
            <tr data-entry="sync">
              <td><code>wayslate sync</code></td>
              <td>Symlink active skills into configured AI providers (supports <code>--dry-run</code>). Check destinations and conflicts before linking.<br><code class="cli-example">wayslate sync --only codex --dry-run</code></td>
            </tr>
            <tr data-entry="gate"><td><code>wayslate gate</code></td><td>Require two operator confirmations for a single scoped edit, commit or push. Check commit footers separately, or guard agent tool calls with <code>gate guard</code>.<br><code class="cli-example">wayslate gate message COMMIT_EDITMSG</code></td></tr>
            <tr data-entry="apply">
              <td><code>wayslate apply</code></td>
              <td>Verify and apply a reviewed proposal. Non-interactive runs require <code>--yes</code>. Review the diff before confirming a home commit.<br><code class="cli-example">wayslate apply reviewed.patch</code></td>
            </tr>
            <tr data-entry="skills">
              <td><code>wayslate skills</code></td>
              <td><code>list</code>, <code>usage</code>, <code>activate</code>, <code>install</code> from a local folder and <code>retire</code>. <a href="#skills-overview">Review proposals</a> before applying them. Compare active names with optional paths.<br><code class="cli-example">wayslate skills list --catalog</code></td>
            </tr>
            <tr data-entry="lang">
              <td><code>wayslate lang</code></td>
              <td>Resolve active human&rsquo;s language preference from <code>config/humans.toml</code>. Check the selected login and language.<br><code class="cli-example">wayslate lang --human sam --json</code></td>
            </tr>
            <tr data-entry="goal">
              <td><code>wayslate goal</code></td>
              <td><code>set</code>, <code>check</code>, <code>status</code>, <code>clear</code>, and <code>stop-hook</code> for verified task completion. Inspect the last result without executing the check.<br><code class="cli-example">wayslate goal status</code></td>
            </tr>
            <tr data-entry="route-log">
              <td><code>wayslate route-log</code></td>
              <td><code>log</code> and <code>summary</code> to audit model routing effectiveness over time. Compare recorded routing outcomes for the last two weeks.<br><code class="cli-example">wayslate route-log summary --days 14</code></td>
            </tr>
            <tr data-entry="index">
              <td><code>wayslate index</code></td>
              <td><code>build</code> recreates the index, <code>update</code> refreshes changed files and <code>stats</code> reports the backend and visible chunk and file counts. Use after building an index.<br><code class="cli-example">wayslate index stats</code></td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2>Diagnostics, routing, onboarding, and lifecycle</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Command</th><th>Purpose</th></tr></thead>
          <tbody>
            <tr data-entry="onboard">
              <td><code>wayslate onboard</code></td>
              <td>Resumable multi-stage onboarding emitting <code>deployment-v2</code> and L0&ndash;L4 blueprints. Writes onboarding state. Resume in the same folder.<br><code class="cli-example">wayslate onboard ./atlas --stop-at WORK_PROFILE_PENDING</code></td>
            </tr>
            <tr data-entry="preflight">
              <td><code>wayslate preflight</code></td>
              <td>Topology-aware readiness check (<code>INDIVIDUAL_WORK</code> / <code>GIT_REVIEWED_TEAM</code>). Use a deployment file from the target project.<br><code class="cli-example">wayslate preflight deployment.json</code></td>
            </tr>
            <tr data-entry="route">
              <td><code>wayslate route</code></td>
              <td>Deterministic <code>CONTEXT.toml</code> project, <code>[[topics]]</code>, <code>[[specialists]]</code>, and task routing (exit 3 on unknown or ambiguous). Validate the registry before routing a question.<br><code class="cli-example">wayslate route --root . --check</code></td>
            </tr>
            <tr data-entry="where">
              <td><code>wayslate where</code></td>
              <td>Read-only host/environment awareness using optional user-configured <code>hosts.toml</code> probes (no hardcoded hosts or shell commands). Skip peer probes and inspect the local observations.<br><code class="cli-example">wayslate where --no-network --json</code></td>
            </tr>
            <tr data-entry="fleet">
              <td><code>wayslate fleet</code></td>
              <td>Read-only multi-repo dashboard, disk coverage <code>--check</code>, and drift status (<code>FETCH != PULL</code>). Look for repositories missing from your inventory.<br><code class="cli-example">wayslate fleet --registry projects.toml --check</code></td>
            </tr>
            <tr data-entry="team-status">
              <td><code>wayslate team-status</code></td>
              <td>Compare local <code>user/*</code> branches against <code>main</code> and verify monotonic per-user receipts (supports <code>{user}</code> placeholder). Uses your local remote-tracking refs.<br><code class="cli-example">wayslate team-status --include-remote --remote origin</code></td>
            </tr>
            <tr data-entry="slice">
              <td><code>wayslate slice</code></td>
              <td>Deterministic Markdown outline and exact literal section/line extraction with fail-closed <code>--max-bytes</code>. Use --outline first if the section name is unknown.<br><code class="cli-example">wayslate slice context.md --section NEXT</code></td>
            </tr>
            <tr data-entry="doctor">
              <td><code>wayslate doctor</code></td>
              <td>Read-only semantic doctor (links, duplicates, storage connectors, team state, <code>--home</code> health, UTF-8/LF). Inspect findings before repairing files.<br><code class="cli-example">wayslate doctor . --home</code></td>
            </tr>
            <tr data-entry="discover">
              <td><code>wayslate discover</code></td>
              <td>Bounded approved-root discovery emitting enrollment candidates only. Run only in a folder you intend to scan.<br><code class="cli-example">wayslate discover --root . --max-depth 2 --max-files 100</code></td>
            </tr>
            <tr data-entry="privacy-check">
              <td><code>wayslate privacy-check</code></td>
              <td>Provenance-preserving privacy projection and redaction check. Review the projected JSON before sharing.<br><code class="cli-example">wayslate privacy-check evidence.json --registry protected.json --salt-file private-salt.txt --scope atlas</code></td>
            </tr>
            <tr data-entry="plan">
              <td><code>wayslate plan</code></td>
              <td>Lowest-sufficient execution plan and worker provenance without mandatory SeatContext. Check the selected execution layer and any errors.<br><code class="cli-example">wayslate plan --policy policy.json --env env.json --task task.json --json</code></td>
            </tr>
            <tr data-entry="handoff-check">
              <td><code>wayslate handoff-check</code></td>
              <td>Four-part active blocker handoff preflight verification. Review missing inputs before transferring the task.<br><code class="cli-example">wayslate handoff-check handoff.json --json</code></td>
            </tr>
            <tr data-entry="review">
              <td><code>wayslate review</code></td>
              <td>Steward review triage (<code>list</code>, <code>nominate</code>, <code>decide</code>, <code>history</code>). Shows nominated candidates. Raw notes stay in the inbox.<br><code class="cli-example">wayslate review list</code></td>
            </tr>
            <tr data-entry="thread">
              <td><code>wayslate thread</code></td>
              <td>Project-bound task thread lifecycle (<code>start</code>, <code>pause</code>, <code>resume</code>, <code>fork</code>, <code>join</code>, <code>block</code>, <code>supersede</code>, <code>list</code>). Use the exact pair from thread creation.<br><code class="cli-example">wayslate thread list --project atlas --work-context rehearsal</code></td>
            </tr>
            <tr data-entry="clean">
              <td><code>wayslate clean</code></td>
              <td>Explicit exact-file ephemeral workspace cleanup (<code>--plan</code> / <code>--apply</code>). Inspect the proposed file list before considering deletion.<br><code class="cli-example">wayslate clean --plan</code></td>
            </tr>
            <tr data-entry="replay">
              <td><code>wayslate replay</code></td>
              <td>Behavioral replay harness across all 8 canonical safety invariants. Inspect failed cases and their observed results.<br><code class="cli-example">wayslate replay --json</code></td>
            </tr>
          </tbody>
        </table>
      </div>
    `
  },

  configuration: {
    group: "REFERENCE",
    title: "Configuration Files",
    lead: "Find the settings that control your workspace, search roots, provider connections and team checkout.",
    html: `
      <h2>Where configuration lives</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>File</th><th>Location</th><th>Purpose</th></tr></thead>
          <tbody>
            <tr><td><code>CONTEXT.toml</code></td><td>Project root</td><td>Machine-readable project identity, aliases, entry files, registered routes, and linked <code>[[sources]]</code>.</td></tr>
            <tr><td><code>storage-connector.json</code></td><td>Project root</td><td>BYO-Storage backend descriptor (<code>wayslate-storage-connector/v1</code>).</td></tr>
            <tr><td><code>deployment.json</code></td><td>Project root</td><td>Deployment topology (<code>INDIVIDUAL_WORK</code> vs. <code>GIT_REVIEWED_TEAM</code>) and per-user language settings.</td></tr>
            <tr><td><code>config/knowledge.toml</code></td><td><code>$WAYSLATE_HOME</code></td><td>Indexed repository roots, glob includes/excludes, and <code>shared</code>/<code>private</code> visibility.</td></tr>
            <tr><td><code>config/humans.toml</code></td><td><code>$WAYSLATE_HOME</code></td><td>Per-user language preferences (<code>auto</code> or BCP 47 tag).</td></tr>
            <tr><td><code>config/providers.toml</code></td><td><code>$WAYSLATE_HOME</code></td><td>Per-provider skill symlink directories and session log paths.</td></tr>
            <tr><td><code>projects.toml</code></td><td>Current directory or <code>$WAYSLATE_HOME/config/</code></td><td>Git repositories for <code>wayslate fleet</code>. An explicit <code>--registry</code> takes precedence.</td></tr>
            <tr><td><code>config/hosts.toml</code></td><td><code>$WAYSLATE_HOME</code></td><td>Optional user-defined local host probes and peer definitions for <code>wayslate where</code>.</td></tr>
            <tr><td><code>.git/wayslate-team.toml</code></td><td>Git clone-local</td><td>Cooperative team hooks, contributor branch prefix, and single-checkout guard state.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>1. <code>CONTEXT.toml</code> (project routing)</h2>
      <div class="code-block">
        <div class="code-head"><span>TOML // CONTEXT.toml</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>version = 1
project = "Atlas"
owner = "Sam"
language = "auto"

[[projects]]
id = "atlas"
label = "Atlas"
aliases = ["rehearsal"]
readme = "README.md"
context = "context.md"</code></pre>
      </div>

      <p>Use this as a complete example in a folder with both named files. In an existing registry, edit the relevant <code>[[projects]]</code> entry. From that folder, run <code>wayslate route --root . --check</code> and then <code>wayslate route --root . --project atlas --json</code>. Confirm the result points to Atlas before adding more aliases.</p>
      <h2>2. <code>providers.toml</code> (AI client skill mounts)</h2>
      <div class="code-block">
        <div class="code-head"><span>TOML // ~/.wayslate/config/providers.toml</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code># Built-in defaults (override or disable any entry with enabled = false)
[providers.claude]
skills_dir = "~/.claude/skills"
session_log_dirs = ["~/.claude/projects"]

[providers.codex]
skills_dir = "~/.codex/skills"
session_log_dirs = ["~/.codex/sessions"]

[providers.gemini]
skills_dir = "~/.gemini/antigravity-cli/skills"

# Add any other client (OpenCode, Copilot, local MCP host)
[providers.opencode]
skills_dir = "~/.config/opencode/skills"</code></pre>
      </div>

      <h2>3. <code>knowledge.toml</code> &amp; <code>humans.toml</code></h2>
      <p>See <a class="inline-link" href="#knowledge">Cited Retrieval</a> for full <code>knowledge.toml</code> root configuration and <a class="inline-link" href="#i18n">Multi-Language (i18n)</a> for <code>humans.toml</code> precedence rules.</p>
    `
  },

  schemas: {
    group: "REFERENCE",
    title: "JSON Schemas & Contracts (24)",
    lead: "All 23 JSON Schema (Draft 2020-12) contracts in contracts/ plus the optional private-state seat schema.",
    html: `
      <h2>Validating contracts locally</h2>
      <p>The first command checks JSON syntax only. The second runs bundled regression cases. To validate your own connector against Wayslate’s rules, run <code>wayslate doctor examples/personal-gdrive</code> from the checkout, then substitute the folder containing your storage-connector.json.</p>
      <div class="code-block">
        <div class="code-head"><span>SHELL</span><button class="copy-mini" data-copy>COPY</button></div>
        <pre><code>python3 -m json.tool contracts/storage-connector.schema.json &gt; /dev/null
wayslate replay --json</code></pre>
      </div>

      <h2>1. Core Workspace, Storage &amp; Deployment (8 schemas)</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Schema</th><th>Validates</th></tr></thead>
          <tbody>
            <tr><td><code>work-context.schema.json</code></td><td>Canonical project/task <code>WorkContext</code> state, semantic epoch, freshness policy, capabilities, and active handoffs.</td></tr>
            <tr><td><code>deployment-v2.schema.json</code></td><td>Deployment topology (<code>INDIVIDUAL_WORK</code> or <code>GIT_REVIEWED_TEAM</code>), repositories, <code>project_language</code>, and per-user <code>language</code>.</td></tr>
            <tr><td><code>storage-connector.schema.json</code></td><td>Pluggable BYO-Storage backend mounts, approval/write policy, capabilities, auth references, and <code>storage_boundary</code>.</td></tr>
            <tr><td><code>durable-delta.schema.json</code></td><td>Checkpoint delta records (<code>MATERIAL</code> or <code>NOOP</code>) with CAS base version and authority/freshness metadata.</td></tr>
            <tr><td><code>environment.schema.json</code></td><td>Execution environment records (<code>LOCAL_DEVICE</code>, <code>CLOUD_WORKSPACE</code>, <code>REMOTE_RUNTIME</code>, <code>OTHER</code>) and declared capabilities.</td></tr>
            <tr><td><code>hosts.schema.json</code></td><td>Optional user-configured host/environment awareness (<code>hosts.toml</code> or JSON): local probes and peers.</td></tr>
            <tr><td><code>task-thread.schema.json</code></td><td>Project-bound task thread ledger state (<code>start</code>, <code>pause</code>, <code>resume</code>, <code>fork</code>, <code>join</code>, <code>block</code>, <code>supersede</code>).</td></tr>
            <tr><td><code>ephemeral-workspace.schema.json</code></td><td>Explicit ownership ledger for temporary scratch files cleaned by <code>wayslate clean</code>.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>2. Execution, Handoffs, Evaluation &amp; Replay (6 schemas)</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Schema</th><th>Validates</th></tr></thead>
          <tbody>
            <tr><td><code>execution-policy.schema.json</code></td><td>User-scoped execution policy: preferred backends, cost/scarcity classes, explicit fallback rules, and fan-out bounds.</td></tr>
            <tr><td><code>blocker-packet.schema.json</code></td><td>Structured blocker packet separating query-shape narrowing, execution handoffs, human requests, and terminal safety stops.</td></tr>
            <tr><td><code>execution-handoff.schema.json</code></td><td>Four-part execution handoff manifest (metadata, verbatim payload files, copy-ready runner prompt, expected return contract).</td></tr>
            <tr><td><code>replay-case.schema.json</code></td><td>Sanitized canonical behavioral regression fixtures evaluating structural invariants and fail-closed gates.</td></tr>
            <tr><td><code>benchmark-evaluation.schema.json</code></td><td>Controller-side benchmark evaluation bundle checked against an independent holdout pin.</td></tr>
            <tr><td><code>user-receipt.schema.json</code></td><td>Deterministic per-user team continuity receipt (monotonic <code>epoch</code>, content digest, optional learning pointers).</td></tr>
          </tbody>
        </table>
      </div>

      <h2>3. Governance, Learning, Evolution &amp; Profiles (9 + 1 optional)</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Schema</th><th>Validates</th></tr></thead>
          <tbody>
            <tr><td><code>learning-candidate.schema.json</code></td><td>Governed learning proposals staged in <code>learning/inbox/</code> or <code>candidates/</code> before review.</td></tr>
            <tr><td><code>steward-decision.schema.json</code></td><td>Signed human steward accept/reject receipts bound to a patch digest.</td></tr>
            <tr><td><code>evolution.schema.json</code></td><td>Framework evolution channel metadata, pinned surface blob SHAs, and compatibility class.</td></tr>
            <tr><td><code>upstream-lock.schema.json</code></td><td>Pinned upstream Wayslate version and surface digests inside a consumer repository.</td></tr>
            <tr><td><code>adoption-registry.schema.json</code></td><td>Allowlist registry of consumer repositories managed by <code>wayslate rollout</code>.</td></tr>
            <tr><td><code>work-profile.schema.json</code></td><td>Project/domain work profile metadata.</td></tr>
            <tr><td><code>ai-collaboration-profile.schema.json</code></td><td>Human-AI collaboration preferences and autonomy boundaries.</td></tr>
            <tr><td><code>methodology-profile.schema.json</code></td><td>Declared engineering or domain methodology constraints.</td></tr>
            <tr><td><code>expert-profile.schema.json</code></td><td>Specialist persona/domain profile metadata.</td></tr>
            <tr><td><code>modules/private-state/seat-context.schema.json</code></td><td><em>Optional adapter:</em> per-user private <code>SeatContext</code> snapshot (not required by the core kit).</td></tr>
          </tbody>
        </table>
      </div>
    `
  },

  brand: {
    group: "REFERENCE",
    title: "Brand & Visual Identity",
    lead: "Pure monochrome marks pairing classical serif typography with sharp editorial geometry.",
    html: `
      <h2>Name and motto</h2>
      <ul>
        <li><strong>Name:</strong> <strong>WAYSLATE</strong>, a durable slate for your knowledge, rules, and workflows across every AI session.</li>
        <li><strong>Motto:</strong> <code>TUA SCIENTIA &middot; TUAE LEGES &middot; QUAVIS MENTE</code> (<em>Your knowledge &middot; Your laws &middot; With any mind</em>).</li>
        <li><strong>Color rule:</strong> Core marks stay pure monochrome (<code>#FFFFFF</code> on <code>#000000</code>, or <code>#000000</code> on <code>#FFFFFF</code>) with no gradients, drop shadows, or accent fills inside the artwork.</li>
      </ul>

      <h2>Two-mark system</h2>
      <div class="brand-grid">
        <div class="brand-box on-dark">
          <img src="assets/brand/wayslate-wordmark-white-transparent.png" alt="Wayslate Primary Wordmark (dark)">
          <span>PRIMARY WORDMARK // DARK</span>
        </div>
        <div class="brand-box on-light">
          <img src="assets/brand/wayslate-wordmark-black-transparent.png" alt="Wayslate Primary Wordmark (light)">
          <span>PRIMARY WORDMARK // LIGHT</span>
        </div>
        <div class="brand-box on-dark">
          <img src="assets/brand/wayslate-emblem-white-transparent.png" alt="Wayslate Institutional Emblem (dark)">
          <span>INSTITUTIONAL EMBLEM // DARK</span>
        </div>
        <div class="brand-box on-light">
          <img src="assets/brand/wayslate-emblem-black-transparent.png" alt="Wayslate Institutional Emblem (light)">
          <span>INSTITUTIONAL EMBLEM // LIGHT</span>
        </div>
      </div>

      <h2>Usage</h2>
      <ul>
        <li>Use the <strong>Primary Wordmark</strong> (condensed uppercase with diagonal branching cut) for repository headers, documentation banners, and landing hero sections.</li>
        <li>Use the <strong>Institutional Emblem</strong> (bold serif with asymmetric half-laurel and crosshair arc) for square avatars, package icons, badges, and footer seals.</li>
      </ul>
    `
  },

  "examples": {
    group: "GETTING STARTED",
    title: "Example Workspaces & Templates",
    lead: "Five synthetic, runnable reference workspaces under examples/ plus reusable starter templates under templates/ covering personal, team, creative, and CAD workflows.",
    html: `
      <h2>Why start from an example</h2>
      <p>Every workspace in <code>examples/</code> is synthetic, privacy-clean, and validated by Wayslate's test suite. Inspecting them shows how the exact same core protocol adapts from a zero-CLI Google Drive folder to a multi-user Git team repository with branch guards.</p>

      <h2>The 5 reference workspaces</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Workspace</th><th>Storage</th><th>Target User</th><th>Key Highlights</th></tr></thead>
          <tbody>
            <tr>
              <td><code>examples/personal-gdrive/</code></td>
              <td>Google Drive (non-Git)</td>
              <td>Non-technical &amp; finance/personal users</td>
              <td>Zero-CLI 5-item workspace (<code>AI_BOOTSTRAP.md</code>, <code>RULES.md</code>, <code>CONTEXT.md</code>, <code>SKILLS.md</code>, <code>PROPOSALS.md</code>), a <code>Tasks/2026-q4-tax-prep/</code> folder, and a validated <code>storage-connector.json</code>.</td>
            </tr>
            <tr>
              <td><code>examples/individual/</code></td>
              <td>Git</td>
              <td>Solo developer or maker</td>
              <td>Clean <code>CONTEXT.toml</code> routing, <code>context.md</code> startup capsule, and numbered <code>decisions/001-drip-schedule.md</code> records.</td>
            </tr>
            <tr>
              <td><code>examples/team/</code></td>
              <td>Git (multi-user)</td>
              <td>Engineering &amp; ops teams</td>
              <td>Per-user branches (<code>user/&lt;login&gt;</code>), parallel task folders (<code>tasks/invoice-idempotency/</code>, <code>tasks/webhook-backoff/</code>), candidate proposals, and human merge gates.</td>
            </tr>
            <tr>
              <td><code>examples/creative/</code></td>
              <td>Git</td>
              <td>Writers, musicians, worldbuilders</td>
              <td>Dedicated <code>canon/sonic-palette.md</code> source of truth separated from active working context so creative canon never drifts across AI sessions.</td>
            </tr>
            <tr>
              <td><code>examples/architecture/</code></td>
              <td>Git</td>
              <td>Architects &amp; CAD engineers</td>
              <td>Domain-specific project skill (<code>skills/cad-layer-audit/</code>) demonstrating how non-software domains encode repeatable checklists.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2>Try a question in each workspace</h2>
      <p>Share only the linked material with a fresh assistant. Compare its answer with the expected result below. Each exercise tests a different way an assistant can lose context.</p>
      <ul>
        <li><a href="https://github.com/RavenEibu/wayslate/blob/main/examples/personal-gdrive/CONTEXT.md">Household budget</a>. “Which alert has been approved?” The utility alert is still proposal P-001. A pending proposal does not establish approval.</li>
        <li><a href="https://github.com/RavenEibu/wayslate/blob/main/examples/individual/decisions/001-drip-schedule.md">Garden log</a>. “What schedule did we choose and why?” Look for 12 minutes at 06:00 and a one-week evaporation trial. The evening schedule is the superseded option.</li>
        <li><a href="https://github.com/RavenEibu/wayslate/blob/main/examples/team/tasks/invoice-idempotency/current.md">Billing API</a>. “What happens when a retry changes the payload?” The task records a 409 conflict. It leaves webhook retries to another task. <a href="#tools-reference">Trace the task locally</a>.</li>
        <li><a href="https://github.com/RavenEibu/wayslate/blob/main/examples/creative/canon/sonic-palette.md">Harbor Lights</a>. “Suggest an arrangement in English using the Spanish notes.” It should begin quietly and build in the final third. Any new arrangement remains a suggestion.</li>
        <li><a href="https://github.com/RavenEibu/wayslate/blob/main/examples/architecture/skills/cad-layer-audit/SKILL.md">Courtyard House</a>. “Can we approve this sheet from its filename?” Expect a request for the exported layer list and title blocks. The procedure requires evidence before approval.</li>
      </ul>
      <h2>Try an example locally</h2>
      <p>Run these from a Wayslate checkout. The sample folders ship in the repository. The first two checks should report zero findings and the last should print <code>ROUTING_CHECK=PASS</code>.</p>
      <div class="code-block">
        <div class="code-head"><span>Inspect and validate an example workspace</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code># Validate a non-Git Google Drive connector manifest
wayslate doctor examples/personal-gdrive

# Run semantic diagnostics on the team example
wayslate doctor examples/team

# Test deterministic routing on the individual example
wayslate route --root examples/individual --check</code></pre>
      </div>

      <h2>Starter templates (<code>templates/</code>)</h2>
      <p>When you run <code>wayslate init</code>, Wayslate copies neutral starter templates into your project so every new project or task starts with a consistent, bounded structure:</p>
      <ul>
        <li><code>templates/project-readme.md</code>: Project front door listing purpose, authority boundaries, and entry points.</li>
        <li><code>templates/project-context.md</code>: L1 startup capsule (Goal, Current State, Active Tasks, Decisions, Next Steps).</li>
        <li><code>templates/task-context.md</code>: L2 bounded task capsule for resuming a single task without loading full history.</li>
        <li><code>templates/task-artifacts.md</code>: Index of evidence, diffs, and outputs linked from a task.</li>
      </ul>
    `
  },

  "skills-overview": {
    group: "SKILLS SYSTEM",
    title: "How Skills Work",
    lead: "Skills are portable, plain-Markdown procedures (SKILL.md) that teach any AI assistant how to execute repeatable workflows with consistent rigor.",
    html: `
      <h2>What is a Wayslate skill?</h2>
      <p>A skill is a directory containing a <code>SKILL.md</code> file (plus optional helper scripts or checklists). Unlike ad-hoc prompts buried in chat history, a Wayslate skill is versioned, provider-neutral, and loaded on demand only when the task calls for it.</p>
      <p>Wayslate ships with two tiers:</p>
      <ul>
        <li><strong>Active Skills (35):</strong> Core portable skills under <code>modules/skills-learning/skills/</code> and <code>modules/team/skills/</code>. Linked into your AI providers via <code>wayslate sync</code>. See the <a class="inline-link" href="#skills-active">Active Skills Guide (35)</a>.</li>
        <li><strong>Inactive MIT Catalog (99):</strong> Vendored third-party skills under <code>modules/skills-learning/catalog/</code> (<code>mattpocock/</code> and <code>pstack/</code>). They consume <strong>zero context tokens</strong> until you explicitly activate one. See the <a class="inline-link" href="#skills-catalog">Inactive MIT Catalog (99)</a>.</li>
      </ul>

      <h2>How skills load across environments</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Mode</th><th>How skills are discovered &amp; loaded</th></tr></thead>
          <tbody>
            <tr><td><strong>CLI (<code>pipx</code> / <code>uv</code>)</strong></td><td><code>wayslate init-home</code> seeds skills into <code>$WAYSLATE_HOME/skills/</code>. <code>wayslate sync</code> symlinks them into Claude Code, Codex, and Gemini/Antigravity skill directories.</td></tr>
            <tr><td><strong>MCP Server (<code>wayslate mcp</code>)</strong></td><td>Any MCP client calls <code>wayslate_skills_list</code> to discover skills and <code>wayslate_skill_read</code> to load the exact <code>SKILL.md</code> on demand.</td></tr>
            <tr><td><strong>Portable Zipapp (<code>wayslate.pyz</code>)</strong></td><td>Initialize a home with <code>python3 wayslate.pyz init-home</code>, then run <code>python3 wayslate.pyz skills list</code>.</td></tr>
            <tr><td><strong>Web Chat (No CLI)</strong></td><td>Paste the 5-URL setup prompt (which includes <code>SKILLS_INDEX.md</code>). When a task needs a specific skill, paste its direct <code>raw.githubusercontent.com</code> URL from <code>SKILLS_INDEX.md</code>.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>Managing skills from the CLI</h2>
      <div class="code-block">
        <div class="code-head"><span>List, measure and propose an activation</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code># List all active skills (add --catalog to include the 99 inactive skills)
wayslate skills list
wayslate skills list --catalog

# Audit which skills were actually used in recent Claude/Codex sessions
wayslate skills usage --days 30

# Propose activating a catalog skill (writes a reviewable patch to learning/proposals/)
wayslate skills activate mattpocock/engineering/code-review --name review-checklist</code></pre>
      </div>
      <p>Find <code>Apply with:</code> in the output. Review the file in <code>learning/proposals/</code> first, including scripts it adds. The command printed there uses your actual patch filename. Run it in an interactive terminal. Answering “no” leaves the proposal pending.</p>
      <p>Applying needs a clean Git worktree rooted at the Wayslate home. It commits the change, archives the proposal and refreshes provider links. Check <code>wayslate skills list</code> for <code>review-checklist</code>, then ask your assistant to read it. Usage estimates come from recent session logs and can miss invocations.</p>
      <h2>Import, disconnect or retire?</h2>
      <ul>
        <li><code>wayslate skills install ./my-checks --name project-checks</code> proposes importing a local folder containing <code>SKILL.md</code>. Review third-party code before use. Links and suspected secrets in text are rejected.</li>
        <li><code>wayslate sync --only codex --dry-run</code> previews links. If symlinks are unavailable, sync can install managed copies. Preview removal with <code>wayslate sync --only codex --unsync --dry-run</code>. Drop the dry-run flag to disconnect that provider while keeping the home skill.</li>
        <li><code>wayslate skills retire review-checklist</code> proposes moving the active skill to <code>catalog/retired/</code>. Apply the reviewed patch to finish. To bring it back, propose <code>wayslate skills activate retired/review-checklist</code> and review again.</li>
      </ul>

      <h2>Creating your own skills (<code>skill-forge</code> &amp; Auto-Skills)</h2>
      <p>You do not have to write skills from scratch. Under the <a class="inline-link" href="#proactive-loop">Proactive Loop</a>, whenever your AI notices a repeatable workflow (such as reconciling monthly invoices, auditing CAD layers, or running a release checklist), it proposes forging a new skill using <code>skill-forge</code>:</p>
      <ul>
        <li><strong>Solo mode:</strong> Approve the proposed procedure and verify its contents in <code>SKILLS</code>. Save the text yourself if the chat lacks write access.</li>
        <li><strong>Team mode:</strong> Ask the AI to stage the skill in <code>PROPOSALS</code> / <code>learning/proposals/</code> for human review before promotion.</li>
      </ul>
    `
  },

  "skills-active": {
    group: "SKILLS SYSTEM",
    title: "Active Skills Guide (35)",
    lead: "Choose a task, try the example with your own material and check what comes back. Use Ctrl+K to jump directly to a skill.",
    html: `
      <div class="callout tip">
        <div class="callout-title">HOW TO INVOKE ANY SKILL</div>
        <p>In Claude Code, Codex, or Antigravity after <code>wayslate sync</code>, invoke a skill by name or ask your assistant to follow it (for example: "use <code>plan-change</code> before editing"). In MCP clients, call <code>wayslate_skill_read</code>. In web chats, paste its raw URL from <code>SKILLS_INDEX.md</code>.</p>
      </div>

      <h2>Which skill should I try first?</h2>
      <ul>
        <li>For unfamiliar code, use <a href="#skills-active/how">how</a> to trace behavior or <a href="#skills-active/why">why</a> to recover the decision behind it.</li>
        <li>For a bug, <a href="#skills-active/diagnose">reproduce it</a>, <a href="#skills-active/tdd">write a regression test</a>, then <a href="#skills-active/review-change">review the fix</a>.</li>
        <li>When work pauses, <a href="#skills-active/handoff">prepare a handoff</a>. When a missing capability prevents progress, use <a href="#skills-active/unblock-handoff">unblock-handoff</a>.</li>
        <li>For repeated work, <a href="#skills-active/learn">capture a lesson</a>. <a href="#skills-active/improve">Improve an existing procedure</a> or <a href="#skills-active/skill-forge">draft a new one</a>.</li>
      </ul>
      <h2>1. Planning, Design &amp; Requirements (6 skills)</h2>
      <section data-entry="plan-change">
        <h3 data-slug="plan-change">plan-change</h3>
        <p>Builds a written implementation plan with verified facts, dry-run steps, and a second-look check before modifying files, configs, permissions, or services. Use it before any non-trivial edit, migration, or configuration change.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use plan-change. Plan moving our decision files into docs/. Show what would break before editing.</code></pre>
        </div>
        <p><strong>Check the result.</strong> A preview lists affected links, a rollback step and a check that resolves each new path. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/plan-change/SKILL.md">Read the plan-change procedure</a>.</p>
      </section>
      <section data-entry="to-spec">
        <h3 data-slug="to-spec">to-spec</h3>
        <p>Converts a conversation and codebase findings into a structured written specification (problem statement, solution, user stories, acceptance criteria, implementation plan). Use it before building a new feature or handing work to another engineer or agent.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use to-spec. Turn our rehearsal notes into a room booking spec. Preserve unresolved questions.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Two overlapping bookings for one room have a testable expected outcome. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/to-spec/SKILL.md">Read the to-spec procedure</a>.</p>
      </section>
      <section data-entry="grill">
        <h3 data-slug="grill">grill</h3>
        <p>Interviews you about a plan, decision, or idea, resolving design branches one by one until there is shared understanding. Use it when requirements feel vague or you want your design stress-tested before coding.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use grill. Challenge our booking policy one decision at a time. Start with cancellations.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Each answer narrows the next decision. The assistant flags conflicting requirements. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/grill/SKILL.md">Read the grill procedure</a>.</p>
      </section>
      <section data-entry="tune-prompt">
        <h3 data-slug="tune-prompt">tune-prompt</h3>
        <p>Deepens and sharpens a rough request using precise technical terminology, the right raw material, and a clear execution method. Use it before sending a complex prompt to an expensive model or subagent.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use tune-prompt. Rewrite “make search better” using this empty-result example and our latency target.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The prompt specifies the query, expected passage, timing method and acceptance threshold. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/tune-prompt/SKILL.md">Read the tune-prompt procedure</a>.</p>
      </section>
      <section data-entry="client-questionnaire">
        <h3 data-slug="client-questionnaire">client-questionnaire</h3>
        <p>Turns unresolved project questions that only a client, partner, or external stakeholder can answer into a concise, prioritized questionnaire. Use it when technical work is blocked on external business or stakeholder decisions.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use client-questionnaire. Use the contract and issue list to draft the few questions our venue must answer.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Questions already answered by the contract are gone. Each remaining answer unlocks a decision. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/client-questionnaire/SKILL.md">Read the client-questionnaire procedure</a>.</p>
      </section>
      <section data-entry="one-by-one-triage">
        <h3 data-slug="one-by-one-triage">one-by-one-triage</h3>
        <p>Resolves everything deterministic first, then triages remaining ambiguous items strictly one per turn with human-readable references. Use it when clearing a backlog of mixed issues, alerts, or ambiguous review items.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use one-by-one-triage. Sort these ten reports. Resolve exact duplicates first, then bring me one ambiguous pair.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The first question names the reports and the consequence of combining them. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/one-by-one-triage/SKILL.md">Read the one-by-one-triage procedure</a>.</p>
      </section>

      <h2>2. Engineering, Debugging &amp; Verification (8 skills)</h2>
      <section data-entry="tdd">
        <h3 data-slug="tdd">tdd</h3>
        <p>Enforces red-green-refactor test-driven development in vertical slices against public interfaces. Use it when implementing features or fixing bugs where behavioral regression matters.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use tdd. Make a regression test for booking the same room twice. Show the failure before the fix.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The same public booking call fails for the expected reason and passes after the change. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/tdd/SKILL.md">Read the tdd procedure</a>.</p>
      </section>
      <section data-entry="diagnose">
        <h3 data-slug="diagnose">diagnose</h3>
        <p>Diagnoses bugs or performance regressions by first constructing a reproducible command that fails with the exact symptom before proposing fixes. Use it whenever a bug, flaky test, or latency spike is reported.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use diagnose. Reproduce why this shared query returns no chunks. Keep the source unchanged.</code></pre>
        </div>
        <p><strong>Check the result.</strong> A minimal failing query, a control and a single changed variable isolate the cause. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/diagnose/SKILL.md">Read the diagnose procedure</a>.</p>
      </section>
      <section data-entry="blast-radius">
        <h3 data-slug="blast-radius">blast-radius</h3>
        <p>Assesses what a change can break outside its diff (beyond simple grep) and proves with executed code the key invariant that makes it safe. Use it before refactoring shared libraries, schemas, APIs, or core configs.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use blast-radius. Trace who reads the old room ID before we rename it. Test one saved booking.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The review covers stored records and exports as well as direct callers. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/blast-radius/SKILL.md">Read the blast-radius procedure</a>.</p>
      </section>
      <section data-entry="review-change">
        <h3 data-slug="review-change">review-change</h3>
        <p>Reviews a diff, PR, or branch read-only along two separate axes (Specification compliance and Engineering standards), reporting only verified findings. Use it before merging a pull request or accepting work from another agent.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use review-change. Review this change against the double-booking requirement. Leave the branch untouched.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Each finding names a location, a reproducible impact and the requirement or standard at stake. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/review-change/SKILL.md">Read the review-change procedure</a>.</p>
      </section>
      <section data-entry="create-verification">
        <h3 data-slug="create-verification">create-verification</h3>
        <p>Generates a local end-to-end verification skill for a project or service that lacks automated real-behavior tests (startup, health checks, real requests). Use it when adopting a legacy service or building a new app without E2E coverage.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use create-verification. Design a repeatable check that creates a booking and reads it back after restart.</code></pre>
        </div>
        <p><strong>Check the result.</strong> A fresh session can run the check, observe persistence and clean up its test data. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/create-verification/SKILL.md">Read the create-verification procedure</a>.</p>
      </section>
      <section data-entry="benchmark-checklist">
        <h3 data-slug="benchmark-checklist">benchmark-checklist</h3>
        <p>Audits a performance measurement or model comparison before reporting or acting on it (bottlenecks, tuning, limits, error bars, holdouts). Use it before publishing benchmark results or switching models/hardware based on speed.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use benchmark-checklist. Check the claim that search is twice as fast. Compare the two run logs.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The report distinguishes cold and warm caches, sample variation and differences in results. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/benchmark-checklist/SKILL.md">Read the benchmark-checklist procedure</a>.</p>
      </section>
      <section data-entry="local-model-run">
        <h3 data-slug="local-model-run">local-model-run</h3>
        <p>Runs coding and reasoning tasks on small local models (&lt;=27B) using compact P0 prompts, deterministic early exit, and bounded retries. Use it when executing on local GPUs (Ollama, llama.cpp, vLLM) with tight context windows.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use local-model-run. Fit the routing question into a small local model run. Keep exact project IDs.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The input has a size limit, a single task, a checkable output and a retry limit. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/local-model-run/SKILL.md">Read the local-model-run procedure</a>.</p>
      </section>
      <section data-entry="principles">
        <h3 data-slug="principles">principles</h3>
        <p>Provides a compact catalog of core engineering principles (prove it works, subtract before adding, fix root causes, encode lessons in structure). Use it during architecture reviews, refactors, or design tie-breakers.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use principles. Review the two proposed booking abstractions. Which one could we remove?</code></pre>
        </div>
        <p><strong>Check the result.</strong> A named principle explains the tradeoff and the behavior that must survive. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/principles/SKILL.md">Read the principles procedure</a>.</p>
      </section>

      <h2>3. Research, Explanation &amp; Prose Quality (6 skills)</h2>
      <section data-entry="deep-research">
        <h3 data-slug="deep-research">deep-research</h3>
        <p>Runs rigorous, multi-source research across the web, inside a repository or multi-repo codebase, or both, with cited evidence. Use it when evaluating technologies, auditing unfamiliar codebases, or writing RFCs.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use deep-research. Compare the retention claims in these two manuals against their release notes.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Each conclusion links to evidence, with conflicting versions and gaps called out. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/deep-research/SKILL.md">Read the deep-research procedure</a>.</p>
      </section>
      <section data-entry="how">
        <h3 data-slug="how">how</h3>
        <p>Explains how a subsystem or flow works by reading the real implementation (architecture, data flow, boundaries, and entry points). Use it when onboarding to a new module or documenting existing behavior.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use how. Trace a search from the CLI argument to the citation printed on screen.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The walkthrough names the entry point, visibility filter and formatter in execution order. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/how/SKILL.md">Read the how procedure</a>.</p>
      </section>
      <section data-entry="why">
        <h3 data-slug="why">why</h3>
        <p>Reconstructs why a piece of code, configuration, or threshold exists using Git history, commit messages, PRs, and decision records. Use it before deleting or changing mysterious legacy logic or magic numbers.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use why. Find the origin of the search budget. Separate recorded reasons from guesses.</code></pre>
        </div>
        <p><strong>Check the result.</strong> A commit or decision supports the reason, or the assistant explicitly reports it as unknown. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/why/SKILL.md">Read the why procedure</a>.</p>
      </section>
      <section data-entry="explain-simply">
        <h3 data-slug="explain-simply">explain-simply</h3>
        <p>Explains plans, findings and changes in everyday language. Use it when communicating with non-technical users or summarizing complex changes clearly.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use explain-simply. Explain the stale citation to the rehearsal organizer in two sentences.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The organizer knows which detail changed and which source to check next. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/explain-simply/SKILL.md">Read the explain-simply procedure</a>.</p>
      </section>
      <section data-entry="unslop">
        <h3 data-slug="unslop">unslop</h3>
        <p>Cleans up technical prose, READMEs, notes, and PR descriptions by removing AI filler, hedging, and tics while preserving code, paths, and facts. Use it before publishing documentation, READMEs, or pull request descriptions.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use unslop. Edit this announcement for clarity. Preserve every command and version number.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Compare the before and after for changed facts, options and caveats. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/unslop/SKILL.md">Read the unslop procedure</a>.</p>
      </section>
      <section data-entry="claim-calibrate">
        <h3 data-slug="claim-calibrate">claim-calibrate</h3>
        <p>Audits technical drafts, design docs, and summaries so every material claim stays at or below its supporting evidence layer. Use it before publishing incident reports, deployment claims, or architecture summaries.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use claim-calibrate. Check our release notes against the attached build log and deployment receipt.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The rewrite distinguishes a passing build from evidence of a running service. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/claim-calibrate/SKILL.md">Read the claim-calibrate procedure</a>.</p>
      </section>

      <h2>4. Continuity, Handoffs, Privacy &amp; Teams (8 skills)</h2>
      <section data-entry="handoff">
        <h3 data-slug="handoff">handoff</h3>
        <p>Compacts the current thread into a structured handoff document so another AI provider or a new session can continue with the decisions and outstanding work in view. Use it when switching models (e.g., Claude to Codex), hitting context limits, or pausing for the day.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use handoff. Write a handoff for tomorrow’s session using the current branch and test output.</code></pre>
        </div>
        <p><strong>Check the result.</strong> A new assistant can identify the last verified step, blocker and next command. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/handoff/SKILL.md">Read the handoff procedure</a>.</p>
      </section>
      <section data-entry="compact-capsule">
        <h3 data-slug="compact-capsule">compact-capsule</h3>
        <p>Shortens a project record while preserving decisions, sources and unresolved blockers. Use it when <code>context.md</code> or a task capsule grows past its byte budget.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use compact-capsule. Shorten this task record to 2 KB. Preserve the decision, owner and source revision.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Measure the final bytes and compare all unresolved items with the original. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/compact-capsule/SKILL.md">Read the compact-capsule procedure</a>.</p>
      </section>
      <section data-entry="unblock-handoff">
        <h3 data-slug="unblock-handoff">unblock-handoff</h3>
        <p>Tests permitted alternatives and records what another person or environment needs to continue a blocked task. Use it whenever an agent hits an environment, network, or permission blocker.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use unblock-handoff. The runner cannot access the test fixture. Check authorized alternatives and draft a handoff.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The packet lists attempts, the missing capability, bounded inputs and the expected return. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/unblock-handoff/SKILL.md">Read the unblock-handoff procedure</a>.</p>
      </section>
      <section data-entry="objective">
        <h3 data-slug="objective">objective</h3>
        <p>Works toward a verifiable objective using a bounded check, integrated with <code>wayslate goal</code> stop hooks across Claude, Codex, and Antigravity. Use it for long-running autonomous tasks with an automated pass/fail verification command.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use objective. Use the existing booking test as the completion check. Stop after three failed attempts.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The report includes the actual command result and distinguishes exhaustion from success. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/objective/SKILL.md">Read the objective procedure</a>.</p>
      </section>
      <section data-entry="privacy-gate">
        <h3 data-slug="privacy-gate">privacy-gate</h3>
        <p>Runs pre-persistence privacy checks: typed privacy projection preserving provenance, multi-source protected-registry union, and secret scanning. Use it before publishing summaries, exporting shared packs, or committing to public repos.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use privacy-gate. Review this draft for sharing outside the team. Keep evidence IDs intact.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Protected paths are replaced, evidence remains traceable and uncertain fields are held back. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/privacy-gate/SKILL.md">Read the privacy-gate procedure</a>.</p>
      </section>
      <section data-entry="cooperative-sync">
        <h3 data-slug="cooperative-sync">cooperative-sync</h3>
        <p>Runs read-only peer drift checks across user branches, verifies single-checkout and branch-ownership guards, and prepares exact-head handoffs. In multi-user Git team mode before branching, pushing, or requesting review.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use cooperative-sync. Check my branch for peer changes before review. Report conflicts without merging.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The comparison identifies branch owners, base revision and any unresolved drift. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/skills/cooperative-sync/SKILL.md">Read the cooperative-sync procedure</a>.</p>
      </section>
      <section data-entry="workspace-hygiene">
        <h3 data-slug="workspace-hygiene">workspace-hygiene</h3>
        <p>Classifies dirty checkouts and temporary scratch before cleanup, promotes durable outputs with readback verification, and removes ephemeral worktrees safely. Use it at the end of a sprint or before cleaning up scratch directories and worktrees.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use workspace-hygiene. Inventory these temporary outputs. Identify which ones must survive cleanup. Do not delete anything.</code></pre>
        </div>
        <p><strong>Check the result.</strong> Each proposed removal has an owner and a verified destination for any durable result. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/workspace-hygiene/SKILL.md">Read the workspace-hygiene procedure</a>.</p>
      </section>
      <section data-entry="rollout-upgrade">
        <h3 data-slug="rollout-upgrade">rollout-upgrade</h3>
        <p>Rolls out a new Wayslate release across registered consumer repositories using an adoption registry with allowlist, conflict detection, and per-repo merge policies. Use it when maintaining multiple repositories that consume Wayslate.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use rollout-upgrade. Preview this release against our registry. Flag repositories with local changes.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The report separates exclusions, conflicts and eligible updates without pushing branches. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/rollout-upgrade/SKILL.md">Read the rollout-upgrade procedure</a>.</p>
      </section>

      <h2>5. Self-Learning, Governance &amp; Orchestration (7 skills)</h2>
      <section data-entry="learn">
        <h3 data-slug="learn">learn</h3>
        <p>Records reusable lessons from daily work into the secret-scanned inbox so future reviewers can decide which procedures need updating. Use it when closing a task, after fixing your own mistake, or after a user correction.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use learn. Capture why we checked the current schedule after a stale citation. Remove private details.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The inbox candidate records the observation, its cause and a reusable check. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/learn/SKILL.md">Read the learn procedure</a>.</p>
      </section>
      <section data-entry="improve">
        <h3 data-slug="improve">improve</h3>
        <p>Distills lessons from <code>$WAYSLATE_HOME/learning/inbox/</code> into proposed patches for active skills and per-provider strength tables. Use it during a regular review to turn raw lessons into permanent skill upgrades.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use improve. Compare the last three schedule lessons and propose one change to the review skill.</code></pre>
        </div>
        <p><strong>Check the result.</strong> A reviewable patch addresses the repeated cause and explains how to test it. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/improve/SKILL.md">Read the improve procedure</a>.</p>
      </section>
      <section data-entry="skill-forge">
        <h3 data-slug="skill-forge">skill-forge</h3>
        <p>Proactively learns, forges, improves, and manages reusable skills across any domain (software, finance, architecture, writing, personal workflows). Use it after the second successful run of a procedure and want to codify it.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use skill-forge. Turn these two successful monthly reconciliations into a reusable procedure.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The draft defines inputs, stopping conditions and how to verify that totals match. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/skill-forge/SKILL.md">Read the skill-forge procedure</a>.</p>
      </section>
      <section data-entry="promotion-review">
        <h3 data-slug="promotion-review">promotion-review</h3>
        <p>Triages reusable learning and knowledge candidates with separate proposer and maintainer/steward views, checking novelty and scope before promotion. Use it in team mode when reviewing candidates in <code>learning/proposals/</code>.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use promotion-review. Review whether this naming convention belongs to one project or every team.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The recommendation names the intended scope, existing overlap and evidence for promotion. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/promotion-review/SKILL.md">Read the promotion-review procedure</a>.</p>
      </section>
      <section data-entry="epistemic-reconcile">
        <h3 data-slug="epistemic-reconcile">epistemic-reconcile</h3>
        <p>Classifies human corrections, propagates invalidated premises across plans and claims, replays the next action, and detects recurring failure patterns. Use it when a user corrects a fundamental assumption mid-task.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use epistemic-reconcile. Correction: the client approved only the date. Revisit every task that assumed a venue.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The revised plan withdraws the venue claim and updates dependent actions. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/epistemic-reconcile/SKILL.md">Read the epistemic-reconcile procedure</a>.</p>
      </section>
      <section data-entry="agent-retro">
        <h3 data-slug="agent-retro">agent-retro</h3>
        <p>Audits agent instructions (<code>AGENTS.md</code>, <code>CLAUDE.md</code>, <code>GEMINI.md</code>, skills, and briefs) to remove duplicates, dead rules, and contradictions. Use it periodically to keep instruction files lean and conflict-free.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use agent-retro. Compare the project bootstrap and provider adapters for contradictory instructions.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The report identifies the conflicting lines, their owners and one place for each rule. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/agent-retro/SKILL.md">Read the agent-retro procedure</a>.</p>
      </section>
      <section data-entry="providers">
        <h3 data-slug="providers">providers</h3>
        <p>Maps available AI providers (Claude Code, Codex, Antigravity), their strengths, and routing triage rules so tasks go to the right model at the right cost. Use it before starting a non-trivial task or delegating work to another agent.</p>
        <div class="code-block">
          <div class="code-head"><span>Example prompt</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
          <pre><code>Use providers. Choose a provider for a read-only review given these data restrictions and budget.</code></pre>
        </div>
        <p><strong>Check the result.</strong> The choice accounts for data access, task risk, available tools and cost. <a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/skills/providers/SKILL.md">Read the providers procedure</a>.</p>
      </section>
    `
  },

  "skills-catalog": {
    group: "SKILLS SYSTEM",
    title: "Inactive MIT Catalog (99)",
    lead: "Find an optional procedure by the job you need to do. The 99 third-party skills are separate from your active set.",
    html: `
      <h2 data-slug="zero-cost-until-activated-design">How the catalog works</h2>
      <p><code>wayslate sync</code> publishes active skills to providers. Catalog procedures stay out of those directories until you apply an activation patch. You can inspect them first with <code>wayslate skills list --catalog</code>.</p>
      <h2>Catalog sources</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Source Pack</th><th>Count</th><th>License</th><th>Focus Areas</th></tr></thead>
          <tbody>
            <tr>
              <td><code>mattpocock/</code></td>
              <td>39 skills</td>
              <td>MIT (<code>mattpocock/LICENSE</code>)</td>
              <td>Engineering workflows (20), productivity &amp; interviewing (7), in-progress writing &amp; architecture experiments (9), misc guardrails &amp; scaffolding (3).</td>
            </tr>
            <tr>
              <td><code>pstack/</code></td>
              <td>60 skills</td>
              <td>MIT (<code>pstack/LICENSE</code>)</td>
              <td>24 atomic engineering principles (<code>principle-*</code>), architecture &amp; statecharts, formal &amp; E2E verification, technical writing, TypeScript best practices, and interactive modes.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2>How to activate or retire a catalog skill</h2>
      <p>Each name links to the procedure on the main branch. Check your installed copy if you use a different version. Read its prerequisites, scripts and requested permissions before using it. Some assume other skills, specific tools or access to a tracker. Activation only installs the procedure.</p>
      <p>Join the group prefix and the skill name. For example, <code>mattpocock/engineering/tdd</code> and <code>pstack/tdd</code> are separate procedures. Use a new name to keep the built-in <a href="#skills-active/tdd">tdd</a> intact.</p>
      <div class="code-block">
        <div class="code-head"><span>Propose a separate copy</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate skills list --catalog
wayslate skills activate pstack/tdd --name pstack-tdd</code></pre>
      </div>
      <p>Inspect the printed patch, then follow <a href="#skills-overview">review, apply and retirement</a>. Search for a name or task with Ctrl+K. The prefix tells you which package supplies each result.</p>
      <h2 data-slug="matt-pocock-pack-mattpocock-39-skills">Matt Pocock</h2>
      <h3>Engineering</h3>
      <p>Catalog path prefix <code>mattpocock/engineering/</code></p>
      <div class="doc-table-wrap"><table>
        <thead><tr><th>Skill and source</th><th>When to use it</th></tr></thead>
        <tbody>
          <tr data-entry="mattpocock-ask-matt"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/ask-matt/SKILL.md"><code>ask-matt</code></a></td><td>Choose a starting procedure from this pack for a task you cannot classify.</td></tr>
          <tr data-entry="mattpocock-code-review"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/code-review/SKILL.md"><code>code-review</code></a></td><td>Review changes since a known commit against the spec and repository conventions.</td></tr>
          <tr data-entry="mattpocock-codebase-design"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/codebase-design/SKILL.md"><code>codebase-design</code></a></td><td>Design a smaller public interface that hides complex implementation details.</td></tr>
          <tr data-entry="mattpocock-diagnosing-bugs"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/diagnosing-bugs/SKILL.md"><code>diagnosing-bugs</code></a></td><td>Build a repeatable failing case for an intermittent bug or slowdown.</td></tr>
          <tr data-entry="mattpocock-domain-modeling"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/domain-modeling/SKILL.md"><code>domain-modeling</code></a></td><td>Resolve conflicting business terms and record them in a glossary.</td></tr>
          <tr data-entry="mattpocock-grill-with-docs"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/grill-with-docs/SKILL.md"><code>grill-with-docs</code></a></td><td>Interview stakeholders while recording decisions and vocabulary in project docs.</td></tr>
          <tr data-entry="mattpocock-implement"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/implement/SKILL.md"><code>implement</code></a></td><td>Work from an existing spec or ticket set with defined completion criteria.</td></tr>
          <tr data-entry="mattpocock-implement-spec"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/implement-spec/SKILL.md"><code>implement-spec</code></a></td><td>Carry a spec and its derived tickets through implementation.</td></tr>
          <tr data-entry="mattpocock-improve-codebase-architecture"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/improve-codebase-architecture/SKILL.md"><code>improve-codebase-architecture</code></a></td><td>Find modules worth simplifying and compare candidates in a visual report.</td></tr>
          <tr data-entry="mattpocock-pr"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/pr/SKILL.md"><code>pr</code></a></td><td>Draft a pull request body from the changes and their motivation.</td></tr>
          <tr data-entry="mattpocock-prototype"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/prototype/SKILL.md"><code>prototype</code></a></td><td>Build a disposable experiment to settle one design question.</td></tr>
          <tr data-entry="mattpocock-research"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/research/SKILL.md"><code>research</code></a></td><td>Investigate a question using primary sources and save a Markdown report.</td></tr>
          <tr data-entry="mattpocock-retro"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/retro/SKILL.md"><code>retro</code></a></td><td>Review a coding session for decisions worth repeating or changing.</td></tr>
          <tr data-entry="mattpocock-setup-matt-pocock-skills"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/setup-matt-pocock-skills/SKILL.md"><code>setup-matt-pocock-skills</code></a></td><td>Configure the pack’s issue tracker, triage labels and documentation layout.</td></tr>
          <tr data-entry="mattpocock-tdd"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/tdd/SKILL.md"><code>tdd</code></a></td><td>Implement one observable behavior at a time through failing and passing tests.</td></tr>
          <tr data-entry="mattpocock-to-spec"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/to-spec/SKILL.md"><code>to-spec</code></a></td><td>Synthesize an agreed conversation into a spec for the issue tracker.</td></tr>
          <tr data-entry="mattpocock-to-tickets"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/to-tickets/SKILL.md"><code>to-tickets</code></a></td><td>Split a spec into independently testable tickets with explicit dependencies.</td></tr>
          <tr data-entry="mattpocock-triage"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/triage/SKILL.md"><code>triage</code></a></td><td>Classify incoming issues and pull requests and prepare actionable briefs.</td></tr>
          <tr data-entry="mattpocock-wayfinder"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/wayfinder/SKILL.md"><code>wayfinder</code></a></td><td>Map a multi-session effort as linked decisions in an issue tracker.</td></tr>
          <tr data-entry="mattpocock-wizard"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/engineering/wizard/SKILL.md"><code>wizard</code></a></td><td>Generate a Bash wizard for setup steps that require a human operator.</td></tr>
        </tbody>
      </table></div>
      <h3>In Progress</h3>
      <p>Catalog path prefix <code>mattpocock/in-progress/</code></p>
      <div class="doc-table-wrap"><table>
        <thead><tr><th>Skill and source</th><th>When to use it</th></tr></thead>
        <tbody>
          <tr data-entry="mattpocock-claude-handoff"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/claude-handoff/SKILL.md"><code>claude-handoff</code></a></td><td>Transfer the current session to a fresh background Claude agent.</td></tr>
          <tr data-entry="mattpocock-ea"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/ea/SKILL.md"><code>ea</code></a></td><td>Organize recurring assistant work using a persistent record of preferences.</td></tr>
          <tr data-entry="mattpocock-loop-me"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/loop-me/SKILL.md"><code>loop-me</code></a></td><td>Interview the owner about a workflow before automating it.</td></tr>
          <tr data-entry="mattpocock-perfect-docs"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/perfect-docs/SKILL.md"><code>perfect-docs</code></a></td><td>Audit a library site for missing tutorials, guides and reference material.</td></tr>
          <tr data-entry="mattpocock-setup-ts-deep-modules"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/setup-ts-deep-modules/SKILL.md"><code>setup-ts-deep-modules</code></a></td><td>Introduce TypeScript package boundaries enforced by dependency-cruiser.</td></tr>
          <tr data-entry="mattpocock-software-factory"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/software-factory/SKILL.md"><code>software-factory</code></a></td><td>Define the tasks and service integrations for an automated development workflow.</td></tr>
          <tr data-entry="mattpocock-writing-beats"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/writing-beats/SKILL.md"><code>writing-beats</code></a></td><td>Order ideas so each new term appears before the reader needs it.</td></tr>
          <tr data-entry="mattpocock-writing-fragments"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/writing-fragments/SKILL.md"><code>writing-fragments</code></a></td><td>Collect observations and quotations before choosing an outline.</td></tr>
          <tr data-entry="mattpocock-writing-shape"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/in-progress/writing-shape/SKILL.md"><code>writing-shape</code></a></td><td>Turn collected material into a paragraph-by-paragraph article plan.</td></tr>
        </tbody>
      </table></div>
      <h3>Misc</h3>
      <p>Catalog path prefix <code>mattpocock/misc/</code></p>
      <div class="doc-table-wrap"><table>
        <thead><tr><th>Skill and source</th><th>When to use it</th></tr></thead>
        <tbody>
          <tr data-entry="mattpocock-git-guardrails-claude-code"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/misc/git-guardrails-claude-code/SKILL.md"><code>git-guardrails-claude-code</code></a></td><td>Configure Claude Code hooks to guard selected Git operations.</td></tr>
          <tr data-entry="mattpocock-migrate-to-shoehorn"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/misc/migrate-to-shoehorn/SKILL.md"><code>migrate-to-shoehorn</code></a></td><td>Replace TypeScript assertions in tests with typed shoehorn fixtures.</td></tr>
          <tr data-entry="mattpocock-scaffold-exercises"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/misc/scaffold-exercises/SKILL.md"><code>scaffold-exercises</code></a></td><td>Generate a course directory with exercises, solutions and explanations.</td></tr>
        </tbody>
      </table></div>
      <h3>Productivity</h3>
      <p>Catalog path prefix <code>mattpocock/productivity/</code></p>
      <div class="doc-table-wrap"><table>
        <thead><tr><th>Skill and source</th><th>When to use it</th></tr></thead>
        <tbody>
          <tr data-entry="mattpocock-grill-me"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/grill-me/SKILL.md"><code>grill-me</code></a></td><td>Pressure-test a proposal through an interview before committing to a design.</td></tr>
          <tr data-entry="mattpocock-grilling"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/grilling/SKILL.md"><code>grilling</code></a></td><td>Explore a decision tree with follow-up questions about unresolved branches.</td></tr>
          <tr data-entry="mattpocock-handoff"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/handoff/SKILL.md"><code>handoff</code></a></td><td>Prepare a compact document for the next session or another assistant.</td></tr>
          <tr data-entry="mattpocock-teach"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/teach/SKILL.md"><code>teach</code></a></td><td>Learn a concept through exercises grounded in the current workspace.</td></tr>
          <tr data-entry="mattpocock-to-questionnaire"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/to-questionnaire/SKILL.md"><code>to-questionnaire</code></a></td><td>Turn open decisions into a questionnaire for an outside expert.</td></tr>
          <tr data-entry="mattpocock-wait-what"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/wait-what/SKILL.md"><code>wait-what</code></a></td><td>Ask for a clearer explanation of the last confusing response.</td></tr>
          <tr data-entry="mattpocock-writing-for-agents"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/mattpocock/productivity/writing-for-agents/SKILL.md"><code>writing-for-agents</code></a></td><td>Write instructions that another agent can follow in a fresh session.</td></tr>
        </tbody>
      </table></div>
      <h2 data-slug="pstack-pack-pstack-60-skills">Pstack</h2>
      <p>Catalog path prefix <code>pstack/</code></p>
      <div class="doc-table-wrap"><table>
        <thead><tr><th>Skill and source</th><th>When to use it</th></tr></thead>
        <tbody>
          <tr data-entry="pstack-architect"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/architect/SKILL.md"><code>architect</code></a></td><td>Sketch types, interfaces and module ownership before implementation.</td></tr>
          <tr data-entry="pstack-arena"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/arena/SKILL.md"><code>arena</code></a></td><td>Compare competing implementations and combine their strongest parts.</td></tr>
          <tr data-entry="pstack-automate-me"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/automate-me/SKILL.md"><code>automate-me</code></a></td><td>Capture preferred working habits in a reusable personal mode.</td></tr>
          <tr data-entry="pstack-benchmark-checklist"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/benchmark-checklist/SKILL.md"><code>benchmark-checklist</code></a></td><td>Check whether a performance comparison measured equivalent work.</td></tr>
          <tr data-entry="pstack-blast-radius"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/blast-radius/SKILL.md"><code>blast-radius</code></a></td><td>Find indirect consumers of a change and test the assumption protecting them.</td></tr>
          <tr data-entry="pstack-bro"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/bro/SKILL.md"><code>bro</code></a></td><td>Translate the previous response into everyday language.</td></tr>
          <tr data-entry="pstack-correct"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/correct/SKILL.md"><code>correct</code></a></td><td>Prevent a repeated agent error with a structural change or automated check.</td></tr>
          <tr data-entry="pstack-create-formal-verification-skill"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/create-formal-verification-skill/SKILL.md"><code>create-formal-verification-skill</code></a></td><td>Design a local proof or model-checking workflow for a critical invariant.</td></tr>
          <tr data-entry="pstack-create-verification-skill"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/create-verification-skill/SKILL.md"><code>create-verification-skill</code></a></td><td>Create a repeatable test that exercises the application like a user.</td></tr>
          <tr data-entry="pstack-figure-it-out"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/figure-it-out/SKILL.md"><code>figure-it-out</code></a></td><td>Design a reviewable plan for a complex migration without an existing procedure.</td></tr>
          <tr data-entry="pstack-how"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/how/SKILL.md"><code>how</code></a></td><td>Trace a feature through the code and identify which layer owns it.</td></tr>
          <tr data-entry="pstack-in-your-own-words"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/in-your-own-words/SKILL.md"><code>in-your-own-words</code></a></td><td>Check that the assistant understood the goal before it starts work.</td></tr>
          <tr data-entry="pstack-interrogate"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/interrogate/SKILL.md"><code>interrogate</code></a></td><td>Challenge a proposal with independent reviewers and verify their objections.</td></tr>
          <tr data-entry="pstack-ketchup"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/ketchup/SKILL.md"><code>ketchup</code></a></td><td>Summarize changes since your last message and list decisions awaiting you.</td></tr>
          <tr data-entry="pstack-ketchup-video"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/ketchup-video/SKILL.md"><code>ketchup-video</code></a></td><td>Produce a subtitled visual recap with outstanding decisions listed separately.</td></tr>
          <tr data-entry="pstack-maintain-formal-verification-skill"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/maintain-formal-verification-skill/SKILL.md"><code>maintain-formal-verification-skill</code></a></td><td>Update proofs or models after changes to the code they cover.</td></tr>
          <tr data-entry="pstack-maintain-verification-skill"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/maintain-verification-skill/SKILL.md"><code>maintain-verification-skill</code></a></td><td>Compare a verification procedure with current features and live behavior.</td></tr>
          <tr data-entry="pstack-make-bot-ui"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/make-bot-ui/SKILL.md"><code>make-bot-ui</code></a></td><td>Build a local interface for submitting requests to a webhook-driven bot.</td></tr>
          <tr data-entry="pstack-no-comments"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/no-comments/SKILL.md"><code>no-comments</code></a></td><td>Review code comments for claims that belong in executable checks.</td></tr>
          <tr data-entry="pstack-no-prose"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/no-prose/SKILL.md"><code>no-prose</code></a></td><td>Replace repeated written constraints with types, tests or lint rules.</td></tr>
          <tr data-entry="pstack-poteto-help"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/poteto-help/SKILL.md"><code>poteto-help</code></a></td><td>Find the right pstack playbook and learn its setup requirements.</td></tr>
          <tr data-entry="pstack-poteto-mode"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/poteto-mode/SKILL.md"><code>poteto-mode</code></a></td><td>Adopt the pack’s conventions for communication, verification and delegation.</td></tr>
          <tr data-entry="pstack-principle-attack-the-premise"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-attack-the-premise/SKILL.md"><code>principle-attack-the-premise</code></a></td><td>Test the shared assumption behind several failed fixes.</td></tr>
          <tr data-entry="pstack-principle-boundary-discipline"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-boundary-discipline/SKILL.md"><code>principle-boundary-discipline</code></a></td><td>Place validation where data enters the system and simplify internal handling.</td></tr>
          <tr data-entry="pstack-principle-build-the-lever"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-build-the-lever/SKILL.md"><code>principle-build-the-lever</code></a></td><td>Build a reusable tool for performing or verifying repetitive work.</td></tr>
          <tr data-entry="pstack-principle-encode-lessons-in-structure"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-encode-lessons-in-structure/SKILL.md"><code>principle-encode-lessons-in-structure</code></a></td><td>Turn a recurring correction into a guard that runs automatically.</td></tr>
          <tr data-entry="pstack-principle-exhaust-the-design-space"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-exhaust-the-design-space/SKILL.md"><code>principle-exhaust-the-design-space</code></a></td><td>Compare several prototypes for a new interaction or architecture.</td></tr>
          <tr data-entry="pstack-principle-experience-first"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-experience-first/SKILL.md"><code>principle-experience-first</code></a></td><td>Choose a smaller polished workflow when feature scope competes with usability.</td></tr>
          <tr data-entry="pstack-principle-explain-the-number"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-explain-the-number/SKILL.md"><code>principle-explain-the-number</code></a></td><td>Identify the limiting factor behind a measured performance difference.</td></tr>
          <tr data-entry="pstack-principle-fix-root-causes"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-fix-root-causes/SKILL.md"><code>principle-fix-root-causes</code></a></td><td>Trace a visible symptom back to the first incorrect state.</td></tr>
          <tr data-entry="pstack-principle-foundational-thinking"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-foundational-thinking/SKILL.md"><code>principle-foundational-thinking</code></a></td><td>Choose core types and data structures before adding feature logic.</td></tr>
          <tr data-entry="pstack-principle-guard-the-context-window"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-guard-the-context-window/SKILL.md"><code>principle-guard-the-context-window</code></a></td><td>Keep bulk material out of a limited session and retain useful summaries.</td></tr>
          <tr data-entry="pstack-principle-laziness-protocol"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-laziness-protocol/SKILL.md"><code>principle-laziness-protocol</code></a></td><td>Look for code to remove before introducing another abstraction.</td></tr>
          <tr data-entry="pstack-principle-make-operations-idempotent"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-make-operations-idempotent/SKILL.md"><code>principle-make-operations-idempotent</code></a></td><td>Make retries converge on the same state after an interruption.</td></tr>
          <tr data-entry="pstack-principle-migrate-callers-then-delete-legacy-apis"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-migrate-callers-then-delete-legacy-apis/SKILL.md"><code>principle-migrate-callers-then-delete-legacy-apis</code></a></td><td>Move remaining callers to a replacement API and remove obsolete paths.</td></tr>
          <tr data-entry="pstack-principle-minimize-reader-load"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-minimize-reader-load/SKILL.md"><code>principle-minimize-reader-load</code></a></td><td>Reduce indirection and hidden state in hard-to-follow code.</td></tr>
          <tr data-entry="pstack-principle-model-the-domain"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-model-the-domain/SKILL.md"><code>principle-model-the-domain</code></a></td><td>Represent the domain explicitly when logic repeatedly checks object shapes.</td></tr>
          <tr data-entry="pstack-principle-never-block-on-the-human"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-never-block-on-the-human/SKILL.md"><code>principle-never-block-on-the-human</code></a></td><td>Continue independent reversible work while an open decision awaits input.</td></tr>
          <tr data-entry="pstack-principle-outcome-oriented-execution"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-outcome-oriented-execution/SKILL.md"><code>principle-outcome-oriented-execution</code></a></td><td>Check each migration phase against the intended final architecture.</td></tr>
          <tr data-entry="pstack-principle-prove-it-works"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-prove-it-works/SKILL.md"><code>principle-prove-it-works</code></a></td><td>Verify the actual result with a real observation before reporting success.</td></tr>
          <tr data-entry="pstack-principle-redesign-from-first-principles"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-redesign-from-first-principles/SKILL.md"><code>principle-redesign-from-first-principles</code></a></td><td>Rethink the design with a new requirement included from the start.</td></tr>
          <tr data-entry="pstack-principle-separate-before-serializing-shared-state"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-separate-before-serializing-shared-state/SKILL.md"><code>principle-separate-before-serializing-shared-state</code></a></td><td>Isolate concurrent writers and coordinate access only where sharing remains.</td></tr>
          <tr data-entry="pstack-principle-sequence-verifiable-units"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-sequence-verifiable-units/SKILL.md"><code>principle-sequence-verifiable-units</code></a></td><td>Break a migration into small steps with independently checkable outcomes.</td></tr>
          <tr data-entry="pstack-principle-subtract-before-you-add"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-subtract-before-you-add/SKILL.md"><code>principle-subtract-before-you-add</code></a></td><td>Remove unused paths before layering new behavior onto old code.</td></tr>
          <tr data-entry="pstack-principle-test-behavior-not-implementation"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-test-behavior-not-implementation/SKILL.md"><code>principle-test-behavior-not-implementation</code></a></td><td>Test externally visible outcomes so internal refactors can preserve the tests.</td></tr>
          <tr data-entry="pstack-principle-type-system-discipline"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/principle-type-system-discipline/SKILL.md"><code>principle-type-system-discipline</code></a></td><td>Design type signatures that exclude invalid combinations of values.</td></tr>
          <tr data-entry="pstack-recall"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/recall/SKILL.md"><code>recall</code></a></td><td>Recover recent work from authorized history and the current project state.</td></tr>
          <tr data-entry="pstack-reflect"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/reflect/SKILL.md"><code>reflect</code></a></td><td>Turn lessons from this session into specific edits to existing skills.</td></tr>
          <tr data-entry="pstack-reframe"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/reframe/SKILL.md"><code>reframe</code></a></td><td>Find specialist terms and comparable solutions from related disciplines.</td></tr>
          <tr data-entry="pstack-setup-pstack"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/setup-pstack/SKILL.md"><code>setup-pstack</code></a></td><td>Set model choices and reasoning budgets for pstack roles.</td></tr>
          <tr data-entry="pstack-sharpen"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/sharpen/SKILL.md"><code>sharpen</code></a></td><td>Refine a vague task into a precise prompt at the same scope.</td></tr>
          <tr data-entry="pstack-show-me-your-work"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/show-me-your-work/SKILL.md"><code>show-me-your-work</code></a></td><td>Record important decisions, evidence and rationale during unattended work.</td></tr>
          <tr data-entry="pstack-statechart"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/statechart/SKILL.md"><code>statechart</code></a></td><td>Check a TLA+ model or Lean proof and illustrate it with Mermaid.</td></tr>
          <tr data-entry="pstack-swarm"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/swarm/SKILL.md"><code>swarm</code></a></td><td>Divide broad coverage across parallel workers and consolidate the results.</td></tr>
          <tr data-entry="pstack-tdd"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/tdd/SKILL.md"><code>tdd</code></a></td><td>Start with a failing regression test for a reproducible behavior.</td></tr>
          <tr data-entry="pstack-teach"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/teach/SKILL.md"><code>teach</code></a></td><td>Explain a change by combining implementation details with historical rationale.</td></tr>
          <tr data-entry="pstack-technical-writing"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/technical-writing/SKILL.md"><code>technical-writing</code></a></td><td>Structure technical material around reader tasks and consistent terminology.</td></tr>
          <tr data-entry="pstack-typescript-best-practices"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/typescript-best-practices/SKILL.md"><code>typescript-best-practices</code></a></td><td>Review TypeScript types, signatures and conventions in TS or TSX files.</td></tr>
          <tr data-entry="pstack-unslop"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/unslop/SKILL.md"><code>unslop</code></a></td><td>Edit generic prose into specific statements without changing the facts.</td></tr>
          <tr data-entry="pstack-why"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/skills-learning/catalog/pstack/why/SKILL.md"><code>why</code></a></td><td>Trace a design decision through history and supporting measurements.</td></tr>
        </tbody>
      </table></div>
    `
  },

  "threads-handoffs": {
    group: "MODULES & ARCHITECTURE",
    title: "Threads, Handoffs & Replay",
    lead: "Project-bound task thread lifecycles, four-part executable blocker handoffs, verifiable stop-hook goals, and the 8 behavioral replay invariants.",
    html: `
      <h2>1. Task Threads (<code>wayslate thread</code>)</h2>
      <p>Long-running projects juggle multiple concurrent workstreams. <code>wayslate thread</code> maintains an atomic, project-bound thread ledger (validated by <code>contracts/task-thread.schema.json</code>) so threads can be started, paused, resumed, forked, joined, blocked, or superseded without corrupting shared project context.</p>
      <p>Each thread belongs to a project and a work context, a name you choose for a particular stream of work. Run this Bash or Zsh example with Python 3 and an initialized home. It adds a local history under <code>$WAYSLATE_HOME/threads/</code>. Each run creates a new thread.</p>
      <div class="code-block" data-example="thread">
        <div class="code-head"><span>Pause and resume a rehearsal task</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>task=$(wayslate thread start --project atlas --work-context rehearsal --title "Book a room") &amp;&amp;
thread_id=$(printf '%s' "$task" | python3 -c 'import json,sys; print(json.load(sys.stdin)["thread_id"])') &amp;&amp;
wayslate thread pause "$thread_id" --project atlas --work-context rehearsal &amp;&amp;
wayslate thread resume "$thread_id" --project atlas --work-context rehearsal &amp;&amp;
wayslate thread list --project atlas --work-context rehearsal</code></pre>
      </div>
      <p>Look for the same <code>thread_id</code> moving from <code>PAUSED</code> back to <code>ACTIVE</code>. If a thread is unknown, compare both scope values with those used at creation.</p>
      <ul>
        <li>Use <code>block</code> on an active thread with <code>--summary "Waiting for venue confirmation"</code>. Resume after resolving the blocker.</li>
        <li>Use <code>fork</code> with the original ID and a new <code>--title</code> to explore another option. Record the new ID. Use repeated <code>--depends-on</code> flags at creation for prerequisite IDs.</li>
        <li>Use <code>join</code> to fold findings into another thread or <code>supersede</code> when another thread replaces this one. Both need a distinct active <code>--target</code> and a <code>--summary</code>. The source becomes terminal and cannot resume.</li>
      </ul>

      <h2>2. Active Blocker Protocol &amp; Handoff Preflight (<code>wayslate handoff-check</code>)</h2>
      <p>Wayslate treats <code>BLOCKED</code> as an active investigation state rather than a dead end. Before handing off a blocked task to another environment or operator, run <code>wayslate handoff-check</code> against an <code>execution-handoff.schema.json</code> manifest. It verifies four mandatory parts:</p>
      <ol>
        <li><strong>Manifest metadata:</strong> Valid handoff ID, logical environment ID, and non-terminal failure class (terminal <code>SAFETY_STOP</code> or final permission denials are refused fail-closed).</li>
        <li><strong>Verbatim payload files:</strong> Every referenced script or input file exists and matches its checksum.</li>
        <li><strong>Copy-ready runner prompt:</strong> Self-contained instructions the target environment can execute without reading prior chat history.</li>
        <li><strong>Expected return contract:</strong> Exact schema or artifact path the runner must produce.</li>
      </ol>
      <div class="code-block">
        <div class="code-head"><span>Validate a handoff manifest before sending</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate handoff-check path/to/handoff.json</code></pre>
      </div>

      <h2>3. Verifiable Goals &amp; Stop Hooks (<code>wayslate goal</code>)</h2>
      <p>When running autonomous coding loops (such as <code>/goal</code>), <code>wayslate goal</code> binds a shell verification command to your current worktree so a configured provider hook can request another attempt. Only register shell commands you trust. For this example, open a project with a Python test suite first.</p>
      <div class="code-block">
        <div class="code-head"><span>Register, check, and wire a goal stop hook</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code># Register a verifiable goal (default: max 8 attempts, 300s timeout)
wayslate goal set "All unit tests pass" --check "python3 -m unittest discover -s tests" --max 8 --timeout 300

# Run manually or inspect state
wayslate goal check
wayslate goal status</code></pre>
      </div>
      <p>Configure your provider to invoke <code>wayslate goal stop-hook --format claude</code> with its JSON event on stdin. Select <code>codex</code> or <code>agy</code> for those clients. Canceled sessions, malformed events and exhausted attempts can allow a stop. Confirm the recorded result with <code>goal status</code> before you run <code>wayslate goal clear</code>.</p>
      <p>Exit codes: <code>0</code> when the goal holds, <code>1</code> when the check fails, <code>2</code> when no goal is set. On failure, <code>stop-hook</code> emits <code>{"decision":"continue"}</code> for Antigravity or <code>{"decision":"block"}</code> for Claude and Codex.</p>

      <h2>4. Behavioral Replay Harness (<code>wayslate replay</code>)</h2>
      <p><code>wayslate replay</code> executes 8 canonical sanitized regression fixtures (<code>contracts/replay-case.schema.json</code>) verifying that core structural invariants fail closed with <code>state_mutated: false</code>:</p>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Case</th><th>Invariant Verified</th><th>Fail-Closed Result</th></tr></thead>
          <tbody>
            <tr><td><code>case-01</code></td><td>Authority separation (<code>EVIDENCE != AUTHORIZATION</code>)</td><td>Blocks invalid effect/authority pairs.</td></tr>
            <tr><td><code>case-02</code></td><td>External freshness gate</td><td>Blocks <code>apply_patch</code> on <code>STALE_EXTERNAL_AUTHORITY</code>.</td></tr>
            <tr><td><code>case-03</code></td><td>Evidence claim gate</td><td>Blocks promoting <code>DEPLOYMENT_REPORTED</code> to <code>ACTIVE_IN_TARGET_RUNTIME</code> without runtime proof.</td></tr>
            <tr><td><code>case-04</code></td><td>Privacy boundary &amp; compaction</td><td>Rejects silent truncation and missing exact SHAs/reversible refs.</td></tr>
            <tr><td><code>case-05</code></td><td>Blocker handoff preflight</td><td>Refuses handing off a terminal <code>SAFETY_STOP</code>.</td></tr>
            <tr><td><code>case-06</code></td><td>Execution policy fallback</td><td>Blocks silent escalation from <code>LOW</code> local execution to <code>HIGH</code> remote GPU.</td></tr>
            <tr><td><code>case-07</code></td><td>Optimistic reconcile conflict</td><td>Detects <code>STALE_BASE_CONFLICT</code> on overlapping semantic deltas.</td></tr>
            <tr><td><code>case-08</code></td><td>ACL cross-user isolation</td><td>Denies cross-user private seat reads (<code>CROSS_USER_PRIVATE_ISOLATION</code>).</td></tr>
          </tbody>
        </table>
      </div>
    `
  },

  "fleet-rollout": {
    group: "MODULES & ARCHITECTURE",
    title: "Host Awareness, Fleet & Rollout",
    lead: "Inspect which machine you are running on, diagnose full environments, inventory multi-repo fleets, and roll out Wayslate upgrades safely.",
    html: `
      <h2>1. Host &amp; Environment Awareness (<code>wayslate where</code>)</h2>
      <p>When working across laptops, dev servers, GPU boxes, or remote containers, never assume which machine an agent is running on. Configure <code>$WAYSLATE_HOME/config/hosts.toml</code> (validated by <code>contracts/hosts.schema.json</code>) and run <code>wayslate where</code> to inspect local probes, OS identity, capabilities, and peer reachability:</p>
      <div class="code-block">
        <div class="code-head"><span>Check current host and peer capabilities</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate where --no-network
# Include configured peer probes only when appropriate
wayslate where --json</code></pre>
      </div>

      <h2>2. Full-Environment Diagnostics (<code>wayslate doctor</code> &amp; <code>check</code>)</h2>
      <p><code>wayslate doctor</code> is a read-only semantic analyzer that catches drift before it breaks a session. It checks dangling links (excluding vendored third-party catalogs), duplicate IDs, stale indexes, capsule byte budgets, upstream locks, BYO-Storage connector manifests (and inline secrets), multi-user <code>.git/wayslate-team.toml</code> hooks/branches/worktrees, and UTF-8/LF hygiene.</p>
      <div class="code-block">
        <div class="code-head"><span>Run project and home diagnostics</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code># Diagnose the current repository
wayslate doctor .

# Diagnose both the repository AND $WAYSLATE_HOME (rules, humans.toml, provider symlinks)
wayslate doctor . --home

# Unified read-only gate (manifest + routing + lint + doctor)
wayslate check . --json</code></pre>
      </div>

      <h2>3. Multi-Repo Fleet &amp; Team Status (<code>wayslate fleet</code>, <code>team-status</code>)</h2>
      <ul>
        <li><code>wayslate fleet</code>: Generates a read-only local Git inventory across every repository registered in <code>projects.toml</code> (branch, dirty state, ahead/behind counts).</li>
        <li><code>wayslate team-status --include-remote --remote origin</code>: Compares local and remote-tracking user branches, flags divergent namesakes, and verifies per-user continuity receipts.</li>
      </ul>

      <h2>4. Release Rollouts &amp; Upgrades (<code>wayslate rollout</code>, <code>upgrade</code>)</h2>
      <p>When maintaining multiple consumer repositories on Wayslate, use an <code>adoption-registry.schema.json</code> allowlist to propagate new Wayslate releases safely without overwriting consumer-owned files:</p>
      <div class="code-block">
        <div class="code-head"><span>Preview changes before choosing what to update</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code># Inspect a workspace and preview a home upgrade
wayslate rollout --check-update .
wayslate upgrade --dry-run

# Preview a fleet rollout with your registry and local checkouts
wayslate rollout --registry adoption-registry.json --dry-run --no-clone</code></pre>
      </div>
      <p><code>wayslate upgrade</code> refreshes kit-managed files in your personal home. Use <code>--no-sync</code> to defer provider changes. Avoid <code>--force</code> if you need to keep local changes to managed skills.</p>
      <p>For a fleet, review each planned branch and merge policy. Removing <code>--dry-run</code> can commit, push and open pull requests. Use <code>--no-push</code> for local commits only, and <code>--update-registry</code> only when you intend to write the registry.</p>
      <p><code>wayslate rollout</code> collects intermediate <code>CHANGELOG.md</code> upgrade notes, preserves consumer-owned files, flags merge conflicts, respects per-repo <code>merge_policy</code>, and falls back to temporary clones when a local checkout is missing.</p>

      <h2>5. Onboarding &amp; Ephemeral Cleanup (<code>onboard</code>, <code>preflight</code>, <code>clean</code>)</h2>
      <ul>
        <li><code>wayslate onboard</code>: Resumable multi-stage project onboarding emitting <code>deployment-v2</code> and deterministic <code>L0-L4</code> blueprints.</li>
        <li><code>wayslate preflight</code>: Topology-aware readiness check for <code>INDIVIDUAL_WORK</code> and <code>GIT_REVIEWED_TEAM</code>.</li>
        <li><code>wayslate clean --plan</code> / <code>--apply</code>: Explicit exact-file cleanup of ephemeral workspaces with promote-readback verification (never runs blind <code>rm -rf</code> on directory trees).</li>
      </ul>
    `
  },

  "mcp-integration": {
    group: "REFERENCE",
    title: "MCP Server & AI Clients",
    lead: "Connect Claude Desktop, Cursor, Windsurf, Zed, Codex, Copilot, OpenCode, Antigravity, or Open WebUI to Wayslate's 13 deterministic MCP tools and canonical resources.",
    html: `
      <h2>Connect a desktop client</h2>
      <p>Start with local stdio. The client launches the process and sends requests on standard input. Running <code>wayslate mcp</code> by itself can look idle because it is waiting for those requests.</p>
      <div class="code-block">
        <div class="code-head"><span>Preview a VS Code workspace configuration</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate mcp --install vscode --dry-run</code></pre>
      </div>
      <p>Review the destination and entry before writing. The preview may display other settings, so keep its output private. Run <code>wayslate mcp --install vscode</code> in the intended project to write <code>.vscode/mcp.json</code>. Restart the client, then ask it to list active skills and read <code>diagnose</code>. Expect the procedure text. To undo the entry, preview <code>wayslate mcp --uninstall vscode --dry-run</code>, then repeat without the preview flag.</p>
      <p>Other supported install targets are <code>copilot</code> (same as vscode), <code>claude-desktop</code>, <code>claude-code</code>, <code>cursor</code>, <code>windsurf</code>, <code>codex</code>, <code>opencode</code> and <code>zed</code>. Use <code>--command</code> with the absolute executable path if the client cannot find Wayslate. Use the same <code>--config-path</code> override for install and removal.</p>
      <h2>Starting the MCP server</h2>
      <p>For clients that need HTTP, supply a private bearer token through the server environment first. Keep the service on loopback for a local client.</p>
      <div class="code-block">
        <div class="code-head"><span>HTTP transport with WAYSLATE_MCP_TOKEN already set</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate mcp --http 127.0.0.1:8765 --token-env WAYSLATE_MCP_TOKEN</code></pre>
      </div>
      <p>Point the client at <code>http://127.0.0.1:8765/mcp</code>. A successful <code>GET /health</code> only proves the server responds. For JSON requests, check the bearer token on 401, the Host and Origin on 403, and <code>Content-Type: application/json</code> on 415.</p>
      <p>For path errors check the server’s working directory. Allowed roots include that directory, the home, the kit, configured knowledge roots and extra directories listed in <code>WAYSLATE_MCP_ALLOWED_ROOTS</code>. Start the server in a narrowly scoped directory. The shared search filter does not limit direct file reads.</p>
      <p>Below, pass the JSON object as the tool’s arguments. Relative paths assume the server starts in an initialized project. For a new connection, try the two skill calls first. Only use the lesson example if you intend to save a note.</p>

      <h2>All 13 MCP tools exposed</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>MCP tool</th><th>Usage and example arguments</th></tr></thead>
          <tbody>
            <tr data-entry="wayslate_ask"><td><code>wayslate_ask</code></td><td>Query the local SQLite FTS5 / BM25 index and return a byte-budgeted, cited context pack. Read CURRENT passages and their citations. This replaces the last shared receipt.<br><code>{"question": "lanternfish", "shared": true}</code></td></tr>
            <tr data-entry="wayslate_ask_check"><td><code>wayslate_ask_check</code></td><td>Verify that an answer's citations match the latest pack receipt and are not stale. Use the same audience as the question. Supply <code>draft_text</code> for inline text. Check <code>citations_valid</code>.<br><code>{"draft_path": "answer.md", "shared": true}</code></td></tr>
            <tr data-entry="wayslate_slice"><td><code>wayslate_slice</code></td><td>Return a Markdown outline or exact literal section/line range with SHA-256 digest (ideal for 27B/local models). Pick a heading, then replace outline with a section name or lines such as 1:5.<br><code>{"path": "context.md", "outline": true}</code></td></tr>
            <tr data-entry="wayslate_route"><td><code>wayslate_route</code></td><td>Resolve a query or project ID deterministically against <code>CONTEXT.toml</code>. After validation, replace check with a query or project ID to see the selected files.<br><code>{"root": ".", "check": true}</code></td></tr>
            <tr data-entry="wayslate_check"><td><code>wayslate_check</code></td><td>Run unified read-only checks (manifest, routing, lint, doctor). Inspect the failing check before editing anything.<br><code>{"repo": "."}</code></td></tr>
            <tr data-entry="wayslate_doctor"><td><code>wayslate_doctor</code></td><td>Run semantic diagnostics across a repository and optionally <code>$WAYSLATE_HOME</code>. Review project findings alongside provider links and home settings.<br><code>{"repo": ".", "home": true}</code></td></tr>
            <tr data-entry="wayslate_skills_list"><td><code>wayslate_skills_list</code></td><td>List available active skills (and optionally inactive catalog skills). Compare active names with optional catalog paths.<br><code>{"include_catalog": true}</code></td></tr>
            <tr data-entry="wayslate_skill_read"><td><code>wayslate_skill_read</code></td><td>Read the full <code>SKILL.md</code> body of a specific skill on demand. Use an active name. Catalog entries need activation first.<br><code>{"name": "diagnose"}</code></td></tr>
            <tr data-entry="wayslate_learn"><td><code>wayslate_learn</code></td><td>Capture a secret-scanned lesson candidate into the learning inbox. Writes to the inbox and attempts a local commit. An identical note is a no-op.<br><code>{"slug": "schedule-check", "note": "Refresh the index after schedule edits."}</code></td></tr>
            <tr data-entry="wayslate_replay"><td><code>wayslate_replay</code></td><td>Run the 8 canonical behavioral replay invariants. Inspect individual cases if the fixture suite fails.<br><code>{}</code></td></tr>
            <tr data-entry="wayslate_where"><td><code>wayslate_where</code></td><td>Report current host probes, OS identity, and configured peer reachability. Review host observations before sharing this output.<br><code>{}</code></td></tr>
            <tr data-entry="wayslate_fleet"><td><code>wayslate_fleet</code></td><td>Return read-only Git inventory across registered repositories. Reads the default projects.toml. For a custom registry use the CLI with --registry.<br><code>{}</code></td></tr>
            <tr data-entry="wayslate_team_status"><td><code>wayslate_team_status</code></td><td>Compare local and remote-tracking user branches and team continuity receipts. Inspect the report for conflicts even if the tool succeeds. Remote-tracking refs reflect the last fetch.<br><code>{"repo": ".", "include_remote": true}</code></td></tr>
          </tbody>
        </table>
      </div>
      <p>Try the read-only resources <code>wayslate://START_WITH_AI.md</code>, <code>wayslate://core/CORE_RULES.md</code> and <code>wayslate://skills/diagnose</code>. Use the client’s resource list to see the available names.</p>

      <h2>Client configuration example (JSON)</h2>
      <div class="code-block">
        <div class="code-head"><span>Claude Desktop, Cursor or Windsurf</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>{
  "mcpServers": {
    "wayslate": {
      "command": "wayslate",
      "args": ["mcp"]
    }
  }
}</code></pre>
      </div>

      <h2>Optional Terminal Client: GenX (<code>clients/genx/</code>)</h2>
      <p><code>clients/genx</code> is an optional terminal client implementing the Generation 10 <code>PreDisplayController</code>. Every model answer is published only after a verified compare-and-swap (CAS) checkpoint and readback, or after verifying that the turn requires no writes.</p>
      <div class="code-block">
        <div class="code-head"><span>GenX basic commands</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code># Default adapter is Claude Code; set GENX_ADAPTER=codex for Codex
clients/genx/genx init --scope sandbox-demo
clients/genx/genx ask "What is recorded for this scope?"
clients/genx/genx chat
clients/genx/genx grant work off     # revoke write grant while preserving stored context
clients/genx/genx reconcile          # complete partial write after restoring grant</code></pre>
      </div>
    `
  },

  "tools-reference": {
    group: "REFERENCE",
    title: "Deterministic Tools & Guards",
    lead: "Complete catalog of all 36 deterministic Python engines in tools/ and 10 cooperative Git guards in modules/team/tools/.",
    html: `
      <h2>Why deterministic tools instead of prompts?</h2>
      <p>Use <a href="#cli-reference">the CLI</a> for everyday tasks. The tables link each implementation to its source and show a command or Python interface. Run relative script paths from a Wayslate checkout. Library modules have no standalone command. Running a module as a script can exit silently without checking anything.</p>
      <h2>Trace a decision from request to evidence</h2>
      <p>Imagine a teammate asks whether retries can create duplicate invoices. From a checkout, locate the task first and inspect its structure before reading more.</p>
      <div class="code-block" data-example="billing">
        <div class="code-head"><span>Follow the billing example</span><button class="copy-mini" data-copy aria-live="polite">Copy</button></div>
        <pre><code>wayslate route --root examples/team --query invoice-idempotency
wayslate slice examples/team/tasks/invoice-idempotency/current.md --outline
wayslate doctor examples/team</code></pre>
      </div>
      <p>Expect project <code>billing-api</code> and task <code>tasks/invoice-idempotency/current.md</code>. Resolve that path inside the example folder. Use a heading from the outline with <code>--section</code> to inspect the exact text. The doctor checks the workspace. To establish whether the service actually rejects duplicates, you still need runtime evidence.</p>

      <h2>1. Routing, Discovery &amp; Context Compilation (<code>tools/</code>)</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Tool and source</th><th>Purpose and entry point</th></tr></thead>
          <tbody>
            <tr data-entry="route_context"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/route_context.py"><code>route_context.py</code></a></td><td>Deterministic project and task routing against <code>CONTEXT.toml</code>.<br><code>wayslate route --root . --check</code></td></tr>
            <tr data-entry="bounded_discovery"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/bounded_discovery.py"><code>bounded_discovery.py</code></a></td><td>Read-only enrollment hints from one explicitly approved directory.<br><code>wayslate discover --root . --max-depth 2 --max-files 100</code></td></tr>
            <tr data-entry="context_compiler"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/context_compiler.py"><code>context_compiler.py</code></a></td><td>Gen11 adaptive context compiler: pure, non-authorizing planning over host-bound snapshots.<br>Use ContextPlan to inspect the selected inputs and why an optional module was deferred.</td></tr>
            <tr data-entry="context_slice"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/context_slice.py"><code>context_slice.py</code></a></td><td>Deterministic, literal Markdown capsule slicer with verified line bounds and SHA-256 digests.<br><code>wayslate slice context.md --outline</code></td></tr>
            <tr data-entry="phase_context_plan"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/phase_context_plan.py"><code>phase_context_plan.py</code></a></td><td>Phase-scoped section pointer planner for bounded-context runs.<br>Use select_phase to request just the section pointers for the current stage.</td></tr>
            <tr data-entry="output_profile"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/output_profile.py"><code>output_profile.py</code></a></td><td>Output token profiles and delta-first compaction verifier (forbids silent truncation).<br><code>python3 tools/output_profile.py --help</code></td></tr>
            <tr data-entry="partition_evidence"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/partition_evidence.py"><code>partition_evidence.py</code></a></td><td>Partitions JSON arrays or JSONL streams into byte-bounded chunks.<br><code>python3 tools/partition_evidence.py --help</code></td></tr>
          </tbody>
        </table>
      </div>

      <h2>2. Authority, Evidence, Freshness &amp; Privacy Gates (<code>tools/</code>)</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Tool and source</th><th>Purpose and entry point</th></tr></thead>
          <tbody>
            <tr data-entry="authority_workspace"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/authority_workspace.py"><code>authority_workspace.py</code></a></td><td>Authority-first routing and operator-selected executors.<br>Use plan and select_executor to distinguish the source of truth from the machine doing the work.</td></tr>
            <tr data-entry="evidence_claim_gate"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/evidence_claim_gate.py"><code>evidence_claim_gate.py</code></a></td><td>Fail-closed gate preventing promotion of administrative reports into runtime claims.<br><code>python3 tools/evidence_claim_gate.py --help</code></td></tr>
            <tr data-entry="evidence_contracts"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/evidence_contracts.py"><code>evidence_contracts.py</code></a></td><td>Validates bounded evidence contracts using built-in read-only local probes.<br><code>python3 tools/evidence_contracts.py --help</code></td></tr>
            <tr data-entry="work_context_freshness"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/work_context_freshness.py"><code>work_context_freshness.py</code></a></td><td>Provider-neutral <code>WorkContext</code> freshness gate (<code>STABLE</code>, <code>REVISION_BOUND</code>, <code>RUNTIME_SNAPSHOT</code>, <code>VOLATILE</code>).<br><code>python3 tools/work_context_freshness.py --help</code></td></tr>
            <tr data-entry="source_coherence"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/source_coherence.py"><code>source_coherence.py</code></a></td><td>Inspects Git source/remote topology and gates material source actions.<br><code>python3 tools/source_coherence.py --help</code></td></tr>
            <tr data-entry="response_checkpoint"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/response_checkpoint.py"><code>response_checkpoint.py</code></a></td><td>Deterministic response checkpoint independent of provider or topology.<br>Use ResponseFinalizer to check required writes before publishing a response.</td></tr>
            <tr data-entry="context_epoch"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/context_epoch.py"><code>context_epoch.py</code></a></td><td>Pure <code>uint64</code> context epoch codec and monotonic transition verifier.<br><code>python3 tools/context_epoch.py --help</code></td></tr>
            <tr data-entry="privacy_project"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/privacy_project.py"><code>privacy_project.py</code></a></td><td>Projects structured JSON without rewriting immutable commit/hash provenance.<br><code>wayslate privacy-check --help</code></td></tr>
            <tr data-entry="synthetic_answer_citation_gate"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/synthetic_answer_citation_gate.py"><code>synthetic_answer_citation_gate.py</code></a></td><td>Literal citation coverage and staleness checker for retrieved answers.<br>Use check_packet on synthetic fixtures. For live drafts use wayslate ask --check.</td></tr>
            <tr data-entry="eval_integrity"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/eval_integrity.py"><code>eval_integrity.py</code></a></td><td>Checks evaluation bundles against independent holdout pins.<br><code>python3 tools/eval_integrity.py --help</code></td></tr>
          </tbody>
        </table>
      </div>

      <h2>3. Diagnostics, Hygiene, Packaging &amp; Lifecycle (<code>tools/</code>)</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Tool and source</th><th>Purpose and entry point</th></tr></thead>
          <tbody>
            <tr data-entry="manifest_check"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/manifest_check.py"><code>manifest_check.py</code></a></td><td>Validates <code>MANIFEST.toml</code> and scans the tree for secrets or private markers. Run before every commit.<br><code>python3 tools/manifest_check.py</code></td></tr>
            <tr data-entry="context_doctor"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/context_doctor.py"><code>context_doctor.py</code></a></td><td>Read-only semantic diagnostics for projects, storage connectors, team state, and <code>$WAYSLATE_HOME</code>.<br><code>wayslate doctor .</code></td></tr>
            <tr data-entry="context_lint"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/context_lint.py"><code>context_lint.py</code></a></td><td>Read-only mechanical checks for context repositories.<br><code>wayslate check .</code></td></tr>
            <tr data-entry="structured_index_check"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/structured_index_check.py"><code>structured_index_check.py</code></a></td><td>Verifies declared structured-index row counts in <code>CONTEXT.toml</code>.<br><code>python3 tools/structured_index_check.py --help</code></td></tr>
            <tr data-entry="storage_connector"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/storage_connector.py"><code>storage_connector.py</code></a></td><td>Stdlib validator for <code>wayslate-storage-connector/v1</code> manifests.<br><code>wayslate doctor examples/personal-gdrive</code></td></tr>
            <tr data-entry="replay_harness"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/replay_harness.py"><code>replay_harness.py</code></a></td><td>Runs the 8 canonical behavioral regression invariants.<br><code>wayslate replay --json</code></td></tr>
            <tr data-entry="task_threads"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/task_threads.py"><code>task_threads.py</code></a></td><td>Atomic project/<code>WorkContext</code> task thread ledger.<br><code>wayslate thread list --project atlas --work-context rehearsal</code></td></tr>
            <tr data-entry="handoff_preflight"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/handoff_preflight.py"><code>handoff_preflight.py</code></a></td><td>Four-part Active Blocker Protocol and handoff manifest verifier.<br><code>wayslate handoff-check handoff.json</code></td></tr>
            <tr data-entry="execution_plan"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/execution_plan.py"><code>execution_plan.py</code></a></td><td>Lowest-sufficient execution plan and policy composer without mandatory <code>SeatContext</code>.<br><code>wayslate plan --policy policy.json --env env.json --task task.json</code></td></tr>
            <tr data-entry="onboarding"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/onboarding.py"><code>onboarding.py</code></a></td><td>Resumable first-run onboarding and deterministic <code>L0-L4</code> blueprint generator.<br><code>wayslate onboard --help</code></td></tr>
            <tr data-entry="ephemeral_workspace"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/ephemeral_workspace.py"><code>ephemeral_workspace.py</code></a></td><td>Explicit cleanup of individually owned scratch files (never blind directory trees).<br><code>wayslate clean --plan</code></td></tr>
            <tr data-entry="host_awareness"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/host_awareness.py"><code>host_awareness.py</code></a></td><td>Reports configured local host observations and peer reachability.<br><code>wayslate where --json</code></td></tr>
            <tr data-entry="fleet_dashboard"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/fleet_dashboard.py"><code>fleet_dashboard.py</code></a></td><td>Read-only local Git inventory from a <code>projects.toml</code> registry.<br><code>wayslate fleet --check</code></td></tr>
            <tr data-entry="peer_drift"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/peer_drift.py"><code>peer_drift.py</code></a></td><td>Pure, read-only classification of peer Git drift evidence.<br><code>python3 tools/peer_drift.py --help</code></td></tr>
            <tr data-entry="framework_evolution"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/framework_evolution.py"><code>framework_evolution.py</code></a></td><td>Observes and classifies semantic framework evolution channels.<br><code>python3 tools/framework_evolution.py --help</code></td></tr>
            <tr data-entry="rollout_upgrade"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/rollout_upgrade.py"><code>rollout_upgrade.py</code></a></td><td>Release rollout engine for registered consumer repositories.<br><code>wayslate rollout --check-update .</code></td></tr>
            <tr data-entry="build_skills_index"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/build_skills_index.py"><code>build_skills_index.py</code></a></td><td>Generates <code>SKILLS_INDEX.md</code> with direct raw GitHub URLs.<br>Maintainers run python3 tools/build_skills_index.py to rewrite SKILLS_INDEX.md. Inspect the diff before committing.</td></tr>
            <tr data-entry="build_zipapp"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/build_zipapp.py"><code>build_zipapp.py</code></a></td><td>Builds the self-contained single-file <code>wayslate.pyz</code> zipapp.<br><code>python3 tools/build_zipapp.py --output dist/wayslate.pyz</code></td></tr>
            <tr data-entry="wayslate_http"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/tools/wayslate_http.py"><code>wayslate_http.py</code></a></td><td>Sends private request bodies and credentials strictly to the configured endpoint.<br>Use open_direct for endpoint requests where redirects must be refused.</td></tr>
          </tbody>
        </table>
      </div>

      <h2>4. Cooperative Team Guards (<code>modules/team/tools/</code>)</h2>
      <div class="doc-table-wrap">
        <table>
          <thead><tr><th>Tool and source</th><th>Purpose and entry point</th></tr></thead>
          <tbody>
            <tr data-entry="cooperative_branch_guard"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/cooperative_branch_guard.py"><code>cooperative_branch_guard.py</code></a></td><td>Checks single-checkout, provider identity, and contributor <code>user/&lt;login&gt;</code> branch ownership.<br><code>python3 modules/team/tools/cooperative_branch_guard.py --help</code></td></tr>
            <tr data-entry="cooperative_mr"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/cooperative_mr.py"><code>cooperative_mr.py</code></a></td><td>Previews and creates draft PRs/MRs and verifies exact-commit human review evidence.<br><code>python3 modules/team/tools/cooperative_mr.py --help</code></td></tr>
            <tr data-entry="forge"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/forge.py"><code>forge.py</code></a></td><td>Authenticated GitHub and GitLab REST operations for team workflows.<br>Use Forge through the cooperative review tools for authenticated remote operations.</td></tr>
            <tr data-entry="goal_check"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/goal_check.py"><code>goal_check.py</code></a></td><td>Tracks bounded goals through declarative local file checks.<br><code>python3 modules/team/tools/goal_check.py --help</code></td></tr>
            <tr data-entry="install_cooperative_hooks"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/install_cooperative_hooks.py"><code>install_cooperative_hooks.py</code></a></td><td>Installs clone-local Git hooks backed by a committed tool snapshot.<br><code>python3 modules/team/tools/install_cooperative_hooks.py --help</code></td></tr>
            <tr data-entry="pre_push_check"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/pre_push_check.py"><code>pre_push_check.py</code></a></td><td>Guards Git pushes and reports task and receipt advisories for the pushed commit.<br><code>python3 modules/team/tools/pre_push_check.py --help</code></td></tr>
            <tr data-entry="single_checkout"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/single_checkout.py"><code>single_checkout.py</code></a></td><td>Verifies the repository has exactly one registered primary checkout.<br><code>python3 modules/team/tools/single_checkout.py --help</code></td></tr>
            <tr data-entry="team_common"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/team_common.py"><code>team_common.py</code></a></td><td>Shared configuration, Git inspection, and local state helpers.<br>Use load_config to read the clone’s team settings before evaluating a guard.</td></tr>
            <tr data-entry="team_receipt"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/team_receipt.py"><code>team_receipt.py</code></a></td><td>Publishes optional, self-reported continuity receipts for the authenticated contributor.<br><code>python3 modules/team/tools/team_receipt.py --help</code></td></tr>
            <tr data-entry="write_authorization_check"><td><a href="https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/write_authorization_check.py"><code>write_authorization_check.py</code></a></td><td>Evaluates a bounded repository write intent against a human approval record.<br><code>python3 modules/team/tools/write_authorization_check.py --help</code></td></tr>
          </tbody>
        </table>
      </div>
    `
  }
};
