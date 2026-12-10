const cameraFeed = document.querySelector("#camera-feed");
const feedPlaceholder = document.querySelector("#feed-placeholder");
const feedState = document.querySelector("#feed-state");
const cameraState = document.querySelector("#camera-state");
const cameraLabel = document.querySelector("#camera-label");
const scanState = document.querySelector("#scan-state");
const startButton = document.querySelector("#start-button");
const stopButton = document.querySelector("#stop-button");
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

async function refreshState() {
    try {
        const response = await fetch("/api/state", { cache: "no-store" });
        const state = await readJson(response);
        if (!response.ok) {
            showError(state.message || "Le serveur est injoignable");
            return;
        }

        cameraFeed.hidden = !state.cameraReady;
        feedPlaceholder.hidden = state.cameraReady;
        feedState.textContent = state.scanning ? "Ouverture de la caméra" : "Caméra arrêtée";
        cameraState.dataset.state = state.cameraReady ? "ready" : "waiting";
        cameraLabel.textContent = state.cameraReady ? "Caméra connectée" : "Caméra arrêtée";
        scanState.textContent = state.scanning
            ? state.cameraReady ? "Lecture en cours" : "Ouverture caméra"
            : state.result ? "Code détecté" : "Prêt à scanner";
        startButton.disabled = !state.canStart;
        stopButton.disabled = !state.scanning;

        if (state.result?.error) {
            showError(state.result.error.message);
        }

        const value = state.result?.valeur;
        if (value && value !== currentResult) {
            currentResult = value;
            resultValue.textContent = value;
            resultType.textContent = state.result.type.toLocaleUpperCase("fr-FR");
            resultType.classList.add("has-result");
            copyButton.disabled = false;
            scanState.textContent = "Code détecté";

            if (value !== recordedResult) {
                recordedResult = value;
                fetch("/api/codes", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ type: state.result.type, value })
                }).then(async response => {
                    const data = await readJson(response);
                    if (!response.ok) showError(data.message || "Enregistrement impossible");
                    await loadHistory();
                }).catch(() => showError("Le serveur est injoignable"));
            }
        }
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
                row.innerHTML = `<span class="history-type">${item.type}</span><span class="history-value"></span><time>${date}</time><span class="history-count">${item.compteurLectures} lecture(s)</span>`;
                row.querySelector(".history-value").textContent = item.valeur;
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
    startButton.disabled = true;
    currentResult = "";
    recordedResult = "";
    resultValue.textContent = "Recherche en cours…";
    resultType.textContent = "SCAN ACTIF";
    resultType.classList.remove("has-result");
    copyButton.disabled = true;
    try {
        const response = await fetch("/api/start", { method: "POST" });
        const data = await readJson(response);
        if (!response.ok) showError(data.message || "Scan indisponible");
        await refreshState();
    } catch {
        showError("Le serveur est injoignable");
    }
});

stopButton.addEventListener("click", async () => {
    stopButton.disabled = true;
    try {
        const response = await fetch("/api/stop", { method: "POST" });
        const data = await readJson(response);
        if (!response.ok) showError(data.message || "Arrêt impossible");
        await refreshState();
        if (!currentResult) {
            resultValue.textContent = "Le résultat apparaîtra ici.";
            resultType.textContent = "AUCUNE LECTURE";
        }
    } catch {
        showError("Le serveur est injoignable");
    }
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

cameraFeed.addEventListener("load", () => {
    feedPlaceholder.hidden = true;
});
cameraFeed.addEventListener("error", () => {
    feedPlaceholder.hidden = false;
});

refreshState();
loadHistory();
window.setInterval(refreshState, 700);
