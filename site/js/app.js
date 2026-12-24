/* ============================================================================
   WAYSLATE SITE ENGINE: Theme, Installation, Docs Router,
   Scroll-Spy TOC, Code Copy, and Ctrl+K Instant Search. Zero dependencies.
   ============================================================================ */
(() => {
  const root = document.documentElement;
  const pageType = document.body.dataset.page || "home";
  const reducedMotion = Boolean(
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
  const scrollBehavior = reducedMotion ? "auto" : "smooth";

  /* 1. THEME TOGGLE (auto-detect browser prefers-color-scheme, persist manual override) */
  const themeBtn = document.getElementById("themeToggle");
  const lightMedia = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : null;

  function readSavedTheme() {
    try {
      const v = localStorage.getItem("wayslate_theme");
      return v === "light" || v === "dark" ? v : null;
    } catch {
      return null;
    }
  }

  function applyTheme(theme, persist) {
    root.dataset.theme = theme;
    if (themeBtn) {
      const next = theme === "dark" ? "light" : "dark";
      themeBtn.setAttribute("aria-label", `${theme} theme. Switch to ${next} theme`);
    }
    if (persist) {
      try { localStorage.setItem("wayslate_theme", theme); } catch {}
    }
  }

  const initialTheme = readSavedTheme() || (lightMedia && lightMedia.matches ? "light" : "dark");
  applyTheme(initialTheme, false);

  if (lightMedia && typeof lightMedia.addEventListener === "function") {
    lightMedia.addEventListener("change", e => {
      if (!readSavedTheme()) {
        applyTheme(e.matches ? "light" : "dark", false);
      }
    });
  }

  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      applyTheme(root.dataset.theme === "dark" ? "light" : "dark", true);
    });
  }

  /* 2. CLIPBOARD HELPER (double-click safe + fallback on rejection) */
  function copyText(text, btn) {
    if (!btn.dataset.origLabel) btn.dataset.origLabel = btn.textContent;
    const done = (label = "COPIED") => {
      if (btn._copyTimer) clearTimeout(btn._copyTimer);
      btn.textContent = label;
      btn._copyTimer = setTimeout(() => {
        btn.textContent = btn.dataset.origLabel;
        btn._copyTimer = null;
      }, 1400);
    };
    const fallback = () => {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      let copied = false;
      try { copied = document.execCommand("copy"); } catch {}
      done(copied ? "COPIED" : "COPY FAILED");
      ta.remove();
      btn.focus({ preventScroll: true });
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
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
  document.addEventListener("click", e => {
    const btn = e.target.closest("button[data-copy]");
    const block = btn?.closest(".code-block");
    const code = block?.querySelector("pre");
    if (code) copyText("shell" in block.dataset ? shellCommands(code.textContent) : code.textContent.trim(), btn);
  });

  function resetCopyLabel(button) {
    if (!button._copyTimer) return;
    clearTimeout(button._copyTimer);
    button.textContent = button.dataset.origLabel;
    button._copyTimer = null;
  }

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
  const setupRef = window.WAYSLATE_SITE_META?.version ? ("v" + window.WAYSLATE_SITE_META.version) : "v0.23.1";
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
  readPromptPreference();
  window.addEventListener("pageshow", event => {
    // Back/forward navigation can restore the old DOM after a change on another page.
    if (event.persisted) {
      readPromptPreference();
      renderSetupPrompt(document);
    }
  });

  function renderSetupPrompt(container) {
    const panel = container.querySelector(".setup-prompt");
    if (!panel) return;
    panel.innerHTML = `
      <div class="prompt-controls">
        <label>Prompt language<select translate="no" autocomplete="off"></select></label>
        <button type="button" class="primary" aria-live="polite">Copy prompt</button>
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
    const sources = panel.querySelector("pre");
    sources.textContent = setupLinks;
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

  /* 3. HOME PAGE INSTALLATION */
  if (pageType === "home") {
    renderSetupPrompt(document);
    const installers = document.querySelectorAll("[data-install]");
    const installCommand = document.getElementById("installCommand");
    installers.forEach(button => {
      button.addEventListener("click", () => {
        installers.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
        installCommand.textContent = button.dataset.install;
        const copy = button.closest(".code-block").querySelector("[data-copy]");
        resetCopyLabel(copy);
      });
    });
  }

  /* Shared navigation. Only the manual uses a second, independent index. */
  const siteMenu = document.getElementById("siteMenu");
  const siteNav = document.getElementById("siteNav");
  const compact = window.matchMedia("(max-width: 1100px)");

  function closeMenu(restoreFocus = false) {
    siteMenu.setAttribute("aria-expanded", "false");
    if (restoreFocus) siteMenu.focus();
  }

  siteMenu.addEventListener("click", () => {
    closeSidebar(false);
    const opening = siteMenu.getAttribute("aria-expanded") !== "true";
    siteMenu.setAttribute("aria-expanded", String(opening));
  });
  compact.addEventListener("change", () => {
    closeMenu(compact.matches && siteNav.contains(document.activeElement));
  });
  document.addEventListener("focusin", e => {
    if (e.target !== siteMenu && !siteNav.contains(e.target)) closeMenu();
  });
  document.addEventListener("click", e => {
    if (e.target !== siteMenu) closeMenu();
  });
  document.querySelector(".skip").addEventListener("click", e => {
    // The documentation router owns the URL fragment.
    e.preventDefault();
    const main = document.querySelector("main");
    main.focus({ preventScroll: true });
    main.scrollIntoView({ behavior: "instant" });
  });

  if (pageType === "home") {
    const sections = [...siteNav.querySelectorAll('a[href^="index.html#"]')];
    // Keep section jumps on the current document, including the /wayslate/ URL.
    sections.forEach(link => link.setAttribute("href", link.hash));
    const markSection = () => {
      sections.forEach(link => {
        if (link.hash === location.hash) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      });
    };
    markSection();
    window.addEventListener("hashchange", markSection);
  } else {
    const activeNav = siteNav.querySelector('a[href^="' + pageType + '.html"]') ||
      ((pageType === "doc-page" || pageType === "docs-index") ? siteNav.querySelector('a[href$="docs.html"]') : null);
    if (activeNav) activeNav.setAttribute("aria-current", "page");
  }

  /* 4. DOCUMENTATION ENGINE (docs.html) */
  const flatItems = [];
  if (window.WAYSLATE_DOCS_NAV) {
    window.WAYSLATE_DOCS_NAV.forEach(sec => {
      sec.items.forEach(item => flatItems.push({ ...item, group: sec.group }));
    });
  }

  let revisitSection;
  let sidebarRef = null;
  let menuBtnRef = null;
  let backdropRef = null;
  const mobileDrawerMedia = window.matchMedia ? window.matchMedia("(max-width: 820px)") : null;

  function syncSidebarInert() {
    if (!sidebarRef) return;
    const isMobile = Boolean(mobileDrawerMedia && mobileDrawerMedia.matches);
    const isOpen = sidebarRef.classList.contains("open");
    sidebarRef.inert = isMobile && !isOpen;
    if (backdropRef) backdropRef.hidden = !(isMobile && isOpen);
  }

  function closeSidebar(restoreFocus) {
    if (!sidebarRef) return;
    const wasOpen = sidebarRef.classList.contains("open");
    sidebarRef.classList.remove("open");
    if (menuBtnRef) menuBtnRef.setAttribute("aria-expanded", "false");
    syncSidebarInert();
    if (restoreFocus && wasOpen && menuBtnRef) menuBtnRef.focus();
  }

  function bindDocsDrawer(sidebar, menuBtn) {
    if (!sidebar) return;
    sidebarRef = sidebar;
    menuBtnRef = menuBtn;
    backdropRef = document.createElement("div");
    backdropRef.className = "sidebar-backdrop";
    backdropRef.hidden = true;
    backdropRef.addEventListener("click", () => closeSidebar(true));
    document.body.appendChild(backdropRef);

    syncSidebarInert();
    if (mobileDrawerMedia && typeof mobileDrawerMedia.addEventListener === "function") {
      mobileDrawerMedia.addEventListener("change", () => {
        if (mobileDrawerMedia.matches && sidebar.contains(document.activeElement) && menuBtn) {
          menuBtn.focus();
        }
        closeSidebar(false);
      });
    }
    if (menuBtn) {
      menuBtn.setAttribute("aria-expanded", "false");
      menuBtn.addEventListener("click", e => {
        e.stopPropagation();
        const isOpen = sidebar.classList.toggle("open");
        menuBtn.setAttribute("aria-expanded", String(isOpen));
        syncSidebarInert();
        if (isOpen) {
          const activeLink = sidebar.querySelector("a.active") || sidebar.querySelector("a[data-doc]");
          if (activeLink) activeLink.focus();
        }
      });
    }
    document.addEventListener("focusin", e => {
      if (sidebar.classList.contains("open") && !sidebar.contains(e.target) &&
          e.target !== menuBtn && !isModalOpen()) closeSidebar(false);
    });
    sidebar.addEventListener("click", e => {
      if (e.target.closest("a[data-doc]")) closeSidebar(false);
    });
    document.addEventListener("click", e => {
      if (sidebar.classList.contains("open") && !sidebar.contains(e.target) && e.target !== menuBtn) {
        closeSidebar(false);
      }
    });
  }

  if (pageType === "docs-index") {
    const sidebar = document.getElementById("docsSidebar");
    const menuBtn = document.getElementById("menuToggle");
    bindDocsDrawer(sidebar, menuBtn);

    function handleLegacyRedirect() {
      const raw = (location.hash || "").slice(1);
      if (!raw) return;
      const map = window.WAYSLATE_LEGACY_REDIRECTS || {};
      const exact = map[raw];
      if (exact) {
        location.replace("docs/" + exact);
        return;
      }
      const notice = document.getElementById("notFoundNotice");
      const msg = document.getElementById("notFoundMessage");
      if (notice && msg) {
        msg.textContent = `Section "${raw}" was not found. Pick a guide below or press Ctrl+K to search.`;
        notice.hidden = false;
      }
    }
    window.addEventListener("hashchange", handleLegacyRedirect);
    handleLegacyRedirect();
  }

  if (pageType === "doc-page") {
    const sidebar = document.getElementById("docsSidebar");
    const content = document.getElementById("docContent");
    const tocList = document.getElementById("docToc");
    const menuBtn = document.getElementById("menuToggle");
    bindDocsDrawer(sidebar, menuBtn);
    if (content) renderSetupPrompt(content);

    const activeSideLink = sidebar?.querySelector('a[aria-current="page"]');
    if (activeSideLink && typeof activeSideLink.scrollIntoView === "function") {
      activeSideLink.scrollIntoView({ block: "nearest", behavior: "instant" });
    }

    const activeHeadings = content ? Array.from(content.querySelectorAll("h2[id], h3[id]")) : [];
    let currentTocId = null;
    function setActivePreRenderedToc(hid) {
      if (!tocList || currentTocId === hid) return;
      currentTocId = hid;
      tocList.querySelectorAll("a[data-toc]").forEach(a => {
        const active = a.dataset.toc === hid;
        a.classList.toggle("active", active);
        if (active) a.setAttribute("aria-current", "location");
        else a.removeAttribute("aria-current");
      });
    }
    if (activeHeadings.length) {
      setActivePreRenderedToc(activeHeadings[0].id);
      window.addEventListener("scroll", () => {
        const atEnd = window.innerHeight + window.scrollY >= root.scrollHeight - 4;
        const heading = atEnd ? activeHeadings.at(-1) :
          activeHeadings.findLast(h => h.getBoundingClientRect().top <= 100);
        setActivePreRenderedToc((heading || activeHeadings[0]).id);
      }, { passive: true });
    }
  }

  if (pageType === "docs" && window.WAYSLATE_DOCS_NAV && window.WAYSLATE_DOCS_PAGES) {
    const sidebar = document.getElementById("docsSidebar");
    const content = document.getElementById("docContent");
    const tocList = document.getElementById("docToc");
    const menuBtn = document.getElementById("menuToggle");
    let currentPageId = null;
    sidebarRef = sidebar;
    menuBtnRef = menuBtn;

    sidebar.innerHTML = window.WAYSLATE_DOCS_NAV.map(sec => `
      <div class="side-group">
        <div class="side-group-title">${sec.group}</div>
        <ul class="side-list">
          ${sec.items.map(it => `<li class="side-item"><a href="#${it.id}" data-doc="${it.id}">${it.title}</a></li>`).join("")}
        </ul>
      </div>
    `).join("");

    syncSidebarInert();
    if (mobileDrawerMedia && typeof mobileDrawerMedia.addEventListener === "function") {
      mobileDrawerMedia.addEventListener("change", () => {
        if (mobileDrawerMedia.matches && sidebar.contains(document.activeElement)) {
          menuBtn.focus();
        }
        closeSidebar(false);
      });
    }

    if (menuBtn) {
      menuBtn.setAttribute("aria-expanded", "false");
      menuBtn.addEventListener("click", e => {
        e.stopPropagation();
        const isOpen = sidebar.classList.toggle("open");
        menuBtn.setAttribute("aria-expanded", String(isOpen));
        syncSidebarInert();
        if (isOpen) {
          const activeLink = sidebar.querySelector("a.active") || sidebar.querySelector("a[data-doc]");
          if (activeLink) activeLink.focus();
        }
      });
    }

    document.addEventListener("focusin", e => {
      if (sidebar.classList.contains("open") && !sidebar.contains(e.target) &&
          e.target !== menuBtn && !isModalOpen()) closeSidebar(false);
    });
    sidebar.addEventListener("click", e => {
      if (e.target.closest("a[data-doc]")) closeSidebar(false);
    });
    document.addEventListener("click", e => {
      if (sidebar.classList.contains("open") && !sidebar.contains(e.target) && e.target !== menuBtn) {
        closeSidebar(false);
      }
    });

    let currentTocId = null;
    let activeHeadings = [];

    function headingSlug(heading) {
      // Existing bookmarks survive changes to the visible heading.
      return heading.dataset.slug || heading.textContent.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
    }

    function setActiveToc(hid) {
      if (currentTocId === hid) return;
      currentTocId = hid;
      tocList.querySelectorAll("a").forEach(a => {
        const active = a.dataset.toc === hid;
        a.classList.toggle("active", active);
        if (active) a.setAttribute("aria-current", "location");
        else a.removeAttribute("aria-current");
      });
    }

    function showSection(slug, behavior, moveFocus) {
      const target = document.getElementById(slug.startsWith("sec-") ? slug : "sec-" + slug);
      if (!target || !content.contains(target)) return false;
      target.scrollIntoView({ behavior });
      if (moveFocus) {
        target.tabIndex = -1;
        target.focus({ preventScroll: true });
      }
      if (activeHeadings.includes(target)) setActiveToc(target.id);
      return true;
    }

    function renderDoc(id, sectionSlug, moveFocus) {
      const pageId = Object.hasOwn(window.WAYSLATE_DOCS_PAGES, id) ? id : "start-with-ai";
      const page = window.WAYSLATE_DOCS_PAGES[pageId];
      currentPageId = pageId;
      document.title = `${page.title}: WAYSLATE Docs`;

      const idx = flatItems.findIndex(x => x.id === pageId);
      const prev = idx > 0 ? flatItems[idx - 1] : null;
      const next = idx >= 0 && idx < flatItems.length - 1 ? flatItems[idx + 1] : null;

      content.innerHTML = `
        <div class="doc-breadcrumb">${page.group} // ${pageId.toUpperCase()}</div>
        <h1 tabindex="-1">${page.title}</h1>
        <p class="doc-lead">${page.lead}</p>
        ${page.html}
        <nav class="pager" aria-label="Page navigation">
          ${prev
            ? `<a class="pager-card prev" href="#${prev.id}"><span class="pager-dir">&larr; PREVIOUS</span><span class="pager-title">${prev.title}</span></a>`
            : `<div></div>`}
          ${next
            ? `<a class="pager-card next" href="#${next.id}"><span class="pager-dir">NEXT &rarr;</span><span class="pager-title">${next.title}</span></a>`
            : `<div></div>`}
        </nav>
      `;

      renderSetupPrompt(content);
      sidebar.querySelectorAll("a[data-doc]").forEach(a => {
        const isActive = a.dataset.doc === pageId;
        a.classList.toggle("active", isActive);
        if (isActive) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current");
      });
      closeSidebar(false);

      currentTocId = null;
      const headings = Array.from(content.querySelectorAll("h2, h3"));
      activeHeadings = headings;
      const usedIds = new Set();
      headings.forEach(h => {
        let hid = headingSlug(h);
        if (usedIds.has(hid)) hid += "-" + usedIds.size;
        usedIds.add(hid);
        h.id = "sec-" + hid;
      });
      tocList.innerHTML = headings.map(h => {
        const slug = h.id.replace(/^sec-/, "");
        return `<li><a href="#${pageId}/${slug}" class="${h.tagName === "H3" ? "sub" : ""}" data-toc="${h.id}">${h.textContent}</a></li>`;
      }).join("");

      tocList.querySelectorAll("a[data-toc]").forEach(a => {
        a.addEventListener("click", e => {
          e.preventDefault();
          const el = document.getElementById(a.dataset.toc);
          if (el) {
            const targetHash = a.getAttribute("href");
            if (targetHash && history.replaceState) {
              history.replaceState(null, "", targetHash);
            }
            el.scrollIntoView({ behavior: scrollBehavior });
            setActiveToc(a.dataset.toc);
          }
        });
      });

      if (headings.length) setActiveToc(headings[0].id);

      content.querySelectorAll("tr[data-entry]").forEach(row => {
        row.id = "sec-" + row.dataset.entry;
      });
      if (sectionSlug && showSection(sectionSlug, "instant", moveFocus)) return;

      window.scrollTo({ top: 0, behavior: "instant" });
      const pb = document.getElementById("scrollProgress");
      if (pb) pb.style.width = "0%";
      if (moveFocus) {
        const h1 = content.querySelector("h1");
        if (h1) h1.focus({ preventScroll: true });
      }
    }

    window.addEventListener("scroll", () => {
      if (!activeHeadings.length) return;
      const atEnd = window.innerHeight + window.scrollY >= root.scrollHeight - 4;
      const heading = atEnd ? activeHeadings.at(-1) :
        activeHeadings.findLast(h => h.getBoundingClientRect().top <= 100);
      setActiveToc((heading || activeHeadings[0]).id);
    }, { passive: true });

    function handleHash(isUserNav) {
      const raw = (location.hash || "#start-with-ai").slice(1);
      if (raw.includes("/")) {
        const [pagePart, secPart] = raw.split("/", 2);
        if (currentPageId === pagePart && secPart && showSection(secPart, scrollBehavior, true)) return;
        renderDoc(pagePart, secPart, isUserNav);
        return;
      }
      if (raw.startsWith("sec-")) {
        const el = document.getElementById(raw);
        if (el) {
          el.scrollIntoView({ behavior: scrollBehavior });
          setActiveToc(raw);
          return;
        }
        // A bare #sec-* bookmark has no page id on a fresh load.
        const owner = flatItems.find(item => {
          const template = document.createElement("template");
          template.innerHTML = window.WAYSLATE_DOCS_PAGES[item.id].html;
          return Array.from(template.content.querySelectorAll("h2, h3"))
            .some(h => "sec-" + headingSlug(h) === raw);
        });
        renderDoc(owner?.id || "start-with-ai", raw, isUserNav);
        return;
      }
      renderDoc(raw, null, isUserNav);
    }

    revisitSection = () => handleHash(true);
    window.addEventListener("hashchange", revisitSection);
    handleHash(false);
  }

  /* 5. GLOBAL SEARCH DIALOG (Ctrl+K / /) */
  const modal = document.getElementById("searchModal");
  const openSearchBtn = document.getElementById("openSearch");
  const closeSearchBtn = document.getElementById("closeSearch");
  const searchInput = document.getElementById("searchInput");
  const searchResults = document.getElementById("searchResults");
  const searchStatus = document.getElementById("searchStatus");

  // Index individual procedures and reference rows without adding hundreds of sidebar links.
  const searchIndex = [];
  function indexEntry(id, group, title, lead, node) {
    const codeTokens = Array.from(node.querySelectorAll("code"), el => el.textContent).join(" ");
    searchIndex.push({
      id, group, title, lead,
      titleLower: title.toLowerCase(),
      idLower: id.split("/").at(-1).toLowerCase(),
      leadLower: lead.toLowerCase(),
      codeTokens: codeTokens.toLowerCase(),
      haystack: [id, group, title, lead, node.textContent].join(" ").replace(/\s+/g, " ").toLowerCase()
    });
  }

  flatItems.forEach(item => {
    const page = window.WAYSLATE_DOCS_PAGES[item.id];
    const tmp = document.createElement("div");
    tmp.innerHTML = page.html;
    indexEntry(item.id, item.group, item.title, page.lead, tmp);
    tmp.querySelectorAll("[data-entry]").forEach(entry => {
      const key = entry.dataset.entry;
      const name = entry.querySelector("h3, td code").textContent;
      const prefix = item.id === "skills-catalog" ? key.split("-")[0] + "/" : "";
      const title = item.id === "cli-reference" ? "wayslate " + key : prefix + name;
      const description = entry.querySelector("p, td:nth-child(2)").textContent.trim();
      indexEntry(item.id + "/" + key, item.title, title, description, entry);
    });
  });

  let selectedIdx = 0;
  let currentMatches = [];
  let lastTriggerEl = null;

  function scoreMatch(entry, q) {
    if (!entry.haystack.includes(q)) return 0;
    let score = 1;
    if (entry.idLower === q || entry.titleLower === q) score += 100;
    if (entry.titleLower.includes(q)) score += 40;
    if (entry.titleLower === q) score += 60;
    if (entry.id.includes("/")) score += 5;
    if (entry.codeTokens.includes(`wayslate ${q}`) || entry.codeTokens.includes(q)) score += 35;
    if (entry.leadLower.includes(q)) score += 15;
    return score;
  }

  function renderSearch(query) {
    const q = query.trim().toLowerCase();
    currentMatches = q
      ? searchIndex
          .map(entry => ({ entry, score: scoreMatch(entry, q) }))
          .filter(x => x.score > 0)
          .sort((a, b) => b.score - a.score)
          .slice(0, 10)
          .map(x => x.entry)
      : searchIndex.slice(0, 8);
    selectedIdx = 0;

    searchResults.textContent = "";
    searchResults.scrollTop = 0;
    if (currentMatches.length === 0) {
      const li = document.createElement("li");
      li.style.cssText = "padding:16px;font-family:var(--font-mono);font-size:0.8rem;color:var(--ink-dim)";
      li.textContent = `NO MATCHES FOR "${query}"`;
      searchResults.appendChild(li);
      if (searchInput) searchInput.removeAttribute("aria-activedescendant");
      if (searchStatus) searchStatus.textContent = `0 results for ${query}`;
      return;
    }

    const docPrefix = pageType === "doc-page" ? "" : "docs/";
    currentMatches.forEach((match, i) => {
      const li = document.createElement("li");
      li.role = "presentation";
      const link = document.createElement("a");
      if (match.id.includes("/")) {
        const [pagePart, entryPart] = match.id.split("/", 2);
        link.href = docPrefix + pagePart + ".html#sec-" + entryPart;
      } else {
        link.href = docPrefix + match.id + ".html";
      }
      link.id = "sr-opt-" + i;
      link.role = "option";
      link.setAttribute("aria-selected", String(i === 0));
      link.classList.toggle("selected", i === 0);
      link.dataset.idx = i;
      for (const [kind, value] of [["group", match.group], ["title", match.title], ["snippet", match.lead]]) {
        const line = document.createElement("div");
        line.className = "sr-" + kind;
        line.textContent = value;
        link.appendChild(line);
      }
      li.appendChild(link);
      searchResults.appendChild(li);
    });

    if (searchInput) searchInput.setAttribute("aria-activedescendant", "sr-opt-0");
    if (searchStatus) {
      searchStatus.textContent = `${currentMatches.length} result${currentMatches.length === 1 ? "" : "s"}`;
    }

    searchResults.querySelectorAll("a").forEach(a => {
      a.addEventListener("click", e => {
        closeSearch(false);
        if (revisitSection && a.hash === location.hash && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
          e.preventDefault();
          revisitSection();
        }
      });
    });
  }

  function isModalOpen() {
    if (!modal) return false;
    return typeof modal.open === "boolean" ? modal.open : modal.classList.contains("open");
  }

  function openSearch() {
    if (!modal || isModalOpen()) return;
    if (siteNav.contains(document.activeElement) && compact.matches) closeMenu(true);
    lastTriggerEl = document.activeElement instanceof HTMLElement ? document.activeElement : openSearchBtn;
    if (typeof modal.showModal === "function") modal.showModal();
    else modal.classList.add("open");
    searchInput.value = "";
    renderSearch("");
    searchInput.focus();
  }

  function closeSearch(restoreFocus = true) {
    if (!modal || !isModalOpen()) return;
    if (typeof modal.close === "function") modal.close();
    else modal.classList.remove("open");
    if (restoreFocus && lastTriggerEl && typeof lastTriggerEl.focus === "function") {
      lastTriggerEl.focus();
    }
  }

  if (openSearchBtn) openSearchBtn.addEventListener("click", openSearch);
  if (closeSearchBtn) closeSearchBtn.addEventListener("click", () => closeSearch(true));
  if (modal) {
    modal.addEventListener("click", e => {
      if (e.target === modal) closeSearch(true);
    });
    modal.addEventListener("cancel", e => {
      e.preventDefault();
      closeSearch(true);
    });
  }
  if (searchInput) {
    searchInput.addEventListener("input", () => renderSearch(searchInput.value));
    searchInput.addEventListener("keydown", e => {
      if (e.key === "ArrowDown" && currentMatches.length) {
        e.preventDefault();
        selectedIdx = (selectedIdx + 1) % currentMatches.length;
        updateSelected();
      } else if (e.key === "ArrowUp" && currentMatches.length) {
        e.preventDefault();
        selectedIdx = (selectedIdx - 1 + currentMatches.length) % currentMatches.length;
        updateSelected();
      } else if (e.key === "Enter" && currentMatches[selectedIdx]) {
        e.preventDefault();
        document.getElementById("sr-opt-" + selectedIdx).click();
      }
    });
  }

  function updateSelected() {
    searchResults.querySelectorAll("a").forEach((a, i) => {
      const sel = i === selectedIdx;
      a.classList.toggle("selected", sel);
      a.setAttribute("aria-selected", String(sel));
      if (sel) {
        a.scrollIntoView({ block: "nearest", behavior: "instant" });
        if (searchInput) searchInput.setAttribute("aria-activedescendant", a.id);
      }
    });
  }

  window.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (isModalOpen()) closeSearch(true);
      else openSearch();
    } else if (e.key === "Escape") {
      if (isModalOpen()) closeSearch(true);
      else if (siteMenu.getAttribute("aria-expanded") === "true") closeMenu(true);
      else closeSidebar(true);
    } else if (e.key === "/" && !isModalOpen() &&
               !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      openSearch();
    }
  });

  /* 6. DOCUMENTATION READING PROGRESS */
  const progressBar = document.getElementById("scrollProgress");
  if (progressBar) {
    const updateProgress = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      const pct = max > 0 ? Math.min(100, Math.max(0, (window.scrollY / max) * 100)) : 0;
      progressBar.style.width = pct.toFixed(1) + "%";
    };
    window.addEventListener("scroll", updateProgress, { passive: true });
    window.addEventListener("resize", updateProgress, { passive: true });
    updateProgress();
  }
})();
