"use strict";

const subjectColors = {
    coral: "#c8664d",
    violet: "#7058a7",
    rose: "#b65070",
    amber: "#b27721",
    blue: "#396da6",
    slate: "#596d7d",
    plum: "#8a4f86",
    teal: "#16877b",
    gold: "#a87d19",
    cyan: "#297b91",
};

const elements = {
    welcomeView: document.querySelector("#welcome-view"),
    gameView: document.querySelector("#game-view"),
    startForm: document.querySelector("#start-form"),
    startButton: document.querySelector("#start-button"),
    startError: document.querySelector("#start-error"),
    playerName: document.querySelector("#player-name"),
    subjectGrid: document.querySelector("#subject-grid"),
    selectAll: document.querySelector("#select-all"),
    selectNone: document.querySelector("#select-none"),
    headerNewRun: document.querySelector("#header-new-run"),
    railNewRun: document.querySelector("#rail-new-run"),
    playerAvatar: document.querySelector("#player-avatar"),
    playerDisplay: document.querySelector("#player-display"),
    scoreValue: document.querySelector("#score-value"),
    correctCount: document.querySelector("#correct-count"),
    incorrectCount: document.querySelector("#incorrect-count"),
    accuracyValue: document.querySelector("#accuracy-value"),
    streakValue: document.querySelector("#streak-value"),
    subjectBadge: document.querySelector("#subject-badge"),
    subjectName: document.querySelector("#subject-name"),
    sourceLabel: document.querySelector("#source-label"),
    questionCard: document.querySelector(".question-card"),
    questionTopic: document.querySelector("#question-topic"),
    questionText: document.querySelector("#question-text"),
    accentNotice: document.querySelector("#accent-notice"),
    readingSpeed: document.querySelector("#reading-speed"),
    revealToggle: document.querySelector("#reveal-toggle"),
    answerForm: document.querySelector("#answer-form"),
    answerInput: document.querySelector("#answer-input"),
    spellingMode: document.querySelector("#spelling-mode"),
    answerButton: document.querySelector("#answer-button"),
    passButton: document.querySelector("#pass-button"),
    answerError: document.querySelector("#answer-error"),
    feedbackCard: document.querySelector("#feedback-card"),
    feedbackIcon: document.querySelector("#feedback-icon"),
    feedbackTitle: document.querySelector("#feedback-title"),
    feedbackAnswer: document.querySelector("#feedback-answer"),
    acceptedLine: document.querySelector("#accepted-line"),
    nextButton: document.querySelector("#next-button"),
    topPlayerCards: [...document.querySelectorAll("[data-top-player]")],
    leaderboardList: document.querySelector("#leaderboard-list"),
    leaderboardEmpty: document.querySelector("#leaderboard-empty"),
    toast: document.querySelector("#toast"),
};

let appState = null;
let displayedQuestionId = null;
let revealParts = [];
let revealIndex = 0;
let revealTimer = null;
let toastTimer = null;

document.addEventListener("DOMContentLoaded", initialize);

async function initialize() {
    restorePreferences();
    bindEvents();
    try {
        appState = await apiRequest("/api/state");
        renderState({ forceQuestion: true });
        if (appState.active) {
            showToast(`Welcome back, ${appState.player_name}. Your ${formatScore(appState.score)} score was restored.`);
        }
    } catch (error) {
        showToast(error.message || "The practice site could not be loaded.");
    }
}

function bindEvents() {
    elements.startForm.addEventListener("submit", startPractice);
    elements.answerForm.addEventListener("submit", submitAnswer);
    elements.passButton.addEventListener("click", passQuestion);
    elements.nextButton.addEventListener("click", moveNext);
    elements.selectAll.addEventListener("click", () => setAllSubjects(true));
    elements.selectNone.addEventListener("click", () => setAllSubjects(false));
    elements.headerNewRun.addEventListener("click", showSetup);
    elements.railNewRun.addEventListener("click", showSetup);
    elements.revealToggle.addEventListener("click", revealAll);
    elements.readingSpeed.addEventListener("change", updateReadingSpeed);
    document.addEventListener("keydown", handleGlobalKeyboard);
}

