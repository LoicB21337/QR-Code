const cameraFeed = document.querySelector("#camera-feed");
const browserCamera = document.querySelector("#browser-camera");
const cameraCanvas = document.querySelector("#camera-canvas");
const feedPlaceholder = document.querySelector("#feed-placeholder");
const feedState = document.querySelector("#feed-state");
const cameraState = document.querySelector("#camera-state");
const cameraLabel = document.querySelector("#camera-label");
const scanState = document.querySelector("#scan-state");
const startButton = document.querySelector("#start-button");
const stopButton = document.querySelector("#stop-button");
const photoInput = document.querySelector("#photo-input");
const resultValue = document.querySelector("#result-value");
const resultType = document.querySelector("#result-type");
const copyButton = document.querySelector("#copy-button");
const historySearch = document.querySelector("#history-search");
const historyType = document.querySelector("#history-type");
const historyRefresh = document.querySelector("#history-refresh");
const historyList = document.querySelector("#history-list");
const historyError = document.querySelector("#history-error");
const historyPrev = document.querySelector("#history-prev");
const historyNext = document.querySelector("#history-next");
const historyPageLabel = document.querySelector("#history-page");

let currentResult = "";
let recordedResult = "";
let historyPage = 1;
let browserStream = null;
let liveDecodeTimer = null;
let decoding = false;

function showError(message) {
    scanState.textContent = message;
    resultValue.textContent = "Le résultat apparaîtra ici.";
    resultType.textContent = "ERREUR";
    resultType.classList.remove("has-result");
}

async function readJson(response) {
    try {
        return await response.json();
    } catch {
        return { code: "SERVER_UNAVAILABLE", message: "Le serveur est injoignable" };
    }
}

async function recordResult(type, value) {
    if (!value || value === recordedResult) return;
    recordedResult = value;
    currentResult = value;
    resultValue.textContent = value;
    resultType.textContent = type.toLocaleUpperCase("fr-FR");
    resultType.classList.add("has-result");
    copyButton.disabled = false;
    scanState.textContent = "Code détecté";

    try {
        const response = await fetch("/api/codes", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ type, value })
        });
        const data = await readJson(response);
        if (!response.ok) showError(data.message || "Enregistrement impossible");
        await loadHistory();
    } catch {
        showError("Le serveur est injoignable");
    }
}

async function decodeImage(dataUrl) {
    if (decoding) return;
    decoding = true;
    try {
        const response = await fetch("/api/decode", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ image: dataUrl })
        });
        const data = await readJson(response);
        if (response.ok) {
            await recordResult(data.type, data.valeur);
            stopLiveDecode();
        } else if (response.status === 404) {
            scanState.textContent = "Aucun code détecté dans l'image";
        } else {
            showError(data.message || "Analyse impossible");
        }
    } catch {
        showError("Le serveur est injoignable");
    } finally {
        decoding = false;
    }
}

function canvasImageDataUrl() {
    if (!browserCamera.videoWidth || !browserCamera.videoHeight) return null;
    cameraCanvas.width = browserCamera.videoWidth;
    cameraCanvas.height = browserCamera.videoHeight;
    const context = cameraCanvas.getContext("2d");
    context.drawImage(browserCamera, 0, 0, cameraCanvas.width, cameraCanvas.height);
    return cameraCanvas.toDataURL("image/jpeg", 0.82);
}

function startLiveDecode() {
    stopLiveDecode();
    liveDecodeTimer = window.setInterval(() => {
        if (!document.hidden) {
            const image = canvasImageDataUrl();
            if (image) decodeImage(image);
        }
    }, 650);
}

function stopLiveDecode() {
    if (liveDecodeTimer) {
        window.clearInterval(liveDecodeTimer);
        liveDecodeTimer = null;
    }
}

async function startBrowserCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
        showError("Caméra navigateur indisponible. Chargez une photo.");
        cameraState.dataset.state = "waiting";
        cameraLabel.textContent = "Caméra non disponible";
        return false;
    }
    try {
        browserStream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
            audio: false
        });
        browserCamera.srcObject = browserStream;
        await browserCamera.play();
        browserCamera.hidden = false;
        feedPlaceholder.hidden = true;
        cameraFeed.hidden = true;
        cameraState.dataset.state = "ready";
        cameraLabel.textContent = "Caméra connectée";
        feedState.textContent = "Caméra du navigateur";
        startLiveDecode();
        return true;
    } catch (error) {
        browserCamera.hidden = true;
        cameraState.dataset.state = "waiting";
        cameraLabel.textContent = "Autorisation caméra refusée";
        showError("Autorisation caméra refusée. Chargez une photo.");
        return false;
    }
}

function stopBrowserCamera() {
    stopLiveDecode();
    if (browserStream) {
        for (const track of browserStream.getTracks()) track.stop();
        browserStream = null;
    }
    browserCamera.srcObject = null;
    browserCamera.hidden = true;
    cameraFeed.src = "";
    cameraFeed.hidden = true;
    feedPlaceholder.hidden = false;
    cameraState.dataset.state = "waiting";
    cameraLabel.textContent = "Caméra arrêtée";
    feedState.textContent = "Caméra arrêtée";
}

