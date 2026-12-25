const STORAGE_KEY = "lazur_recent_evaluations";
const STATUS_LABELS = new Map([
  ["pending", "В очереди"],
  ["processing", "Обрабатывается"],
  ["completed", "Готово"],
  ["failed", "Ошибка"],
]);

const root = document.getElementById("eval-root");
const evaluationId = Number(root.dataset.evalId);
const initialStatus = root.dataset.status;
const labTitle = root.dataset.labTitle || "";

function saveRecentStatus(status) {
  try {
    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    const items = Array.isArray(stored)
      ? stored.filter((item) => item && item.id !== evaluationId)
      : [];
    items.unshift({ id: evaluationId, title: labTitle, status });
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items.slice(0, 8)));
  } catch {
    // storage may be unavailable
  }
}

function startPolling() {
  const statusBadge = document.getElementById("eval-status-badge");
  const queueText = document.getElementById("eval-queue-text");
  const elapsedEl = document.getElementById("eval-elapsed");
  const warningEl = document.getElementById("poll-warning");
  const startedAt = Date.now();
  let pollDelay = 1500;
  let stopped = false;

  function updateElapsed() {
    if (!elapsedEl) return;
    const totalSec = Math.floor((Date.now() - startedAt) / 1000);
    const mins = Math.floor(totalSec / 60);
    const secs = String(totalSec % 60).padStart(2, "0");
    elapsedEl.textContent = `Прошло: ${mins}:${secs}`;
  }

  updateElapsed();
  const timerId = window.setInterval(updateElapsed, 1000);

  async function poll() {
    if (stopped) return;
    try {
      const resp = await fetch(`/api/evaluations/${evaluationId}`, {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      if (warningEl) warningEl.hidden = true;
      pollDelay = 1500;

      if (statusBadge && data.status) {
        const label = STATUS_LABELS.get(data.status) || data.status;
        statusBadge.textContent = label;
        statusBadge.className = `badge badge-${data.status}`;
      }
      saveRecentStatus(data.status);

      if (data.status === "completed" || data.status === "failed") {
        stopped = true;
        window.clearInterval(timerId);
        window.location.reload();
        return;
      }

      if (queueText) {
        if (data.status === "processing") {
          queueText.textContent = "Модель анализирует код...";
        } else if (typeof data.queue_position === "number") {
          queueText.textContent = `Позиция в очереди: ${data.queue_position}`;
        } else {
          queueText.textContent = "Ожидает обработки...";
        }
      }
    } catch {
      if (warningEl) warningEl.hidden = false;
      pollDelay = 3000;
    }

    if (!stopped) window.setTimeout(poll, pollDelay);
  }

  window.setTimeout(poll, pollDelay);
}

function bindCopy(buttonId, sourceId, defaultText) {
  const btn = document.getElementById(buttonId);
  const source = document.getElementById(sourceId);
  if (!btn || !source) return;

  btn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(source.textContent || "");
      btn.textContent = "Скопировано";
    } catch {
      btn.textContent = "Не удалось";
    }
    window.setTimeout(() => {
      btn.textContent = defaultText;
    }, 1800);
  });
}

saveRecentStatus(initialStatus);

if (initialStatus === "pending" || initialStatus === "processing") {
  startPolling();
}

bindCopy("copy-md-btn", "feedback-markdown", "Скопировать отчёт");
bindCopy("copy-code-btn", "submitted-code", "Скопировать код");

const downloadBtn = document.getElementById("download-md-btn");
const mdSource = document.getElementById("feedback-markdown");
if (downloadBtn && mdSource) {
  downloadBtn.addEventListener("click", () => {
    const blob = new Blob([mdSource.textContent || ""], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `lazur-evaluation-${evaluationId}.md`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  });
}