function restorePreferences() {
    const savedName = window.localStorage.getItem("cac-player-name");
    const savedSpeed = window.localStorage.getItem("cac-reading-speed");
    if (savedName) elements.playerName.value = savedName;
    if (savedSpeed && [...elements.readingSpeed.options].some((option) => option.value === savedSpeed)) {
        elements.readingSpeed.value = savedSpeed;
    }
}

function setAllSubjects(checked) {
    elements.subjectGrid.querySelectorAll('input[type="checkbox"]').forEach((input) => {
        input.checked = checked;
    });
    hideError(elements.startError);
}

async function startPractice(event) {
    event.preventDefault();
    hideError(elements.startError);
    const playerName = elements.playerName.value.trim();
    const subjects = [...elements.subjectGrid.querySelectorAll('input[type="checkbox"]:checked')]
        .map((input) => input.value);

    if (!playerName) {
        showError(elements.startError, "Enter a player or team name.");
        elements.playerName.focus();
        return;
    }
    if (subjects.length === 0) {
        showError(elements.startError, "Choose at least one subject.");
        return;
    }

    setLoading(elements.startButton, true, "Starting…");
    try {
        appState = await apiRequest("/api/session", {
            method: "POST",
            body: JSON.stringify({ player_name: playerName, subjects }),
        });
        window.localStorage.setItem("cac-player-name", playerName);
        displayedQuestionId = null;
        renderState({ forceQuestion: true });
        window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (error) {
        showError(elements.startError, error.message);
    } finally {
        setLoading(elements.startButton, false);
    }
}

async function submitAnswer(event) {
    event.preventDefault();
    hideError(elements.answerError);
    const answer = elements.answerInput.value.trim();
    if (!answer) {
        showError(elements.answerError, "Type an answer before submitting.");
        elements.answerInput.focus();
        return;
    }

    stopReveal();
    elements.passButton.disabled = true;
    setLoading(elements.answerButton, true, "Scoring…");
    try {
        appState = await apiRequest("/api/answer", {
            method: "POST",
            body: JSON.stringify({ answer }),
        });
        renderState();
        elements.nextButton.focus({ preventScroll: true });
    } catch (error) {
        showError(elements.answerError, error.message);
        elements.answerInput.disabled = false;
        elements.passButton.disabled = false;
        elements.answerInput.focus();
    } finally {
        setLoading(elements.answerButton, false);
    }
}

async function passQuestion() {
    hideError(elements.answerError);
    stopReveal();
    elements.answerInput.disabled = true;
    elements.answerButton.disabled = true;
    setLoading(elements.passButton, true, "Passing…");
    try {
        appState = await apiRequest("/api/pass", { method: "POST", body: "{}" });
        renderState();
        elements.nextButton.focus({ preventScroll: true });
    } catch (error) {
        showError(elements.answerError, error.message);
        elements.answerInput.disabled = false;
        elements.answerButton.disabled = false;
        elements.answerInput.focus();
    } finally {
        setLoading(elements.passButton, false);
    }
}

async function moveNext() {
    setLoading(elements.nextButton, true, "Loading…");
    try {
        appState = await apiRequest("/api/next", { method: "POST", body: "{}" });
        renderState({ forceQuestion: true });
    } catch (error) {
        showToast(error.message);
    } finally {
        setLoading(elements.nextButton, false);
    }
}

function showSetup() {
    stopReveal();
    elements.gameView.hidden = true;
    elements.welcomeView.hidden = false;
    elements.headerNewRun.hidden = true;
    if (appState?.player_name) elements.playerName.value = appState.player_name;
    if (appState?.selected_subjects) {
        const selected = new Set(appState.selected_subjects);
        elements.subjectGrid.querySelectorAll('input[type="checkbox"]').forEach((input) => {
            input.checked = selected.has(input.value);
        });
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
    window.setTimeout(() => elements.playerName.focus(), 180);
}

function renderState(options = {}) {
    renderLeaderboard(appState?.leaderboard || []);
    if (!appState?.active) {
        elements.welcomeView.hidden = false;
        elements.gameView.hidden = true;
        elements.headerNewRun.hidden = true;
        return;
    }

    elements.welcomeView.hidden = true;
    elements.gameView.hidden = false;
    elements.headerNewRun.hidden = false;
    renderScore();

    const questionChanged = displayedQuestionId !== appState.question.id;
    if (questionChanged || options.forceQuestion) {
        displayedQuestionId = appState.question.id;
        renderQuestion();
    }
    if (appState.answered) {
        revealAll();
        renderFeedback();
    } else {
        renderAnswerForm();
    }
}

function renderScore() {
    const name = appState.player_name || "Team";
    elements.playerDisplay.textContent = name;
    elements.playerAvatar.textContent = (name.match(/[\p{L}\p{N}]/u)?.[0] || "T").toUpperCase();
    elements.scoreValue.textContent = formatScore(appState.score);
    elements.scoreValue.classList.toggle("negative", appState.score < 0);
    elements.correctCount.textContent = String(appState.correct);
    elements.incorrectCount.textContent = String(appState.incorrect);
    elements.accuracyValue.textContent = `${appState.accuracy}%`;
    elements.streakValue.textContent = String(appState.streak);
}

function renderQuestion() {
    stopReveal();
    const question = appState.question;
    const color = subjectColors[question.color] || subjectColors.slate;
    elements.subjectBadge.textContent = question.subject_code;
    elements.subjectBadge.style.setProperty("--subject-color", color);
    elements.subjectName.textContent = question.subject;
    elements.sourceLabel.textContent = question.source_label;
    elements.questionTopic.textContent = question.topic || "Practice question";
    elements.questionCard.style.setProperty("--subject-color", color);
    elements.accentNotice.hidden = !question.requires_accents;
    const spellingAssistance = question.subject_code !== "FL";
    elements.answerInput.spellcheck = spellingAssistance;
    elements.answerInput.setAttribute("autocorrect", spellingAssistance ? "on" : "off");
    elements.spellingMode.textContent = spellingAssistance
        ? "Minor spelling errors are accepted."
        : "Foreign-language spelling and accents are graded exactly.";
    elements.answerInput.value = "";
    elements.answerInput.disabled = false;
    elements.answerButton.disabled = false;
    elements.passButton.disabled = false;
    elements.feedbackCard.hidden = true;
    elements.answerForm.hidden = false;
    hideError(elements.answerError);
    startReveal(question.question);
    window.setTimeout(() => elements.answerInput.focus({ preventScroll: true }), 120);
}

function renderAnswerForm() {
    elements.feedbackCard.hidden = true;
    elements.answerForm.hidden = false;
    elements.answerInput.disabled = false;
    elements.passButton.disabled = false;
}

function renderFeedback() {
    const result = appState.result;
    const outcome = result.outcome || (result.correct ? "correct" : "incorrect");
    const passed = outcome === "passed";
    elements.answerInput.disabled = true;
    elements.answerButton.disabled = true;
    elements.passButton.disabled = true;
    elements.answerForm.hidden = true;
    elements.feedbackCard.hidden = false;
    elements.feedbackCard.classList.toggle("incorrect", outcome === "incorrect");
    elements.feedbackCard.classList.toggle("passed", passed);
    elements.feedbackIcon.textContent = passed ? "↷" : result.correct ? "✓" : "×";

    elements.feedbackTitle.replaceChildren();
    const title = passed ? "Passed " : result.correct ? "Correct " : "Incorrect ";
    elements.feedbackTitle.append(document.createTextNode(title));
    const delta = document.createElement("strong");
    delta.textContent = result.delta > 0 ? `+${result.delta}` : result.delta < 0 ? `−${Math.abs(result.delta)}` : "0";
    elements.feedbackTitle.append(delta);

    elements.feedbackAnswer.replaceChildren();
    elements.feedbackAnswer.append(document.createTextNode(result.correct ? "Answer: " : "Correct answer: "));
    const answer = document.createElement("strong");
    answer.textContent = result.answer;
    elements.feedbackAnswer.append(answer);

    const aliases = result.accepted_answers || [];
    elements.acceptedLine.hidden = aliases.length === 0;
    elements.acceptedLine.textContent = aliases.length ? `Also accepted: ${aliases.join(" · ")}` : "";
}

function startReveal(text) {
    stopReveal();
    revealParts = text.match(/\S+\s*/g) || [text];
    revealIndex = 0;
    elements.questionText.textContent = "";
    elements.questionText.classList.remove("reveal-complete");
    elements.revealToggle.textContent = "Reveal all";

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        revealAll();
        return;
    }
    revealNextPart();
    revealTimer = window.setInterval(revealNextPart, Number(elements.readingSpeed.value));
}

function revealNextPart() {
    if (revealIndex >= revealParts.length) {
        finishReveal();
        return;
    }
    elements.questionText.textContent += revealParts[revealIndex];
    revealIndex += 1;
}

function revealAll() {
    if (!appState?.question) return;
    stopReveal();
    revealIndex = revealParts.length;
    elements.questionText.textContent = appState.question.question;
    elements.questionText.classList.add("reveal-complete");
    elements.revealToggle.textContent = "Revealed";
}

function finishReveal() {
    stopReveal();
    elements.questionText.classList.add("reveal-complete");
    elements.revealToggle.textContent = "Revealed";
}

function stopReveal() {
    if (revealTimer !== null) {
        window.clearInterval(revealTimer);
        revealTimer = null;
    }
}

function updateReadingSpeed() {
    window.localStorage.setItem("cac-reading-speed", elements.readingSpeed.value);
    if (revealTimer !== null) {
        stopReveal();
        revealTimer = window.setInterval(revealNextPart, Number(elements.readingSpeed.value));
    }
}

function renderLeaderboard(rows) {
    const leader = rows[0] || null;
    for (const card of elements.topPlayerCards) {
        card.hidden = !leader;
        card.classList.toggle("current", Boolean(leader?.is_current));
        if (!leader) continue;
        card.querySelector("[data-top-name]").textContent = leader.player_name;
        card.querySelector("[data-top-score]").textContent = `${formatScore(leader.score)} pts`;
        card.querySelector("[data-top-record]").textContent =
            `${leader.correct} correct · best streak ${leader.best_streak}`;
    }

    elements.leaderboardList.replaceChildren();
    elements.leaderboardEmpty.hidden = rows.length > 0;
    for (const row of rows.slice(1)) {
        const item = document.createElement("li");
        item.className = `leaderboard-row${row.is_current ? " current" : ""}`;

        const rank = document.createElement("span");
        rank.className = "rank";
        rank.textContent = String(row.rank);

        const nameWrap = document.createElement("span");
        nameWrap.className = "leader-name";
        const name = document.createElement("strong");
        name.textContent = row.player_name;
        const record = document.createElement("span");
        record.textContent = `${row.correct} correct · ${row.incorrect} incorrect`;
        nameWrap.append(name, record);

        const score = document.createElement("span");
        score.className = `leader-score${row.score < 0 ? " negative" : ""}`;
        score.textContent = formatScore(row.score);

        item.append(rank, nameWrap, score);
        elements.leaderboardList.append(item);
    }
}

function handleGlobalKeyboard(event) {
    if (event.key !== "Enter" || !appState?.active || !appState.answered) return;
    if (event.target === elements.nextButton || event.target?.closest?.("button")) return;
    event.preventDefault();
    moveNext();
}

function formatScore(score) {
    if (score > 0) return `+${score}`;
    if (score < 0) return `−${Math.abs(score)}`;
    return "0";
}

function showError(element, message) {
    element.textContent = message;
    element.hidden = false;
}

function hideError(element) {
    element.hidden = true;
    element.textContent = "";
}

function setLoading(button, loading, label = "Loading…") {
    if (loading) {
        button.dataset.originalHtml = button.innerHTML;
        button.textContent = label;
        button.disabled = true;
    } else {
        if (button.dataset.originalHtml) button.innerHTML = button.dataset.originalHtml;
        button.disabled = false;
    }
}

function showToast(message) {
    window.clearTimeout(toastTimer);
    elements.toast.textContent = message;
    elements.toast.hidden = false;
    toastTimer = window.setTimeout(() => {
        elements.toast.hidden = true;
    }, 4200);
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        credentials: "same-origin",
        ...options,
    });
    let payload;
    try {
        payload = await response.json();
    } catch {
        payload = {};
    }
    if (!response.ok) {
        throw new Error(payload.error || `Request failed (${response.status}).`);
    }
    return payload;
}
