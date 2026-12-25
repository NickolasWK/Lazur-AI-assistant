const MAX_BYTES = 128 * 1024;
const ALLOWED_EXT = [".cs", ".txt"];
const STORAGE_KEY = "lazur_recent_evaluations";
const STATUS_LABELS = new Map([
  ["pending", "В очереди"],
  ["processing", "Обрабатывается"],
  ["completed", "Готово"],
  ["failed", "Ошибка"],
]);

const encoder = new TextEncoder();
const form = document.getElementById("submit-form");
const assignmentSelect = document.getElementById("assignment");
const codeArea = document.getElementById("code");
const sizeEl = document.getElementById("code-size");
const overrideNote = document.getElementById("code-override-note");
const fileInput = document.getElementById("source-file");
const dropzone = document.getElementById("file-dropzone");
const fileBar = document.getElementById("selected-file-bar");
const fileInfo = document.getElementById("selected-file-info");
const clearFileBtn = document.getElementById("clear-file-btn");
const clientError = document.getElementById("client-error");
const submitBtn = document.getElementById("submit-btn");

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} Б`;
  const kb = (bytes / 1024).toFixed(1);
  return `${kb.endsWith(".0") ? kb.slice(0, -2) : kb} КБ`;
}

function showError(message) {
  clientError.textContent = message || "";
  clientError.hidden = !message;
}

function updateByteCounter() {
  const bytes = encoder.encode(codeArea.value).length;
  const over = bytes > MAX_BYTES;
  sizeEl.textContent = `${formatSize(bytes)} / 128 КБ`;
  sizeEl.classList.toggle("is-over", over);
  return over;
}

function validateFile(file) {
  const name = (file.name || "").toLowerCase();
  if (!ALLOWED_EXT.some((ext) => name.endsWith(ext))) {
    return "Выберите файл .cs или .txt.";
  }
  if (file.size === 0) return "Выбранный файл пуст.";
  if (file.size > MAX_BYTES) return "Размер файла не должен превышать 128 КБ.";
  return "";
}

function updateFileState() {
  const file = fileInput.files?.[0];
  if (!file) {
    fileBar.hidden = true;
    fileInfo.textContent = "";
    overrideNote.hidden = true;
    codeArea.classList.remove("is-dimmed");
    showError("");
    return "";
  }
  fileInfo.textContent = `${file.name} (${formatSize(file.size)})`;
  fileBar.hidden = false;
  overrideNote.hidden = false;
  codeArea.classList.add("is-dimmed");
  const err = validateFile(file);
  showError(err);
  return err;
}

function readRecent() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function renderRecent() {
  const section = document.getElementById("recent-checks");
  const list = document.getElementById("recent-list");
  const clearBtn = document.getElementById("clear-recent-btn");
  const items = readRecent().filter((item) => item && item.id).slice(0, 6);

  if (!items.length) {
    section.hidden = true;
    list.replaceChildren();
    return;
  }

  const rows = items.map((item) => {
    const li = document.createElement("li");
    const link = document.createElement("a");
    link.href = `/evaluations/${encodeURIComponent(item.id)}`;
    link.textContent = item.title ? `Работа №${item.id} (${item.title})` : `Работа №${item.id}`;

    const status = STATUS_LABELS.has(item.status) ? item.status : "pending";
    const badge = document.createElement("span");
    badge.className = `badge badge-${status}`;
    badge.textContent = STATUS_LABELS.get(status);

    li.append(link, badge);
    return li;
  });

  list.replaceChildren(...rows);
  section.hidden = false;

  clearBtn.onclick = () => {
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      // storage may be disabled
    }
    section.hidden = true;
    list.replaceChildren();
  };
}

codeArea.addEventListener("input", () => {
  const over = updateByteCounter();
  if (!fileInput.files?.[0]) {
    showError(over ? "Размер кода не должен превышать 128 КБ в UTF-8." : "");
  }
});

fileInput.addEventListener("change", updateFileState);

clearFileBtn.addEventListener("click", () => {
  fileInput.value = "";
  updateFileState();
  if (updateByteCounter()) {
    showError("Размер кода не должен превышать 128 КБ в UTF-8.");
  }
});

dropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropzone.classList.add("is-dragover");
});

dropzone.addEventListener("dragleave", () => {
  dropzone.classList.remove("is-dragover");
});

dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropzone.classList.remove("is-dragover");
  const files = event.dataTransfer?.files;
  if (!files?.length) return;
  if (files.length > 1) {
    showError("Загрузите один файл (.cs или .txt) или вставьте весь код в поле.");
    return;
  }
  const transfer = new DataTransfer();
  transfer.items.add(files[0]);
  fileInput.files = transfer.files;
  updateFileState();
});

form.addEventListener("submit", (event) => {
  const file = fileInput.files?.[0];
  if (file) {
    const fileError = validateFile(file);
    if (fileError) {
      event.preventDefault();
      showError(fileError);
      return;
    }
  } else if (!codeArea.value.trim()) {
    event.preventDefault();
    showError("Добавьте код работы или выберите файл.");
    codeArea.focus();
    return;
  } else if (encoder.encode(codeArea.value).length > MAX_BYTES) {
    event.preventDefault();
    showError("Размер кода не должен превышать 128 КБ в UTF-8.");
    codeArea.focus();
    return;
  }

  if (!assignmentSelect.value) {
    event.preventDefault();
    showError("Выберите задание из списка.");
    assignmentSelect.focus();
    return;
  }

  showError("");
  submitBtn.disabled = true;
  submitBtn.textContent = "Отправка...";
});

window.addEventListener("pageshow", () => {
  submitBtn.disabled = false;
  submitBtn.textContent = "Отправить работу";
  updateByteCounter();
  updateFileState();
});

updateByteCounter();
updateFileState();
renderRecent();