function showUploadedImagePreview(dataUrl, fileName) {
    stopLiveDecode();
    if (browserStream) {
        for (const track of browserStream.getTracks()) track.stop();
        browserStream = null;
    }
    browserCamera.srcObject = null;
    browserCamera.hidden = true;
    cameraFeed.src = dataUrl;
    cameraFeed.alt = `Aperçu de l'image chargée : ${fileName}`;
    cameraFeed.hidden = false;
    feedPlaceholder.hidden = true;
    cameraState.dataset.state = "waiting";
    cameraLabel.textContent = "Image chargée";
    feedState.textContent = "Aperçu de l'image";
}

async function refreshState() {
    try {
        const response = await fetch("/api/state", { cache: "no-store" });
        const state = await readJson(response);
        if (!response.ok) {
            showError(state.message || "Le serveur est injoignable");
            return;
        }
        if (!browserStream) {
            cameraFeed.hidden = true;
        }
        startButton.disabled = state.scanning || !!browserStream;
        stopButton.disabled = !state.scanning && !browserStream;
    } catch {
        cameraState.dataset.state = "waiting";
        cameraLabel.textContent = "Serveur injoignable";
        startButton.disabled = true;
        showError("Le serveur est injoignable");
    }
}

async function loadHistory() {
    const parameters = new URLSearchParams({ page: String(historyPage), taillePage: "20" });
    if (historySearch.value.trim()) parameters.set("valeur", historySearch.value.trim());
    if (historyType.value) parameters.set("type", historyType.value);

    historyError.hidden = true;
    try {
        const response = await fetch(`/api/codes?${parameters}`, { cache: "no-store" });
        const data = await readJson(response);
        if (!response.ok) {
            historyError.textContent = data.message || "Recherche impossible";
            historyError.hidden = false;
            historyList.textContent = "";
            return;
        }
        if (!data.items || data.items.length === 0) {
            historyList.textContent = "Aucun résultat";
        } else {
            historyList.replaceChildren();
            for (const item of data.items) {
                const row = document.createElement("article");
                row.className = "history-item";
                const date = new Date(item.dateUtc).toLocaleString("fr-FR");
                row.innerHTML = '<span class="history-type"></span><span class="history-value"></span><time></time><span class="history-count"></span>';
                row.querySelector(".history-type").textContent = item.type;
                row.querySelector(".history-value").textContent = item.valeur;
                row.querySelector("time").textContent = date;
                row.querySelector(".history-count").textContent = `${item.compteurLectures} lecture(s)`;
                historyList.appendChild(row);
            }
        }
        historyPageLabel.textContent = `Page ${data.page} / ${Math.max(data.totalPages, 1)}`;
        historyPrev.disabled = data.page <= 1;
        historyNext.disabled = data.page >= data.totalPages;
    } catch {
        historyError.textContent = "Le serveur est injoignable";
        historyError.hidden = false;
    }
}

startButton.addEventListener("click", async () => {
    currentResult = "";
    recordedResult = "";
    resultValue.textContent = "Autorisation caméra en cours…";
    resultType.textContent = "SCAN ACTIF";
    resultType.classList.remove("has-result");
    copyButton.disabled = true;

    try {
        const response = await fetch("/api/start", { method: "POST" });
        const data = await readJson(response);
        if (!response.ok) {
            showError(data.message || "Scan indisponible");
            return;
        }
    } catch {
        showError("Le serveur est injoignable");
        return;
    }

    await startBrowserCamera();
    await refreshState();
});

stopButton.addEventListener("click", async () => {
    stopBrowserCamera();
    try {
        await fetch("/api/stop", { method: "POST" });
    } catch {
        showError("Le serveur est injoignable");
    }
    await refreshState();
});

photoInput.addEventListener("change", async () => {
    const file = photoInput.files?.[0];
    if (!file) return;
    if (!file.type.startsWith("image/")) {
        showError("Sélectionnez une image valide.");
        photoInput.value = "";
        return;
    }
    if (file.size > 4_000_000) {
        showError("Image trop volumineuse (4 Mo maximum).");
        photoInput.value = "";
        return;
    }
    stopLiveDecode();
    if (browserStream) {
        for (const track of browserStream.getTracks()) track.stop();
        browserStream = null;
    }
    browserCamera.srcObject = null;
    browserCamera.hidden = true;

    try {
        await fetch("/api/stop", { method: "POST" });
    } catch {
        // La prévisualisation reste utilisable même si l'arrêt du flux échoue.
    }
    await refreshState();

    cameraState.dataset.state = "waiting";
    cameraLabel.textContent = "Analyse de l'image";
    const reader = new FileReader();
    reader.onload = () => {
        showUploadedImagePreview(reader.result, file.name);
        scanState.textContent = "Analyse de l'image…";
        decodeImage(reader.result);
    };
    reader.readAsDataURL(file);
    photoInput.value = "";
});

copyButton.addEventListener("click", async () => {
    if (!currentResult) return;
    await navigator.clipboard.writeText(currentResult);
    copyButton.dataset.copied = "true";
    window.setTimeout(() => delete copyButton.dataset.copied, 1200);
});

historyRefresh.addEventListener("click", () => {
    historyPage = 1;
    loadHistory();
});
historySearch.addEventListener("keydown", event => {
    if (event.key === "Enter") {
        historyPage = 1;
        loadHistory();
    }
});
historyPrev.addEventListener("click", () => {
    if (historyPage > 1) {
        historyPage -= 1;
        loadHistory();
    }
});
historyNext.addEventListener("click", () => {
    historyPage += 1;
    loadHistory();
});

refreshState();
loadHistory();
