/** Git Log 提交详情、文件导航与逐文件阅读布局。 */
import { createHistoryDiffs } from "./history-diffs.js";

/**
 * 创建提交详情里的状态消息。
 * @param {string} messageText 消息文案。
 * @param {boolean} [isFailure] 是否作为错误显示。
 * @returns {HTMLParagraphElement} 消息节点。
 */
function buildHistoryMessage(messageText, isFailure = false) {
  const messageNode = document.createElement("p");
  messageNode.className = isFailure ? "history-message is-error" : "history-message";
  messageNode.textContent = messageText;
  return messageNode;
}

/**
 * 创建 Git 历史分页操作按钮。
 * @param {string} label 按钮文案。
 * @param {string} action 按钮动作。
 * @returns {HTMLButtonElement} 新建的按钮。
 */
export function buildHistoryActionButton(label, action) {
  const actionButton = document.createElement("button");
  actionButton.type = "button";
  actionButton.className = "head-action history-load-more";
  actionButton.dataset.historyAction = action;
  actionButton.textContent = label;
  return actionButton;
}

/**
 * 创建可在三栏与连续阅读布局之间切换的提交详情面板。
 * @param {object} historyContext 查看器的共享接口与元素。
 * @param {HTMLElement} infoSeparator 可调整桌面两栏宽度的分隔条。
 * @returns {object} 面板节点及其更新、暂停操作。
 */
