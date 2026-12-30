/**
 * 本机文件与改动查看器的前端交互。
 *
 * 数据来自本机查看器接口。文件视图支持编辑已有 UTF-8 文本并显式保存；改动视图、Git Log 与预览
 * 保持只读。页面不做心跳轮询——一旦开始轮询，服务端的空闲自动回收就会静默失效。
 *
 * 改动视图在界面上分两段展示，与 VSCode 对齐：`Staged Changes` 与 `Changes`（后者由服务端
 * 的「未暂存」与「未跟踪」两段合并而来）。**同一个文件可以同时出现在两段里**（暂存了几个 hunk
 * 之后又改了几行），因此条目的身份是「路径 + 底层分区」而不是路径；选中态、请求参数与直达路径
 * 的归属都按这个二元组走，显示上的合并不改变它。折叠有三层粒度：整段（点分段标题）、段内目录、
 * 叶子——三层都用同一份「用户动过手才记」的口径，见 isChangeGroupExpanded 与
 * isDirectoryExpanded。整段的默认值两段不同：`Staged Changes` 默认收起（那是已经看过、
 * 等提交的部分），`Changes` 默认展开（那才是手头正在改的），见 CHANGE_GROUPS 的
 * defaultExpanded。
 *
 * 文件视图的编辑器通过 `POST /api/file/save` 显式保存当前文件；`Changes` 里的加号通过
 * `POST /api/stage` 暂存；内容区头部的「在系统中打开」通过 `POST /api/open` 调起系统应用。
 * 编辑只允许保存已有文本文件，改动与历史视图不提供写操作。
 *
 * 文件与改动视图各自记一份「上一次看的那一个」（成功读到内容才记），切视图时还原，而不是每次
 * 都回到空态。Git Log 是独立的按需视图，分页状态在切换期间保留。
 *
 * 左树宽度由树头那个图标按钮切换（双箭头，常态指向右）：点一下把左栏放宽到放得下最长的
 * 那一行（上限视口 60%、下限 340px），箭头随之翻向左边表示「收回去」。它只改布局，不取任何
 * 数据，也不参与任何一次渲染路径。
 *
 * 预览的默认值按文件类型定：Markdown 直接进预览（源码是一次显式切换），图片直接显示（没有
 * 源码可切），其它文本文件与 HTML 默认源码。Markdown 的渲染结果由服务端给出、由「预览」开关
 * 按需取回；图片与 HTML 都指向服务端原样供出的 `/raw/`（HTML 在新标签页里打开，不内联渲染）。
 * 哪个文件支持哪种预览由服务端在 /api/file 的 `preview` / `kind` 字段里给出，本文件不复制
 * 任何后缀表。
 *
 * Markdown 里的 mermaid 围栏由服务端换成 `<pre class="mermaid">`，图本身交给浏览器里的
 * mermaid.js 画（服务端不认识 mermaid，也就无从校验语法）。那份 mermaid 是随查看器一起分发
 * 的第三方产物 `assets/mermaid.min.js`：mermaid 官方压缩包，v11.17.2，MIT，取自
 * `https://cdn.jsdelivr.net/npm/mermaid@11.17.2/dist/mermaid.min.js`
 * （sha256 `581ed7d74bd9048d0e3a91363927d72ef22942d7722546b27f7cc29e35390eb8`，字节与上游
 * 一致）。升级就是换掉这个文件与上面这行版本号，然后在真浏览器里把图看一遍。
 */
