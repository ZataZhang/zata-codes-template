/** 同时读取少量文件，让大提交的滚动和目录跳转都能及时响应。 */
const MAX_CONCURRENT_READS = 2;
const PREFETCH_MARGIN_PX = 220;

/**
 * 为 Git Log 的单文件详情与连续阅读视图共用加载、格式化及缓存。
 * @param {object} context 查看器的只读请求、服务退出处理与 diff 渲染函数。
 * @returns {object} 当前提交的文件读取与滚动监听操作。
 */
export function createHistoryDiffs({
  requestJson, guardAgainstServiceExit, buildDiffRowsNode, buildHistoryMessage,
}) {
  let commit = { hash: "", files: new Map(), requests: new Map() };
  const activeReads = new Set();
  let bindings = new WeakMap();
  let observer = null;
  let scrollRoot = null;
  let renderFrame = 0;
  const nearbySections = new Set();

  /** 停止旧列表的预读，进行中的请求仍可用于同一提交的新布局。 */
  function disconnect() {
    observer?.disconnect();
    observer = null;
    scrollRoot?.removeEventListener("scroll", scheduleVisibleFiles);
    scrollRoot = null;
    nearbySections.clear();
    cancelAnimationFrame(renderFrame);
    renderFrame = 0;
    bindings = new WeakMap();
  }

  /** 切换提交时隔离请求和缓存，包括切回相同哈希时仍在返回的旧请求。 */
  function reset(commitHash) {
    disconnect();
    commit = { hash: commitHash, files: new Map(), requests: new Map() };
  }

  /** 将同一帧内的可见区域变化与读取完成事件合并处理。 */
  function scheduleVisibleFiles() {
    if (scrollRoot && !renderFrame) {
      renderFrame = requestAnimationFrame(loadVisibleFiles);
    }
  }

  /** 优先读取屏内文件；新 diff 撑开占位后，按最新几何位置决定下一次预读。 */
  function loadVisibleFiles() {
    renderFrame = 0;
    if (!scrollRoot?.isConnected || activeReads.size >= MAX_CONCURRENT_READS) return;
    const viewport = scrollRoot.getBoundingClientRect();
    const candidates = [];
    for (const section of nearbySections) {
      const content = section.querySelector(".history-diff-content");
      if (bindings.has(content)) continue;
      const bounds = section.getBoundingClientRect();
      const distance = Math.max(0, viewport.top - bounds.bottom, bounds.top - viewport.bottom);
      if (distance <= PREFETCH_MARGIN_PX) candidates.push({ section, content, distance });
    }
    candidates.sort((left, right) => left.distance - right.distance);
    for (const { section, content } of candidates) {
      if (activeReads.size >= MAX_CONCURRENT_READS) break;
      void showFile(content, { path: section.dataset.diffPath });
    }
  }

  /** 更新位于可见区上方的占位时，以其后一个文件为锚补偿浏览器尚未处理的位移。 */
  function replaceContent(container, ...children) {
    const section = container.parentElement;
    const indexHeight = scrollRoot?.querySelector(".history-file-index")?.offsetHeight || 0;
    const isAboveViewport = scrollRoot?.contains(container) &&
      container.getBoundingClientRect().bottom <= scrollRoot.getBoundingClientRect().top + indexHeight;
    const anchor = isAboveViewport ? section?.nextElementSibling : null;
    const previousTop = anchor?.getBoundingClientRect().top;
    container.replaceChildren(...children);
    if (anchor) scrollRoot.scrollTop += anchor.getBoundingClientRect().top - previousTop;
  }

  /** 缓存服务端结果，复用仍存活的行节点，允许浏览器回收已关闭布局。 */
  function renderDiff(container, file) {
    const { payload } = file;
    if (payload.binary || payload.empty) {
      const message = payload.binary ? "二进制文件不提供逐行 diff。" : "该文件没有可显示的逐行改动。";
      replaceContent(container, buildHistoryMessage(message));
      return;
    }
    const existingRows = file.rowsRef?.deref();
    if (existingRows?.parentNode === container) return;
    const rows = existingRows || buildDiffRowsNode(payload.rows);
    file.rowsRef = new WeakRef(rows);
    const warnings = payload.truncated ? [buildHistoryMessage("改动较大，已截断到 4,000 行。")] : [];
    replaceContent(container, ...warnings, rows);
  }

  /** 每个提交内合并同一路径的请求；完成后释放跨提交共享的并发名额。 */
  function requestFile(sourceCommit, path) {
    if (sourceCommit.requests.has(path)) return sourceCommit.requests.get(path);
    let result;
    const request = guardAgainstServiceExit(async () => {
      const query = new URLSearchParams({ hash: sourceCommit.hash, path });
      const response = await requestJson(`/api/log/diff?${query}`);
      if (response.status === 200) {
        const file = { payload: response.body };
        sourceCommit.files.set(path, file);
        result = { file };
      } else {
        result = { error: response.body.error || "文件改动读取失败。" };
      }
    }).then(() => result).finally(() => {
      sourceCommit.requests.delete(path);
      activeReads.delete(request);
      scheduleVisibleFiles();
    });
    activeReads.add(request);
    sourceCommit.requests.set(path, request);
    return request;
  }

  /** 等待可用名额或同一路径的请求，返回时只修改原来绑定的容器。 */
  async function fillFile(container, binding) {
    const { path } = binding;
    const sourceCommit = commit;
    if (!sourceCommit.files.has(path)) {
      replaceContent(container, buildHistoryMessage("正在读取文件改动…"));
      while (!sourceCommit.requests.has(path) && activeReads.size >= MAX_CONCURRENT_READS) {
        await Promise.race(activeReads);
        if (!container.isConnected || bindings.get(container) !== binding) return;
      }
    }
    // 等待名额期间，同一路径也可能已经由另一布局的请求填入缓存。
    const cachedFile = sourceCommit.files.get(path);
    if (cachedFile) {
      renderDiff(container, cachedFile);
      return;
    }
    const result = await requestFile(sourceCommit, path);
    if (!container.isConnected || bindings.get(container) !== binding || !result) return;
    if (result.file) {
      renderDiff(container, result.file);
      return;
    }
    const retryButton = document.createElement("button");
    retryButton.type = "button";
    retryButton.className = "head-action";
    retryButton.textContent = "重试";
    retryButton.addEventListener("click", () => {
      bindings.delete(container);
      void showFile(container, { path });
    });
    replaceContent(container, buildHistoryMessage(result.error, true), retryButton);
  }

  /**
   * 展示一个文件，重复调用时复用同一份请求和已挂载的内容。
   * @param {HTMLElement} container 文件正文容器。
   * @param {{path: string}} changedFile 所选提交中的改动文件。
   * @returns {Promise<void>} 正文加载或已由其他视图接管时完成。
   */
  function showFile(container, changedFile) {
    const path = changedFile.path;
    const previous = bindings.get(container);
    if (previous?.path === path) return previous.ready;
    const binding = { path };
    bindings.set(container, binding);
    binding.ready = fillFile(container, binding);
    return binding.ready;
  }

  /**
   * 恢复已读取文件的实际高度，其余文件接近滚动区时再读取。
   * @param {HTMLElement} root 详情的纵向滚动容器。
   * @param {Map<string, HTMLElement>} sections 按文件清单排序的独立区段。
   */
  function observeSections(root, sections) {
    disconnect();
    scrollRoot = root;
    observer = new IntersectionObserver((changes, source) => {
      if (source !== observer) return;
      for (const change of changes) {
        if (change.isIntersecting) nearbySections.add(change.target);
        else nearbySections.delete(change.target);
      }
      scheduleVisibleFiles();
    }, { root, rootMargin: `${PREFETCH_MARGIN_PX}px 0px` });
    for (const [path, section] of sections) {
      if (commit.files.has(path)) {
        void showFile(section.querySelector(".history-diff-content"), { path });
      } else {
        observer.observe(section);
      }
    }
    root.addEventListener("scroll", scheduleVisibleFiles, { passive: true });
  }

  return {
    reset, showFile, observeSections, disconnect,
    getCached: (path) => commit.files.get(path)?.payload || null,
  };
}
