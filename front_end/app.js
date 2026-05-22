const API_ROOT = window.location.protocol === "file:" ? "http://127.0.0.1:8000" : "";
const CONVERSATION_KEY = "battery-soh-conversations-zh-v2";
const ACTIVE_KEY = "battery-soh-active-conversation-zh-v2";

const elements = {
  sidebar: document.querySelector("#sidebar"),
  sessionList: document.querySelector("#sessionList"),
  sessionCount: document.querySelector("#sessionCount"),
  newChatButton: document.querySelector("#newChatButton"),
  openSidebar: document.querySelector("#openSidebar"),
  closeSidebar: document.querySelector("#closeSidebar"),
  conversationTitle: document.querySelector("#conversationTitle"),
  connectionState: document.querySelector("#connectionState"),
  stream: document.querySelector("#messageStream"),
  composer: document.querySelector("#composer"),
  prompt: document.querySelector("#promptInput"),
  sendButton: document.querySelector("#sendButton"),
  csvInput: document.querySelector("#csvInput"),
};

const state = {
  activeId: localStorage.getItem(ACTIVE_KEY),
  conversations: loadConversations(),
  busy: false,
};

function localId(prefix) {
  const randomPart = window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`;
  return `${prefix}_${randomPart}`;
}

function loadConversations() {
  try {
    const stored = JSON.parse(localStorage.getItem(CONVERSATION_KEY) || "[]");
    return Array.isArray(stored) ? stored : [];
  } catch (error) {
    return [];
  }
}

function apiUrl(path) {
  return `${API_ROOT}${path}`;
}

function mediaUrl(path) {
  if (!path || /^https?:\/\//.test(path) || path.startsWith("data:")) {
    return path;
  }
  return apiUrl(path);
}

async function apiRequest(path, options = {}) {
  const response = await fetch(apiUrl(path), options);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || `请求失败，状态码 ${response.status}。`);
  }
  return payload;
}

function getConversation(id = state.activeId) {
  return state.conversations.find((conversation) => conversation.id === id);
}

function saveState() {
  localStorage.setItem(CONVERSATION_KEY, JSON.stringify(state.conversations));
  if (state.activeId) {
    localStorage.setItem(ACTIVE_KEY, state.activeId);
  } else {
    localStorage.removeItem(ACTIVE_KEY);
  }
}

function summaryToConversation(summary, messages = []) {
  return {
    id: summary.id,
    title: summary.title || "新建电池对话",
    created_at: summary.created_at || new Date().toISOString(),
    updated_at: summary.updated_at || new Date().toISOString(),
    messages,
  };
}

function upsertConversation(summary) {
  const existing = getConversation(summary.id);
  if (existing) {
    existing.title = summary.title || existing.title;
    existing.updated_at = summary.updated_at || existing.updated_at;
    existing.created_at = summary.created_at || existing.created_at;
    return existing;
  }

  const conversation = summaryToConversation(summary);
  state.conversations.unshift(conversation);
  return conversation;
}

function sortConversations() {
  state.conversations.sort((left, right) => {
    return new Date(right.updated_at || 0) - new Date(left.updated_at || 0);
  });
}

function stamp(conversation) {
  conversation.updated_at = new Date().toISOString();
}

function formatTime(timestamp) {
  if (!timestamp) {
    return "";
  }

  return new Intl.DateTimeFormat("zh-CN", {
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(timestamp));
}

function formatSessionTime(timestamp) {
  if (!timestamp) {
    return "本地会话";
  }

  return new Intl.DateTimeFormat("zh-CN", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(timestamp));
}

function textElement(tagName, className, value) {
  const element = document.createElement(tagName);
  if (className) {
    element.className = className;
  }
  element.textContent = value;
  return element;
}

function iconElement(pathValue) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(namespace, "path");
  path.setAttribute("d", pathValue);
  svg.append(path);
  return svg;
}

function renderSessions() {
  sortConversations();
  elements.sessionList.replaceChildren();
  elements.sessionCount.textContent = state.conversations.length;

  state.conversations.forEach((conversation) => {
    const row = document.createElement("div");
    row.className = "session-row";
    const button = document.createElement("button");
    button.className = `session-button${conversation.id === state.activeId ? " active" : ""}`;
    button.type = "button";
    button.append(
      textElement("span", "session-title", conversation.title || "新建电池对话"),
      textElement("span", "session-meta", formatSessionTime(conversation.updated_at)),
    );
    button.addEventListener("click", () => selectConversation(conversation.id));

    const deleteButton = document.createElement("button");
    deleteButton.className = "session-delete";
    deleteButton.type = "button";
    deleteButton.title = "删除会话";
    deleteButton.setAttribute("aria-label", `删除会话 ${conversation.title || ""}`);
    deleteButton.append(
      iconElement("M3 6h18M8 6V4h8v2m-9 0 1 15h8l1-15M10 10v7M14 10v7"),
    );
    deleteButton.addEventListener("click", () => deleteConversation(conversation));
    row.append(button, deleteButton);
    elements.sessionList.append(row);
  });
}

function renderEmptyState() {
  const empty = document.createElement("div");
  empty.className = "empty-state";
  empty.append(
    textElement("h2", "", "电池分析助手"),
    textElement(
      "p",
      "",
      "可以询问电池 SOH、生成预测曲线，或查看文献引用。",
    ),
  );
  elements.stream.replaceChildren(empty);
}

function normalizedImages(message) {
  const values = [];
  if (message.image_url) {
    values.push({ url: message.image_url, caption: message.image_caption });
  }
  if (Array.isArray(message.images)) {
    values.push(...message.images);
  } else if (message.images) {
    values.push(message.images);
  }

  const seen = new Set();
  return values
    .map((image) => {
      if (typeof image === "string") {
        return { url: image };
      }
      return {
        url: image?.url || image?.src || image?.image_url,
        caption: image?.caption || image?.alt,
      };
    })
    .filter((image) => image.url && !seen.has(image.url) && seen.add(image.url));
}

function renderAttachments(message, container) {
  if (!Array.isArray(message.attachments) || !message.attachments.length) {
    return;
  }

  const attachmentList = document.createElement("div");
  attachmentList.className = "attachment-list";
  message.attachments.forEach((attachment) => {
    attachmentList.append(
      textElement("span", "attachment-pill", attachment.name || "已上传文件"),
    );
  });
  container.append(attachmentList);
}

function renderImages(message, container) {
  const images = normalizedImages(message);
  if (!images.length) {
    return;
  }

  const grid = document.createElement("div");
  grid.className = "image-grid";
  images.forEach((image, index) => {
    const figure = document.createElement("figure");
    figure.className = "message-figure";
    const img = document.createElement("img");
    img.loading = "lazy";
    img.src = mediaUrl(image.url);
    img.alt = image.caption || `AI 结果图片 ${index + 1}`;
    figure.append(img);
    if (image.caption) {
      figure.append(textElement("figcaption", "", image.caption));
    }
    grid.append(figure);
  });
  container.append(grid);
}

function predictionMetrics(prediction) {
  if (Array.isArray(prediction.metrics)) {
    return prediction.metrics;
  }
  if (Array.isArray(prediction.key_values)) {
    return prediction.key_values;
  }
  return [];
}

function renderPrediction(message, container) {
  const prediction = message.prediction;
  if (!prediction || typeof prediction !== "object") {
    return;
  }

  const block = document.createElement("section");
  block.className = "prediction-block";
  const title = document.createElement("div");
  title.className = "block-title";
  title.append(
    textElement("h3", "", "寿命预测"),
    textElement("span", "", prediction.model || "结构化结果"),
  );
  block.append(title);

  const metrics = predictionMetrics(prediction);
  if (metrics.length) {
    const list = document.createElement("dl");
    list.className = "metric-list";
    metrics.forEach((metric) => {
      const item = document.createElement("div");
      item.className = "metric";
      item.append(
        textElement("dt", "", metric.label || metric.name || "数值"),
        textElement("dd", "", String(metric.value ?? metric.soh ?? "--")),
      );
      list.append(item);
    });
    block.append(list);
  }

  const metaPairs = [
    ["观测行数", prediction.observed_rows],
    ["训练行数", prediction.training_rows],
    ["拟合 MSE", prediction.fit_mse],
  ].filter((pair) => pair[1] !== undefined && pair[1] !== null);
  if (metaPairs.length) {
    const metadata = document.createElement("div");
    metadata.className = "prediction-meta";
    metaPairs.forEach(([label, value]) => {
      metadata.append(textElement("span", "", `${label}: ${value}`));
    });
    block.append(metadata);
  }

  if (prediction.note) {
    block.append(textElement("p", "prediction-note", prediction.note));
  }
  container.append(block);
}

function renderReferences(message, container) {
  if (!Array.isArray(message.references) || !message.references.length) {
    return;
  }

  const block = document.createElement("section");
  block.className = "reference-block";
  const title = document.createElement("div");
  title.className = "block-title";
  title.append(
    textElement("h3", "", "文献引用"),
    textElement("span", "", `${message.references.length} 条`),
  );
  block.append(title);

  const list = document.createElement("div");
  list.className = "reference-list";
  message.references.forEach((reference) => {
    const item = document.createElement("article");
    const citationMark = reference.citation_index ? `[${reference.citation_index}] ` : "";
    item.append(
      textElement(
        "strong",
        "",
        `${citationMark}${reference.title || reference.label || "引用文献"}`,
      ),
    );
    if (reference.locator || reference.source) {
      item.append(
        textElement("span", "reference-locator", reference.locator || reference.source),
      );
    }
    if (reference.excerpt || reference.note) {
      item.append(textElement("p", "", reference.excerpt || reference.note));
    }
    list.append(item);
  });
  block.append(list);
  container.append(block);
}

function appendInlineText(container, text) {
  const lines = String(text).split("\n");
  lines.forEach((line, index) => {
    if (index) {
      container.append(document.createElement("br"));
    }
    if (line) {
      container.append(document.createTextNode(line));
    }
  });
}

function safeLinkHref(value) {
  try {
    const url = new URL(value, window.location.href);
    if (["http:", "https:", "mailto:"].includes(url.protocol)) {
      return url.href;
    }
  } catch (error) {
    return "";
  }
  return "";
}

function appendInlineMarkdown(container, text) {
  const inlinePattern = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*|\[[^\]\n]+\]\([^) \n]+\))/g;
  let lastIndex = 0;

  for (const match of String(text).matchAll(inlinePattern)) {
    appendInlineText(container, text.slice(lastIndex, match.index));
    const token = match[0];
    if (token.startsWith("`")) {
      container.append(textElement("code", "", token.slice(1, -1)));
    } else if (token.startsWith("**")) {
      const strong = document.createElement("strong");
      appendInlineText(strong, token.slice(2, -2));
      container.append(strong);
    } else if (token.startsWith("*")) {
      const emphasis = document.createElement("em");
      appendInlineText(emphasis, token.slice(1, -1));
      container.append(emphasis);
    } else {
      const linkMatch = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      const href = safeLinkHref(linkMatch?.[2] || "");
      if (!href) {
        appendInlineText(container, token);
      } else {
        const link = document.createElement("a");
        link.href = href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        appendInlineText(link, linkMatch[1]);
        container.append(link);
      }
    }
    lastIndex = match.index + token.length;
  }

  appendInlineText(container, text.slice(lastIndex));
}

