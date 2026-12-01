
const API_BASE = "https://jesus-translator-api.onrender.com";

const videoUrl = document.getElementById("videoUrl");
const pasteBtn = document.getElementById("pasteBtn");
const translateBtn = document.getElementById("translateBtn");

const progressArea = document.getElementById("progressArea");
const progressBar = document.getElementById("progressBar");
const progressPercent = document.getElementById("progressPercent");
const statusText = document.getElementById("statusText");
const statusDetail = document.getElementById("statusDetail");

const downloadArea = document.getElementById("downloadArea");
const downloadBtn = document.getElementById("downloadBtn");
const errorMessage = document.getElementById("errorMessage");

let activeJob = false;

pasteBtn.addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    videoUrl.value = text.trim();
    videoUrl.focus();
  } catch {
    showError("Clipboard access unavailable. Please paste your URL manually.");
  }
});

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.classList.remove("hidden");
}

function hideMessages() {
  errorMessage.classList.add("hidden");
  downloadArea.classList.add("hidden");
}

function updateProgress(percent, status, detail) {
  const value = Math.max(0, Math.min(100, Number(percent) || 0));

  progressArea.classList.remove("hidden");
  progressBar.style.width = value + "%";
  progressPercent.textContent = value + "%";
  statusText.textContent = status || "Processing...";
  statusDetail.textContent = detail || "Please wait...";
}

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function startTranslation() {
  if (activeJob) return;

  hideMessages();

  const url = videoUrl.value.trim();

  if (!url) {
    showError("Please paste your English video URL.");
    return;
  }

  let parsedUrl;

  try {
    parsedUrl = new URL(url);
  } catch {
    showError("Please enter a valid video URL.");
    return;
  }

  if (!["http:", "https:"].includes(parsedUrl.protocol)) {
    showError("Only HTTP and HTTPS video URLs are supported.");
    return;
  }

  activeJob = true;
  translateBtn.disabled = true;
  translateBtn.textContent = "✦ Connecting to AI Studio...";

  updateProgress(0, "Connecting to server", "Checking your video URL...");

  try {
    const response = await fetch(`${API_BASE}/api/jobs`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ url })
    });

    const result = await response.json();

    if (!response.ok) {
      throw new Error(result.detail || "Could not start translation.");
    }

    if (!result.job_id) {
      throw new Error("Server did not return a job ID.");
    }

    await monitorJob(result.job_id);

  } catch (error) {
    showError(error.message || "Connection failed. Check your backend.");
  } finally {
    activeJob = false;
    translateBtn.disabled = false;
    translateBtn.innerHTML =
      '<span>✦</span> Translate to Modern Tamil <span class="btn-arrow">→</span>';
  }
}

async function monitorJob(jobId) {
  let attempts = 0;
  const maxAttempts = 3600;

  while (attempts < maxAttempts) {
    await sleep(5000);
    attempts++;

    const response = await fetch(
      `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}`
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Could not retrieve job status.");
    }

    updateProgress(
      data.progress ?? 0,
      data.status || "Processing",
      data.message || "Your Tamil video is being prepared..."
    );

    if (data.status === "completed") {
      if (!data.download_url) {
        throw new Error("Completed job has no download URL.");
      }

      downloadBtn.href = new URL(data.download_url, API_BASE).href;
      downloadArea.classList.remove("hidden");
      statusText.textContent = "Translation completed!";
      updateProgress(100, "Completed", "Your Tamil video is ready.");
      return;
    }

    if (data.status === "failed") {
      throw new Error(data.error || data.message || "Translation failed.");
    }
  }

  throw new Error("Processing is taking too long. Please check the server.");
}

translateBtn.addEventListener("click", startTranslation);

videoUrl.addEventListener("keydown", event => {
  if (event.key === "Enter") startTranslation();
});
