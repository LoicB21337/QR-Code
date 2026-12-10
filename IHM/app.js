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

let currentResult = "";

cameraFeed.addEventListener("load", () => {
    feedPlaceholder.hidden = true;
});

cameraFeed.addEventListener("error", () => {
    feedPlaceholder.hidden = false;
});

async function refreshState() {
    try {
        const response = await fetch("/api/state", { cache: "no-store" });
        const state = await response.json();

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

        if (state.result && state.result.value !== currentResult) {
            currentResult = state.result.value;
            resultValue.textContent = currentResult;
            resultType.textContent = state.result.type.toLocaleUpperCase("fr-FR");
            resultType.classList.add("has-result");
            copyButton.disabled = false;
            scanState.textContent = "Code détecté";
        }
    } catch {
        cameraState.dataset.state = "waiting";
        cameraLabel.textContent = "Connexion au serveur";
        startButton.disabled = true;
    }
}

startButton.addEventListener("click", async () => {
    startButton.disabled = true;
    currentResult = "";
    resultValue.textContent = "Recherche en cours…";
    resultType.textContent = "SCAN ACTIF";
    resultType.classList.remove("has-result");
    copyButton.disabled = true;
    try {
        const response = await fetch("/api/start", { method: "POST" });
        if (!response.ok) throw new Error("Scan indisponible");
        await refreshState();
    } catch {
        scanState.textContent = "Prêt à scanner";
    }
});

stopButton.addEventListener("click", async () => {
    stopButton.disabled = true;
    try {
        await fetch("/api/stop", { method: "POST" });
        await refreshState();
        if (!currentResult) {
            resultValue.textContent = "Le résultat apparaîtra ici.";
            resultType.textContent = "AUCUNE LECTURE";
        }
    } catch {
        scanState.textContent = "Prêt à scanner";
    }
});

copyButton.addEventListener("click", async () => {
    if (!currentResult) return;
    await navigator.clipboard.writeText(currentResult);
    copyButton.dataset.copied = "true";
    window.setTimeout(() => delete copyButton.dataset.copied, 1200);
});

refreshState();
window.setInterval(refreshState, 700);