/**
 * 文件历史留在当前页面的历史项里。跨目录由浏览器切换不同端口的本机实例，
 * 不把其他实例的文件路径交给当前服务器读取。
 * @param {object} options 查看器状态、网络请求和选中文件的操作。
 * @returns {object} 加载路径、切换可见性及记录文件选择的方法。
 */
window.createDirectoryNavigation = function createDirectoryNavigation(options) {
  "use strict";
  const { requestJson, viewState, elements, selectPath, busy } = options;
  const bar = document.getElementById("directory-nav");
  const [back, forward, up, home] = bar.querySelectorAll("button");
  const trail = document.getElementById("directory-trail");
  const entry = history.state?.directoryNav || {
    files: [], index: -1, previous: location.hash === "#zview-directory" && history.length > 1,
    next: false,
  };
  let depth = 0;
  let moving = false;
  let restoring = false;

  function update() {
    back.disabled = moving || (!entry.previous && entry.index <= 0);
    forward.disabled = moving || (!entry.next && entry.index >= entry.files.length - 1);
    up.disabled = moving || !depth;
    home.disabled = up.disabled || !viewState.gitAvailable;
    bar.setAttribute("aria-busy", String(moving));
  }

  function save(url = location.href) {
    history.replaceState({ ...history.state, directoryNav: entry }, "", url);
    update();
  }

  function visit(path) {
    if (restoring || !path || entry.files[entry.index] === path) return;
    entry.files.splice(entry.index + 1, Infinity, path);
    if (entry.files.length > 100) entry.files.shift();
    entry.index = entry.files.length - 1;
    entry.next = false;
    save();
  }

  function step(offset) {
    if (moving || busy()) return;
    const target = entry.index + offset;
    const file = entry.files[target];
    if (!file) {
      history.go(offset);
      return;
    }
    // selectPath 在首个 await 前执行草稿确认，取消时保持原历史位置。
    restoring = true;
    try {
      void selectPath(file);
      if (viewState.selectedPath === file) {
        entry.index = target;
        save();
      }
    } finally {
      restoring = false;
    }
  }

  function fileUrl(base, prefix) {
    const url = new URL(base);
    url.searchParams.set("view", "files");
    url.searchParams.delete("path");
    for (const path of new Set([viewState.selectedPath, ...viewState.openedFilePaths])) {
      if (path) url.searchParams.append("path", prefix + path);
    }
    return url;
  }

  async function ascend(levels) {
    if (moving || busy() || !levels) return;
    moving = true;
    update();
    elements.statusHint.textContent = "正在打开目录…";
    try {
      const response = await requestJson("/api/open", {
        method: "POST", body: { ancestor_levels: levels },
      });
      if (response.status !== 200) throw new Error(response.body.error);
      const destination = fileUrl(response.body.url, response.body.prefix + "/");
      if (destination.protocol !== "http:" || destination.hostname !== "127.0.0.1") {
        throw new Error("目标查看器地址无效。");
      }
      if (busy() || bar.hidden || !options.confirmDiscardFileEdits()) {
        elements.statusHint.textContent = "";
        return;
      }
      destination.hash = "zview-directory";
      entry.files.splice(entry.index + 1);
      entry.next = true;
      save(fileUrl(location.href, ""));
      location.assign(destination.href);
    } catch (error) {
      elements.statusHint.textContent = "打开目录失败：" + error.message;
    } finally {
      moving = false;
      update();
    }
  }

  function load(names = []) {
    depth = Math.max(0, names.length - 1);
    trail.replaceChildren();
    names.forEach((name, index) => {
      if (index) {
        const separator = document.createElement("span");
        separator.textContent = "›";
        separator.ariaHidden = "true";
        trail.append(separator);
      }
      const crumb = document.createElement("button");
      crumb.type = "button";
      crumb.textContent = name;
      crumb.title = name;
      const levels = depth - index;
      if (levels) crumb.onclick = () => ascend(levels);
      else {
        crumb.setAttribute("aria-current", "location");
        crumb.disabled = true;
      }
      trail.append(crumb);
    });
    const current = new URL(location.href);
    if (current.hash === "#zview-directory") current.hash = "";
    save(current);
  }

  back.onclick = () => step(-1);
  forward.onclick = () => step(1);
  up.onclick = () => ascend(1);
  home.onclick = () => ascend(depth);
  window.addEventListener("pageshow", () => {
    moving = false;
    update();
    if (elements.statusHint.textContent === "正在打开目录…") elements.statusHint.textContent = "";
  });
  return {
    load, visit,
    show(visible) {
      bar.hidden = !visible;
      if (visible) trail.scrollLeft = trail.scrollWidth;
    },
  };
};