function isMarkdownBlockStart(line) {
  return (
    /^```/.test(line) ||
    /^#{1,4}\s+/.test(line) ||
    /^\s*>\s?/.test(line) ||
    /^\s*[-*]\s+/.test(line) ||
    /^\s*\d+[.)]\s+/.test(line)
  );
}

function markdownParagraph(lines) {
  const paragraph = document.createElement("p");
  appendInlineMarkdown(paragraph, lines.join("\n"));
  return paragraph;
}

function markdownList(lines, ordered) {
  const list = document.createElement(ordered ? "ol" : "ul");
  lines.forEach((line) => {
    const item = document.createElement("li");
    const itemText = line.replace(ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*]\s+/, "");
    appendInlineMarkdown(item, itemText);
    list.append(item);
  });
  return list;
}

function markdownContent(text) {
  const body = document.createElement("div");
  body.className = "message-copy markdown-body";
  const lines = String(text).replace(/\r\n?/g, "\n").split("\n");
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    if (/^```/.test(line)) {
      const language = line.slice(3).trim();
      const codeLines = [];
      index += 1;
      while (index < lines.length && !/^```/.test(lines[index])) {
        codeLines.push(lines[index]);
        index += 1;
      }
      index += index < lines.length ? 1 : 0;
      const pre = document.createElement("pre");
      const code = textElement("code", language ? `language-${language}` : "", codeLines.join("\n"));
      pre.append(code);
      body.append(pre);
      continue;
    }

    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = Math.min(headingMatch[1].length + 1, 4);
      const heading = document.createElement(`h${level}`);
      appendInlineMarkdown(heading, headingMatch[2]);
      body.append(heading);
      index += 1;
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const quoteLines = [];
      while (index < lines.length && /^\s*>\s?/.test(lines[index])) {
        quoteLines.push(lines[index].replace(/^\s*>\s?/, ""));
        index += 1;
      }
      const quote = document.createElement("blockquote");
      quote.append(markdownParagraph(quoteLines));
      body.append(quote);
      continue;
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const listLines = [];
      while (index < lines.length && /^\s*[-*]\s+/.test(lines[index])) {
        listLines.push(lines[index]);
        index += 1;
      }
      body.append(markdownList(listLines, false));
      continue;
    }

    if (/^\s*\d+[.)]\s+/.test(line)) {
      const listLines = [];
      while (index < lines.length && /^\s*\d+[.)]\s+/.test(lines[index])) {
        listLines.push(lines[index]);
        index += 1;
      }
      body.append(markdownList(listLines, true));
      continue;
    }

    const paragraphLines = [];
    while (
      index < lines.length &&
      lines[index].trim() &&
      !isMarkdownBlockStart(lines[index])
    ) {
      paragraphLines.push(lines[index]);
      index += 1;
    }
    body.append(markdownParagraph(paragraphLines));
  }

  return body;
}

function renderMessage(message) {
  const article = document.createElement("article");
  article.className = `message ${message.role || "assistant"}${message.error ? " error" : ""}`;
  const inner = document.createElement("div");
  inner.className = "message-inner";

  const head = document.createElement("div");
  head.className = "message-head";
  head.append(
    textElement("span", "role-mark", message.role === "user" ? "我" : "AI"),
    textElement("span", "role-name", message.role === "user" ? "用户" : "助手"),
    textElement("time", "message-time", formatTime(message.created_at)),
  );
  inner.append(head);

  if (message.content) {
    if (message.role === "assistant" && !message.error) {
      inner.append(markdownContent(message.content));
    } else {
      inner.append(textElement("p", "message-copy", message.content));
    }
  }
  renderAttachments(message, inner);
  renderPrediction(message, inner);
  renderImages(message, inner);
  renderReferences(message, inner);
  article.append(inner);
  return article;
}

function renderActiveConversation() {
  const conversation = getConversation();
  elements.conversationTitle.textContent = conversation?.title || "新建电池对话";
  if (!conversation || !conversation.messages.length) {
    renderEmptyState();
    return;
  }

  elements.stream.replaceChildren(...conversation.messages.map(renderMessage));
  elements.stream.scrollTop = elements.stream.scrollHeight;
}

function addLocalMessage(message) {
  const conversation = getConversation();
  conversation.messages.push({
    id: message.id || localId("msg"),
    created_at: message.created_at || new Date().toISOString(),
    ...message,
  });
  stamp(conversation);
  saveState();
  renderSessions();
  renderActiveConversation();
}

function updateConnection(label, isError = false) {
  elements.connectionState.textContent = label;
  elements.connectionState.style.color = isError ? "var(--warning)" : "";
}

function setBusy(busy) {
  state.busy = busy;
  elements.sendButton.disabled = busy;
  elements.csvInput.disabled = busy;
  document.querySelector(".upload-button").classList.toggle("disabled", busy);
}

async function createConversation() {
  try {
    const payload = await apiRequest("/api/conversations", { method: "POST" });
    const conversation = summaryToConversation(payload.conversation, payload.messages || []);
    state.conversations.unshift(conversation);
    state.activeId = conversation.id;
    updateConnection("正式后端已连接");
  } catch (error) {
    const timestamp = new Date().toISOString();
    const conversation = {
      id: localId("conv"),
      title: "新建电池对话",
      created_at: timestamp,
      updated_at: timestamp,
      messages: [],
    };
    state.conversations.unshift(conversation);
    state.activeId = conversation.id;
    updateConnection("后端未启动，当前为本地会话", true);
  }

  saveState();
  renderSessions();
  renderActiveConversation();
}

async function mergeRemoteConversations() {
  try {
    const payload = await apiRequest("/api/conversations");
    (payload.conversations || []).forEach(upsertConversation);
    updateConnection("正式后端已连接");
  } catch (error) {
    updateConnection("无法连接正式后端", true);
  }
}

async function fetchRemoteMessages(conversation) {
  try {
    const payload = await apiRequest(`/api/conversations/${encodeURIComponent(conversation.id)}`);
    upsertConversation(payload.conversation);
    if ((payload.messages || []).length >= conversation.messages.length) {
      conversation.messages = payload.messages;
    }
    saveState();
    renderActiveConversation();
  } catch (error) {
    // Local storage still restores the selected session when the API is unavailable.
  }
}

async function selectConversation(id) {
  state.activeId = id;
  saveState();
  renderSessions();
  renderActiveConversation();
  elements.sidebar.classList.remove("open");
  const conversation = getConversation(id);
  if (conversation) {
    await fetchRemoteMessages(conversation);
  }
}

async function deleteConversation(conversation) {
  if (!window.confirm(`删除会话“${conversation.title || "新建电池对话"}”？`)) {
    return;
  }

  try {
    await apiRequest(`/api/conversations/${encodeURIComponent(conversation.id)}`, {
      method: "DELETE",
    });
    updateConnection("会话已删除");
  } catch (error) {
    updateConnection(`远程删除失败：${error.message}`, true);
  }

  const wasActive = conversation.id === state.activeId;
  state.conversations = state.conversations.filter((item) => item.id !== conversation.id);
  if (wasActive) {
    state.activeId = state.conversations[0]?.id || null;
  }
  saveState();
  renderSessions();
  renderActiveConversation();

  if (wasActive && state.activeId) {
    await fetchRemoteMessages(getConversation());
  }
  if (!state.activeId) {
    await createConversation();
  }
}

function applyServerSummary(summary) {
  const conversation = upsertConversation(summary);
  saveState();
  renderSessions();
  renderActiveConversation();
  return conversation;
}

async function sendMessage(content) {
  addLocalMessage({ role: "user", content });
  setBusy(true);
  try {
    const payload = await apiRequest("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        conversation_id: state.activeId,
        content,
      }),
    });
    applyServerSummary(payload.conversation);
    addLocalMessage(payload.message);
    updateConnection("正式后端已连接");
  } catch (error) {
    addLocalMessage({
      role: "assistant",
      content: error.message,
      error: true,
    });
    updateConnection("消息请求失败", true);
  } finally {
    setBusy(false);
    elements.prompt.focus();
  }
}

async function uploadCsv(file) {
  addLocalMessage({
    role: "user",
    content: `已上传 CSV：${file.name}`,
    attachments: [{ name: file.name, type: file.type || "text/csv" }],
  });
  setBusy(true);
  try {
    const body = new FormData();
    body.append("conversation_id", state.activeId);
    body.append("file", file);
    const payload = await apiRequest("/api/upload", {
      method: "POST",
      body,
    });
    applyServerSummary(payload.conversation);
    addLocalMessage(payload.message);
    updateConnection("CSV 预测结果已返回");
  } catch (error) {
    addLocalMessage({
      role: "assistant",
      content: error.message,
      error: true,
    });
    updateConnection("CSV 上传失败", true);
  } finally {
    elements.csvInput.value = "";
    setBusy(false);
  }
}

function resizePrompt() {
  elements.prompt.style.height = "auto";
  elements.prompt.style.height = `${Math.min(elements.prompt.scrollHeight, 148)}px`;
}

elements.newChatButton.addEventListener("click", createConversation);
elements.openSidebar.addEventListener("click", () => elements.sidebar.classList.add("open"));
elements.closeSidebar.addEventListener("click", () => elements.sidebar.classList.remove("open"));
elements.prompt.addEventListener("input", resizePrompt);
elements.prompt.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    elements.composer.requestSubmit();
  }
});
elements.composer.addEventListener("submit", async (event) => {
  event.preventDefault();
  const content = elements.prompt.value.trim();
  if (!content || state.busy) {
    return;
  }
  elements.prompt.value = "";
  resizePrompt();
  await sendMessage(content);
});
elements.csvInput.addEventListener("change", async (event) => {
  const [file] = event.target.files || [];
  if (file && !state.busy) {
    await uploadCsv(file);
  }
});

async function boot() {
  await mergeRemoteConversations();
  if (!getConversation()) {
    await createConversation();
  } else {
    renderSessions();
    renderActiveConversation();
    await fetchRemoteMessages(getConversation());
  }
  resizePrompt();
}

boot();
