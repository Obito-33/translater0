const API_BASE = "https://jesus-translator-api.onrender.com";
const fileInput = document.getElementById("videoFile");
const permissionCheck = document.getElementById("permissionCheck");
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

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.classList.remove("hidden");
}
function updateProgress(percent, stage, message) {
  const value = Math.max(0, Math.min(100, Number(percent) || 0));
  progressArea.classList.remove("hidden");
  progressBar.style.width = value + "%";
  progressPercent.textContent = value + "%";
  statusText.textContent = stage || "Processing";
  statusDetail.textContent = message || "Your Tamil video is being prepared...";
}
function setBusy(busy) {
  activeJob = busy;
  translateBtn.disabled = busy;
  fileInput.disabled = busy;
  permissionCheck.disabled = busy;
  translateBtn.textContent = busy ? "✦ Processing your video..." : "";
  if (!busy) translateBtn.innerHTML = '<span>✦</span> Translate to Modern Tamil <span class="btn-arrow">→</span>';
}
function startUpload(file) {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    form.append("authorized", "true");
    const request = new XMLHttpRequest();
    request.open("POST", API_BASE + "/api/jobs");
    request.upload.addEventListener("progress", event => {
      if (event.lengthComputable) {
        const percent = Math.round((event.loaded / event.total) * 10);
        updateProgress(percent, "Uploading video", Math.round(event.loaded / 1024 / 1024) + " MB uploaded");
      }
    });
    request.addEventListener("load", () => {
      let data = {};
      try { data = JSON.parse(request.responseText); } catch {}
      if (request.status < 200 || request.status >= 300) {
        reject(new Error(data.detail || "The video upload failed."));
      } else if (!data.job_id) {
        reject(new Error("The server did not return a job ID."));
      } else {
        resolve(data);
      }
    });
    request.addEventListener("error", () => reject(new Error("Could not connect to the video server.")));
    request.addEventListener("abort", () => reject(new Error("The upload was cancelled.")));
    request.send(form);
  });
}
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

async function monitorJob(jobId) {
  for (let attempt = 0; attempt < 2880; attempt++) {
    const response = await fetch(API_BASE + "/api/jobs/" + encodeURIComponent(jobId));
    let data = {};
    try { data = await response.json(); } catch {}
    if (!response.ok) throw new Error(data.detail || "Could not retrieve processing status.");
    updateProgress(data.progress, data.stage || data.status, data.message);
    if (data.status === "completed") {
      if (!data.download_url) throw new Error("The completed job has no download link.");
      downloadBtn.href = new URL(data.download_url, API_BASE).href;
      downloadArea.classList.remove("hidden");
      updateProgress(100, "Completed", "Your Tamil MP4 is ready to download.");
      return;
    }
    if (data.status === "failed") throw new Error(data.error || data.message || "Video processing failed.");
    await sleep(5000);
  }
  throw new Error("Processing exceeded the 4-hour wait limit. Check the Render service logs.");
}

async function startTranslation() {
  if (activeJob) return;
  errorMessage.classList.add("hidden");
  downloadArea.classList.add("hidden");
  const file = fileInput.files && fileInput.files[0];
  if (!file) return showError("Choose a video file first.");
  if (file.size > 1024 * 1024 * 1024) return showError("This file exceeds the 1024 MB upload limit.");
  if (!permissionCheck.checked) return showError("Confirm that you own the video or have permission to translate it.");
  setBusy(true);
  updateProgress(0, "Preparing upload", "Connecting to the processing service...");
  try {
    const job = await startUpload(file);
    updateProgress(job.progress || 5, "Upload complete", job.message || "Processing is starting.");
    await monitorJob(job.job_id);
  } catch (error) {
    showError(error.message || "Something went wrong while processing your video.");
  } finally {
    setBusy(false);
  }
}
translateBtn.addEventListener("click", startTranslation);


// Dedicated MP3-to-MP3 workflow. It uses separate API routes and UI state,
// so the existing video dubbing workflow remains unchanged.
const audioFileInput = document.getElementById("audioFile");
const audioPermissionCheck = document.getElementById("audioPermissionCheck");
const audioTranslateBtn = document.getElementById("audioTranslateBtn");
const audioProgressArea = document.getElementById("audioProgressArea");
const audioProgressBar = document.getElementById("audioProgressBar");
const audioProgressPercent = document.getElementById("audioProgressPercent");
const audioStatusText = document.getElementById("audioStatusText");
const audioStatusDetail = document.getElementById("audioStatusDetail");
const audioDownloadArea = document.getElementById("audioDownloadArea");
const audioDownloadBtn = document.getElementById("audioDownloadBtn");
const audioErrorMessage = document.getElementById("audioErrorMessage");
let activeAudioJob = false;

