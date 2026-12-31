/* ============================================================================
   WAYSLATE SITE. No dependencies.
   1 Announcements and theme  2 Copying  3 Setup prompt, install command and examples
   4 Menus  5 Contents list and reading position  6 Old links  7 Search

   Every page can be read without this file. It adds search, menus, themes and copying.
   ============================================================================ */
(() => {
  const root = document.documentElement;
  const pageType = document.body.dataset.page || "home";
  const siteRoot = document.body.dataset.siteRoot || ".";
  const byId = id => document.getElementById(id);
  const all = (selector, scope = document) => [...scope.querySelectorAll(selector)];

  /* 1. ANNOUNCEMENTS AND THEME ================================================ */
  const announcer = document.createElement("div");
  announcer.className = "sr-only";
  announcer.setAttribute("role", "status");
  document.body.append(announcer);
  function announce(text) {
    announcer.textContent = "";
    setTimeout(() => { announcer.textContent = text; }, 50);  // the same words twice in a row are read twice
  }

  const themeKey = "wayslate_theme";
  const themeButton = byId("themeToggle");
  const lightSystem = window.matchMedia("(prefers-color-scheme: light)");
  const systemTheme = () => (lightSystem.matches ? "light" : "dark");

  function savedTheme() {
    try {
      const value = localStorage.getItem(themeKey);
      return value === "light" || value === "dark" ? value : null;
    } catch {
      return null;
    }
  }

  function showTheme(theme) {
    root.dataset.theme = theme;
    themeButton.setAttribute("aria-label", `Switch to ${theme === "dark" ? "light" : "dark"} theme`);
  }

  showTheme(savedTheme() || systemTheme());
  lightSystem.addEventListener("change", () => {
    if (!savedTheme()) showTheme(systemTheme());
  });
  themeButton.addEventListener("click", () => {
    const theme = root.dataset.theme === "dark" ? "light" : "dark";
    showTheme(theme);
    try {
      // Choosing the system's own theme again means following the system from then on.
      if (theme === systemTheme()) localStorage.removeItem(themeKey);
      else localStorage.setItem(themeKey, theme);
    } catch {}
  });

  /* 2. COPYING ================================================================ */
  function resetCopyLabel(button) {
    if (!button._copyTimer) return;
    clearTimeout(button._copyTimer);
    button._copyTimer = null;
    button.textContent = button.dataset.label;
  }

  function showCopied(button, copied) {
    resetCopyLabel(button);
    button.dataset.label = button.textContent;
    button.textContent = copied ? "Copied" : "Copy failed";
    announce(copied ? "Copied" : "Copy failed. Select the text and copy it yourself.");
    button._copyTimer = setTimeout(() => resetCopyLabel(button), 1600);
  }

  function copyText(text, button) {
    const fallback = () => {
      const area = document.createElement("textarea");
      area.value = text;
      area.readOnly = true;
      area.style.cssText = "position:fixed;opacity:0";
      document.body.append(area);
      area.select();
      let copied = false;
      try { copied = document.execCommand("copy"); } catch {}
      area.remove();
      button.focus({ preventScroll: true });
      showCopied(button, copied);
    };
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(() => showCopied(button, true), fallback);
    } else {
      fallback();
    }
  }

  // Some shells, such as zsh, reject a pasted "# note". Leave out comments, but keep a # inside quotes or a word.
  function shellCommands(source) {
    let out = "";
    let quote = "";
    for (let i = 0; i < source.length; i++) {
      const c = source[i];
      if (c === "\\" && quote !== "'") {
        out += c + (source[++i] ?? "");
      } else if (c === "#" && !quote && (i === 0 || /\s/.test(source[i - 1]))) {
        const end = source.indexOf("\n", i);
        out = out.replace(/[ \t]+$/, "");
        i = end === -1 ? source.length : end;
        // A line with only a comment goes away. A comment after a command leaves its line break.
        if (end !== -1 && out && !out.endsWith("\n")) out += "\n";
      } else {
        if (quote ? c === quote : c === "'" || c === '"') quote = quote ? "" : c;
        out += c;
      }
    }
    return out.trim();
  }

  // Copy source text so visual line wrapping never changes a URL or command.
  document.addEventListener("click", event => {
    const button = event.target.closest("button[data-copy]");
    const block = button?.closest(".code-block");
    const code = block?.querySelector("pre");
    if (code) copyText("shell" in block.dataset ? shellCommands(code.textContent) : code.textContent.trim(), button);
  });

  // The Markdown version of a guide, for pasting into a chat. If it cannot be copied, the button opens it.
  all("[data-copy-page]").forEach(button => {
    button.hidden = false;
    button.addEventListener("click", () => {
      const address = button.dataset.copyPage;
      const text = fetch(address).then(reply => (reply.ok ? reply.text() : Promise.reject(reply.status)));
      const open = () => { location.href = address; };
      if (window.ClipboardItem && navigator.clipboard?.write) {
        // Safari accepts a copy that starts in the click and finishes later only in this form.
        const blob = text.then(value => new Blob([value], { type: "text/plain" }));
        navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]).then(() => showCopied(button, true), open);
      } else {
        text.then(value => copyText(value, button), open);
      }
    });
  });

  /* 3. SETUP PROMPT, INSTALL COMMAND AND EXAMPLES ============================= */
  // Only the opening instruction changes. Every language uses the same files.
  const setupLanguages = [
    ["en", "English", "Read these Wayslate files and set up my workspace (ask me for the topic and where I want to store it if I did not specify them):"],
    ["es", "Español", "Lee estos archivos de Wayslate y configura mi espacio de trabajo. Si no te indiqué el tema o dónde guardarlo, pregúntame lo que falte:"],
    ["pt-BR", "Português (Brasil)", "Leia estes arquivos do Wayslate e configure meu espaço de trabalho. Se eu não tiver informado o tema ou onde salvar o espaço, pergunte o que falta:"],
    ["fr", "Français", "Lis ces fichiers Wayslate et configure mon espace de travail. Si je n’ai pas précisé le sujet ou l’emplacement où l’enregistrer, demande-moi les informations manquantes :"],
    ["de", "Deutsch", "Lies diese Wayslate-Dateien und richte meinen Arbeitsbereich ein. Falls ich das Thema oder den Speicherort nicht angegeben habe, frag mich danach:"],
    ["it", "Italiano", "Leggi questi file di Wayslate e configura il mio spazio di lavoro. Se non ho specificato l’argomento o dove salvarlo, chiedimi le informazioni mancanti:"],
    ["zh-Hans", "简体中文", "请阅读以下 Wayslate 文件并设置我的工作区。如果我没有说明主题或保存位置，请向我询问缺少的信息："],
    ["ja", "日本語", "以下の Wayslate ファイルを読み、私のワークスペースを設定してください。テーマや保存先を指定していない場合は、不足している情報を私に確認してください。"],
    ["ko", "한국어", "다음 Wayslate 파일을 읽고 제 작업 공간을 설정해 주세요. 주제나 저장 위치를 지정하지 않았다면 빠진 정보를 저에게 물어봐 주세요."]
  ];
  const setupRef = window.WAYSLATE_SITE_META?.version ? ("v" + window.WAYSLATE_SITE_META.version) : "v0.29.0";
  const setupLinks = [
    "START_WITH_AI.md", "core/CORE_RULES.md", "SKILLS_INDEX.md"
  ].map(path => "https://raw.githubusercontent.com/RavenEibu/wayslate/" + setupRef + "/" + path).join("\n");

  function browserPromptLanguage() {
    const locales = navigator.languages?.length ? navigator.languages : [navigator.language || "en"];
    for (const locale of locales) {
      const base = locale.toLowerCase().split("-")[0];
      const match = setupLanguages.find(([tag]) => tag.split("-")[0] === base);
      if (match) return match;
    }
    return setupLanguages[0];
  }

  const languageKey = "wayslate_prompt_language";
  let preferredLanguage = "";
  function readPromptPreference() {
    try { preferredLanguage = localStorage.getItem(languageKey) || ""; } catch {}
  }

  function renderSetupPrompt() {
    const panel = document.querySelector(".setup-prompt");
    if (!panel) return;
    panel.innerHTML = `
      <div class="prompt-controls">
        <label>Prompt language<select translate="no" autocomplete="off"></select></label>
        <button type="button" class="primary">Copy prompt</button>
      </div>
      <div class="prompt-preview">
        <span translate="no"></span>
        <details>
          <summary>3 links included</summary>
          <pre translate="no"></pre>
        </details>
      </div>
      <p>Wayslate works in any language. You can write in yours, even if it isn’t listed here.</p>
    `;
    const select = panel.querySelector("select");
    const copy = panel.querySelector("button");
    const preview = panel.querySelector(".prompt-preview span");
    panel.querySelector("pre").textContent = setupLinks;
    const automatic = browserPromptLanguage();
    select.add(new Option("Auto · " + automatic[1], ""));
    for (const [tag, name] of setupLanguages) {
      const option = new Option(name, tag);
      option.lang = tag;
      select.add(option);
    }

    function update() {
      const chosen = setupLanguages.find(([tag]) => tag === preferredLanguage);
      const [tag, , prompt] = chosen || automatic;
      select.value = chosen ? tag : "";
      preview.lang = tag;
      preview.textContent = prompt;
      resetCopyLabel(copy);
    }

    select.addEventListener("change", () => {
      preferredLanguage = select.value;
      try {
        if (preferredLanguage) localStorage.setItem(languageKey, preferredLanguage);
        else localStorage.removeItem(languageKey);
      } catch {}
      update();
    });
    copy.addEventListener("click", () => copyText(preview.textContent + "\n" + setupLinks, copy));
    update();
  }

  readPromptPreference();
  renderSetupPrompt();
  window.addEventListener("pageshow", event => {
    // Back and forward can restore this page after the language changed on another one.
    if (!event.persisted) return;
    readPromptPreference();
    renderSetupPrompt();
  });

  const installers = all("[data-install]");
  installers.forEach(button => {
    button.addEventListener("click", () => {
      installers.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      byId("installCommand").textContent = button.dataset.install;
      resetCopyLabel(button.closest(".code-block").querySelector("[data-copy]"));
    });
  });

  // The two examples on the start page. Each button shows what its answer would leave in the file.
  function example(id, show) {
    const buttons = all("button", byId(id) || document.createElement("div"));
    buttons.forEach(button => button.addEventListener("click", () => {
      buttons.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
      show(button.dataset.answer);
    }));
  }

  function showState(id, state, title, detail) {
    const box = byId(id);
    box.dataset.state = state;
    box.querySelector("b").textContent = title;
    box.querySelector("span").textContent = detail;
  }

  function stateLine(text, state) {
    const line = document.createElement("mark");
    line.dataset.state = state;
    line.textContent = text;
    return line;
  }

  const ruleAnswers = {
    save: ["- Always give one hint before the full answer.", "It reads your rule and starts with a hint.", "ok", "✓ Approved", "Saved with your yes."],
    tweak: ["- For homework, give one hint before the full answer.", "It gives the hint for homework, and a direct answer for the rest.", "ok", "✓ Approved", "Saved with your change."],
    skip: ["", "It never heard of the hint. You explain it again.", "no", "× Skipped", "Nothing was saved."],
  };
  const ruleFile = byId("ruleFile");
  const rulesBefore = ruleFile ? ruleFile.textContent : "";
  example("ruleDemo", answer => {
    const [line, later, ...state] = ruleAnswers[answer];
    ruleFile.replaceChildren(rulesBefore, ...(line ? [stateLine(line, "ok")] : []));
    byId("ruleLater").textContent = later;
    showState("ruleState", ...state);
  });
  example("proofDemo", answer => {
    const edited = answer === "edited";
    byId("proofLine").replaceChildren(edited ? stateLine("The lanternfish rehearsal is on Monday.", "no") : "The lanternfish rehearsal is on Friday.");
    showState("proofState", edited ? "no" : "ok", edited ? "× No longer valid" : "✓ Still valid", String(!edited));
  });

  // A box that scrolls must be reachable with the keyboard. One that fits should not cost a Tab press.
  if (window.ResizeObserver) {
    const watch = new ResizeObserver(boxes => boxes.forEach(({ target }) => {
      if (target.scrollWidth > target.clientWidth + 1) target.tabIndex = 0;
      else target.removeAttribute("tabindex");
    }));
    all("[data-scroller]").forEach(box => watch.observe(box));
  }

  /* 4. MENUS ================================================================== */

  // The site menu on narrow screens
  const siteMenu = byId("siteMenu");
  const siteNav = byId("siteNav");
  const compact = window.matchMedia("(max-width: 67.5em)");

  const siteMenuOpen = () => siteMenu.getAttribute("aria-expanded") === "true";
  function closeSiteMenu(restoreFocus = false) {
    siteMenu.setAttribute("aria-expanded", "false");
    if (restoreFocus) siteMenu.focus();
  }
  siteMenu.addEventListener("click", () => siteMenu.setAttribute("aria-expanded", String(!siteMenuOpen())));
  compact.addEventListener("change", () => closeSiteMenu(compact.matches && siteNav.contains(document.activeElement)));

  // The list of guides on narrow screens. While it is closed, the keyboard skips it.
  const drawer = byId("docsSidebar");
  const drawerButton = byId("menuToggle");
  const narrow = window.matchMedia("(max-width: 53.75em)");
  const backdrop = document.createElement("div");
  backdrop.className = "sidebar-backdrop";
  backdrop.hidden = true;

  const drawerOpen = () => Boolean(drawer) && drawer.classList.contains("open");
  function setDrawer(open, restoreFocus = false) {
    if (!drawer) return;
    drawer.classList.toggle("open", open);
    drawer.inert = narrow.matches && !open;
    backdrop.hidden = !(narrow.matches && open);
    drawerButton.setAttribute("aria-expanded", String(open));
    if (open) (drawer.querySelector("[aria-current]") || drawer.querySelector("a")).focus();
    else if (restoreFocus) drawerButton.focus();
  }

  // The contents of this page on narrow screens
  const contents = byId("tocSmall");
  function closeContents(restoreFocus = false) {
    if (!contents?.open) return;
    contents.open = false;
    if (restoreFocus) contents.querySelector("summary").focus();
  }

  if (drawer) {
    document.body.append(backdrop);
    setDrawer(false);
    drawerButton.addEventListener("click", () => setDrawer(!drawerOpen()));
    narrow.addEventListener("change", () => setDrawer(false, narrow.matches && drawer.contains(document.activeElement)));
    contents.addEventListener("click", event => {
      if (event.target.closest("a")) closeContents();
    });

    // Groups that the reader closed stay closed on the next page, except the one with that page.
    const groupsKey = "wayslate_closed_groups";
    const groups = all("details", drawer);
    const nameOf = group => group.querySelector("summary").textContent;
    try {
      const closed = JSON.parse(sessionStorage.getItem(groupsKey) || "[]");
      groups.forEach(group => {
        if (closed.includes(nameOf(group)) && !group.querySelector("[aria-current]")) group.open = false;
        group.addEventListener("toggle", () => {
          try {
            sessionStorage.setItem(groupsKey, JSON.stringify(groups.filter(item => !item.open).map(nameOf)));
          } catch {}
        });
      });
    } catch {}
  }

  // Leaving an open menu, with the keyboard or the mouse, closes it.
  function leave(target) {
    if (siteMenuOpen() && target !== siteMenu && !siteNav.contains(target)) closeSiteMenu();
    if (drawerOpen() && target !== drawerButton && !drawer.contains(target)) setDrawer(false);
    if (contents?.open && !contents.contains(target)) closeContents();
  }
  document.addEventListener("focusin", event => {
    if (!searchOpen()) leave(event.target);
  });
  document.addEventListener("click", event => leave(event.target));

  if (pageType === "home") {
    // On the start page, the header links move inside the page instead of loading it again.
    const sections = all('a[href^="index.html#"]', siteNav);
    sections.forEach(link => link.setAttribute("href", link.hash));
    const markSection = () => sections.forEach(link => {
      if (link.hash === location.hash) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    });
    markSection();
    window.addEventListener("hashchange", markSection);
    siteNav.addEventListener("click", () => closeSiteMenu());
  }

  /* 5. CONTENTS LIST AND READING POSITION ===================================== */
  // Bring a link into view inside its own column, without moving the page.
  function reveal(link, column) {
    if (!link || !column) return;
    const item = link.getBoundingClientRect();
    const box = column.getBoundingClientRect();
    if (item.top < box.top + 40 || item.bottom > box.bottom - 40) column.scrollTop += item.top - box.top - box.height / 2;
  }
  if (drawer) reveal(drawer.querySelector("a[aria-current]"), drawer);

  const tocLinks = all("[data-toc]");
  const headings = [...new Set(tocLinks.map(link => link.dataset.toc))].map(byId).filter(Boolean);
  const progress = byId("scrollProgress");
  let currentHeading = null;

  function followReader() {
    const end = root.scrollHeight - window.innerHeight;
    if (progress) progress.style.transform = `scaleX(${end > 0 ? Math.min(1, Math.max(0, window.scrollY / end)) : 0})`;
    if (!headings.length) return;
    const line = (parseFloat(getComputedStyle(root).scrollPaddingTop) || 0) + 16;
    const heading = end > 0 && window.scrollY >= end - 4
      ? headings.at(-1)
      : headings.findLast(item => item.getBoundingClientRect().top <= line) || headings[0];
    if (heading === currentHeading) return;
    currentHeading = heading;
    tocLinks.forEach(link => {
      if (link.dataset.toc === heading.id) {
        link.setAttribute("aria-current", "location");
        reveal(link, link.closest(".toc"));
      } else {
        link.removeAttribute("aria-current");
      }
    });
  }

  if (headings.length || progress) {
    let waiting = false;
    const schedule = () => {
      if (waiting) return;
      waiting = true;
      requestAnimationFrame(() => { waiting = false; followReader(); });
    };
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule, { passive: true });
    followReader();
  }

  /* 6. OLD LINKS ============================================================== */
  // docs-data.js holds the search text and the map of old links. It is large, so a page loads it only to use it.
  let docsData = null;
  function loadDocs() {
    docsData ||= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = siteRoot + "/js/docs-data.js";
      script.onload = resolve;
      script.onerror = () => { docsData = null; script.remove(); reject(new Error("docs-data.js did not load")); };
      document.head.append(script);
    });
    return docsData;
  }

  if (pageType === "docs-index") {
    // Before every guide had a page, links looked like docs.html#guide/section. They still work.
    const followOldLink = async () => {
      let name = location.hash.slice(1);
      try { name = decodeURIComponent(name); } catch {}
      if (!name || byId(name)) return;
      await loadDocs().catch(() => {});
      const targets = window.WAYSLATE_LEGACY_REDIRECTS || {};
      if (Object.hasOwn(targets, name)) {
        location.replace("docs/" + targets[name]);
        return;
      }
      byId("notFoundMessage").textContent = `Section "${name}" was not found. Pick a guide below or press Ctrl+K to search.`;
      byId("notFoundNotice").hidden = false;
    };
    window.addEventListener("hashchange", followOldLink);
    followOldLink();
  }

  /* 7. SEARCH (Ctrl+K, Cmd+K or /) ============================================ */
  const modal = byId("searchModal");
  const openButton = byId("openSearch");
  const input = byId("searchInput");
  const results = byId("searchResults");
  const status = byId("searchStatus");
  const MAX_RESULTS = 12;
  let searchIndex = null;
  let matches = [];
  let selected = 0;

  const searchOpen = () => modal.open;
  const plain = text => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const squeeze = text => text.replace(/\s+/g, " ").trim();

  // One entry for each guide, each of its sections and each row or skill with its own bookmark.
  function buildIndex() {
    const entries = [];
    const add = (kind, target, path, title, text, code = "") => entries.push({
      kind, target, path, title, text,
      titlePlain: plain(title), textPlain: plain(text), codePlain: plain(code), pathPlain: plain(path)
    });
    for (const { group, items } of window.WAYSLATE_DOCS_NAV) {
      for (const { id, title } of items) {
        const page = window.WAYSLATE_DOCS_PAGES[id];
        // This parsed document stays inert, with everything made from it: it loads no image and runs nothing.
        const inert = new DOMParser().parseFromString(page.html, "text/html");
        const codeOf = node => all("code", node).map(code => code.textContent).join(" ");
        const textFrom = first => {
          const part = inert.createElement("div");
          for (let next = first; next && !/^H[23]$/.test(next.tagName); next = next.nextElementSibling) {
            part.append(next.cloneNode(true));
          }
          all("caption, button, [data-entry]", part).forEach(node => node.remove());
          all("td, th, li, p, pre, div, summary", part).forEach(node => node.append(" "));  // blocks are separate words
          return part;
        };
        const opening = textFrom(inert.body.firstElementChild);
        add("guide", `${id}.html`, group, title, squeeze(`${page.lead} ${page.for} ${page.get} ${opening.textContent}`), id + " " + codeOf(opening));
        all("h2, h3", inert.body).forEach((heading, position) => {
          if (heading.closest("[data-entry]")) return;
          const part = textFrom(heading.nextElementSibling);
          add("section", `${id}.html#${page.sections[position]}`, `${group} / ${title}`, squeeze(heading.textContent), squeeze(part.textContent), codeOf(part));
        });
        all("[data-entry]", inert.body).forEach(entry => {
          const key = entry.dataset.entry;
          const name = squeeze(entry.querySelector("h3, td code").textContent);
          const pack = id === "skills-catalog" ? key.split("-")[0] + "/" : "";
          const label = id === "cli-reference" ? "wayslate " + key : pack + name;
          const text = squeeze(entry.querySelector("p, td:nth-child(2)").textContent);
          add("entry", `${id}.html#sec-${key}`, `${group} / ${title}`, label, text, codeOf(entry));
        });
      }
    }
    return entries;
  }

  // Every word must appear somewhere. Titles count most, then code and paths, then the text.
  function score(entry, query, words) {
    let points = { guide: 6, entry: 5, section: 3 }[entry.kind];
    for (const word of words) {
      const inTitle = entry.titlePlain.indexOf(word);
      if (inTitle >= 0) points += inTitle === 0 || /[^a-z0-9]/.test(entry.titlePlain[inTitle - 1]) ? 30 : 18;
      else if (entry.codePlain.includes(word)) points += 10;
      else if (entry.pathPlain.includes(word)) points += 6;
      else if (entry.textPlain.includes(word)) points += 4;
      else return 0;
      points += Math.min(5, entry.textPlain.split(word).length - 1);  // a text that keeps naming it is about it
    }
    if (entry.titlePlain === query || entry.titlePlain.split(/[ /]/).at(-1) === query) points += 60;
    else if (entry.titlePlain.startsWith(query)) points += 30;
    if (words.length > 1 && entry.textPlain.includes(query)) points += 8;
    return points;
  }

  function find(text) {
    const query = squeeze(plain(text));
    if (!query) return searchIndex.filter(entry => entry.kind === "guide").slice(0, 7);
    const words = query.split(" ");
    return searchIndex
      .map((entry, order) => ({ entry, order, points: score(entry, query, words) }))
      .filter(match => match.points > 0)
      .sort((a, b) => b.points - a.points || a.order - b.order)
      .slice(0, MAX_RESULTS)
      .map(match => match.entry);
  }

  // Show `text` with the searched words marked, starting near the first one when it is long.
  function marked(tag, text, words, long = false) {
    const node = document.createElement(tag);
    if (long && text.length > 150) {
      const first = Math.min(...words.map(word => plain(text).indexOf(word)).filter(place => place >= 0), text.length);
      const start = first < text.length && first > 90 ? text.lastIndexOf(" ", first - 40) + 1 : 0;
      text = (start ? "… " : "") + text.slice(start, start + 180);
    }
    const pattern = words.map(word => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
    if (!pattern) {
      node.textContent = text;
      return node;
    }
    text.split(new RegExp(`(${pattern})`, "gi")).forEach((piece, position) => {
      if (position % 2) {
        const mark = document.createElement("mark");
        mark.textContent = piece;
        node.append(mark);
      } else {
        node.append(piece);
      }
    });
    return node;
  }

  function select(position) {
    selected = position;
    all("a", results).forEach((link, index) => {
      link.setAttribute("aria-selected", String(index === selected));
      if (index === selected) link.scrollIntoView({ block: "nearest", behavior: "instant" });
    });
    if (matches.length) input.setAttribute("aria-activedescendant", `result-${selected}`);
    else input.removeAttribute("aria-activedescendant");
  }

  function showResults() {
    const words = squeeze(plain(input.value)).split(" ").filter(Boolean);
    matches = find(input.value);
    results.replaceChildren(...matches.map((entry, position) => {
      const item = document.createElement("li");
      item.role = "presentation";
      const link = document.createElement("a");
      link.id = `result-${position}`;
      link.role = "option";
      link.tabIndex = -1;
      link.href = `${siteRoot}/docs/${entry.target}`;
      link.append(marked("small", entry.path, []), marked("b", entry.title, words), marked("span", entry.text, words, true));
      item.append(link);
      return item;
    }));
    input.setAttribute("aria-expanded", String(matches.length > 0));
    results.scrollTop = 0;
    select(0);
    if (!words.length) status.textContent = "Good places to start";
    else if (!matches.length) status.textContent = `No results for "${input.value.trim()}". Try a shorter word.`;
    else status.textContent = matches.length === MAX_RESULTS ? `The best ${MAX_RESULTS} results` : `${matches.length} result${matches.length === 1 ? "" : "s"}`;
  }

  async function openSearch() {
    if (searchOpen()) return;
    closeSiteMenu(siteNav.contains(document.activeElement) && compact.matches);
    input.value = "";
    modal.showModal();
    input.focus();
    if (!searchIndex) {
      status.textContent = "Loading the search...";
      try {
        await loadDocs();
        searchIndex = buildIndex();
      } catch {
        status.textContent = "The search could not load. Check your connection and try again.";
        return;
      }
    }
    showResults();
  }

  if (/Mac|iPhone|iPad/.test(navigator.userAgentData?.platform || navigator.platform || "")) {
    openButton.querySelector("kbd").textContent = "⌘K";
  }
  openButton.addEventListener("click", openSearch);
  byId("closeSearch").addEventListener("click", () => modal.close());
  modal.addEventListener("click", event => {
    // The dark area around the box belongs to the dialog too. A result closes it, also on the page that is open.
    if (event.target === modal || event.target.closest("a")) modal.close();
  });
  input.addEventListener("input", () => {
    if (searchIndex) showResults();
  });
  input.addEventListener("keydown", event => {
    if (!matches.length || event.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      select((selected + (event.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      byId(`result-${selected}`).click();
    }
  });

  window.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (searchOpen()) modal.close();
      else openSearch();
    } else if (event.key === "Escape" && !searchOpen()) {
      if (siteMenuOpen()) closeSiteMenu(true);
      else if (contents?.open) closeContents(true);
      else if (drawerOpen()) setDrawer(false, true);
    } else if (event.key === "/" && !searchOpen() && !event.ctrlKey && !event.metaKey && !event.altKey &&
               !event.target.closest?.("input, textarea, select, [contenteditable]")) {
      event.preventDefault();
      openSearch();
    }
  });
})();
