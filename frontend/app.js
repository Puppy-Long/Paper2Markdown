const landing = document.getElementById("landing");
const workspace = document.getElementById("workspace");
const tryButton = document.getElementById("tryButton");
const readerCard = document.getElementById("readerCard");
const fileInput = document.getElementById("fileInput");
const pdfFrame = document.getElementById("pdfFrame");
const pdfEmpty = document.getElementById("pdfEmpty");
const pdfViewport = document.getElementById("pdfViewport");
const runState = document.getElementById("runState");
const runIdLabel = document.getElementById("runId");
const noteContent = document.getElementById("noteContent");
const credentialTemplate = document.getElementById("credentialTemplate");

let selectedFile = null;
let timer = null;
let localPdfUrl = null;

tryButton.addEventListener("click", () => {
  landing.hidden = true;
  workspace.hidden = false;
});

readerCard.addEventListener("click", () => {
  if (!selectedFile) fileInput.click();
});
readerCard.addEventListener("keydown", (event) => {
  if ((event.key === "Enter" || event.key === " ") && !selectedFile) {
    event.preventDefault();
    fileInput.click();
  }
});
fileInput.addEventListener("change", () => {
  const file = fileInput.files && fileInput.files[0];
  if (!file) return;
  selectedFile = file;
  if (localPdfUrl) URL.revokeObjectURL(localPdfUrl);
  localPdfUrl = URL.createObjectURL(file);
  pdfFrame.src = `${localPdfUrl}#toolbar=0&navpanes=0&view=FitV`;
  pdfEmpty.hidden = true;
  pdfViewport.hidden = false;
  readerCard.classList.remove("is-empty");
  noteContent.replaceChildren(credentialTemplate.content.cloneNode(true));
  document.getElementById("credentialForm").addEventListener("submit", startRun);
  runState.textContent = "Waiting for credentials";
});

async function startRun(event) {
  event.preventDefault();
  const data = new FormData();
  data.append("file", selectedFile);
  data.append("mineru_token", document.getElementById("mineruToken").value);
  data.append("deepseek_api_key", document.getElementById("deepseekKey").value);
  runState.textContent = "Queued";
  noteContent.innerHTML = `<section><h3>Process</h3><p class="muted">Creating run...</p></section>`;
  const response = await fetch("/api/runs", { method: "POST", body: data });
  if (!response.ok) {
    runState.textContent = "Failed";
    noteContent.innerHTML = `<section><h3>Error</h3><p class="error">${escapeHtml(await response.text())}</p></section>`;
    return;
  }
  const run = await response.json();
  runIdLabel.textContent = run.run_id;
  pdfFrame.src = `${run.pdf_url}#toolbar=0&navpanes=0&view=FitV`;
  poll(run);
}

async function poll(run) {
  clearTimeout(timer);
  const response = await fetch(run.status_url);
  const status = await response.json();
  renderStatus(status);
  if (status.state === "completed") {
    const output = await fetch(run.output_url);
    noteContent.innerHTML = `<div class="markdown">${markdownToHtml(await output.text())}</div>`;
    return;
  }
  if (status.state === "failed") return;
  timer = setTimeout(() => poll(run), 1200);
}

function renderStatus(status) {
  runState.textContent = displayState(status.state);
  const sections = [];
  sections.push(`
    <section>
      <h3>Process</h3>
      ${stageRow("Parsing", status.stages.parsing, { strong: true })}
      ${stageRow("Summarization", status.stages.summarization, { strong: true })}
      ${stageRow("Search", status.stages.search, { strong: true, dividerBefore: true })}
      ${comparisonBlock(status.comparison)}
    </section>
  `);
  sections.push(`
    <section>
      <h3>Relevant Research</h3>
      <div class="message-box">${escapeHtml(status.relevant_research.message || "")}</div>
      ${researchList(status.relevant_research)}
    </section>
  `);
  if (status.warnings && status.warnings.length) {
    sections.push(`<section><h3>Warnings</h3><ul class="research-list warning">${
      status.warnings.map(item => `<li>${escapeHtml(item)}</li>`).join("")
    }</ul></section>`);
  }
  if (status.errors && status.errors.length) {
    sections.push(`<section><h3>Error</h3><ul class="research-list error">${
      status.errors.map(item => `<li>${escapeHtml(item.stage)}: ${escapeHtml(item.message)}</li>`).join("")
    }</ul></section>`);
  }
  noteContent.innerHTML = sections.join("");
}