function showAudioError(message) {
  audioErrorMessage.textContent = message;
  audioErrorMessage.classList.remove("hidden");
}
function updateAudioProgress(percent, stage, message) {
  const value = Math.max(0, Math.min(100, Number(percent) || 0));
  audioProgressArea.classList.remove("hidden");
  audioProgressBar.style.width = value + "%";
  audioProgressPercent.textContent = value + "%";
  audioStatusText.textContent = stage || "Processing";
  audioStatusDetail.textContent = message || "Your Tamil MP3 is being prepared...";
}
function setAudioBusy(busy) {
  activeAudioJob = busy;
  audioTranslateBtn.disabled = busy;
  audioFileInput.disabled = busy;
  audioPermissionCheck.disabled = busy;
  audioTranslateBtn.innerHTML = busy
    ? "✦ Processing your audio..."
    : '<span>✦</span> Dub MP3 into Tamil <span class="btn-arrow">→</span>';
}
function startAudioUpload(file) {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    form.append("authorized", "true");
    const request = new XMLHttpRequest();
    request.open("POST", API_BASE + "/api/audio-jobs");
    request.upload.addEventListener("progress", event => {
      if (event.lengthComputable) {
        const percent = Math.round((event.loaded / event.total) * 10);
        updateAudioProgress(percent, "Uploading audio",
          Math.round(event.loaded / 1024 / 1024) + " MB uploaded");
      }
    });
    request.addEventListener("load", () => {
      let data = {};
      try { data = JSON.parse(request.responseText); } catch {}
      if (request.status < 200 || request.status >= 300) {
        reject(new Error(data.detail || "The Audio upload failed."));
      } else if (!data.job_id) {
        reject(new Error("The server did not return an audio job ID."));
      } else resolve(data);
    });
    request.addEventListener("error", () => reject(new Error("Could not connect to the audio server.")));
    request.addEventListener("abort", () => reject(new Error("The Audio upload was cancelled.")));
    request.send(form);
  });
}
async function monitorAudioJob(jobId) {
  for (let attempt = 0; attempt < 2880; attempt++) {
    const response = await fetch(API_BASE + "/api/jobs/" + encodeURIComponent(jobId));
    let data = {};
    try { data = await response.json(); } catch {}
    if (!response.ok) throw new Error(data.detail || "Could not retrieve audio processing status.");
    updateAudioProgress(data.progress, data.stage || data.status, data.message);
    if (data.status === "completed") {
      if (!data.download_url) throw new Error("The completed audio job has no download link.");
      audioDownloadBtn.href = new URL(data.download_url, API_BASE).href;
      audioDownloadArea.classList.remove("hidden");
      updateAudioProgress(100, "Completed", "Your Tamil MP3 is ready.");
      return;
    }
    if (data.status === "failed") throw new Error(data.error || data.message || "MP3 dubbing failed.");
    await sleep(5000);
  }
  throw new Error("Audio processing exceeded the 4-hour browser wait window. Check the Render service logs.");
}
async function startAudioDubbing() {
  if (activeAudioJob || activeJob) return;
  audioErrorMessage.classList.add("hidden");
  audioDownloadArea.classList.add("hidden");
  const file = audioFileInput.files && audioFileInput.files[0];
  if (!file) return showAudioError("Choose an English audio file first.");
  if (!/\.(mp3|m4a|wav|flac|aac|ogg|opus|webm)$/i.test(file.name)) return showAudioError("Choose MP3, M4A, WAV, FLAC, AAC, OGG, OPUS, or WebM audio.");
  if (file.size > 200 * 1024 * 1024) return showAudioError("This audio exceeds the 1024 MB upload limit.");
  if (!audioPermissionCheck.checked) return showAudioError("Confirm that you own the audio or have permission to translate it.");
  setAudioBusy(true);
  updateAudioProgress(0, "Preparing upload", "Connecting to the audio processing service...");
  try {
    const job = await startAudioUpload(file);
    updateAudioProgress(job.progress || 5, "Upload complete", job.message || "Audio processing is starting.");
    await monitorAudioJob(job.job_id);
  } catch (error) {
    showAudioError(error.message || "Something went wrong while dubbing your MP3.");
  } finally {
    setAudioBusy(false);
  }
}
audioTranslateBtn.addEventListener("click", startAudioDubbing);
