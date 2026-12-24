"use strict";

const subjectColors = {
    coral: "#c8664d", violet: "#7058a7", rose: "#b65070", amber: "#b27721",
    blue: "#396da6", slate: "#596d7d", plum: "#8a4f86", teal: "#16877b",
    gold: "#a87d19", cyan: "#297b91",
};

const elements = {
    playerOne: document.querySelector("#player-one"),
    playerTwo: document.querySelector("#player-two"),
    scoreOne: document.querySelector("#score-one"),
    scoreTwo: document.querySelector("#score-two"),
    subjectBadge: document.querySelector("#subject-badge"),
    subjectName: document.querySelector("#subject-name"),
    questionNumber: document.querySelector("#question-number"),
    bankCount: document.querySelector("#bank-count"),
    questionAccent: document.querySelector("#question-accent"),
    questionTopic: document.querySelector("#question-topic"),
    questionText: document.querySelector("#question-text"),
    waitingState: document.querySelector("#waiting-state"),
    waitingCopy: document.querySelector("#waiting-copy"),
    answerForm: document.querySelector("#answer-form"),
    answeringPlayer: document.querySelector("#answering-player"),
    answerInput: document.querySelector("#answer-input"),
    answerButton: document.querySelector("#answer-button"),
    answerError: document.querySelector("#answer-error"),
    feedback: document.querySelector("#feedback"),
    feedbackTitle: document.querySelector("#feedback-title"),
    feedbackAnswer: document.querySelector("#feedback-answer"),
    nextQuestion: document.querySelector("#next-question"),
    resetMatch: document.querySelector("#reset-match"),
    toast: document.querySelector("#toast"),
};

let state = null;
let busy = false;
let toastTimer = null;

document.addEventListener("DOMContentLoaded", initialize);

async function initialize() {
    bindEvents();
    await updateState("/api/head-to-head/state");
}

function bindEvents() {
    document.addEventListener("keydown", handleKeyDown);
    elements.playerOne.addEventListener("click", () => buzz(1));
    elements.playerTwo.addEventListener("click", () => buzz(2));
    elements.answerForm.addEventListener("submit", submitAnswer);
    elements.nextQuestion.addEventListener("click", nextQuestion);
    elements.resetMatch.addEventListener("click", resetMatch);
}

function handleKeyDown(event) {
    const key = event.key.toLowerCase();
    if (key === "enter" && state?.answered) {
        event.preventDefault();
        nextQuestion();
        return;
    }
    if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) return;
    if (key === "a" || key === "l") {
        event.preventDefault();
        buzz(key === "a" ? 1 : 2);
    } else if (key === "q" || key === "p") {
        event.preventDefault();
        pass(key === "q" ? 1 : 2);
    }
}

async function buzz(player) {
    if (busy || state?.buzzed_player || state?.answered || state?.passed_players?.[String(player)]) return;
    await updateState("/api/head-to-head/buzz", { player });
    elements.answerInput.focus({ preventScroll: true });
}

async function pass(player) {
    if (busy || state?.buzzed_player || state?.answered || state?.passed_players?.[String(player)]) return;
    await updateState("/api/head-to-head/pass", { player });
}

async function submitAnswer(event) {
    event.preventDefault();
    const answer = elements.answerInput.value.trim();
    if (!answer) {
        showError("Type an answer before submitting.");
        return;
    }
    await updateState("/api/head-to-head/answer", { answer });
}

async function nextQuestion() {
    await updateState("/api/head-to-head/next", {});
}

async function resetMatch() {
    await updateState("/api/head-to-head/reset", {});
}

async function updateState(url, body) {
    if (busy) return;
    busy = true;
    setControlsDisabled(true);
    try {
        const options = body === undefined ? {} : { method: "POST", body: JSON.stringify(body) };
        const response = await fetch(url, {
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            ...options,
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.error || `Request failed (${response.status}).`);
        const questionChanged = state?.question?.id !== payload.question?.id;
        state = payload;
        render(questionChanged);
    } catch (error) {
        showToast(error.message || "The match could not be updated.");
    } finally {
        busy = false;
        setControlsDisabled(false);
    }
}

function render(questionChanged) {
    const question = state.question;
    const color = subjectColors[question.color] || subjectColors.slate;
    elements.scoreOne.textContent = formatScore(state.scores["1"]);
    elements.scoreTwo.textContent = formatScore(state.scores["2"]);
    elements.subjectBadge.textContent = question.subject_code;
    elements.subjectBadge.style.setProperty("--subject-color", color);
    elements.subjectName.textContent = question.subject;
    elements.questionNumber.textContent = `Question ${state.question_number}`;
    elements.bankCount.textContent = `${state.question_bank_size.toLocaleString()}-question bank`;
    elements.questionAccent.style.setProperty("--subject-color", color);
    elements.questionTopic.textContent = question.topic || "Practice question";
    elements.questionText.textContent = question.question;

    const passedOne = state.passed_players["1"];
    const passedTwo = state.passed_players["2"];
    elements.playerOne.classList.toggle("buzzed", state.buzzed_player === 1);
    elements.playerTwo.classList.toggle("buzzed", state.buzzed_player === 2);
    elements.playerOne.classList.toggle("passed", passedOne);
    elements.playerTwo.classList.toggle("passed", passedTwo);

    if (questionChanged) elements.answerInput.value = "";
    elements.answerError.hidden = true;
    elements.feedback.hidden = !state.answered;
    elements.answerForm.hidden = !state.buzzed_player || state.answered;
    elements.waitingState.hidden = Boolean(state.buzzed_player) || state.answered;

    if (!state.buzzed_player && !state.answered) {
        elements.waitingCopy.textContent = passedOne
            ? "Player 1 passed — waiting for Player 2…"
            : passedTwo
                ? "Player 2 passed — waiting for Player 1…"
                : "Waiting for a buzz…";
    }
    if (state.buzzed_player && !state.answered) {
        elements.answeringPlayer.textContent = `Player ${state.buzzed_player}`;
    }
    if (state.answered) {
        const result = state.result;
        elements.feedback.classList.toggle("incorrect", !result.correct);
        elements.feedbackTitle.textContent = result.correct
            ? `Player ${result.player} is correct · +5`
            : `Player ${result.player} is incorrect · −5`;
        elements.feedbackAnswer.textContent = result.correct
            ? `Answer: ${result.answer}`
            : `Correct answer: ${result.answer}`;
        elements.nextQuestion.focus({ preventScroll: true });
    }
}

function setControlsDisabled(disabled) {
    const locked = state?.buzzed_player || state?.answered;
    elements.playerOne.disabled = disabled || Boolean(locked) || Boolean(state?.passed_players?.["1"]);
    elements.playerTwo.disabled = disabled || Boolean(locked) || Boolean(state?.passed_players?.["2"]);
    elements.answerButton.disabled = disabled;
    elements.nextQuestion.disabled = disabled;
    elements.resetMatch.disabled = disabled;
}

function formatScore(score) {
    if (score > 0) return `+${score}`;
    if (score < 0) return `−${Math.abs(score)}`;
    return "0";
}

function showError(message) {
    elements.answerError.textContent = message;
    elements.answerError.hidden = false;
    elements.answerInput.focus();
}

function showToast(message) {
    window.clearTimeout(toastTimer);
    elements.toast.textContent = message;
    elements.toast.hidden = false;
    toastTimer = window.setTimeout(() => { elements.toast.hidden = true; }, 4200);
}