function comparisonBlock(comparison) {
  const articles = comparison && comparison.articles ? comparison.articles : [];
  const rows = [
    stageRow(
      "Comparison",
      {
        status: articles.length ? "running" : "pending",
        percent: 0,
        message: articles.length
          ? `Analyzing (Threshold = ${Number(comparison.threshold).toFixed(2)})`
          : "Waiting for retrieval",
      },
      { strong: true, dividerBefore: true },
    ),
  ];
  rows.push(articles.map((article, index) => `
    <div class="comparison-article">
      <p class="article-title">${index + 1}. ${escapeHtml(article.title || article.work_id)}</p>
      ${stageRow("Parsing", article.parsing)}
      ${stageRow("Summarization", article.summarization)}
      ${stageRow("Distillation", article.distillation)}
    </div>
  `).join(""));
  rows.push(stageRow("Reconstruction", comparison && comparison.reconstruction, { strong: true, dividerBefore: true }));
  return rows.join("");
}

function stageRow(label, stage, options = {}) {
  const value = stage || { status: "pending", percent: 0, message: "" };
  const percent = Number(value.percent || 0);
  const active = value.status === "running";
  const message = String(value.message || "");
  const classes = ["stage-block"];
  if (options.dividerBefore) classes.push("has-divider");
  const labelClasses = ["stage-label"];
  if (options.strong) labelClasses.push("is-strong");
  return `
    <div class="${classes.join(" ")}">
      <div class="stage-row">
        <div class="${labelClasses.join(" ")}">${escapeHtml(label)}</div>
        <div class="progress-track ${active ? "is-active" : ""}">
          <div class="progress-fill" style="width:${percent}%"></div>
        </div>
        <div class="stage-meta">${percent}%</div>
      </div>
      <div class="stage-note ${message ? "" : "is-empty"}">${message ? escapeHtml(message) : "&nbsp;"}</div>
    </div>
  `;
}

function researchList(research) {
  const items = research && research.articles ? research.articles : [];
  if (!items.length) return "";
  return `<ol class="research-list">${items.map(item => {
    const status = item.retrieval_status || "pending";
    const citation = item.citation ? ` <span class="citation">${escapeHtml(item.citation)}</span>` : "";
    return `<li class="${status === "skipped" ? "is-skipped" : status === "retrieved" ? "is-retrieved" : ""}">${
      escapeHtml(item.title || item.work_id)
    }${citation}</li>`;
  }).join("")}</ol>`;
}

function markdownToHtml(markdown) {
  const lines = markdown.split(/\r?\n/);
  let html = "";
  let inTable = false;
  let inList = false;
  let listType = "";
  for (const line of lines) {
    if (/^\|.*\|$/.test(line)) {
      if (inList) { html += `</${listType}>`; inList = false; listType = ""; }
      if (!inTable) { html += '<div class="table-scroll"><table><tbody>'; inTable = true; }
      const cells = line.split("|").slice(1, -1).map(cell => cell.trim());
      if (!cells.every(cell => /^:?-+:?$/.test(cell))) {
        html += `<tr>${cells.map(cell => `<td>${inlineMarkdown(escapeHtml(cell))}</td>`).join("")}</tr>`;
      }
      continue;
    }
    if (inTable) { html += "</tbody></table></div>"; inTable = false; }
    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    if (heading) {
      if (inList) { html += `</${listType}>`; inList = false; listType = ""; }
      html += `<h${heading[1].length}>${inlineMarkdown(escapeHtml(heading[2]))}</h${heading[1].length}>`;
      continue;
    }
    const unordered = /^(\s*)-\s+(.+)$/.exec(line);
    const ordered = /^(\s*)\d+\.\s+(.+)$/.exec(line);
    if (unordered || ordered) {
      const targetType = ordered ? "ol" : "ul";
      if (!inList || listType !== targetType) {
        if (inList) html += `</${listType}>`;
        html += `<${targetType}>`;
        inList = true;
        listType = targetType;
      }
      const match = unordered || ordered;
      const nested = match[1].length > 0 ? ' class="is-nested"' : "";
      html += `<li${nested}>${inlineMarkdown(escapeHtml(match[2]))}</li>`;
      continue;
    }
    if (inList) { html += `</${listType}>`; inList = false; listType = ""; }
    if (line.trim()) html += `<p>${inlineMarkdown(escapeHtml(line))}</p>`;
  }
  if (inList) html += `</${listType}>`;
  if (inTable) html += "</tbody></table></div>";
  return html;
}

function inlineMarkdown(text) {
  return text
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
  })[char]);
}
function displayState(value) {
  if (value === "running") return "Executing";
  return value ? value.charAt(0).toUpperCase() + value.slice(1) : "";
}