export function createHistoryDetail(historyContext, infoSeparator) {
  const { elements, openCommitInDiffView } = historyContext;
  const diffs = createHistoryDiffs({ ...historyContext, buildHistoryMessage });
  const element = document.createElement("aside");
  element.className = "history-detail-pane";
  element.setAttribute("aria-label", "提交详情");
  const split = document.createElement("div");
  split.className = "history-detail-split";
  const infoPane = document.createElement("section");
  infoPane.className = "history-info-pane";
  infoPane.setAttribute("aria-label", "提交信息与改动文件");
  const codePane = document.createElement("section");
  codePane.className = "history-code-pane";
  codePane.setAttribute("aria-label", "文件改动");
  split.append(infoPane, infoSeparator, codePane);
  element.append(split);

  const expandedMessages = { stacked: false, columns: true };
  let selectedPath = "";
  let renderedCommit;
  let renderedFilter;
  let renderedMessage;
  let isStacked;
  let pausedPosition;
  let fileIndex;
  let currentPathLabel;
  let scrollFrame = 0;
  const fileButtons = new Map();
  const sections = new Map();
  let orderedSections = [];

  /**
   * 构建提交详情顶部的摘要行：短哈希、提交标题、作者/日期/父提交与「提交信息」开关。
   * @param {object} selectedCommit 选中的提交。
   * @returns {HTMLElement} 摘要行。
   */
  function buildCommitDetailSummary(selectedCommit) {
    const detailSummary = document.createElement("header");
    detailSummary.className = "history-detail-summary";
    const titleRow = document.createElement("div");
    titleRow.className = "history-detail-title-row";
    const commitTitle = document.createElement("h2");
    commitTitle.textContent = `提交 ${selectedCommit.short_hash}`;
    const commitSubject = document.createElement("p");
    commitSubject.className = "history-detail-subject";
    commitSubject.textContent = selectedCommit.message.split("\n")[0] || "（无提交说明）";
    commitSubject.title = commitSubject.textContent;
    const toggleButton = document.createElement("button");
    toggleButton.type = "button";
    toggleButton.className = "history-detail-toggle";
    titleRow.append(commitTitle, commitSubject, toggleButton);

    const metaRow = document.createElement("div");
    metaRow.className = "history-detail-meta-row";
    const metaText = document.createElement("p");
    metaText.className = "history-detail-meta";
    const parentText = selectedCommit.parents.length
      ? `首个父提交 ${selectedCommit.parents[0].slice(0, 12)}`
      : "空树（根提交）";
    metaText.textContent = `${selectedCommit.author_name} <${selectedCommit.author_email}> · ${selectedCommit.authored_at} · ${parentText}`;
    metaText.title = metaText.textContent;
    const showCommitChangesButton = buildHistoryActionButton(
      "在改动视图查看全部改动",
      "show-in-diff-view"
    );
    showCommitChangesButton.classList.add("history-diff-view-button");
    showCommitChangesButton.addEventListener("click", () => {
      openCommitInDiffView({
        commit: selectedCommit,
        selectedPath,
        selectedDiff: diffs.getCached(selectedPath),
      });
    });
    metaRow.append(metaText, showCommitChangesButton);
    detailSummary.append(titleRow, metaRow);
    return detailSummary;
  }

  /**
   * 取出提交说明里「标题之后」的正文；只有一行标题时返回空串。
   * @param {object} selectedCommit 选中的提交。
   * @returns {string} 正文文本。
   */
  function readCommitMessageBody(selectedCommit) {
    return selectedCommit.message.split("\n").slice(1).join("\n").trim();
  }

  /**
   * 同步「提交信息」开关的文案与 aria 状态。
   * @param {HTMLButtonElement} toggleButton 开关按钮。
   * @param {boolean} isExpanded 是否已展开。
   */
  function syncDetailToggle(toggleButton, isExpanded) {
    toggleButton.setAttribute("aria-expanded", String(isExpanded));
    toggleButton.textContent = isExpanded ? "收起提交信息" : "提交信息";
  }

  /**
   * 构建可展开的提交说明正文区。
   * @param {string} commitMessageBody 标题之外的提交说明正文。
   * @returns {HTMLElement} 提交信息区。
   */
  function buildCommitMessagePane(commitMessageBody) {
    const messagePane = document.createElement("div");
    messagePane.className = "history-detail-info";
    messagePane.setAttribute("aria-label", "提交信息");
    const fullMessage = document.createElement("pre");
    fullMessage.className = "history-commit-message";
    fullMessage.textContent = commitMessageBody;
    messagePane.append(fullMessage);
    return messagePane;
  }

  /** 目录条目与文件标题共享状态和新旧路径的显示。 */
  function appendFileLabel(parent, changedFile) {
    const statusBadge = document.createElement("span");
    statusBadge.className = `history-file-status is-${changedFile.status[0].toLowerCase()}`;
    statusBadge.textContent = changedFile.status;
    const pathLabel = document.createElement("span");
    pathLabel.className = "history-file-path mono";
    pathLabel.textContent = changedFile.old_path
      ? `${changedFile.old_path} → ${changedFile.path}`
      : changedFile.path;
    parent.title = pathLabel.textContent;
    parent.append(statusBadge, pathLabel);
  }

  /** 同步目录的当前位置，滚动时只更新前后两个条目。 */
  function selectPath(path) {
    fileButtons.get(selectedPath)?.setAttribute("aria-pressed", "false");
    selectedPath = path;
    fileButtons.get(path)?.setAttribute("aria-pressed", "true");
    if (currentPathLabel) {
      currentPathLabel.textContent = path.split("/").pop();
      currentPathLabel.title = path;
    }
  }

  /** 宽屏文件栏使用与连续阅读相同的 diff 渲染器。 */
  function showSingleFile(changedFile) {
    const heading = document.createElement("h3");
    heading.className = "history-change-heading";
    appendFileLabel(heading, changedFile);
    const content = document.createElement("div");
    content.className = "history-diff-content";
    codePane.replaceChildren(heading, content);
    codePane.scrollTop = 0;
    void diffs.showFile(content, changedFile);
  }

  /** 收起目录并把阅读位置与键盘焦点交给目标文件。 */
  function jumpToFile(changedFile, focusHeading = true) {
    const section = sections.get(changedFile.path);
    if (!section) {
      return;
    }
    fileIndex.open = false;
    codePane.classList.add("has-file-jump");
    selectPath(changedFile.path);
    section.scrollIntoView({ block: "start" });
    if (focusHeading) {
      section.querySelector("h3").focus({ preventScroll: true });
    }
    void diffs.showFile(section.querySelector(".history-diff-content"), changedFile);
  }

  /** 创建文件清单；窄屏使用原生折叠控件，宽屏列表常驻。 */
  function buildFileIndex(matchingFiles) {
    const index = document.createElement(isStacked ? "details" : "div");
    index.className = isStacked ? "history-files-strip history-file-index" : "history-files-strip";
    const label = document.createElement(isStacked ? "summary" : "span");
    label.className = "history-files-label";
    const total = renderedCommit.files.length;
    label.textContent = renderedFilter
      ? `改动文件（${matchingFiles.length}/${total}）`
      : `改动文件（${total}）`;
    if (isStacked) {
      currentPathLabel = document.createElement("span");
      currentPathLabel.className = "history-index-current";
      label.append(currentPathLabel);
      index.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && index.open) {
          event.preventDefault();
          index.open = false;
          label.focus({ preventScroll: true });
        }
      });
    }
    const list = document.createElement("div");
    list.className = "history-changed-files";
    for (const changedFile of matchingFiles) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "history-changed-file";
      button.dataset.historyFilePath = changedFile.path;
      button.setAttribute("aria-pressed", String(selectedPath === changedFile.path));
      appendFileLabel(button, changedFile);
      button.addEventListener("click", () => {
        if (isStacked) {
          jumpToFile(changedFile);
        } else {
          selectPath(changedFile.path);
          showSingleFile(changedFile);
        }
      });
      fileButtons.set(changedFile.path, button);
      list.append(button);
    }
    index.append(label, list);
    return index;
  }

  // 标题以下第一段仍可见的文件就是当前阅读位置。按 DOM 顺序二分查找，避免每帧遍历长清单。
  element.addEventListener("scroll", () => {
    if (!isStacked || !orderedSections.length || scrollFrame) {
      return;
    }
    scrollFrame = requestAnimationFrame(() => {
      scrollFrame = 0;
      if (!element.isConnected || !orderedSections.length) {
        return;
      }
      const top = element.getBoundingClientRect().top + fileIndex.offsetHeight + 2;
      let first = 0;
      let last = orderedSections.length - 1;
      while (first < last) {
        const middle = Math.floor((first + last) / 2);
        if (orderedSections[middle].getBoundingClientRect().bottom <= top) {
          first = middle + 1;
        } else {
          last = middle;
        }
      }
      const visiblePath = orderedSections[first].dataset.diffPath;
      if (visiblePath !== selectedPath) {
        selectPath(visiblePath);
      }
    });
  }, { passive: true });

  /**
   * 按提交、文件过滤条件和布局更新；仅提交图数据变化时保留当前详情 DOM 与阅读位置。
   * @param {{commit: object|null, message: string, isFailure: boolean, stacked: boolean}} options 当前视图状态。
   */
  function update({ commit, message, isFailure, stacked }) {
    const filter = elements.filterInput.value.trim().toLowerCase();
    if (renderedCommit === commit && renderedFilter === filter &&
        renderedMessage === message && isStacked === stacked) {
      if (pausedPosition) {
        element.scrollTop = pausedPosition.detail;
        infoPane.scrollTop = pausedPosition.info;
        codePane.scrollTop = pausedPosition.code;
        pausedPosition = null;
        if (isStacked) {
          diffs.observeSections(element, sections);
        } else {
          const content = codePane.querySelector(".history-diff-content");
          if (content) {
            void diffs.showFile(content, { path: selectedPath });
          }
        }
      }
      return;
    }
    const becameStacked = stacked && isStacked === false && renderedCommit === commit;
    if (renderedCommit !== commit) {
      diffs.reset(commit?.hash || "");
      selectedPath = commit?.files[0]?.path || "";
    }
    diffs.disconnect();
    cancelAnimationFrame(scrollFrame);
    scrollFrame = 0;
    pausedPosition = null;
    renderedCommit = commit;
    renderedMessage = message;
    renderedFilter = filter;
    isStacked = stacked;
    fileButtons.clear();
    sections.clear();
    orderedSections = [];
    currentPathLabel = null;
    fileIndex = null;
    infoPane.replaceChildren();
    codePane.replaceChildren();
    codePane.classList.remove("has-file-jump");
    split.replaceChildren(infoPane, infoSeparator, codePane);
    element.scrollTop = 0;
    infoPane.scrollTop = 0;
    codePane.scrollTop = 0;

    if (!commit) {
      infoPane.append(buildHistoryMessage(message, isFailure));
      return;
    }
    const summary = buildCommitDetailSummary(commit);
    infoPane.append(summary);
    const messageBody = readCommitMessageBody(commit);
    const toggle = summary.querySelector(".history-detail-toggle");
    if (messageBody) {
      const messagePane = buildCommitMessagePane(messageBody);
      const mode = isStacked ? "stacked" : "columns";
      messagePane.hidden = !expandedMessages[mode];
      syncDetailToggle(toggle, expandedMessages[mode]);
      toggle.addEventListener("click", () => {
        expandedMessages[mode] = !expandedMessages[mode];
        messagePane.hidden = !expandedMessages[mode];
        syncDetailToggle(toggle, expandedMessages[mode]);
      });
      infoPane.append(messagePane);
    } else {
      toggle.hidden = true;
    }
    if (!commit.files.length) {
      codePane.append(buildHistoryMessage("该提交相对首个父提交没有文件差异。"));
      return;
    }

    const matchingFiles = commit.files.filter((changedFile) =>
      [changedFile.path, changedFile.old_path].some((path) => path?.toLowerCase().includes(filter))
    );
    fileIndex = buildFileIndex(matchingFiles);
    if (isStacked) {
      split.insertBefore(fileIndex, codePane);
    } else {
      infoPane.append(fileIndex);
    }
    if (!matchingFiles.length) {
      codePane.append(buildHistoryMessage("没有匹配的改动文件。"));
      return;
    }
    const selectedFile = matchingFiles.find((changedFile) => changedFile.path === selectedPath);
    if (!isStacked) {
      if (selectedFile) {
        showSingleFile(selectedFile);
      } else {
        codePane.append(buildHistoryMessage("从筛选结果中选择一个文件查看改动。"));
      }
      return;
    }

    for (const changedFile of matchingFiles) {
      const section = document.createElement("section");
      section.className = "history-diff-section";
      section.dataset.diffPath = changedFile.path;
      const heading = document.createElement("h3");
      heading.className = "history-change-heading";
      heading.tabIndex = -1;
      appendFileLabel(heading, changedFile);
      const content = document.createElement("div");
      content.className = "history-diff-content";
      content.append(buildHistoryMessage("正在读取文件改动…"));
      section.append(heading, content);
      sections.set(changedFile.path, section);
      codePane.append(section);
    }
    orderedSections = Array.from(sections.values());
    diffs.observeSections(element, sections);
    if (becameStacked && selectedFile && selectedFile !== matchingFiles[0]) {
      jumpToFile(selectedFile, false);
    } else {
      selectPath(matchingFiles[0].path);
    }
  }

  /** 离开 Git Log 时保留阅读位置，停止预读。 */
  function suspend() {
    pausedPosition = { detail: element.scrollTop, info: infoPane.scrollTop, code: codePane.scrollTop };
    diffs.disconnect();
  }

  return { element, split, update, suspend };
}