(() => {
  "use strict";

  /** CSP nonce 由服务端按页面请求生成，动态加载的受信脚本沿用它。 */
  const VIEWER_SCRIPT_NONCE = document.currentScript?.nonce || "";

  const FILES_VIEW = "files";
  const DIFF_VIEW = "diff";
  const HISTORY_VIEW = "history";
  const HISTORY_COMMIT_SECTION = "history-commit";
  const SOURCE_MODE = "source";
  const PREVIEW_MODE = "preview";
  const INTERACTIVE_MODE = "interactive";
  let launchEntry = location.hash.startsWith("#interactive=") ? location.hash.slice("#interactive=".length) : "";

  /** 文件视图那棵目录树的标识；改动视图每段各有一棵，见 treeKeyForGroup。 */
  const FILES_TREE_KEY = FILES_VIEW;

  /**
   * 改动视图在界面上显示的**两段**，与 VSCode 对齐：`Staged Changes` 与 `Changes`。
   *
   * 服务端仍按三段给数据（HEAD↔索引 / 索引↔工作区 / 未跟踪的 git 口径互不相同，单文件 diff
   * 与暂存动作都要知道自己面对哪一种），因此合并只发生在这里——`memberSections` 是这一段由
   * 哪几个底层分区拼出来的。`canStage` 决定这一段的标题旁摆不摆「全部暂存」的加号：已经在索引
   * 里的东西再暂存一次没有意义。`defaultExpanded` 是用户没动过手时该段是否展开：已暂存的那段
   * 默认收起（摊开只会把手头正在改的 `Changes` 挤下去），正在改的那段默认展开。
   */
  const CHANGE_GROUPS = [
    {
      key: "staged",
      label: "Staged Changes",
      memberSections: ["staged"],
      canStage: false,
      defaultExpanded: false,
    },
    {
      key: "changes",
      label: "Changes",
      memberSections: ["unstaged", "untracked"],
      canStage: true,
      defaultExpanded: true,
    },
  ];

  /**
   * 改动视图里某一段那棵目录树的标识。
   * @param {string} groupKey 显示分段的标识。
   * @returns {string} 树标识。
   */
  function treeKeyForGroup(groupKey) {
    return `${DIFF_VIEW}:${groupKey}`;
  }

  const elements = {
    repoName: document.getElementById("repo-name"),
    remoteLink: document.getElementById("remote-link"),
    branchChip: document.getElementById("branch-chip"),
    branchPicker: document.getElementById("branch-picker"),
    tabFiles: document.getElementById("tab-files"),
    tabDiff: document.getElementById("tab-diff"),
    tabHistory: document.getElementById("tab-history"),
    commitDiffExitButton: document.getElementById("commit-diff-exit"),
    commitHistoryBackButton: document.getElementById("commit-history-back"),
    diffCount: document.getElementById("diff-count"),
    filterInput: document.getElementById("filter-input"),
    refreshButton: document.getElementById("refresh-view"),
    refreshTimer: document.getElementById("refresh-timer"),
    treeTitle: document.getElementById("tree-title"),
    treeNote: document.getElementById("tree-note"),
    ignoredToggle: document.getElementById("ignored-toggle"),
    treeWidthToggle: document.getElementById("tree-width-toggle"),
    treeBody: document.getElementById("tree-body"),
    bodyGrid: document.querySelector(".body-grid"),
    viewerPath: document.getElementById("viewer-path"),
    absoluteViewerPath: document.getElementById("viewer-absolute-path"),
    openFileTabs: document.getElementById("open-file-tabs"),
    copyPathButton: document.getElementById("copy-path"),
    openInSystemButton: document.getElementById("open-in-system"),
    editFileButton: document.getElementById("edit-file"),
    saveFileButton: document.getElementById("save-file"),
    cancelFileEditButton: document.getElementById("cancel-file-edit"),
    previewSwitch: document.getElementById("preview-switch"),
    tabSource: document.getElementById("tab-source"),
    tabInteractive: document.getElementById("tab-interactive"),
    tabPreview: document.getElementById("tab-preview"),
    openFileButton: document.getElementById("open-file"),
    fullDiffButton: document.getElementById("full-diff"),
    openExternal: document.getElementById("open-external"),
    viewerMeta: document.getElementById("viewer-meta"),
    viewerBody: document.getElementById("viewer-body"),
    imageZoom: document.getElementById("image-zoom"),
    imageZoomImage: document.getElementById("image-zoom-img"),
    imageZoomCaption: document.getElementById("image-zoom-caption"),
    copyToast: document.getElementById("copy-toast"),
    statusDot: document.getElementById("status-dot"),
    statusText: document.getElementById("status-text"),
    statusHint: document.getElementById("status-hint"),
  };

  /** 页面的全部可变状态；渲染只读它，用户操作只改它。默认落在改动视图。 */
  const viewState = {
    navigationVersion: 0,
    view: DIFF_VIEW,
    selectedPath: "",
    selectedSection: "",
    fullDiffContext: false,
    activeDiffRequest: null,
    /**
     * 各棵目录树里被手工折叠/展开过的目录：树标识 → (目录路径 → 是否展开)。
     *
     * 只记「用户动过手」的那几个，默认值因此可以是视图相关的（见 isDirectoryExpanded）。
     * 树标识区分「文件视图」与「改动视图的每段」——改动视图里同一个目录路径会出现在多段里，
     * 只按路径记会把一段的折叠连带作用到别段。
     */
    directoryExpansionByTree: new Map(),
    /**
     * 改动视图里被手工折叠/展开过的分段：显示分段的标识 → 是否展开。
     *
     * 与目录折叠同一条口径：只记「用户动过手」的那几个，没记过的按默认值（展开）走。
     * 分段是整段一起收起来的那一层——目录折叠管段内，这一层管段本身。
     */
    changeGroupExpansion: new Map(),
    /** 左树是否加宽（树头那个方向开关）。只影响布局，不参与任何取数。 */
    isTreeWide: false,
    filterText: "",
    filePaths: [],
    /** 当前查看器的绝对根目录，由 /api/info 提供。 */
    viewRootPath: "",
    /** 文件视图里已打开的文件路径；顺序与标签显示顺序一致。 */
    openedFilePaths: [],
    /** 当前目标是否连接到 Git；普通目录只开放文件视图。 */
    gitAvailable: true,
    ignoredFilePaths: new Set(),
    includeIgnoredFiles: true,
    isLoadingIgnoredFiles: false,
    changedSections: [],
    isDisconnected: false,
    /** 一次手动刷新是否正在进行；用来防止连点发出多份请求。 */
    isRefreshing: false,
    /** 正在离开当前页面，打开另一个 worktree 的查看器。 */
    isOpeningWorktree: false,
    /** 一次暂存请求是否正在进行；同样防连点——连点会发出两遍 `git add`。 */
    isStaging: false,
    /** 当前文件是否正在编辑、读取可编辑源码或保存。 */
    isEditingFile: false,
    isLoadingEditableSource: false,
    isSavingFile: false,
    /** 每次切换/重置编辑上下文都递增，用来丢弃过期的源码响应。 */
    fileEditLoadToken: 0,
    /** 编辑器原文、草稿、版本摘要和原始换行格式。 */
    editSourceText: "",
    editDraftText: "",
    editRevision: "",
    editLineEnding: "lf",
    /** 当前 Markdown 预览的版本摘要与任务切换状态。 */
    markdownRevision: "",
    isTogglingMarkdownTask: false,
    /** 非空时，改动视图展示只读的历史提交，而不是当前工作区。 */
    historicalCommitContext: null,
    /** 离开 Git Log 前的列表滚动位置；切回来时用它抵消重绘带来的回顶。 */
    historyGraphScrollTop: 0,
    /** 上次刷新的时刻（`performance.now()`，单调、不受改系统时间影响）。 */
    lastRefreshedAtMonotonic: 0,
    // --- 两个视图各自记住「上一次看的那一个」，切视图时还原（见 switchView） ---
    /** 文件视图里上一次成功读到正文的路径；空串表示还没看过任何文件。 */
    lastFileViewPath: "",
    /** 改动视图里上一次成功读到改动的「路径 + 分区」；分区一起记，否则同一文件的两段会串。 */
    lastDiffViewSelection: { path: "", section: "" },
    // --- 当前选中文件的预览状态，换文件或切视图时由 resetFilePreview 清空 ---
    /** 当前正文来自 /api/file 的应答；没有可显示正文时为 null。 */
    loadedFile: null,
    /** 服务端给出的预览能力：{mode: 'markdown'} / {mode: 'external', url} / null。 */
    previewDescriptor: null,
    /** 当前显示源码还是预览。 */
    renderMode: SOURCE_MODE,
    /** 已取回的 Markdown 预览片段；null 表示还没取过。 */
    markdownHtml: null,
  };

  /** 首次进入 Git Log 前不加载历史组件，避免默认视图承担它的模块与状态内存开销。 */
  let historyViewer = null;
  let historyViewModuleLoading = null;

  /**
   * 请求一个接口。
   *
   * GET 读取本机内容；`POST` 用于编辑保存、暂存或打开本地资源，且必须带 JSON 请求体：
   * 服务端用 `Content-Type: application/json` 把跨站表单式 POST 挡在预检外。
   * @param {string} requestUrl 接口地址。
   * @param {{method?: string, body?: object}} [requestOptions] 方法与 JSON 请求体；缺省是 GET。
   * @returns {Promise<{status: number, body: object}>} 应答状态码与 JSON 正文。
   */
  async function requestJson(requestUrl, requestOptions = {}) {
    const requestBody = requestOptions.body;
    const response = await fetch(requestUrl, {
      method: requestOptions.method || "GET",
      headers: {
        Accept: "application/json",
        ...(requestBody ? { "Content-Type": "application/json" } : {}),
      },
      ...(requestBody ? { body: JSON.stringify(requestBody) } : {}),
    });
    const responseBody = await response.json();
    return { status: response.status, body: responseBody };
  }

  const directoryNav = window.createDirectoryNavigation({
    requestJson, viewState, elements, selectPath, confirmDiscardFileEdits,
    busy: () => viewState.isSavingFile || viewState.isLoadingEditableSource ||
      viewState.isTogglingMarkdownTask || viewState.isOpeningWorktree || viewState.isRefreshing,
  });

  const worktreePicker = window.zviewWorktreePicker.create({
    branchChip: elements.branchChip,
    branchPicker: elements.branchPicker,
    statusHint: elements.statusHint,
    requestJson,
    isGitAvailable: () => viewState.gitAvailable,
    getCurrentView: () => (viewState.view === FILES_VIEW ? FILES_VIEW : DIFF_VIEW),
    getBusyMessage: () => {
      if (viewState.isTogglingMarkdownTask) {
        return "正在更新任务，请稍候再切换。";
      }
      if (viewState.isLoadingEditableSource) {
        return "正在读取文件，请稍候再切换工作区。";
      }
      return viewState.isSavingFile ? "文件正在保存，完成后再切换。" : "";
    },
    hasUnsavedFileEdits,
    getEditDraftText: () => viewState.editDraftText,
    setOpeningWorktree: (isOpeningWorktree) => {
      viewState.isOpeningWorktree = isOpeningWorktree;
    },
  });

  /**
   * 应用服务端返回的工作区信息，并按是否有 Git 同步可用视图。
   * @param {{view_root_path?: string, repo_name: string, branch: string, git_available?: boolean, remote_web_url?: string}} workspaceInfo 工作区信息。
   */
  function applyWorkspaceInfo(workspaceInfo) {
    viewState.gitAvailable = workspaceInfo.git_available !== false;
    viewState.viewRootPath = workspaceInfo.view_root_path || "";
    directoryNav.load(workspaceInfo.directory_trail);
    if (!viewState.gitAvailable) {
      viewState.view = FILES_VIEW;
      viewState.historicalCommitContext = null;
    }
    elements.repoName.textContent = workspaceInfo.repo_name;
    elements.remoteLink.hidden = !workspaceInfo.remote_web_url;
    if (workspaceInfo.remote_web_url) {
      elements.remoteLink.href = workspaceInfo.remote_web_url;
    } else {
      elements.remoteLink.removeAttribute("href");
    }
    applyRepositoryTint(workspaceInfo.repo_name);
    elements.branchChip.textContent = workspaceInfo.branch;
    elements.branchChip.hidden = !viewState.gitAvailable;
    elements.branchPicker.hidden = true;
    elements.branchPicker.disabled = false;
    if (!viewState.gitAvailable) {
      elements.branchPicker.replaceChildren();
    }
    document.querySelectorAll("[data-git-shortcut]").forEach((shortcutHint) => {
      shortcutHint.hidden = !viewState.gitAvailable;
    });
    window.document.title = `${workspaceInfo.repo_name} · 本机文件查看器`;
    renderViewTabs();
  }

  /**
   * 按仓库名派生一个稳定色相，作为整页淡底色，便于区分同时打开的多个仓库。
   *
   * 同一仓库刷新或切换分支都不会变色；不同仓库名会落到不同色相。
   * @param {string} repositoryName 仓库目录名。
   */
  function applyRepositoryTint(repositoryName) {
    let tintHue = 0;
    for (const nameCharacter of repositoryName) {
      tintHue = (tintHue * 31 + nameCharacter.codePointAt(0)) % 360;
    }
    document.documentElement.style.setProperty("--repo-tint-hue", String(tintHue));
  }

  /**
   * 切换到「服务已退出」状态：左树置灰不可点，内容区给出重新连接指引。
   * @param {string} failureMessage 失败说明，用于状态条。
   */
  function enterDisconnectedState(failureMessage) {
    viewState.isDisconnected = true;
    stopRefreshTimer();
    elements.treeBody.classList.add("is-stale");
    elements.statusDot.classList.add("down");
    elements.statusText.textContent = "服务已退出 · 运行 zview 或 just view 重新连接";
    renderDisconnectedNotice(failureMessage);
  }

  /**
   * 在内容区渲染服务退出提示。
   * @param {string} failureMessage 失败说明。
   */
  function renderDisconnectedNotice(failureMessage) {
    elements.viewerPath.textContent = "服务已退出";
    elements.copyPathButton.hidden = true;
    elements.copyPathButton.dataset.copied = "false";
    elements.openInSystemButton.hidden = true;
    elements.editFileButton.hidden = true;
    elements.saveFileButton.hidden = true;
    elements.cancelFileEditButton.hidden = true;
    renderPreviewControls(null);
    elements.viewerMeta.textContent = "";
    const disconnectedNotice = buildNotice({
      isFailure: true,
      title: "服务已退出",
      paragraphs: [
        "查看器空闲到时限后会自动退出（默认 30 分钟无任何请求），也可以用 zview --stop 或 just view --stop 立刻回收。",
        "在同一目标目录重新执行 zview，或在仓库里执行 just view，会新起一个实例并打开新标签页；本页不再自动恢复。",
      ],
      hint: failureMessage ? `本次请求失败原因：${failureMessage}` : "",
    });
    const disconnectedContent = [disconnectedNotice];
    if (hasUnsavedFileEdits()) {
      const retainedDraft = document.createElement("textarea");
      retainedDraft.className = "file-editor-retained";
      retainedDraft.setAttribute("aria-label", "服务退出前未保存的草稿");
      retainedDraft.readOnly = true;
      retainedDraft.value = viewState.editDraftText;
      disconnectedContent.push(retainedDraft);
    }
    elements.viewerBody.replaceChildren(...disconnectedContent);
  }

  /**
   * 转义要拼进 innerHTML 的文本。
   *
   * 提示块的段落走 innerHTML，而界面上的路径来自 git、文件名本身可以含 `& < >`
   * （例如 `a<b.md`），不转义会让提示块结构错乱。
   * @param {string} rawText 原始文本。
   * @returns {string} 转义后的文本。
   */
  function escapeHtmlText(rawText) {
    return rawText
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  /**
   * 构造一个内容区提示块。
   * @param {{isFailure?: boolean, title: string, paragraphs: string[], hint?: string}} noticeInput 提示内容。
   * @returns {HTMLElement} 提示块节点。
   */
  function buildNotice(noticeInput) {
    const noticeNode = document.createElement("div");
    noticeNode.className = noticeInput.isFailure ? "notice down" : "notice";
    const titleNode = document.createElement("h3");
    titleNode.textContent = noticeInput.title;
    noticeNode.append(titleNode);
    for (const paragraphText of noticeInput.paragraphs) {
      const paragraphNode = document.createElement("p");
      paragraphNode.innerHTML = paragraphText;
      noticeNode.append(paragraphNode);
    }
    if (noticeInput.hint) {
      const hintNode = document.createElement("p");
      hintNode.textContent = noticeInput.hint;
      noticeNode.append(hintNode);
    }
    return noticeNode;
  }

  /**
   * 执行一次接口调用并把网络失败统一转成「服务已退出」。
   * @param {() => Promise<unknown>} action 需要保护的调用。
   * @returns {Promise<boolean>} 调用是否成功完成。
   */
  async function guardAgainstServiceExit(action) {
    if (viewState.isDisconnected) {
      return false;
    }
    try {
      await action();
      return true;
    } catch (networkError) {
      enterDisconnectedState(networkError instanceof Error ? networkError.message : "");
      return false;
    }
  }

  /**
   * 读取 URL 上的初始视图与直达路径。
   *
   * 直达路径不带分区：一个路径可能同时出现在多个分区里，归属在改动列表加载完之后
   * 按分区顺序解析（见 `resolveSectionForPath`）。
   * @returns {string|null} 直达提交的哈希，未指定时返回空值。
   */
  function applyInitialQueryParameters() {
    const searchParameters = new URLSearchParams(window.location.search);
    const requestedView = searchParameters.has("commit") ? DIFF_VIEW : searchParameters.get("view");
    if (
      requestedView === DIFF_VIEW ||
      requestedView === FILES_VIEW ||
      requestedView === HISTORY_VIEW
    ) {
      viewState.view = requestedView;
    }
    const requestedFilePaths = [...new Set(searchParameters.getAll("path").filter(Boolean))];
    viewState.selectedPath = requestedFilePaths[0] || "";
    viewState.openedFilePaths = requestedView === FILES_VIEW ? requestedFilePaths : [];
    return searchParameters.get("commit");
  }

  /** 正计时定时器的句柄；页面退出「服务已退出」态后就停掉它。 */
  let refreshTimerHandle = 0;

  /**
   * 启动「距上次刷新」的正计时，并把起点定为现在。
   *
   * 这个定时器**只改本地文字，不发任何请求**：不轮询那条口径说的是请求，页面依旧是「用户不
   * 动就不产生流量」。它存在的意义是把「你看到的这份状态有多旧」摆在眼前——查看器不会自己
   * 跟上文件变更，而人很容易以为它是实时的。
   */
  function startRefreshTimer() {
    viewState.lastRefreshedAtMonotonic = performance.now();
    updateRefreshTimerText();
    if (refreshTimerHandle) {
      return;
    }
    refreshTimerHandle = window.setInterval(updateRefreshTimerText, 1000);
  }

  /**
   * 停掉正计时并把它藏起来。服务已退出时留着它只会误导：那个数字说得像是「刚刚还看过」。
   */
  function stopRefreshTimer() {
    if (refreshTimerHandle) {
      window.clearInterval(refreshTimerHandle);
      refreshTimerHandle = 0;
    }
    elements.refreshTimer.hidden = true;
  }

  /**
   * 把「距上次刷新」画成 `分:秒`（超过一小时才显示小时），并在 title 里写清整句。
   */
  function updateRefreshTimerText() {
    const elapsedSeconds = Math.floor(
      (performance.now() - viewState.lastRefreshedAtMonotonic) / 1000
    );
    const elapsedHours = Math.floor(elapsedSeconds / 3600);
    const elapsedMinutes = Math.floor((elapsedSeconds % 3600) / 60);
    const remainingSeconds = elapsedSeconds % 60;
    const paddedMinutes = String(elapsedMinutes).padStart(2, "0");
    const paddedSeconds = String(remainingSeconds).padStart(2, "0");
    elements.refreshTimer.textContent =
      elapsedHours > 0
        ? `${elapsedHours}:${paddedMinutes}:${paddedSeconds}`
        : `${elapsedMinutes}:${paddedSeconds}`;
    elements.refreshTimer.title =
      `距上次刷新已过去 ${elapsedHours > 0 ? `${elapsedHours} 小时 ` : ""}` +
      `${elapsedMinutes} 分 ${remainingSeconds} 秒（查看器不会自动刷新，点「刷新」重新计时）`;
  }

  /**
   * 手动刷新：重取仓库信息、文件树，并按当前视图重取内容。
   *
   * 页面**刻意不做任何轮询**，所以「看到
   * 最新的文件状态」这件事是一个显式动作。它比页面初始化多做的就一件：重取文件树——树只在
   * 初始化时取过一次，新建或删掉的文件不重取就永远不会出现（这也是这个按钮存在的主要理由）。
   *
   * 选中项尽量保住：文件视图重读当前那个文件（文件已被删就照实报「未找到」），改动视图重新
   * 列改动（那一条已经不在列表里就回到空态）。
   */
  async function refreshWorkspace() {
    if (
      viewState.isRefreshing ||
      (viewState.view === HISTORY_VIEW &&
        (historyViewer?.isLoading() || historyViewModuleLoading))
    ) {
      return;
    }
    if (!confirmDiscardFileEdits({ restoreContent: false })) {
      return;
    }
    viewState.navigationVersion += 1;
    viewState.isRefreshing = true;
    elements.refreshButton.setAttribute("aria-busy", "true");
    const didRefresh = await guardAgainstServiceExit(async () => {
      const infoResponse = await requestJson("/api/info");
      applyWorkspaceInfo(infoResponse.body);
      await worktreePicker.load();

      if (viewState.view === HISTORY_VIEW) {
        const historyView = await ensureHistoryViewerLoaded();
        if (historyView) {
          await historyView.load({ reset: true });
        }
        return;
      }
      if (viewState.view === DIFF_VIEW && viewState.historicalCommitContext) {
        await loadHistoricalCommitFiles();
        return;
      }
      await loadFileTree();
      if (viewState.view === DIFF_VIEW) {
        await loadChangedFiles();
        return;
      }
      // 先展开祖先目录再渲染树，否则选中项落在折叠目录里时树上看不到它（与切视图同一条顺序）。
      expandToSelectedPath();
      renderTree();
      if (viewState.selectedPath) {
        await selectPath(viewState.selectedPath);
        return;
      }
      renderPlaceholder();
    });
    viewState.isRefreshing = false;
    elements.refreshButton.setAttribute("aria-busy", "false");
    if (didRefresh) {
      startRefreshTimer();
      showRefreshFeedback();
    }
  }

  /**
   * 给刷新按钮一个短暂的对勾反馈。
   *
   * 与「复制路径」同一套做法：成功只做图标反馈，不动状态条——状态条那行写的是当前内容的
   * 渲染方式，覆盖掉反而丢信息。
   */
  function showRefreshFeedback() {
    elements.refreshButton.dataset.refreshed = "true";
    window.setTimeout(() => {
      elements.refreshButton.dataset.refreshed = "false";
    }, 1200);
  }

  /**
   * 初始化页面：拉取仓库信息与文件树，然后按初始状态渲染。
   */
  async function initializeViewer() {
    const requestedCommit = applyInitialQueryParameters();
    const initialNavigation = viewState.navigationVersion;
    renderTreeWidth();
    renderViewTabs();
    const didLoad = await guardAgainstServiceExit(async () => {
      const infoResponse = await requestJson("/api/info");
      applyWorkspaceInfo(infoResponse.body);
      await worktreePicker.load();

      await loadFileTree();
    });
    if (!didLoad) {
      return;
    }

    // 页面打开这一次本身就是一次读取，「距上次刷新」从此刻起算。
    startRefreshTimer();
    if (initialNavigation !== viewState.navigationVersion) return;
    expandToSelectedPath();
    if (requestedCommit !== null && viewState.gitAvailable) {
      await guardAgainstServiceExit(async () => {
        const response = await requestJson(`/api/log/commit?hash=${encodeURIComponent(requestedCommit)}`);
        if (initialNavigation !== viewState.navigationVersion) return;
        if (response.status !== 200) {
          renderNotice(buildNotice({
            title: "无法打开指定提交",
            paragraphs: [response.body.error || "请检查提交哈希是否正确且唯一。"],
          }));
          return;
        }
        setHistoricalCommitContext({ commit: response.body, selectedPath: viewState.selectedPath });
        renderViewTabs();
        await loadHistoricalCommitFiles();
      });
    } else if (viewState.view === DIFF_VIEW) {
      await loadChangedFiles();
    } else if (viewState.view === HISTORY_VIEW) {
      const historyView = await ensureHistoryViewerLoaded();
      if (historyView) {
        await historyView.load();
      }
    } else {
      renderTree();
      if (viewState.selectedPath) {
        await selectPath(viewState.selectedPath);
      } else {
        renderPlaceholder();
      }
    }
    renderViewTabs();
  }

  /**
   * 按当前显示偏好读取文件树。
   */
  async function loadFileTree() {
    const treeUrl = viewState.includeIgnoredFiles
      ? "/api/tree?include_ignored=1"
      : "/api/tree";
    const treeResponse = await requestJson(treeUrl);
    viewState.filePaths = treeResponse.body.paths;
    viewState.ignoredFilePaths = new Set(treeResponse.body.ignored_paths || []);
  }

  /**
   * 判断一个目录当前是否展开。
   *
   * 默认值按视图定：**文件视图默认折叠**——仓库动辄几百上千个文件，全摊开是一堵墙，找目录
   * 得先滚半天；改动视图默认展开——那里只有改动涉及的目录，本来就没几个，分段标题也已经把
   * 噪音分掉了。
   *
   * 用户点过箭头的目录以那次点击为准，但记录按**树**分开（节点的 `treeKey`）：改动视图里
   * 同一个目录路径会在每段各出现一次，只按路径记的话，折起未暂存那段里的 `previews/` 会把
   * 已暂存那段里的也一起折了——两段是两棵树，各折各的。
   *
   * 过滤生效时一律展开：命中的路径必须看得见，否则过滤会得到一个「有命中却全是折叠目录」的
   * 空树——那和「没有命中」在界面上长得一模一样，是明确错误的结论。
   * @param {{treeKey: string, path: string}} directoryNode 目录节点。
   * @param {string} filterText 小写过滤词。
   * @returns {boolean} 是否展开。
   */
  function isDirectoryExpanded(directoryNode, filterText) {
    if (filterText) {
      return true;
    }
    const explicitExpansion = readDirectoryExpansion(directoryNode.treeKey, directoryNode.path);
    if (explicitExpansion !== undefined) {
      return explicitExpansion;
    }
    return viewState.view === DIFF_VIEW;
  }

  /**
   * 读出一棵树里某个目录被手工设成的展开态。
   * @param {string} treeKey 树标识。
   * @param {string} directoryPath 目录的仓库相对路径。
   * @returns {boolean|undefined} 手工设过的展开态；没设过时为 undefined（按默认值走）。
   */
  function readDirectoryExpansion(treeKey, directoryPath) {
    const expansionByPath = viewState.directoryExpansionByTree.get(treeKey);
    return expansionByPath ? expansionByPath.get(directoryPath) : undefined;
  }

  /**
   * 记下一棵树里某个目录的展开态。
   * @param {string} treeKey 树标识。
   * @param {string} directoryPath 目录的仓库相对路径。
   * @param {boolean} isExpanded 是否展开。
   */
  function writeDirectoryExpansion(treeKey, directoryPath, isExpanded) {
    let expansionByPath = viewState.directoryExpansionByTree.get(treeKey);
    if (!expansionByPath) {
      expansionByPath = new Map();
      viewState.directoryExpansionByTree.set(treeKey, expansionByPath);
    }
    expansionByPath.set(directoryPath, isExpanded);
  }

  /**
   * 判断改动视图里某一段当前是否展开。
   *
   * 默认值两段不同（由 `CHANGE_GROUPS` 的 `defaultExpanded` 给出）：`Changes` 默认展开——
   * 那是用户手头正在改的东西；`Staged Changes` 默认收起——它列的是已经看过、等提交的部分，
   * 摊开只会把真正要盯的 `Changes` 挤出视口。段内目录的默认展开仍是「展开」，那是另一层
   * 粒度（见 `isDirectoryExpanded`）。用户点过标题的那一段以那次点击为准，其余按默认值走。
   *
   * 过滤生效时一律展开，与目录同一条口径：命中项被藏在折叠的段里，界面和「没有命中」
   * 长得一模一样，那是明确错误的结论。
   * @param {string} groupKey 显示分段的标识。
   * @param {string} filterText 小写过滤词。
   * @returns {boolean} 是否展开。
   */
  function isChangeGroupExpanded(groupKey, filterText) {
    if (filterText) {
      return true;
    }
    const explicitExpansion = viewState.changeGroupExpansion.get(groupKey);
    if (explicitExpansion !== undefined) {
      return explicitExpansion;
    }
    const changedGroup = CHANGE_GROUPS.find((group) => group.key === groupKey);
    return changedGroup ? changedGroup.defaultExpanded : true;
  }

  /**
   * 记下某一段的展开态。
   * @param {string} groupKey 显示分段的标识。
   * @param {boolean} isExpanded 是否展开。
   */
  function writeChangeGroupExpansion(groupKey, isExpanded) {
    viewState.changeGroupExpansion.set(groupKey, isExpanded);
  }

  /**
   * 展开文件视图里直达路径上的全部祖先目录。
   *
   * 只写文件视图那棵树：直达链接、切视图还原都落在文件视图上；改动视图的每段默认展开，
   * 不需要（也不该）被这里改动。只展开祖先、不含文件自身——文件那条路径不是目录，写进
   * 展开表只会多一个永远不会被查的键。
   */
  function expandToSelectedPath() {
    if (!viewState.selectedPath) {
      return;
    }
    const pathSegments = viewState.selectedPath.split("/");
    for (let segmentIndex = 0; segmentIndex < pathSegments.length - 1; segmentIndex += 1) {
      writeDirectoryExpansion(
        FILES_TREE_KEY,
        pathSegments.slice(0, segmentIndex + 1).join("/"),
        true
      );
    }
  }

  /**
   * 找出某个路径当前所属的分区，用于给不带分区的直达路径定归属。
   *
   * 同一路径可能同时以「已暂存」与「未暂存」两种身份出现，这里取底层分区顺序上的第一个
   * （已暂存优先），与列表的展示顺序一致——点开哪一段都能看到改动，但不能没有确定答案。
   * @param {string} repositoryPath 仓库相对路径。
   * @returns {string} 分区取值；该路径不在任何分区里时为空串。
   */
  function resolveSectionForPath(repositoryPath) {
    const matchedSection = viewState.changedSections.find((section) =>
      section.files.some((changedFile) => changedFile.path === repositoryPath)
    );
    return matchedSection ? matchedSection.section : "";
  }

  /**
   * 变更是否仍出现在改动列表里——路径与分区都要对得上。
   * @param {string} repositoryPath 仓库相对路径。
   * @param {string} sectionName 分区取值。
   * @returns {boolean} 该条目当前是否可见。
   */
  function isSelectableChange(repositoryPath, sectionName) {
    return viewState.changedSections.some(
      (section) =>
        section.section === sectionName &&
        section.files.some((changedFile) => changedFile.path === repositoryPath)
    );
  }

  /**
   * 读取三个分区的改动文件列表。
   */
  async function loadChangedFiles() {
    const didLoad = await guardAgainstServiceExit(async () => {
      const changesResponse = await requestJson("/api/changes");
      if (changesResponse.status !== 200) {
        viewState.changedSections = [];
        renderNotice(buildNotice({ title: "无法列出改动", paragraphs: [changesResponse.body.error] }));
        return;
      }
      viewState.changedSections = changesResponse.body.sections;
      elements.diffCount.textContent = String(countVisibleChangedFiles());
      elements.diffCount.hidden = false;
      // 增删合计只跟在能提供它的那一段后面：`Changes` 里混着未跟踪文件，它们的增删数 git 的
      // 列表命令不报，就不把一个只覆盖一部分文件的 `+N -M` 混进看起来覆盖全部的数字里。
      elements.statusHint.textContent = buildDisplayGroups()
        .map((displayGroup) =>
          displayGroup.statsAvailable
            ? `${displayGroup.label} ${displayGroup.files.length} ` +
              `(+${displayGroup.totals.add} -${displayGroup.totals.del})`
            : `${displayGroup.label} ${displayGroup.files.length}`
        )
        .join(" · ");
    });
    if (!didLoad) {
      return;
    }
    renderTree();
    if (!viewState.selectedPath) {
      renderPlaceholder();
      return;
    }
    // 直达路径（或切换视图前的选中项）不带分区时，按分区顺序补一个。
    const resolvedSection =
      viewState.selectedSection || resolveSectionForPath(viewState.selectedPath);
    if (resolvedSection && isSelectableChange(viewState.selectedPath, resolvedSection)) {
      await selectPath(viewState.selectedPath, resolvedSection);
      return;
    }
    // 还原过来的那条改动已经不在列表里（提交了、撤销了、换过 worktree）：清掉选中态
    // 再报空态。不清的话「内容区是空态、selectedPath 却还指着某个文件」，复制与跳转
    // 按钮的开关就跟内容对不上了。
    viewState.selectedPath = "";
    viewState.selectedSection = "";
    renderPlaceholder();
  }

  /**
   * 工作区文件保存后只同步顶部改动数，保留当前文件内容与目录树状态。
   * @param {string} savedActionMessage 保存成功时的提示文案。
   * @returns {Promise<boolean>} 是否已同步最新改动数；非 Git 目录视为无需同步。
   */
  async function refreshChangedFileCountAfterWrite(savedActionMessage) {
    if (!viewState.gitAvailable || viewState.historicalCommitContext) {
      return true;
    }

    let didRefreshChangedFileCount = false;
    await guardAgainstServiceExit(async () => {
      const changesResponse = await requestJson("/api/changes");
      if (changesResponse.status !== 200) {
        return;
      }
      viewState.changedSections = changesResponse.body.sections;
      elements.diffCount.textContent = String(countVisibleChangedFiles());
      elements.diffCount.hidden = false;
      didRefreshChangedFileCount = true;
    });

    if (!didRefreshChangedFileCount && !viewState.isDisconnected) {
      elements.statusHint.textContent = `${savedActionMessage}，但改动数暂未更新；请手动刷新。`;
    }
    return didRefreshChangedFileCount;
  }

  /**
   * 用历史提交的文件列表填充既有改动树，并按需读取当前选中项的提交 diff。
   */
  async function loadHistoricalCommitFiles() {
    const commitContext = viewState.historicalCommitContext;
    if (!commitContext) {
      return;
    }
    const commitFiles = commitContext.files.map((commitFile) => ({
      path: commitFile.path,
      status: commitFile.status[0],
      rename_from: commitFile.old_path,
      add: null,
      del: null,
      section: HISTORY_COMMIT_SECTION,
      statsAvailable: false,
    }));
    viewState.changedSections = [
      { section: HISTORY_COMMIT_SECTION, stats_available: false, files: commitFiles },
    ];
    elements.diffCount.textContent = String(commitFiles.length);
    elements.diffCount.hidden = false;
    elements.treeNote.textContent = `${commitFiles.length} 个文件`;
    elements.statusHint.textContent = `提交 ${commitContext.shortHash} · ${commitFiles.length} 个文件`;

    const selectedCommitFile =
      commitFiles.find((commitFile) => commitFile.path === commitContext.selectedPath) ||
      commitFiles[0];
    if (!selectedCommitFile) {
      viewState.selectedPath = "";
      viewState.selectedSection = HISTORY_COMMIT_SECTION;
      renderTree();
      renderNotice(
        buildNotice({ title: "该提交没有文件改动", paragraphs: [commitContext.subject] })
      );
      return;
    }
    commitContext.selectedPath = selectedCommitFile.path;
    viewState.selectedPath = selectedCommitFile.path;
    viewState.selectedSection = HISTORY_COMMIT_SECTION;
    await selectPath(selectedCommitFile.path, HISTORY_COMMIT_SECTION);
  }

  /**
   * 首次进入 Git Log 时才下载并初始化历史视图代码。
   * @returns {Promise<object|null>} 历史视图实例；加载失败时返回 null。
   */
  function ensureHistoryViewerLoaded() {
    if (historyViewer) {
      return Promise.resolve(historyViewer);
    }
    if (historyViewModuleLoading) {
      return historyViewModuleLoading;
    }

    historyViewModuleLoading = new Promise((resolve, reject) => {
      const historyScript = document.createElement("script");
      historyScript.type = "module";
      historyScript.nonce = VIEWER_SCRIPT_NONCE;
      historyScript.src = "/assets/history-view.js";
      historyScript.onload = resolve;
      historyScript.onerror = () => {
        historyScript.remove();
        reject(new Error("Git Log 界面组件加载失败。"));
      };
      document.head.append(historyScript);
    })
      .then(() => {
        historyViewer = window.LocalViewHistory.create({
          elements: {
            viewerPath: elements.viewerPath,
            copyPathButton: elements.copyPathButton,
            openInSystemButton: elements.openInSystemButton,
            openFileButton: elements.openFileButton,
            openExternal: elements.openExternal,
            viewerMeta: elements.viewerMeta,
            viewerBody: elements.viewerBody,
            statusHint: elements.statusHint,
            copyToast: elements.copyToast,
            filterInput: elements.filterInput,
          },
          requestJson,
          guardAgainstServiceExit,
          renderPreviewControls,
          buildDiffRowsNode,
          isActive: () => viewState.view === HISTORY_VIEW,
          isDisconnected: () => viewState.isDisconnected,
          openCommitInDiffView: openHistoryCommitInDiffView,
        });
        historyViewModuleLoading = null;
        return historyViewer;
      })
      .catch((loadError) => {
        historyViewModuleLoading = null;
        enterDisconnectedState(loadError instanceof Error ? loadError.message : "");
        return null;
      });
    return historyViewModuleLoading;
  }

  /**
   * 在改动视图中打开历史提交，并保存返回工作区改动时的选中项。
   * @param {{commit: object, selectedPath: string, selectedDiff: object|null}} commitViewInput 历史提交与已读 diff。
   */
  function openHistoryCommitInDiffView(commitViewInput) {
    setHistoricalCommitContext(commitViewInput);
    void switchView(DIFF_VIEW);
  }

  /** 链接直达与 Git Log 共用只读提交上下文。 */
  function setHistoricalCommitContext(commitViewInput) {
    const commitDetails = commitViewInput.commit;
    if (!commitDetails) {
      return;
    }
    const url = new URL(location.href);
    url.searchParams.set("commit", commitDetails.hash);
    history.replaceState(history.state, "", url);
    const firstChangedFile = commitDetails.files[0];
    const selectedPath = commitViewInput.selectedPath || firstChangedFile?.path || "";
    viewState.historicalCommitContext = {
      hash: commitDetails.hash,
      shortHash: commitDetails.short_hash,
      subject: commitDetails.message.split("\n")[0] || "（无提交说明）",
      files: commitDetails.files,
      selectedPath,
      selectedDiff:
        commitViewInput.selectedDiff?.path === selectedPath ? commitViewInput.selectedDiff : null,
      returnSelection: { ...viewState.lastDiffViewSelection },
    };
    viewState.selectedPath = selectedPath;
    viewState.selectedSection = HISTORY_COMMIT_SECTION;
  }

  /**
   * 结束历史提交的只读浏览，把改动视图的选中项还给工作区。
   * @returns {boolean} 当前是否确实处在历史提交的改动视图里。
   */
  function leaveHistoricalCommitContext() {
    const commitContext = viewState.historicalCommitContext;
    if (!commitContext) {
      return false;
    }
    const url = new URL(location.href);
    url.searchParams.delete("commit");
    history.replaceState(history.state, "", url);
    viewState.historicalCommitContext = null;
    viewState.selectedPath = commitContext.returnSelection.path;
    viewState.selectedSection = commitContext.returnSelection.section;
    return true;
  }

  /**
   * 渲染视图切换按钮。
   */
  function renderViewTabs() {
    const isDiffView = viewState.view === DIFF_VIEW;
    const isFilesView = viewState.view === FILES_VIEW;
    const isHistoryView = viewState.view === HISTORY_VIEW;
    const isHistoricalCommitDiffView = isDiffView && Boolean(viewState.historicalCommitContext);
    if (!isDiffView) {
      elements.fullDiffButton.hidden = true;
    }
    elements.tabDiff.hidden = !viewState.gitAvailable;
    elements.tabHistory.hidden = !viewState.gitAvailable;
    elements.tabFiles.setAttribute("aria-selected", String(isFilesView));
    elements.tabDiff.setAttribute("aria-selected", String(isDiffView));
    elements.tabHistory.setAttribute("aria-selected", String(isHistoryView));
    elements.bodyGrid.classList.toggle("is-history", isHistoryView);
    elements.filterInput.placeholder = isHistoryView ? "过滤所选提交的文件…" : "过滤文件…";
    elements.filterInput.setAttribute(
      "aria-label",
      isHistoryView ? "过滤所选提交的文件" : "过滤文件"
    );
    elements.commitDiffExitButton.hidden = !isHistoricalCommitDiffView;
    elements.commitHistoryBackButton.hidden = !isHistoricalCommitDiffView;
    elements.refreshButton.title = isHistoryView
      ? "重新读取 Git 历史（页面不会自动刷新）"
      : isHistoricalCommitDiffView
        ? `重新读取提交 ${viewState.historicalCommitContext.shortHash} 的改动`
        : "重新读取文件树与当前内容（页面不会自动刷新）";
    const treeTitleNode = document.createElement("b");
    treeTitleNode.textContent = isHistoricalCommitDiffView
      ? `提交 ${viewState.historicalCommitContext.shortHash}`
      : isDiffView
        ? "改动文件"
        : "文件树";
    elements.treeTitle.replaceChildren(treeTitleNode);
    directoryNav.show(viewState.view === FILES_VIEW);
    elements.ignoredToggle.hidden =
      !viewState.gitAvailable || isDiffView || isHistoryView;
    renderIgnoredFilesToggle();
    renderOpenFileTabs();
  }

  /**
   * 渲染文件视图中已打开文件的切换标签。
   */
  function renderOpenFileTabs() {
    const visibleFilePaths = viewState.openedFilePaths;
    elements.openFileTabs.hidden = viewState.view !== FILES_VIEW || visibleFilePaths.length < 2;
    if (elements.openFileTabs.hidden) {
      elements.openFileTabs.replaceChildren();
      return;
    }

    const fileTabNodes = visibleFilePaths.map((filePath) => {
      const fileTabNode = document.createElement("div");
      fileTabNode.className = "open-file-tab";

      const fileTabTrigger = document.createElement("button");
      fileTabTrigger.type = "button";
      fileTabTrigger.className = "open-file-tab-trigger";
      fileTabTrigger.setAttribute("aria-current", String(filePath === viewState.selectedPath));
      const absoluteFilePath = buildAbsoluteFilePath(filePath);
      const fileName = filePath.split("/").at(-1) || filePath;
      fileTabTrigger.setAttribute("aria-label", `${fileName} · ${absoluteFilePath}`);
      fileTabTrigger.title = absoluteFilePath;
      fileTabTrigger.textContent = filePath;
      fileTabTrigger.addEventListener("click", () => {
        void selectPath(filePath);
      });

      const closeFileTabButton = document.createElement("button");
      closeFileTabButton.type = "button";
      closeFileTabButton.className = "open-file-tab-close";
      closeFileTabButton.setAttribute("aria-label", `关闭 ${absoluteFilePath}`);
      closeFileTabButton.title = `关闭 ${absoluteFilePath}（⌥W / Alt+W）`;
      closeFileTabButton.textContent = "×";
      closeFileTabButton.addEventListener("click", () => {
        closeOpenFileTab(filePath);
      });

      fileTabNode.append(fileTabTrigger, closeFileTabButton);
      return fileTabNode;
    });
    elements.openFileTabs.replaceChildren(...fileTabNodes);
  }

  /**
   * 关闭一个已打开的文件标签；关闭当前标签时切到相邻文件。
   * @param {string} filePath 要关闭的仓库相对路径。
   */
  function closeOpenFileTab(filePath) {
    const closedFileTabIndex = viewState.openedFilePaths.indexOf(filePath);
    if (closedFileTabIndex < 0) {
      return;
    }
    const isClosingSelectedFile = viewState.selectedPath === filePath;
    if (isClosingSelectedFile && !confirmDiscardFileEdits({ restoreContent: false })) {
      return;
    }

    viewState.openedFilePaths = viewState.openedFilePaths.filter(
      (openedFilePath) => openedFilePath !== filePath
    );
    const nextSelectedPath = isClosingSelectedFile
      ? viewState.openedFilePaths[
          Math.min(closedFileTabIndex, viewState.openedFilePaths.length - 1)
        ] || ""
      : viewState.selectedPath;
    if (isClosingSelectedFile) {
      viewState.selectedPath = nextSelectedPath;
      viewState.lastFileViewPath = nextSelectedPath;
      viewState.selectedSection = "";
    }
    renderOpenFileTabs();
    if (!isClosingSelectedFile) {
      return;
    }

    resetFilePreview();
    if (nextSelectedPath) {
      void selectPath(nextSelectedPath);
      return;
    }
    renderTree();
    renderPlaceholder();
  }

  /**
   * 同步忽略项开关的可访问名称与状态。
   */
  function renderIgnoredFilesToggle() {
    const isEnabled = viewState.includeIgnoredFiles;
    const actionLabel = isEnabled ? "隐藏" : "显示";
    const accessibleLabel = `${actionLabel}被 Git 忽略的文件`;
    elements.ignoredToggle.textContent = `${actionLabel}忽略`;
    elements.ignoredToggle.setAttribute("aria-pressed", String(isEnabled));
    elements.ignoredToggle.setAttribute("aria-label", accessibleLabel);
    elements.ignoredToggle.title = `${accessibleLabel}；依赖和缓存目录仍隐藏`;
  }

  /**
   * 渲染左树的栏宽开关。
   *
   * 加宽只改布局：不取数据、不重渲染树，所以它不走 renderTree——树的每一次重渲染都只写
   * 列表内容，栏宽是页面级的显示状态。两个箭头都在 DOM 里，由 CSS 按 `aria-pressed` 选一个
   * 显示：常态是「往右撑开」，加宽后换成「收回去」，title / aria-label 跟着一起换。
   */
  function renderTreeWidth() {
    const isWide = viewState.isTreeWide;
    elements.bodyGrid.classList.toggle("is-tree-wide", isWide);
    elements.treeWidthToggle.setAttribute("aria-pressed", String(isWide));
    const toggleLabel = isWide ? "恢复默认栏宽" : "加宽左侧栏，显示完整文件名";
    elements.treeWidthToggle.title = toggleLabel;
    elements.treeWidthToggle.setAttribute("aria-label", toggleLabel);
  }

  /**
   * 写内容区头部的路径，并同步「复制路径」与「在系统中打开」「查看文件」的可见性。
   *
   * 头部没有真实路径（占位符、服务已退出、提示块）时必须把按钮收起来：留一个复制
   * 不到东西的按钮比没有按钮更糟。「查看文件」只在**改动视图**里有意义——文件视图本来
   * 就在看正文，那里摆一个跳回自己的按钮是纯噪音。三个按钮都取
   * `viewState.selectedPath`，因此这里不另存一份路径，只负责显示与按钮的开关。
   * @param {string} repositoryPath 仓库相对路径；空串表示只显示占位符。
   */
  function setViewerPath(repositoryPath) {
    const isHistoricalCommitDiff =
      viewState.view === DIFF_VIEW && Boolean(viewState.historicalCommitContext);
    elements.fullDiffButton.hidden = true;
    elements.viewerPath.textContent = repositoryPath || "—";
    const absoluteFilePath = buildAbsoluteFilePath(repositoryPath);
    elements.viewerPath.title = absoluteFilePath;
    elements.absoluteViewerPath.textContent = absoluteFilePath;
    elements.absoluteViewerPath.title = absoluteFilePath;
    elements.absoluteViewerPath.hidden = !absoluteFilePath;
    elements.copyPathButton.hidden = !repositoryPath;
    elements.copyPathButton.dataset.copied = "false";
    elements.openInSystemButton.hidden = !repositoryPath || isHistoricalCommitDiff;
    elements.openFileButton.hidden =
      !repositoryPath || viewState.view !== DIFF_VIEW || isHistoricalCommitDiff;
    renderFileEditControls();
  }

  /**
   * 把查看根与仓库相对路径拼成当前平台的绝对路径。
   * @param {string} repositoryPath 仓库相对路径。
   * @returns {string} 文件绝对路径；查看器根路径缺失时返回相对路径。
   */
  function buildAbsoluteFilePath(repositoryPath) {
    if (!repositoryPath || !viewState.viewRootPath) {
      return repositoryPath;
    }
    const pathSeparator = viewState.viewRootPath.includes("\\") ? "\\" : "/";
    const normalizedRootPath = viewState.viewRootPath.replace(/[\\/]+$/, "");
    const normalizedRelativePath = repositoryPath.replace(/[\\/]/g, pathSeparator);
    return `${normalizedRootPath}${pathSeparator}${normalizedRelativePath}`;
  }

  /**
   * 判断当前编辑器是否有未保存的草稿。
   * @returns {boolean} 草稿是否与最初读取的源码不同。
   */
  function hasUnsavedFileEdits() {
    return viewState.isEditingFile && viewState.editDraftText !== viewState.editSourceText;
  }

  /**
   * 在离开当前文件前保护草稿；确认后退出编辑态并恢复文件预览。
   * @param {{restoreContent?: boolean}} [options] 是否在当前视图中立即恢复文件内容。
   * @returns {boolean} 是否可以继续当前导航或刷新。
   */
  function confirmDiscardFileEdits({ restoreContent = true } = {}) {
    if (viewState.isTogglingMarkdownTask) {
      elements.statusHint.textContent = "正在更新任务，请稍候再切换。";
      return false;
    }
    if (viewState.isSavingFile) {
      elements.statusHint.textContent = "文件正在保存，完成后再切换。";
      return false;
    }
    if (hasUnsavedFileEdits() && !window.confirm("文件有未保存的修改，要放弃草稿吗？")) {
      return false;
    }
    if (viewState.isEditingFile || viewState.isLoadingEditableSource) {
      resetFileEditState();
      if (restoreContent && viewState.loadedFile && viewState.view === FILES_VIEW) {
        void renderLoadedFile();
      }
    }
    return true;
  }

  /**
   * 清除编辑状态并让尚未完成的源码读取响应失效。
   */
  function resetFileEditState() {
    viewState.fileEditLoadToken += 1;
    viewState.isEditingFile = false;
    viewState.isLoadingEditableSource = false;
    viewState.isSavingFile = false;
    viewState.editSourceText = "";
    viewState.editDraftText = "";
    viewState.editRevision = "";
    viewState.editLineEnding = "lf";
    renderFileEditControls();
  }

  /**
   * 按当前文件和编辑状态同步编辑、保存、取消按钮。
   */
  function renderFileEditControls() {
    const hasTextFile = viewState.view === FILES_VIEW && viewState.loadedFile?.kind === "text";
    const isBusyLoading = viewState.isLoadingEditableSource;
    elements.editFileButton.hidden =
      !hasTextFile || viewState.isEditingFile || isBusyLoading || viewState.isDisconnected;
    elements.editFileButton.disabled = viewState.isTogglingMarkdownTask;
    elements.saveFileButton.hidden = !viewState.isEditingFile || viewState.isDisconnected;
    elements.saveFileButton.disabled =
      viewState.isSavingFile || viewState.editDraftText === viewState.editSourceText;
    elements.cancelFileEditButton.hidden =
      (!viewState.isEditingFile && !isBusyLoading) || viewState.isDisconnected;
    elements.cancelFileEditButton.disabled = viewState.isSavingFile;
    if (viewState.isEditingFile && viewState.loadedFile) {
      elements.viewerMeta.textContent = `${viewState.loadedFile.language} · ${
        hasUnsavedFileEdits() ? "有未保存修改" : "编辑中"
      }`;
    }
  }

  /**
   * 按需读取文件源码与版本摘要，然后进入编辑态。
   */
  async function beginFileEdit() {
    const fileToEdit = viewState.loadedFile;
    if (
      !fileToEdit ||
      fileToEdit.kind !== "text" ||
      viewState.view !== FILES_VIEW ||
      viewState.isLoadingEditableSource ||
      viewState.isSavingFile ||
      viewState.isTogglingMarkdownTask
    ) {
      return;
    }
    const filePath = fileToEdit.path;
    const loadToken = viewState.fileEditLoadToken + 1;
    viewState.fileEditLoadToken = loadToken;
    viewState.isLoadingEditableSource = true;
    renderFileEditControls();
    renderPreviewControls(viewState.previewDescriptor);
    elements.statusHint.textContent = "正在读取可编辑文本…";

    const didLoad = await guardAgainstServiceExit(async () => {
      const sourceResponse = await requestJson(
        `/api/file/source?path=${encodeURIComponent(filePath)}`
      );
      if (
        loadToken !== viewState.fileEditLoadToken ||
        viewState.selectedPath !== filePath ||
        viewState.view !== FILES_VIEW
      ) {
        return;
      }
      if (sourceResponse.status !== 200) {
        elements.statusHint.textContent = `无法编辑：${sourceResponse.body.error}`;
        return;
      }
      viewState.isEditingFile = true;
      viewState.editSourceText = sourceResponse.body.source;
      viewState.editDraftText = sourceResponse.body.source;
      viewState.editRevision = sourceResponse.body.revision;
      viewState.editLineEnding = sourceResponse.body.line_ending;
      renderFileEditor();
      renderFileEditControls();
      elements.statusHint.textContent = "编辑文本 · ⌘/Ctrl+S 保存 · 取消可放弃草稿";
    });
    if (loadToken === viewState.fileEditLoadToken) {
      viewState.isLoadingEditableSource = false;
      renderFileEditControls();
      if (!didLoad || !viewState.isEditingFile) {
        renderPreviewControls(viewState.previewDescriptor);
      }
    }
  }

  /**
   * 创建文本编辑器并连接草稿更新事件。
   */
  function renderFileEditor() {
    const editorShell = document.createElement("section");
    editorShell.className = "file-editor";
    const editorHint = document.createElement("div");
    editorHint.className = "file-editor-hint";
    editorHint.textContent = "正在编辑仓库中的这个文件。保存会直接写回工作区。";
    const editorTextarea = document.createElement("textarea");
    editorTextarea.className = "file-editor-textarea";
    editorTextarea.setAttribute("aria-label", `编辑 ${viewState.selectedPath}`);
    editorTextarea.autocomplete = "off";
    editorTextarea.autocapitalize = "off";
    editorTextarea.spellcheck = false;
    editorTextarea.wrap = "off";
    editorTextarea.value = viewState.editDraftText;
    editorTextarea.addEventListener("input", () => {
      viewState.editDraftText = editorTextarea.value;
      renderFileEditControls();
    });
    editorTextarea.addEventListener("keydown", (keyboardEvent) => {
      if (keyboardEvent.key === "Tab") {
        keyboardEvent.preventDefault();
        const selectionStart = editorTextarea.selectionStart;
        const selectionEnd = editorTextarea.selectionEnd;
        editorTextarea.setRangeText("  ", selectionStart, selectionEnd, "end");
        editorTextarea.dispatchEvent(new Event("input", { bubbles: true }));
      }
    });
    editorShell.append(editorHint, editorTextarea);
    elements.viewerBody.replaceChildren(editorShell);
    editorTextarea.focus();
  }

  /**
   * 保存当前编辑器内容；版本冲突时保留草稿供用户复制或取消。
   */
  async function saveFileEdit() {
    const editorTextarea = elements.viewerBody.querySelector(".file-editor-textarea");
    const filePath = viewState.loadedFile?.path;
    if (!viewState.isEditingFile || !editorTextarea || !filePath || viewState.isSavingFile) {
      return;
    }
    viewState.editDraftText = editorTextarea.value;
    if (!hasUnsavedFileEdits()) {
      renderFileEditControls();
      return;
    }
    viewState.isSavingFile = true;
    renderFileEditControls();
    elements.statusHint.textContent = "正在保存文件…";
    let didSaveFileSuccessfully = false;
    const didSaveRequest = await guardAgainstServiceExit(async () => {
      const saveResponse = await requestJson("/api/file/save", {
        method: "POST",
        body: {
          path: filePath,
          source: viewState.editDraftText,
          revision: viewState.editRevision,
          line_ending: viewState.editLineEnding,
        },
      });
      if (saveResponse.status !== 200) {
        elements.statusHint.textContent = `保存失败：${saveResponse.body.error}`;
        return;
      }
      viewState.editSourceText = viewState.editDraftText;
      viewState.editRevision = saveResponse.body.revision;
      didSaveFileSuccessfully = true;
      viewState.isSavingFile = false;
      renderFileEditControls();
      elements.statusHint.textContent = "文件已保存";
    });
    if (!didSaveRequest) {
      viewState.isSavingFile = false;
      renderFileEditControls();
      return;
    }
    if (viewState.isEditingFile) {
      viewState.isSavingFile = false;
      renderFileEditControls();
    }
    if (didSaveFileSuccessfully) {
      await refreshChangedFileCountAfterWrite("文件已保存");
    }
  }

  /**
   * 取消文件编辑并恢复源码或 Markdown 预览。
   */
  function cancelFileEdit() {
    if (!confirmDiscardFileEdits({ restoreContent: false })) {
      return;
    }
    const filePath = viewState.selectedPath;
    if (filePath && viewState.view === FILES_VIEW) {
      void guardAgainstServiceExit(async () => {
        await loadFileContent(filePath);
      });
    }
  }

  /**
   * 把内容区当前文件的绝对路径复制到剪贴板。
   */
  async function copyCurrentViewerPath() {
    const pathToCopy = buildAbsoluteFilePath(viewState.selectedPath);
    if (!pathToCopy) {
      return;
    }
    if (!navigator.clipboard) {
      elements.statusHint.textContent = "当前环境不支持剪贴板写入，请手动选中路径复制";
      return;
    }
    try {
      await navigator.clipboard.writeText(pathToCopy);
    } catch (copyError) {
      elements.statusHint.textContent = `复制路径失败：${
        copyError instanceof Error ? copyError.message : copyError
      }，请手动选中路径复制`;
      return;
    }
    // 成功后只做图标反馈，不动状态条：那行的语法高亮说明是常驻信息，覆盖掉反而丢信息。
    elements.copyPathButton.dataset.copied = "true";
    window.setTimeout(() => {
      elements.copyPathButton.dataset.copied = "false";
    }, 1200);
  }

  /**
   * 把内容区当前文件交给系统默认应用打开（`POST /api/open`；服务端调 macOS `open` /
   * Windows `startfile` / 其它 `xdg-open`）。
   *
   * 与暂存同一条写口径：POST + JSON 体。结果只写状态条，界面布局与正文都不动——查看器里
   * 看不了的二进制与超大文件正是靠它出去的，出去之后这里显示什么不该被打断。
   */
  async function openCurrentPathInSystem() {
    const pathToOpen = viewState.selectedPath;
    if (!pathToOpen || viewState.isDisconnected) {
      return;
    }
    await guardAgainstServiceExit(async () => {
      const openResponse = await requestJson("/api/open", {
        method: "POST",
        body: { path: pathToOpen },
      });
      if (openResponse.status !== 200) {
        elements.statusHint.textContent = `打开失败：${openResponse.body.error}`;
        return;
      }
      elements.statusHint.textContent = `已交给系统打开：${pathToOpen}`;
    });
  }

  /**
   * 在内容区渲染一个提示块。
   * @param {HTMLElement} noticeNode 提示块节点。
   * @param {string} [noticePath] 提示块针对的文件路径；给出的头部保留该路径与
   *   「复制 / 在系统中打开」两个按钮（「文件过大」「二进制文件」这类提示正是最需要
   *   它们的时候）。缺省按占位符处理，收起全部头部控件。
   */
  function renderNotice(noticeNode, noticePath = "") {
    setViewerPath(noticePath);
    // 提示块不是文件正文，预览控件必须跟着收起：留一个点到没有内容的开关比没有更糟。
    renderPreviewControls(null);
    elements.viewerMeta.textContent = "";
    elements.viewerBody.replaceChildren(noticeNode);
  }

  /**
   * 渲染未选中文件时的空态。
   */
  function renderPlaceholder() {
    if (viewState.view === DIFF_VIEW) {
      const hasChangedFiles = countChangedFiles() > 0;
      renderNotice(
        buildNotice({
          title: hasChangedFiles ? "选择一个改动文件" : "工作区没有改动",
          paragraphs: [
            hasChangedFiles
              ? "左侧按「Staged Changes / Changes」分段列出有改动的文件，点开任意一个查看逐行改动。"
              : "索引与工作区都与 HEAD 一致，也没有未跟踪文件。",
          ],
          hint: hasChangedFiles
            ? "提示：同一个文件可以同时出现在两段里——暂存之后又改的那几行属于未暂存。"
            : "",
        })
      );
      return;
    }
    renderNotice(
      buildNotice({
        title: "选择一个文件",
        paragraphs: ["左侧是本仓库的文件树，点开任意文件即可在右侧查看带行号与语法高亮的正文。"],
        hint: "快捷键：f 切文件视图、d 切改动视图、/ 聚焦过滤框。",
      })
    );
  }

  /**
   * 统计三个分区里的改动文件总数。
   * @returns {number} 改动文件数。
   */
  function countChangedFiles() {
    return viewState.changedSections.reduce((fileCount, section) => {
      return fileCount + section.files.length;
    }, 0);
  }

  /**
   * 渲染左侧树；两个视图共用同一套目录树，只有叶子行与空态文案不同。
   *
   * 改动视图先按分区分段、段内再按目录分组，而不是铺成一长条扁平行：改动文件动辄成百
   * 上千，扁平列表既看不出改动落在哪些目录，也分不清哪几行已经进过索引。
   */
  function renderTree() {
    const isDiffView = viewState.view === DIFF_VIEW;
    const filterText = viewState.filterText.trim().toLowerCase();
    const treeFragment = document.createDocumentFragment();

    if (isDiffView) {
      appendChangedSections(treeFragment, filterText);
      elements.treeNote.textContent = `${countChangedFiles()} 个文件`;
    } else {
      const directoryTree = buildDirectoryTree(
        viewState.filePaths.map((filePath) => ({
          path: filePath,
          ignored: viewState.ignoredFilePaths.has(filePath),
        })),
        FILES_TREE_KEY
      );
      const ordinaryFileCount = viewState.filePaths.length - viewState.ignoredFilePaths.size;
      elements.treeNote.textContent = viewState.ignoredFilePaths.size
        ? `${ordinaryFileCount} 个文件 · ${viewState.ignoredFilePaths.size} 个忽略项`
        : `${ordinaryFileCount} 个文件`;
      appendDirectoryChildren(treeFragment, directoryTree, 0, filterText);
    }

    if (!treeFragment.childNodes.length) {
      elements.treeBody.replaceChildren(buildTreeEmpty(emptyTreeMessage(isDiffView)));
      return;
    }
    elements.treeBody.replaceChildren(treeFragment);
  }

  /**
   * 去掉已被重命名消费掉的删除行。
   *
   * 未暂存区里的「删除」与未跟踪区里的「新文件」可以是同一处工作区重命名（普通 `mv`）：服务端
   * 把目的地认成 `R` 并给出旧路径之后，那条删除行再单列一次就会让人以为文件被删了。只在同一
   * 显示段内折叠——跨段折叠会把别处的同名删除也顺带藏起来。
   * @param {Array<object>} changedFiles 合并后的改动条目。
   * @returns {Array<object>} 去掉重命名来源后的条目。
   */
  function dropRowsConsumedByRenames(changedFiles) {
    const renameSourcePaths = new Set(
      changedFiles.map((changedFile) => changedFile.rename_from).filter(Boolean)
    );
    return changedFiles.filter(
      (changedFile) => !(changedFile.status === "D" && renameSourcePaths.has(changedFile.path))
    );
  }

  /**
   * 数出改动列表里**能看到的**条目数。
   *
   * 与服务端的分区合计不同：一处工作区重命名在服务端是「未暂存的删除 + 未跟踪的新文件」两条，
   * 显示上折叠成一条 `R`，照搬服务端那个数就会和树对不上。已暂存的重命名本来就是一条 `R`，
   * 这个口径与它一致。
   * @returns {number} 可见改动条目数。
   */
  function countVisibleChangedFiles() {
    return buildDisplayGroups().reduce(
      (fileCount, displayGroup) => fileCount + displayGroup.files.length,
      0
    );
  }

  /**
   * 把服务端给的三段整理成界面上显示的两段。
   *
   * 每个文件条目都带上它**底层**的分区取值（`section`）：单文件 diff 与暂存动作都要靠它，
   * 而显示上的分段只是把后两段并到了一起。合并之后段内仍是一棵树，因此未暂存的与未跟踪的
   * 文件按同一套目录顺序排在一起，靠状态徽标区分（`M` 与 `A`）。
   * @returns {Array<{key: string, label: string, files: Array<object>, canStage: boolean, statsAvailable: boolean, totals: {add: number, del: number}}>} 两段。
   */
  function buildDisplayGroups() {
    if (viewState.historicalCommitContext) {
      const historySection = viewState.changedSections.find(
        (changedSection) => changedSection.section === HISTORY_COMMIT_SECTION
      );
      return [
        {
          key: HISTORY_COMMIT_SECTION,
          label: `提交 ${viewState.historicalCommitContext.shortHash}`,
          canStage: false,
          files: historySection ? historySection.files : [],
          statsAvailable: false,
          totals: { add: 0, del: 0 },
        },
      ];
    }
    return CHANGE_GROUPS.map((changedGroup) => {
      const memberSections = viewState.changedSections.filter((changedSection) =>
        changedGroup.memberSections.includes(changedSection.section)
      );
      return {
        key: changedGroup.key,
        label: changedGroup.label,
        canStage: changedGroup.canStage,
        files: dropRowsConsumedByRenames(
          memberSections.flatMap((changedSection) =>
            changedSection.files.map((changedFile) => ({
              ...changedFile,
              section: changedSection.section,
              statsAvailable: changedSection.stats_available,
            }))
          )
        ),
        // 「这一段能不能给出完整的增删合计」= 成员段都提供统计。`Changes` 里混着未跟踪文件，
        // git 的列表命令不为它们报增删（逐文件去取在 800 个文件时会让页面卡住），只把其中
        // 一部分加起来当成整段合计就是编数字。
        statsAvailable:
          memberSections.length > 0 &&
          memberSections.every((changedSection) => changedSection.stats_available),
        totals: {
          add: memberSections.reduce((addSum, section) => addSum + section.totals.add, 0),
          del: memberSections.reduce((delSum, section) => delSum + section.totals.del, 0),
        },
      };
    });
  }

  /**
   * 按显示分段追加改动列表：每段一条标题行，后面跟该段自己的目录树。
   *
   * 段内那棵树先建进临时片段再判断有没有内容——空段（或被过滤掉全部内容的段）不该
   * 留下一条孤零零的标题行。折叠的段同样要把这棵树建出来：判空看的是「这一段有没有
   * 可见内容」，不是「眼下展开了几行」，否则折起来再过滤就会得到一条骗人的空段标题。
   * @param {DocumentFragment} treeFragment 目标片段。
   * @param {string} filterText 小写过滤词。
   */
  function appendChangedSections(treeFragment, filterText) {
    for (const displayGroup of buildDisplayGroups()) {
      const sectionFragment = document.createDocumentFragment();
      // 底层分区取值与「本段是否提供 +N -M」随条目一起进树：叶子行需要它们才能把「路径 +
      // 分区」这个身份还原出来、并按段决定统计列的显示，而递归渲染函数自己不知道当前
      // 在哪一段。
      appendDirectoryChildren(
        sectionFragment,
        buildDirectoryTree(displayGroup.files, treeKeyForGroup(displayGroup.key)),
        0,
        filterText
      );
      if (!sectionFragment.childNodes.length) {
        continue;
      }
      treeFragment.append(buildChangedSectionHeader(displayGroup, filterText));
      if (isChangeGroupExpanded(displayGroup.key, filterText)) {
        treeFragment.append(sectionFragment);
      }
    }
  }

  /**
   * 构造一条分段标题行：折叠箭头 + 标签 + 文件数 +（`Changes` 段才有的）全部暂存加号。
   *
   * 标题行整行可点，点一下收起或展开整段（折叠粒度：整段 → 段内目录 → 叶子）。可点的那部分
   * 必须是一个真按钮，且**不能**把暂存加号套在里面：按钮套按钮不是合法 HTML，键盘用户也分不出
   * 两者——与 `buildChangedFileRow` 里那条约束同源，所以加号是它的兄弟节点。
   * @param {{key: string, label: string, files: Array<object>, canStage: boolean}} displayGroup 显示分段。
   * @param {string} filterText 小写过滤词。
   * @returns {HTMLElement} 标题行节点。
   */
  function buildChangedSectionHeader(displayGroup, filterText) {
    const isExpanded = isChangeGroupExpanded(displayGroup.key, filterText);

    const headerNode = document.createElement("div");
    headerNode.className = "section-head";
    headerNode.dataset.section = displayGroup.key;

    const toggleNode = document.createElement("button");
    toggleNode.type = "button";
    toggleNode.className = "section-toggle";
    toggleNode.setAttribute("aria-expanded", String(isExpanded));

    const caretNode = document.createElement("span");
    caretNode.className = "caret";
    caretNode.textContent = isExpanded ? "▾" : "▸";
    toggleNode.append(caretNode);

    const labelNode = document.createElement("span");
    labelNode.className = "section-label";
    labelNode.textContent = displayGroup.label;
    toggleNode.append(labelNode);

    const countNode = document.createElement("span");
    countNode.className = "chip";
    countNode.textContent = String(displayGroup.files.length);
    toggleNode.append(countNode);

    toggleNode.addEventListener("click", () => {
      // 取反按「不过滤时的状态」算，与目录折叠同一条理由：过滤生效时一律被强制展开、箭头恒为
      // ▾，这时点击本就没有可见效果，该记下的是「清掉过滤词之后希望它是什么样」。
      writeChangeGroupExpansion(displayGroup.key, !isChangeGroupExpanded(displayGroup.key, ""));
      renderTree();
    });
    headerNode.append(toggleNode);

    if (displayGroup.canStage) {
      const stageAllNode = buildStageButton({
        title: "把这一段的全部改动加入索引（git add -A）",
        label: "+",
        isSectionLevel: true,
      });
      stageAllNode.addEventListener("click", () => {
        void stageRequest({ scope: "all" });
      });
      headerNode.append(stageAllNode);
    }
    return headerNode;
  }

  /**
   * 构造一个「加入索引」按钮。
   * @param {{title: string, label: string, isSectionLevel: boolean}} stageButtonInput 按钮内容。
   * @returns {HTMLElement} 按钮节点。
   */
  function buildStageButton(stageButtonInput) {
    const stageButtonNode = document.createElement("button");
    stageButtonNode.type = "button";
    stageButtonNode.className = stageButtonInput.isSectionLevel
      ? "tree-icon-button stage-button section-level"
      : "tree-icon-button stage-button";
    stageButtonNode.title = stageButtonInput.title;
    stageButtonNode.setAttribute("aria-label", stageButtonInput.title);
    stageButtonNode.textContent = stageButtonInput.label;
    return stageButtonNode;
  }

  /**
   * 左树的空态文案。
   * @param {boolean} isDiffView 是否处于改动视图。
   * @returns {string} 空态说明。
   */
  function emptyTreeMessage(isDiffView) {
    if (!isDiffView) {
      return "没有匹配过滤条件的文件。";
    }
    if (viewState.historicalCommitContext && !viewState.historicalCommitContext.files.length) {
      return "该提交没有文件改动。";
    }
    return countChangedFiles()
      ? "没有匹配过滤条件的改动文件。"
      : "工作区没有改动文件。";
  }

  /**
   * 给树行画缩进参考线：第 i 层祖先在第 i 层缩进的中缝留一条 1px 的淡竖线，贯穿整行。
   *
   * 行是拍平的按钮，层级只靠 `paddingLeft` 的 14px 步长表达时，深一层的目录与浅一层的文件
   * 很难一眼对上归属；参考线把「这些行同属一个父目录」钉在背景上。画在行自己的背景层
   * （inline style）而不是给行套嵌套容器：渲染保持扁平结构，hover 与选中改的底色走
   * background-color，不会抹掉这层背景图。
   * @param {HTMLElement} rowButton 树行按钮。
   * @param {number} depth 缩进层级。
   */
  function applyIndentGuides(rowButton, depth) {
    if (depth <= 0) {
      return;
    }
    rowButton.style.backgroundImage = Array.from(
      { length: depth },
      () => "linear-gradient(var(--indent-guide), var(--indent-guide))"
    ).join(", ");
    rowButton.style.backgroundRepeat = "no-repeat";
    rowButton.style.backgroundSize = "1px 100%";
    rowButton.style.backgroundPosition = Array.from(
      { length: depth },
      (_, levelIndex) => `${8 + levelIndex * 14 + 5}px 0`
    ).join(", ");
  }

  /**
   * 构造一个改动文件叶子行：状态徽标 + 文件名 + 增删统计（+ 还在「Changes」里时的加号）。
   * 目录上下文由所在层级表达，行内不再重复完整路径。
   *
   * 统计列有三种状态：给出 `+N -M`、给一个 `01` 徽标（git 判定为二进制，不逐行给数）、以及
   * 不提供（未跟踪文件，git 的列表命令不报这个数）。后两者不能混：`01` 是「有改动但数不出
   * 行」，不提供是「本轮没取」。
   *
   * 行本身是一个 `<button>`，因此那个加号**不能**嵌在它里面（按钮套按钮不是合法 HTML，键盘
   * 用户也分不出两者）。它作为兄弟节点放在外层容器里，各点各的。
   * @param {{path: string, status: string, rename_from?: string|null, add: number|null, del: number|null, section: string, statsAvailable: boolean}} changedFile 改动文件（含底层分区与统计可用性）。
   * @param {number} depth 缩进层级。
   * @returns {HTMLElement} 条目节点。
   */
  function buildChangedFileRow(changedFile, depth) {
    const rowButton = document.createElement("button");
    rowButton.type = "button";
    rowButton.className = "node";
    rowButton.style.paddingLeft = `${8 + depth * 14}px`;
    applyIndentGuides(rowButton, depth);
    rowButton.title = changedFile.rename_from
      ? `${changedFile.path}\n重命名自 ${changedFile.rename_from}`
      : changedFile.path;
    rowButton.setAttribute(
      "aria-selected",
      String(
        changedFile.path === viewState.selectedPath &&
          changedFile.section === viewState.selectedSection
      )
    );
    rowButton.append(buildCaretPlaceholder());

    const badgeNode = document.createElement("span");
    badgeNode.className = `badge ${changedFile.status}`;
    badgeNode.textContent = changedFile.status;
    rowButton.append(badgeNode);

    const nameNode = document.createElement("span");
    nameNode.className = "name";
    // `Changes` 段（未暂存 + 未跟踪）的文件名给一层淡绿：同一个文件同时出现在两段里时，
    // 一眼分得清哪条还没进索引；`Staged Changes` 段保持默认色不动。
    if (!viewState.historicalCommitContext && changedFile.section !== "staged") {
      nameNode.classList.add("name-unstaged");
    }
    const lastSlashIndex = changedFile.path.lastIndexOf("/");
    nameNode.textContent =
      lastSlashIndex >= 0 ? changedFile.path.slice(lastSlashIndex + 1) : changedFile.path;
    rowButton.append(nameNode);

    if (changedFile.rename_from) {
      const renameSourceNode = document.createElement("span");
      renameSourceNode.className = "rename-source";
      renameSourceNode.textContent = `← ${changedFile.rename_from}`;
      renameSourceNode.setAttribute("aria-label", `重命名自 ${changedFile.rename_from}`);
      rowButton.append(renameSourceNode);
    }

    // 统计列的显示口径：这一条自己有可信的增删数就显示。段级的 `statsAvailable` 不够用——未跟踪
    // 那一段普通文件没有统计（`add`/`del` 为 null 表示「本轮不提供」），但其中被认作重命名目的地
    // 的那一条，两个数是服务端在一次性索引上单独算出来的。`rename_from` 非空即为后者：它的数不是
    // 「不提供」，`null` 在这里只可能是二进制。
    if (
      !viewState.historicalCommitContext &&
      (changedFile.statsAvailable || changedFile.rename_from)
    ) {
      const statNode = document.createElement("span");
      statNode.className = "stat";
      if (changedFile.add === null || changedFile.del === null) {
        const binaryNode = document.createElement("span");
        binaryNode.className = "badge";
        // 用 `01` 而不是中文「二进制」：这一列只有十几像素宽，三个汉字会折成三行把行高顶开；
        // 而 `01` 与同排的 A / D / R 一样是语言无关的短记号，含义靠 title 兜住。
        binaryNode.textContent = "01";
        binaryNode.title = "二进制文件：内容有变化，但 git 不提供逐行改动";
        statNode.append(binaryNode);
      } else {
        statNode.append(buildStatNode("add", `+${changedFile.add}`));
        statNode.append(buildStatNode("del", `-${changedFile.del}`));
      }
      rowButton.append(statNode);
    }

    rowButton.addEventListener("click", () => {
      void selectPath(changedFile.path, changedFile.section);
    });

    const rowNode = document.createElement("div");
    rowNode.className = "node-row";
    rowNode.append(rowButton);
    // 只在「Changes」里的条目上给加号：已经在索引里的东西再暂存一次没有意义（这也是为什么
    // 「Staged Changes」那一段没有反向的减号——取消暂存是刻意不做的，不是漏了）。
    if (!viewState.historicalCommitContext && changedFile.section !== "staged") {
      const stageButtonNode = buildStageButton({
        title: `把 ${changedFile.path} 的当前内容加入索引（git add）`,
        label: "+",
        isSectionLevel: false,
      });
      stageButtonNode.addEventListener("click", () => {
        void stageRequest({ scope: "path", path: changedFile.path });
      });
      rowNode.append(stageButtonNode);
    }
    return rowNode;
  }

  /**
   * 发起一次暂存请求，并把界面拉到暂存之后的状态。
   *
   * 这是改动视图里的写操作（`POST /api/stage`，服务端只做 `git add`）。暂存之后那个文件就不在
   * 「Changes」里了：把选中项的分区清空，交给重新取回的列表按分区顺序解析——它自然落到
   * 「Staged Changes」那一侧，而不是留下一句「该文件在此区段下没有改动」，看着像把手上的东西
   * 弄丢了。
   * @param {{scope: string, path?: string}} stageBody 暂存范围：`{scope:"path", path}` 或 `{scope:"all"}`。
   */
  async function stageRequest(stageBody) {
    if (viewState.isStaging) {
      return;
    }
    viewState.isStaging = true;
    const didStage = await guardAgainstServiceExit(async () => {
      const stageResponse = await requestJson("/api/stage", { method: "POST", body: stageBody });
      if (stageResponse.status !== 200) {
        // 失败照实说，且不改动列表——观众看到的那份状态和仓库仍然一致。
        elements.statusHint.textContent = `暂存失败：${stageResponse.body.error}`;
        return false;
      }
      return true;
    });
    viewState.isStaging = false;
    if (!didStage) {
      return;
    }
    viewState.selectedSection = "";
    await loadChangedFiles();
  }

  /**
   * 构造一个增删统计节点。
   * @param {"add"|"del"} statKind 统计类型。
   * @param {string} statText 统计文本。
   * @returns {HTMLElement} 统计节点。
   */
  function buildStatNode(statKind, statText) {
    const statNode = document.createElement("span");
    statNode.className = statKind;
    statNode.textContent = statText;
    return statNode;
  }

  /**
   * 构造占位用的折叠箭头，让改动视图的条目与文件树条目左缘对齐。
   * @returns {HTMLElement} 占位节点。
   */
  function buildCaretPlaceholder() {
    const caretNode = document.createElement("span");
    caretNode.className = "caret";
    return caretNode;
  }

  /**
   * 构造文件树的空态节点。
   * @param {string} emptyMessage 空态说明。
   * @returns {HTMLElement} 空态节点。
   */
  function buildTreeEmpty(emptyMessage) {
    const emptyNode = document.createElement("div");
    emptyNode.className = "tree-empty";
    emptyNode.textContent = emptyMessage;
    return emptyNode;
  }

  /**
   * 把扁平的条目列表组装成目录树。
   *
   * 文件视图传 `{path}`，改动视图传改动文件对象；叶子节点把原条目留在 `payload` 里，
   * 于是两种叶子行都能从同一棵树渲染。`treeKey` 标出这棵树是谁的，用来把折叠状态按树分开：
   * 改动视图里同一个目录路径会在每段各出现一次，两段是两棵树。
   * @param {Array<{path: string, ignored?: boolean}>} treeEntries 每条含路径，可标记忽略文件。
   * @param {string} treeKey 这棵树的标识（文件视图或改动视图的某一段）。
   * @returns {{name: string, path: string, treeKey: string, isDirectory: boolean, children: Map, payload: object|null}} 根节点。
   */
  function buildDirectoryTree(treeEntries, treeKey) {
    const rootNode = {
      name: "",
      path: "",
      treeKey,
      isDirectory: true,
      children: new Map(),
      payload: null,
    };
    for (const treeEntry of treeEntries) {
      const pathSegments = treeEntry.path.split("/");
      let currentNode = rootNode;
      for (let segmentIndex = 0; segmentIndex < pathSegments.length; segmentIndex += 1) {
        const pathSegment = pathSegments[segmentIndex];
        if (!currentNode.children.has(pathSegment)) {
          currentNode.children.set(pathSegment, {
            name: pathSegment,
            path: pathSegments.slice(0, segmentIndex + 1).join("/"),
            treeKey,
            isDirectory: segmentIndex < pathSegments.length - 1,
            children: new Map(),
            payload: null,
          });
        }
        currentNode = currentNode.children.get(pathSegment);
      }
      currentNode.payload = treeEntry;
    }
    return rootNode;
  }

  /**
   * 递归追加目录下的可见节点。
   * @param {DocumentFragment} treeFragment 目标片段。
   * @param {{name: string, path: string, isDirectory: boolean, children: Map}} directoryNode 当前目录。
   * @param {number} depth 缩进层级。
   * @param {string} filterText 小写过滤词；非空时只保留命中路径及其祖先。
   */
  function appendDirectoryChildren(treeFragment, directoryNode, depth, filterText) {
    const sortedChildren = [...directoryNode.children.values()].sort(compareTreeNode);
    for (const childNode of sortedChildren) {
      if (!matchesFilter(childNode, filterText)) {
        continue;
      }
      if (childNode.isDirectory) {
        treeFragment.append(buildDirectoryRow(childNode, depth, filterText));
        if (isDirectoryExpanded(childNode, filterText)) {
          appendDirectoryChildren(treeFragment, childNode, depth + 1, filterText);
        }
      } else if (viewState.view === DIFF_VIEW) {
        treeFragment.append(buildChangedFileRow(childNode.payload, depth));
      } else {
        treeFragment.append(buildFileRow(childNode, depth));
      }
    }
  }

  /**
   * 判断节点是否命中过滤条件；目录在本目录自身或任一后代命中时保留。
   * @param {{name: string, path: string, isDirectory: boolean, children: Map, payload: object|null}} treeNode 待判定节点。
   * @param {string} filterText 小写过滤词。
   * @returns {boolean} 是否应当显示。
   */
  function matchesFilter(treeNode, filterText) {
    if (!filterText) {
      return true;
    }
    if (treeNode.path.toLowerCase().includes(filterText)) {
      return true;
    }
    if (!treeNode.isDirectory) {
      // 重命名那一行还要能按**旧路径**搜到：消费掉的那条删除行已经不在树里，只按新路径匹配的话，
      // 用户照旧路径搜索会得到一片空白。
      const renameSource = treeNode.payload ? treeNode.payload.rename_from : null;
      return Boolean(renameSource && renameSource.toLowerCase().includes(filterText));
    }
    return [...treeNode.children.values()].some((childNode) =>
      matchesFilter(childNode, filterText)
    );
  }

  /**
   * 排序：目录在前，同类按名称排序。
   * @param {{name: string, isDirectory: boolean}} leftNode 左节点。
   * @param {{name: string, isDirectory: boolean}} rightNode 右节点。
   * @returns {number} 排序比较值。
   */
  function compareTreeNode(leftNode, rightNode) {
    if (leftNode.isDirectory !== rightNode.isDirectory) {
      return leftNode.isDirectory ? -1 : 1;
    }
    return leftNode.name.localeCompare(rightNode.name);
  }

  /**
   * 构造目录行。
   * @param {{name: string, path: string, children: Map}} directoryNode 目录节点。
   * @param {number} depth 缩进层级。
   * @param {string} filterText 小写过滤词；命中目录强制展开，便于看到命中项。
   * @returns {HTMLElement} 目录行。
   */
  function buildDirectoryRow(directoryNode, depth, filterText) {
    const isCollapsed = !isDirectoryExpanded(directoryNode, filterText);
    const rowButton = document.createElement("button");
    rowButton.type = "button";
    // is-dir 给目录名加一档字重：段标题 → 目录 → 文件三层的中间层看得出来（见 viewer.css）。
    rowButton.className = "node is-dir";
    rowButton.style.paddingLeft = `${8 + depth * 14}px`;
    applyIndentGuides(rowButton, depth);
    rowButton.setAttribute("aria-expanded", String(!isCollapsed));

    const caretNode = document.createElement("span");
    caretNode.className = "caret";
    caretNode.textContent = isCollapsed ? "▸" : "▾";
    rowButton.append(caretNode);

    const nameNode = document.createElement("span");
    nameNode.className = "name";
    nameNode.textContent = `${directoryNode.name}/`;
    rowButton.append(nameNode);

    if (!filterText) {
      const countNode = document.createElement("span");
      countNode.className = "chip";
      countNode.textContent = String(countFileLeaves(directoryNode));
      rowButton.append(countNode);
    }

    rowButton.addEventListener("click", () => {
      // 取反按「不过滤时的状态」算，不看当场那个值：过滤生效时目录一律被强制展开、箭头恒为
      // ▾，这时点击本就没有可见效果，该记下的是「清掉过滤词之后希望它是什么样」。按当场值
      // 取反会把这个被强制出来的 true 当成用户的意愿，反过来记成折叠。
      const isExpandedWithoutFilter = isDirectoryExpanded(directoryNode, "");
      writeDirectoryExpansion(directoryNode.treeKey, directoryNode.path, !isExpandedWithoutFilter);
      renderTree();
    });
    return rowButton;
  }

  /**
   * 统计目录下的文件数。
   * @param {{isDirectory: boolean, children: Map}} treeNode 目录节点。
   * @returns {number} 文件数。
   */
  function countFileLeaves(treeNode) {
    if (!treeNode.isDirectory) {
      return 1;
    }
    let fileCount = 0;
    for (const childNode of treeNode.children.values()) {
      fileCount += countFileLeaves(childNode);
    }
    return fileCount;
  }

  /**
   * 构造文件行。
   * @param {{name: string, path: string, payload: {ignored?: boolean}|null}} fileNode 文件节点。
   * @param {number} depth 缩进层级。
   * @returns {HTMLElement} 文件行。
   */
  function buildFileRow(fileNode, depth) {
    const rowButton = document.createElement("button");
    rowButton.type = "button";
    rowButton.className = "node";
    rowButton.style.paddingLeft = `${8 + depth * 14}px`;
    applyIndentGuides(rowButton, depth);
    rowButton.setAttribute("aria-selected", String(fileNode.path === viewState.selectedPath));
    rowButton.append(buildCaretPlaceholder());

    const nameNode = document.createElement("span");
    nameNode.className = "name";
    nameNode.textContent = fileNode.name;
    rowButton.append(nameNode);

    if (fileNode.payload && fileNode.payload.ignored) {
      const ignoredBadge = document.createElement("span");
      ignoredBadge.className = "ignored-badge";
      ignoredBadge.textContent = "忽略";
      ignoredBadge.title = "被 Git 忽略；可在文件视图编辑，但不进入改动列表或暂存";
      rowButton.append(ignoredBadge);
    }

    rowButton.addEventListener("click", () => {
      void selectPath(fileNode.path);
    });
    return rowButton;
  }

  /**
   * 选中一个条目并按当前视图加载内容。
   *
   * 改动视图下条目的身份是「路径 + 分区」：同一个文件可以同时在已暂存与未暂存两段里，
   * 只给路径会拿到错误的 diff。分区缺省时按分区顺序解析。
   * @param {string} repositoryPath 仓库相对路径。
   * @param {string} sectionName 分区取值；文件视图不用。
   */
  async function selectPath(repositoryPath, sectionName = "") {
    if (!confirmDiscardFileEdits({ restoreContent: false })) {
      return;
    }
    viewState.selectedPath = repositoryPath;
    if (viewState.view === FILES_VIEW) directoryNav.visit(repositoryPath);
    if (viewState.view === FILES_VIEW && !viewState.openedFilePaths.includes(repositoryPath)) {
      viewState.openedFilePaths = [...viewState.openedFilePaths, repositoryPath];
    }
    viewState.selectedSection =
      viewState.view === DIFF_VIEW
        ? sectionName || resolveSectionForPath(repositoryPath)
        : "";
    renderTree();
    renderOpenFileTabs();
    await guardAgainstServiceExit(async () => {
      if (viewState.view === DIFF_VIEW) {
        await loadDiffForPath(repositoryPath, viewState.selectedSection);
      } else {
        await loadFileContent(repositoryPath);
      }
    });
  }

  /**
   * 加载并渲染单个文件正文。默认渲染源码，预览要由用户显式切换。
   * @param {string} repositoryPath 仓库相对路径。
   */
  async function loadFileContent(repositoryPath) {
    resetFilePreview();
    const fileResponse = await requestJson(`/api/file?path=${encodeURIComponent(repositoryPath)}`);
    if (viewState.view !== FILES_VIEW || repositoryPath !== viewState.selectedPath) {
      return;
    }
    setViewerPath(repositoryPath);
    if (fileResponse.status !== 200) {
      renderNotice(buildNotice({ isFailure: true, title: "无法读取", paragraphs: [fileResponse.body.error] }), repositoryPath);
      return;
    }
    // 读到了才算「在文件视图里看过这个文件」：读失败的提示块不该被记下来，否则每次切回
    // 文件视图都会重新弹同一个错误。
    viewState.lastFileViewPath = repositoryPath;
    const fileBody = fileResponse.body;
    if (fileBody.kind === "image") {
      // 图片没有逐行正文，也就没有「源码 / 预览」可切：内容区就是这张图，头部不摆预览控件。
      elements.viewerMeta.textContent = fileBody.size_label;
      elements.statusHint.textContent = "文件视图 · 图片预览";
      renderImagePreview(fileBody);
      return;
    }
    if (fileBody.kind !== "text") {
      elements.viewerMeta.textContent = fileBody.size_label;
      renderNotice(
        buildNotice({
          title: fileBody.kind === "binary" ? "二进制文件" : "文件过大",
          paragraphs: [fileBody.note],
          hint:
            fileBody.kind === "binary"
              ? "二进制文件没有可读正文，查看器不猜测它的内容。"
              : "大文件在浏览器里渲染既慢又难读，可用本地编辑器打开，或点头部的「在系统中打开」。",
        }),
        repositoryPath
      );
      return;
    }
    viewState.loadedFile = fileBody;
    viewState.previewDescriptor = fileBody.preview || null;
    // Markdown 默认进预览：文档先看渲染结果，源码是一次显式切换。其它文本文件默认源码。
    if (viewState.previewDescriptor && ["markdown", "external"].includes(viewState.previewDescriptor.mode)) {
      viewState.renderMode = PREVIEW_MODE;
    }
    renderPreviewControls(viewState.previewDescriptor);
    await renderLoadedFile();
    if (launchEntry && !elements.tabInteractive.hidden) {
      const expected = launchEntry;
      launchEntry = "";
      await activateInteractive(expected);
    }
  }

  /** 只接受当前服务为当前文件签发的地址，切换文件后丢弃旧结果。 */
  async function activateInteractive(expected = "") {
    const file = viewState.loadedFile;
    if (!file || viewState.renderMode === INTERACTIVE_MODE) return;
    const previousMode = viewState.renderMode;
    const response = await fetch("/api/interactive?path=" + encodeURIComponent(file.path), {
      headers: { "X-ZView-Preview": "interactive" },
    });
    const entry = await response.json();
    if (file !== viewState.loadedFile || previousMode !== viewState.renderMode || elements.previewSwitch.hidden) return;
    if (!response.ok || (expected && expected !== entry.url)) {
      elements.statusHint.textContent = entry.error || "交互入口已失效，请点击交互预览重试。";
      return;
    }
    viewState.previewDescriptor.interactiveUrl = entry.url;
    await setRenderMode(INTERACTIVE_MODE);
  }

  /**
   * 加载并渲染单个文件在某个分区下的逐行改动。
   * @param {string} repositoryPath 仓库相对路径。
   * @param {string} sectionName 分区取值。
   */
  async function loadDiffForPath(repositoryPath, sectionName) {
    const fullContext = viewState.fullDiffContext;
    const contextQuery = fullContext ? "&context=full" : "";
    const commitContext = viewState.historicalCommitContext;
    const diffRequest = Symbol();
    viewState.activeDiffRequest = diffRequest;
    elements.fullDiffButton.disabled = true;
    // 请求返回前就切换标题与正文，避免新选中的文件仍显示上一份改动。
    renderNotice(buildNotice({ title: "正在读取改动…", paragraphs: [] }), repositoryPath);
    const isCurrentDiffRequest = () =>
      viewState.activeDiffRequest === diffRequest &&
      viewState.view === DIFF_VIEW &&
      viewState.selectedPath === repositoryPath &&
      viewState.selectedSection === sectionName &&
      viewState.historicalCommitContext === commitContext;

    if (commitContext) {
      let historyDiff = commitContext.selectedDiff;
      if (!fullContext && historyDiff?.path === repositoryPath) {
        commitContext.selectedDiff = null;
      } else {
        const historyDiffResponse = await requestJson(
          `/api/log/diff?hash=${encodeURIComponent(commitContext.hash)}&path=${encodeURIComponent(repositoryPath)}${contextQuery}`
        );
        if (!isCurrentDiffRequest()) {
          return;
        }
        if (historyDiffResponse.status !== 200) {
          elements.viewerMeta.textContent = "";
          renderNotice(
            buildNotice({
              isFailure: true,
              title: "无法读取提交改动",
              paragraphs: [historyDiffResponse.body.error],
            }),
            repositoryPath
          );
          return;
        }
        historyDiff = historyDiffResponse.body;
      }
      commitContext.selectedPath = repositoryPath;
      viewState.selectedPath = repositoryPath;
      viewState.selectedSection = sectionName;
      setViewerPath(repositoryPath);
      renderPreviewControls(null);
      const changedFile = commitContext.files.find((commitFile) => commitFile.path === repositoryPath);
      elements.viewerMeta.textContent = `提交 ${commitContext.shortHash} · ${changedFile?.status || "改动"}`;
      elements.statusHint.textContent = `Git Log · 提交 ${commitContext.shortHash} · 只读`;

      if (historyDiff.binary || historyDiff.empty) {
        const oldPath = historyDiff.old_path;
        renderNotice(
          buildNotice(
            historyDiff.binary
              ? {
                  title: "二进制文件，无逐行改动",
                  paragraphs: ["该文件在此提交中有变化，但 Git 不提供二进制文件的逐行 diff。"],
                }
              : oldPath
                ? {
                    title: "重命名，内容未变",
                    paragraphs: [`该提交将文件从 ${escapeHtmlText(oldPath)} 重命名，正文没有变化。`],
                  }
                : {
                    title: "该文件没有可显示的逐行改动",
                    paragraphs: [`提交 ${commitContext.shortHash} 中没有可显示的文本改动。`],
                  }
          ),
          repositoryPath
        );
        return;
      }
      renderDiffRows(historyDiff);
      return;
    }

    const diffResponse = await requestJson(
      `/api/diff?path=${encodeURIComponent(repositoryPath)}&section=${encodeURIComponent(sectionName)}${contextQuery}`
    );
    if (!isCurrentDiffRequest()) {
      return;
    }
    setViewerPath(repositoryPath);
    if (diffResponse.status !== 200) {
      elements.viewerMeta.textContent = "";
      renderNotice(buildNotice({ isFailure: true, title: "无法读取改动", paragraphs: [diffResponse.body.error] }), repositoryPath);
      return;
    }
    // 与文件视图同一条口径：读到了才算「在改动视图里看过这条」，读失败的应答不记。
    viewState.lastDiffViewSelection = { path: repositoryPath, section: sectionName };
    const diffBody = diffResponse.body;
    // 图片改动放在最前面：它没有逐行内容，但两版画面是可比的，比下面那句「无逐行改动」
    // 有用得多。服务端只在能给出至少一版时才带这个字段。
    if (diffBody.image_comparison) {
      elements.viewerMeta.textContent = diffBody.section_label;
      elements.statusHint.textContent = "只读视图 · 图片改动，旧新两版对比";
      renderImageComparison(diffBody.image_comparison, diffBody.path);
      return;
    }
    // 头部在空态下由 renderNotice 保留路径（「复制 / 在系统中打开」还挂着），所以来源只在
    // 有逐行改动时才写头部，纯重命名与二进制那两支交给提示块正文自己说。
    if (diffBody.empty) {
      renderNotice(
        buildNotice(
          // 纯重命名没有逐行改动可看，但它并不是「与当前内容一致」——路径确实变了，
          // 说成「没有改动」会把人引向错误结论。二进制同理：内容确实变了，只是
          // git 不逐行给。
          diffBody.rename_from
            ? {
                title: "重命名，内容未变",
                paragraphs: [
                  `该文件在「${diffBody.section_label}」里由 <code>${escapeHtmlText(diffBody.rename_from)}</code> 重命名而来，正文没有变化，因此没有逐行改动可看。`,
                ],
              }
            : diffBody.binary
              ? {
                  title: "二进制文件，无逐行改动",
                  paragraphs: [
                    `该文件在「${diffBody.section_label}」里的内容有变化，但 git 判定它是二进制，不提供逐行 diff。`,
                  ],
                  hint: "要对比二进制内容，请在本机用专门工具打开这两个版本，或点头部的「在系统中打开」。",
                }
              : {
                  title: "该文件在此区段下没有改动",
                  paragraphs: [`「${diffBody.section_label}」中没有这个文件的改动。`],
                }
        ),
        repositoryPath
      );
      return;
    }
    elements.viewerMeta.textContent = diffBody.rename_from
      ? `${diffBody.section_label} · 重命名自 ${diffBody.rename_from}`
      : diffBody.section_label;
    renderDiffRows(diffBody);
  }

  /**
   * 渲染带行号的正文；行内容来自服务端已转义的 HTML 片段。
   * @param {string[]} highlightedLines 逐行 HTML。
   */
  function renderCodeLines(highlightedLines) {
    const codeBlock = document.createElement("div");
    codeBlock.className = "code";
    const codeFragment = document.createDocumentFragment();
    highlightedLines.forEach((highlightedLine, lineIndex) => {
      const rowNode = document.createElement("div");
      rowNode.className = "row";
      const lineNumberNode = document.createElement("span");
      lineNumberNode.className = "lineno";
      lineNumberNode.textContent = String(lineIndex + 1);
      const sourceNode = document.createElement("span");
      sourceNode.className = "src";
      // 服务端产出的是 Pygments 转义后的行级 HTML 或转义后的纯文本，不含未转义的源码字符。
      sourceNode.innerHTML = highlightedLine;
      rowNode.append(lineNumberNode, sourceNode);
      codeFragment.append(rowNode);
    });
    codeBlock.append(codeFragment);
    elements.viewerBody.replaceChildren(codeBlock);
  }

  /**
   * 渲染图片改动的旧新两版对比。
   *
   * 每一版一栏，栏内是标签 + 图；两栏在宽屏（横屏）左右并排，竖屏或窗口放不下时改上下
   * ——这一条由 CSS 管（见 `.image-compare`），这里只负责把结构摆出来。只有一版时也照
   * 样渲染，缺的那一版由服务端给的 `note` 说明，而不是在这里猜。
   * @param {{panes: Array<{label: string, url: string, size_label: string}>, note: string}} imageComparison 服务端给出的两版信息。
   * @param {string} repositoryPath 仓库相对路径，用于图片的 alt 文本。
   */
  function renderImageComparison(imageComparison, repositoryPath) {
    const compareNode = document.createElement("div");
    compareNode.className =
      imageComparison.panes.length > 1 ? "preview image-compare" : "preview image-compare single";
    for (const pane of imageComparison.panes) {
      const paneNode = document.createElement("figure");
      paneNode.className = "image-pane";
      const captionNode = document.createElement("figcaption");
      captionNode.textContent = `${pane.label} · ${pane.size_label}`;
      const imageNode = document.createElement("img");
      imageNode.src = pane.url;
      imageNode.alt = `${repositoryPath}（${pane.label}）`;
      paneNode.append(captionNode, imageNode);
      compareNode.append(paneNode);
    }
    if (imageComparison.note) {
      const noteNode = document.createElement("p");
      noteNode.className = "image-compare-note";
      noteNode.textContent = imageComparison.note;
      compareNode.append(noteNode);
    }
    elements.viewerBody.replaceChildren(compareNode);
  }

  /**
   * 渲染图片预览：内容区放一张指向 `/raw/` 的图。
   *
   * 地址由服务端拼好（``fileBody.url``）——URL 编码只在服务端一处负责，这里不自己拼路径。
   * 图片原始字节是浏览器直接向 `/raw/` 取，不经过 ``/api/file``，因此这里不读、也没有
   * 「正文过大不渲染」这回事。
   * @param {{url: string, path: string, size_label: string}} imageFile 图片文件应答。
   */
  function renderImagePreview(imageFile) {
    const containerNode = document.createElement("div");
    containerNode.className = "preview image";
    const imageNode = document.createElement("img");
    imageNode.src = imageFile.url;
    // 路径进 alt：图裂或加载中时能看出这里本该是哪张图。
    imageNode.alt = imageFile.path;
    containerNode.append(imageNode);
    elements.viewerBody.replaceChildren(containerNode);
  }

  /**
   * 打开图片放大层：默认「适应屏幕」，点图片可在它和「原始像素」之间来回切。
   *
   * 内容区里任何图片都能点开——文件视图的图片预览、改动视图的旧新两栏、以及 Markdown 里
   * 引到的图，走的是同一个入口（见 viewerBody 上的点击委托）。它只是把同一份 `/raw/` 字节
   * 放大显示，不改任何状态，也不重新取图。
   * @param {HTMLImageElement} imageNode 被点击的图片。
   */
  function openImageZoom(imageNode) {
    elements.imageZoomImage.src = imageNode.src;
    elements.imageZoomImage.alt = imageNode.alt;
    setImageZoomToActualSize(false);
    elements.imageZoom.hidden = false;
  }

  /**
   * 关闭图片放大层。
   *
   * 顺手把 src 清掉：留着会让关掉的放大层继续持有一份解码后的图片，而这一层的图动辄几 MB，
   * 用户看过的每一张都会攒在内存里。
   */
  function closeImageZoom() {
    elements.imageZoom.hidden = true;
    elements.imageZoomImage.removeAttribute("src");
    elements.imageZoomCaption.textContent = "";
  }

  /**
   * 在「适应屏幕」与「原始像素」之间切换放大层。
   *
   * 适应屏幕是打开时的默认值——先看全貌，知道自己看的是什么；要看细节再切到原始像素，那一档
   * 不缩放、由整层滚动承载，截图里的字才真的看得清。
   * @param {boolean} isActualSize 是否切到原始像素。
   */
  function setImageZoomToActualSize(isActualSize) {
    elements.imageZoom.classList.toggle("is-actual-size", isActualSize);
    // 路径从放大层自己的 alt 读：它就在同一份 DOM 上，再存一个变量只会多一处可能不同步的状态。
    const imageLabel = elements.imageZoomImage.alt;
    elements.imageZoomCaption.textContent = isActualSize
      ? `${imageLabel} · 原始像素（可滚动）· 点图片回到适应屏幕 · 点空白处或按 Esc 关闭`
      : `${imageLabel} · 适应屏幕 · 点图片看原始像素 · 点空白处或按 Esc 关闭`;
  }

  /**
   * 清空当前文件的预览状态，并把界面上的预览控件一起收掉。
   *
   * 换文件、切视图都要走一遍：不清的话上一个文件的预览能力（以及已取回的 HTML）会跟着
   * 新文件一起留着，点出来的预览与内容区的正文不是同一个文件。
   *
   * **状态和控件必须一起清。** 两个预览控件的可见性只由 `renderPreviewControls` 决定，
   * 只把 `previewDescriptor` 置空而不同步界面，上一个 `.md` 留下的「源码 / 预览」开关
   * （以及 HTML 留下的「在新标签页打开」）就会滞留在头部——切到改动视图时最明显，那里
   * 根本没有正文可预览。所以这里自己收尾，而不是指望每个调用方都记得再调一次。
   */
  function resetFilePreview() {
    viewState.loadedFile = null;
    viewState.previewDescriptor = null;
    viewState.renderMode = SOURCE_MODE;
    viewState.markdownHtml = null;
    viewState.markdownRevision = "";
    resetFileEditState();
    renderPreviewControls(null);
  }

  /**
   * 同步预览控件的可见性与选中态。
   *
   * 仅 HTML 支持交互预览，独立打开链接随静态或交互模式切换。
   * @param {{mode: string, url?: string}|null} previewDescriptor 服务端给出的预览能力。
   */
  function renderPreviewControls(previewDescriptor) {
    const previewMode = previewDescriptor ? previewDescriptor.mode : "";
    const isEditing = viewState.isEditingFile || viewState.isLoadingEditableSource;
    elements.previewSwitch.hidden = isEditing || !["markdown", "external"].includes(previewMode);
    elements.tabSource.disabled = viewState.isTogglingMarkdownTask;
    elements.tabPreview.disabled = viewState.isTogglingMarkdownTask;
    const html = previewMode === "external" && /\.html?$/i.test(viewState.loadedFile?.path || "");
    const interactive = viewState.renderMode === INTERACTIVE_MODE;
    elements.tabInteractive.hidden = !html;
    elements.tabInteractive.setAttribute("aria-selected", String(interactive));
    elements.tabPreview.textContent = html ? "静态预览" : "预览";
    elements.openExternal.textContent = interactive ? "独立打开" : html ? "打开静态页" : "在新标签页打开";
    elements.openExternal.hidden = isEditing || previewMode !== "external";
    if (previewMode === "external") {
      elements.openExternal.href = interactive ? previewDescriptor.interactiveUrl : previewDescriptor.url;
    } else {
      elements.openExternal.removeAttribute("href");
    }
    const isPreview = viewState.renderMode === PREVIEW_MODE;
    elements.tabSource.setAttribute("aria-selected", String(!isPreview && !interactive));
    elements.tabPreview.setAttribute("aria-selected", String(isPreview));
  }

  /**
   * 按当前模式渲染已加载的文件正文。
   */
  async function renderLoadedFile() {
    const fileBody = viewState.loadedFile;
    elements.viewerMeta.textContent = `${fileBody.language} · ${fileBody.line_count} 行 · ${fileBody.size_label}`;
    renderFileEditControls();
    const interactive = viewState.renderMode === INTERACTIVE_MODE;
    if (interactive || viewState.renderMode === PREVIEW_MODE) {
      if (viewState.previewDescriptor?.mode === "external") {
        if (fileBody.path.toLowerCase().endsWith(".svg")) {
          renderImagePreview({ ...fileBody, url: viewState.previewDescriptor.url });
          elements.statusHint.textContent = "文件视图 · SVG 预览";
          return;
        }
        const previewNode = document.createElement("iframe");
        previewNode.className = "document-preview";
        previewNode.title = fileBody.path;
        previewNode.setAttribute("sandbox", interactive ? "allow-scripts allow-popups allow-forms" : "");
        previewNode.src = interactive ? viewState.previewDescriptor.interactiveUrl : viewState.previewDescriptor.url;
        elements.viewerBody.replaceChildren(previewNode);
        elements.statusHint.textContent = interactive ? "交互预览 · 脚本在独立来源运行" : "静态预览 · 脚本已禁用，可信 HTML 可切换到交互预览";
        return;
      }
      await renderMarkdownPreview();
      return;
    }
    elements.statusHint.textContent = fileBody.highlighted
      ? "文件视图 · 服务端语法高亮"
      : "文件视图 · 未安装语法高亮依赖，已降级为纯文本";
    if (fileBody.source_unavailable) {
      renderNotice(buildNotice({ title: "Source exceeds 256 KiB", paragraphs: ["Preview is available. Open in your editor to read the source."] }), fileBody.path);
      return;
    }
    renderCodeLines(fileBody.lines);
  }

  const previewLibraries = new Map();

  /** 只加载调用方指定的本地库。失败后移除缓存，让下次预览可以重试。 */
  function loadPreviewLibrary(name) {
    if (!previewLibraries.has(name)) {
      const pending = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.nonce = VIEWER_SCRIPT_NONCE;
        script.src = `/assets/${name}.min.js`;
        script.addEventListener("load", () => {
          if (window[name]) resolve(window[name]);
          else reject(new Error(`${name} 资源没有挂到全局对象上`));
        });
        script.addEventListener("error", () => reject(new Error(`${name} 资源取不到`)));
        document.head.append(script);
      });
      previewLibraries.set(name, pending);
      pending.catch(() => previewLibraries.delete(name));
    }
    return previewLibraries.get(name);
  }

  /** 仅处理解析器标记的公式。单个公式失败时保留原文，不影响后续公式。 */
  async function renderMarkdownMath(previewNode) {
    const formulas = previewNode.querySelectorAll("span.math.inline, div.math.block, div.math.inline");
    if (!formulas.length) return;
    let katex;
    try {
      katex = await loadPreviewLibrary("katex");
    } catch {
      if (previewNode.isConnected) elements.statusHint.textContent = "公式资源加载失败，已保留原文";
      return;
    }
    for (const formula of formulas) {
      const source = formula.textContent.trim();
      try {
        katex.render(source, formula, {
          output: "mathml", displayMode: formula.tagName === "DIV", trust: false, maxSize: 20,
        });
      } catch {
        formula.textContent = source;
        formula.title = "公式解析失败，已保留原文";
      }
    }
  }

  /**
   * 把预览里的 mermaid 块画成 SVG。
   *
   * 服务端把围栏换成 `<pre class="mermaid">` 之后就不管了，图由这里画：mermaid 读的是块里的
   * 文本（服务端已转义，`&gt;` 在浏览器里解回来还是 `>`），画完把内容换成 `<svg>` 并打上
   * `data-processed`——所以同一块重复调用是安全的。来回切「源码 / 预览」会重新插入一份 DOM，
   * 那是新节点，会再画一次。
   *
   * 两种失败都不往上抛：资源取不到时退回代码块并由状态条说明，图本身语法有错时 mermaid 自己
   * 在块里画出错误说明，这里只把状态条补上。
   * @param {HTMLElement} previewNode 刚插进内容区的预览节点。
   */
  async function renderMermaidDiagrams(previewNode) {
    const diagramNodes = Array.from(previewNode.querySelectorAll("pre.mermaid"));
    if (diagramNodes.length === 0) {
      return;
    }
    let mermaidLibrary;
    try {
      mermaidLibrary = await loadPreviewLibrary("mermaid");
    } catch (loadError) {
      elements.statusHint.textContent = `文件视图 · ${loadError.message}，Mermaid 图按源码显示`;
      return;
    }
    mermaidLibrary.initialize({
      startOnLoad: false,
      fontFamily:
        '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
    });
    try {
      await mermaidLibrary.run({ nodes: diagramNodes });
    } catch (renderError) {
      elements.statusHint.textContent = `文件视图 · 有 Mermaid 图没画出来：${renderError.message}`;
    }
  }

  /**
   * 渲染 Markdown 预览。
   *
   * 预览片段向服务端要一次并缓存：来回切换是查看 Markdown 的常规动作，每次都重新请求
   * 既慢又要多跑一遍服务端渲染。取不到时退回源码并说明原因，不把空白预览留在那里。
   */
  async function renderMarkdownPreview() {
    if (viewState.markdownHtml === null) {
      const markdownResponse = await requestJson(
        `/api/markdown?path=${encodeURIComponent(viewState.loadedFile.path)}`
      );
      if (markdownResponse.status !== 200) {
        await setRenderMode(SOURCE_MODE);
        elements.statusHint.textContent = `文件视图 · 无法生成预览：${markdownResponse.body.error}`;
        return;
      }
      viewState.markdownHtml = markdownResponse.body.html;
      viewState.markdownRevision = markdownResponse.body.revision || "";
    }
    const previewNode = document.createElement("div");
    previewNode.className = "preview markdown";
    // 服务端渲染出的 HTML 片段；CSP 禁止预览内容里的脚本执行。
    previewNode.innerHTML = viewState.markdownHtml;
    elements.viewerBody.replaceChildren(previewNode);
    bindMarkdownTaskCheckboxes(previewNode, viewState.loadedFile.path);
    elements.statusHint.textContent = "文件视图 · Markdown 预览（服务端渲染）";
    await Promise.all([renderMarkdownMath(previewNode), renderMermaidDiagrams(previewNode)]);
  }

  /**
   * 只启用服务端确认能映射回 Markdown 源码的任务复选框。
   * @param {HTMLElement} previewNode 当前 Markdown 预览节点。
   * @param {string} filePath 仓库相对路径。
   */
  function bindMarkdownTaskCheckboxes(previewNode, filePath) {
    const taskCheckboxes = Array.from(
      previewNode.querySelectorAll("li.task-list-item input[type='checkbox'][data-zview-task-index]")
    );
    for (const taskCheckbox of taskCheckboxes) {
      taskCheckbox.disabled = viewState.isTogglingMarkdownTask || !viewState.markdownRevision;
      taskCheckbox.title = "点击切换此任务状态";
      const taskLabel = taskCheckbox.closest("li")?.textContent?.trim() || "任务项";
      taskCheckbox.setAttribute("aria-label", `切换任务状态：${taskLabel}`);
      if (taskCheckbox.dataset.zviewTaskBound === "true") {
        continue;
      }
      taskCheckbox.dataset.zviewTaskBound = "true";
      taskCheckbox.addEventListener("change", () => {
        void toggleMarkdownTaskCheckbox(taskCheckbox, filePath, previewNode);
      });
    }
  }

  /**
   * 保存 Markdown 预览中的任务状态，并在成功后重新加载文件内容。
   * @param {HTMLInputElement} taskCheckbox 被点击的复选框。
   * @param {string} filePath 仓库相对路径。
   * @param {HTMLElement} previewNode 发起切换的 Markdown 预览节点。
   */
  async function toggleMarkdownTaskCheckbox(taskCheckbox, filePath, previewNode) {
    if (viewState.isTogglingMarkdownTask || !viewState.markdownRevision) {
      return;
    }
    const checkboxIndex = Number(taskCheckbox.dataset.zviewTaskIndex);
    if (!Number.isInteger(checkboxIndex) || checkboxIndex < 0) {
      taskCheckbox.checked = !taskCheckbox.checked;
      elements.statusHint.textContent = "无法定位这个任务项，请重新打开 Markdown 预览。";
      return;
    }

    const previousCheckedState = !taskCheckbox.checked;
    const desiredCheckedState = taskCheckbox.checked;
    viewState.isTogglingMarkdownTask = true;
    renderPreviewControls(viewState.previewDescriptor);
    bindMarkdownTaskCheckboxes(previewNode, filePath);
    elements.statusHint.textContent = "正在保存任务状态…";
    await guardAgainstServiceExit(async () => {
      const toggleResponse = await requestJson("/api/file/toggle-task", {
        method: "POST",
        body: {
          path: filePath,
          revision: viewState.markdownRevision,
          checkbox_index: checkboxIndex,
          checked: desiredCheckedState,
        },
      });
      if (toggleResponse.status !== 200) {
        taskCheckbox.checked = previousCheckedState;
        elements.statusHint.textContent = `任务状态未保存：${toggleResponse.body.error}`;
        return;
      }
      await loadFileContent(filePath);
      elements.statusHint.textContent = "任务状态已保存";
      await refreshChangedFileCountAfterWrite("任务状态已保存");
    });

    viewState.isTogglingMarkdownTask = false;
    renderFileEditControls();
    renderPreviewControls(viewState.previewDescriptor);
    if (
      viewState.view === FILES_VIEW &&
      viewState.selectedPath === filePath &&
      viewState.renderMode === PREVIEW_MODE
    ) {
      const currentPreviewNode = elements.viewerBody.querySelector(".preview.markdown");
      if (currentPreviewNode) {
        bindMarkdownTaskCheckboxes(currentPreviewNode, filePath);
      }
    }
  }

  /**
   * 切换源码与预览。
   * @param {"source"|"preview"|"interactive"} nextMode 目标模式。
   */
  async function setRenderMode(nextMode) {
    if (
      !viewState.loadedFile ||
      viewState.renderMode === nextMode ||
      viewState.isTogglingMarkdownTask
    ) {
      return;
    }
    viewState.renderMode = nextMode;
    renderPreviewControls(viewState.previewDescriptor);
    await guardAgainstServiceExit(async () => {
      await renderLoadedFile();
    });
  }

  /**
   * 渲染逐行 diff 并更新上下文切换按钮。
   * @param {{rows: Array<object>, truncated: boolean}} diffBody 改动及截断状态。
   */
  function renderDiffRows(diffBody) {
    elements.fullDiffButton.setAttribute("aria-pressed", String(viewState.fullDiffContext));
    elements.fullDiffButton.disabled = false;
    elements.fullDiffButton.hidden = false;
    if (diffBody.truncated) {
      elements.viewerMeta.textContent += " · 仅显示前若干行";
    }
    elements.viewerBody.replaceChildren(buildDiffRowsNode(diffBody.rows));
  }

  /**
   * 创建逐行 diff 节点，供改动视图和提交详情共用。
   * @param {Array<{kind: string, old_no: number|null, new_no: number|null, text: string, inline_html?: string}>} diffRows 逐行改动。
   * @returns {HTMLDivElement} 逐行 diff 容器。
   */
  function buildDiffRowsNode(diffRows) {
    const codeBlock = document.createElement("div");
    codeBlock.className = "code diff";
    const codeFragment = document.createDocumentFragment();
    for (const diffRow of diffRows) {
      const rowNode = document.createElement("div");
      rowNode.className = `row ${diffRow.kind}`;
      if (diffRow.kind === "hunk") {
        rowNode.textContent = diffRow.text;
        codeFragment.append(rowNode);
        continue;
      }
      const lineNumberNode = document.createElement("span");
      lineNumberNode.className = "lineno";
      const oldLineNumberNode = document.createElement("span");
      oldLineNumberNode.textContent = diffRow.old_no === null ? "" : String(diffRow.old_no);
      const lineNumberDividerNode = document.createElement("em");
      const newLineNumberNode = document.createElement("span");
      newLineNumberNode.textContent = diffRow.new_no === null ? "" : String(diffRow.new_no);
      lineNumberNode.append(oldLineNumberNode, lineNumberDividerNode, newLineNumberNode);
      const sourceNode = document.createElement("span");
      sourceNode.className = "src";
      if (diffRow.inline_html) {
        // 服务端先转义仓库文本，再用固定的 span 标记差异。
        sourceNode.innerHTML = diffRow.inline_html;
      } else {
        sourceNode.textContent = diffRow.text;
      }
      rowNode.append(lineNumberNode, sourceNode);
      codeFragment.append(rowNode);
    }
    codeBlock.append(codeFragment);
    return codeBlock;
  }

  /**
   * 切换视图。
   *
   * 两个视图各记一份「上一次看的那一个」，切过去时还原，而不是每次都回到空态：在改动里
   * 看到一半切去翻文件、再切回来，本该还在原来那条改动上。`pathToSelect` 是显式指定，
   * 优先级高于记忆——改动视图头部的「查看文件」就是靠它跳到当前这条改动对应的文件（那
   * 是「看你点的这一条」，不是「回到上次看的那个文件」）。还原是尽力而为：文件可能已经
   * 被删、改动可能已经提交，两种情况都由下游给出明确结果（未找到文件 / 空态）。
   * @param {string} nextView 目标视图。
   * @param {string} pathToSelect 显式要选中的仓库相对路径；空串表示用目标视图的记忆。
   */
  async function switchView(nextView, pathToSelect = "") {
    if (
      viewState.isDisconnected ||
      viewState.view === nextView ||
      (!viewState.gitAvailable && nextView !== FILES_VIEW)
    ) {
      return;
    }
    if (!confirmDiscardFileEdits({ restoreContent: false })) {
      return;
    }
    viewState.navigationVersion += 1;
    if (viewState.view === HISTORY_VIEW) {
      historyViewer?.suspend();
      viewState.historyGraphScrollTop =
        elements.viewerBody.querySelector(".history-graph-list")?.scrollTop || 0;
    }
    if (nextView === HISTORY_VIEW && viewState.historicalCommitContext) {
      // 从历史提交的改动跳去 Git Log，等于结束这次只读浏览：改动视图回到工作区，
      // 否则之后再点「改动」会莫名其妙又打开那条提交。
      leaveHistoricalCommitContext();
    }
    viewState.view = nextView;
    resetFilePreview();
    renderViewTabs();
    if (nextView === DIFF_VIEW) {
      if (viewState.historicalCommitContext) {
        viewState.selectedPath = viewState.historicalCommitContext.selectedPath;
        viewState.selectedSection = HISTORY_COMMIT_SECTION;
        await loadHistoricalCommitFiles();
        return;
      }
      // 分区也要一起还原：同一个文件可以同时出现在已暂存与未暂存两段，只带路径回去会
      // 落到按分区顺序解析出来的另一段。
      viewState.selectedPath = pathToSelect || viewState.lastDiffViewSelection.path;
      viewState.selectedSection = pathToSelect ? "" : viewState.lastDiffViewSelection.section;
      await loadChangedFiles();
      return;
    }
    if (nextView === HISTORY_VIEW) {
      elements.statusHint.textContent = "";
      const historyView = await ensureHistoryViewerLoaded();
      if (!historyView || viewState.view !== HISTORY_VIEW) {
        return;
      }
      if (historyView.hasLoaded()) {
        historyView.render();
        // 历史视图重绘会按当前 DOM 还原滚动位置，而这里 DOM 是新建的；用离开前记下的位置补回。
        const historyGraphList = elements.viewerBody.querySelector(".history-graph-list");
        if (historyGraphList && viewState.historyGraphScrollTop) {
          historyGraphList.scrollTop = viewState.historyGraphScrollTop;
        }
      } else {
        await historyView.load();
      }
      return;
    }
    viewState.selectedPath = pathToSelect || viewState.lastFileViewPath;
    viewState.selectedSection = "";
    elements.statusHint.textContent = "";
    // 先展开祖先目录再渲染树，否则文件落在折叠的目录里时树上看不到选中态。
    expandToSelectedPath();
    renderTree();
    if (viewState.selectedPath) {
      await selectPath(viewState.selectedPath);
    } else {
      renderPlaceholder();
    }
  }

  /**
   * 切换是否在文件树中包含被忽略的文件。
   */
  async function toggleIgnoredFiles() {
    if (
      viewState.isDisconnected ||
      viewState.view !== FILES_VIEW ||
      viewState.isLoadingIgnoredFiles
    ) {
      return;
    }
    if (!confirmDiscardFileEdits()) {
      return;
    }
    viewState.isLoadingIgnoredFiles = true;
    viewState.includeIgnoredFiles = !viewState.includeIgnoredFiles;
    elements.ignoredToggle.disabled = true;
    renderIgnoredFilesToggle();
    await guardAgainstServiceExit(async () => {
      await loadFileTree();
      if (
        !viewState.includeIgnoredFiles &&
        viewState.view === FILES_VIEW &&
        viewState.selectedPath &&
        !viewState.filePaths.includes(viewState.selectedPath)
      ) {
        viewState.selectedPath = "";
        viewState.lastFileViewPath = "";
        resetFilePreview();
        renderPlaceholder();
      }
      if (viewState.view !== FILES_VIEW) {
        return;
      }
      expandToSelectedPath();
      renderTree();
    });
    viewState.isLoadingIgnoredFiles = false;
    elements.ignoredToggle.disabled = false;
  }

  elements.tabFiles.addEventListener("click", () => {
    void switchView(FILES_VIEW);
  });
  elements.treeWidthToggle.addEventListener("click", () => {
    viewState.isTreeWide = !viewState.isTreeWide;
    renderTreeWidth();
  });
  elements.ignoredToggle.addEventListener("click", () => {
    void toggleIgnoredFiles();
  });
  elements.copyPathButton.addEventListener("click", () => {
    void copyCurrentViewerPath();
  });
  elements.editFileButton.addEventListener("click", () => {
    void beginFileEdit();
  });
  elements.saveFileButton.addEventListener("click", () => {
    void saveFileEdit();
  });
  elements.cancelFileEditButton.addEventListener("click", () => {
    cancelFileEdit();
  });
  // 交给系统打开：与「复制路径」一样现取 selectedPath，不在渲染时捕获进闭包——
  // 每点一个条目都会换一份路径，捕获的那份会开错文件。
  elements.openInSystemButton.addEventListener("click", () => {
    void openCurrentPathInSystem();
  });
  elements.tabSource.addEventListener("click", () => {
    void setRenderMode(SOURCE_MODE);
  });
  elements.tabInteractive.addEventListener("click", () => {
    void guardAgainstServiceExit(() => activateInteractive());
  });
  elements.tabPreview.addEventListener("click", () => {
    void setRenderMode(PREVIEW_MODE);
  });
  // 从改动跳到文件：这里现取 selectedPath，而不是在渲染时就把它捕获进闭包——改动视图
  // 里每点一个条目都会换一份路径，捕获的那份会跳错文件。
  elements.fullDiffButton.addEventListener("click", () => {
    viewState.fullDiffContext = !viewState.fullDiffContext;
    void guardAgainstServiceExit(() => loadDiffForPath(viewState.selectedPath, viewState.selectedSection));
  });
  elements.openFileButton.addEventListener("click", () => {
    void switchView(FILES_VIEW, viewState.selectedPath);
  });
  elements.refreshButton.addEventListener("click", () => {
    void refreshWorkspace();
  });
  // 内容区里点图片即放大。用事件委托而不是逐个挂监听：图片是每次渲染才创建的，逐个挂必然
  // 会在某条重渲染路径上漏掉。
  elements.viewerBody.addEventListener("click", (clickEvent) => {
    const clickedImage = clickEvent.target.closest("img");
    if (clickedImage) {
      openImageZoom(clickedImage);
    }
  });
  elements.imageZoom.addEventListener("click", () => {
    closeImageZoom();
  });
  // 点图片本身不关，而是切「适应屏幕 / 原始像素」——放大一层只为了看清楚，切两档比反复开关
  // 顺手。所以这里要拦住冒泡，否则外层那个「点空白处关闭」会立刻把它关掉。
  elements.imageZoomImage.addEventListener("click", (clickEvent) => {
    clickEvent.stopPropagation();
    setImageZoomToActualSize(!elements.imageZoom.classList.contains("is-actual-size"));
  });
  elements.tabDiff.addEventListener("click", () => {
    void switchView(DIFF_VIEW);
  });
  elements.commitDiffExitButton.addEventListener("click", () => {
    if (!leaveHistoricalCommitContext()) {
      return;
    }
    renderViewTabs();
    void loadChangedFiles();
  });
  // 返回 Git Log：提交选择与列表位置都还留在历史视图里，切回去接着看。
  elements.commitHistoryBackButton.addEventListener("click", () => {
    void switchView(HISTORY_VIEW);
  });
  elements.tabHistory.addEventListener("click", () => {
    void switchView(HISTORY_VIEW);
  });
  elements.filterInput.addEventListener("input", () => {
    viewState.filterText = elements.filterInput.value;
    if (viewState.view === HISTORY_VIEW) {
      historyViewer?.render();
    } else {
      renderTree();
    }
  });
  window.document.addEventListener("keydown", (keyboardEvent) => {
    if (viewState.isEditingFile && (keyboardEvent.metaKey || keyboardEvent.ctrlKey)) {
      if (keyboardEvent.key.toLowerCase() === "s") {
        keyboardEvent.preventDefault();
        void saveFileEdit();
        return;
      }
    }
    if (viewState.isEditingFile && keyboardEvent.key === "Escape") {
      keyboardEvent.preventDefault();
      cancelFileEdit();
      return;
    }
    if (keyboardEvent.target instanceof HTMLTextAreaElement) {
      return;
    }
    // 放大层开着时只认 Esc：底下的 f / d / 过滤快捷键不该在看一张大图时把视图换掉。
    if (!elements.imageZoom.hidden) {
      if (keyboardEvent.key === "Escape") {
        closeImageZoom();
      }
      return;
    }
    if (keyboardEvent.target === elements.filterInput) {
      if (keyboardEvent.key === "Escape") {
        elements.filterInput.blur();
      }
      return;
    }
    const keyEventTargetElement =
      keyboardEvent.target instanceof Element ? keyboardEvent.target : null;
    const hasFocusedTextControl = Boolean(
      keyEventTargetElement?.closest("input, textarea, select, [contenteditable='true']")
    );
    const isCloseFileTabShortcut =
      keyboardEvent.code === "KeyW" &&
      keyboardEvent.altKey &&
      !keyboardEvent.ctrlKey &&
      !keyboardEvent.metaKey &&
      !keyboardEvent.shiftKey;
    if (
      isCloseFileTabShortcut &&
      !hasFocusedTextControl &&
      viewState.view === FILES_VIEW &&
      viewState.selectedPath &&
      viewState.openedFilePaths.includes(viewState.selectedPath)
    ) {
      keyboardEvent.preventDefault();
      closeOpenFileTab(viewState.selectedPath);
      return;
    }
    // 改动条目选中后，空格直接执行头部「查看文件」的同一跳转。仅在正文/当前改动行上接管，
    // 输入区域与其它按钮仍保留各自的空格行为；文件树行本身是按钮，原生空格激活已能打开文件。
    if (
      keyboardEvent.key === " " &&
      !keyboardEvent.altKey &&
      !keyboardEvent.ctrlKey &&
      !keyboardEvent.metaKey &&
      !keyboardEvent.shiftKey &&
      viewState.view === DIFF_VIEW &&
      viewState.selectedPath &&
      !elements.openFileButton.hidden
    ) {
      const eventTargetElement =
        keyboardEvent.target instanceof Element ? keyboardEvent.target : null;
      const focusedButton = eventTargetElement?.closest("button");
      const focusedInput = eventTargetElement?.closest(
        "input, textarea, select, [contenteditable='true']"
      );
      const isSelectedChangeRow =
        focusedButton?.matches(".node[aria-selected='true']") ?? false;
      if (!focusedInput && (!focusedButton || isSelectedChangeRow)) {
        keyboardEvent.preventDefault();
        void switchView(FILES_VIEW, viewState.selectedPath);
        return;
      }
    }
    if (keyboardEvent.key === "f") {
      void switchView(FILES_VIEW);
    } else if (keyboardEvent.key === "d") {
      void switchView(DIFF_VIEW);
    } else if (keyboardEvent.key === "g") {
      void switchView(HISTORY_VIEW);
    } else if (keyboardEvent.key === "/") {
      keyboardEvent.preventDefault();
      elements.filterInput.focus();
    }
  });
  window.addEventListener("beforeunload", (unloadEvent) => {
    if (hasUnsavedFileEdits() && !viewState.isOpeningWorktree) {
      unloadEvent.preventDefault();
      unloadEvent.returnValue = "";
    }
  });

  void window.connectZviewProjects({
    requestJson, elements, hasUnsavedFileEdits,
    busy: () => viewState.isSavingFile || viewState.isTogglingMarkdownTask ||
      viewState.isStaging || viewState.isOpeningWorktree || viewState.isLoadingEditableSource,
  });
  void initializeViewer();
})();
