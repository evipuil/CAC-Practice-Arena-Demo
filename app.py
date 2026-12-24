from __future__ import annotations

import json
import hashlib
import os
import re
import secrets
import sqlite3
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    current_app,
    g,
    has_app_context,
    jsonify,
    redirect,
    render_template,
    request,
    session,
)
from werkzeug.middleware.proxy_fix import ProxyFix

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # Local SQLite development does not require Postgres extras.
    psycopg = None
    dict_row = None


BASE_DIR = Path(__file__).resolve().parent
TRUE_ENV_VALUES = {"1", "true", "yes", "on"}
DEFAULT_DATABASE = (
    Path(os.environ.get("TMPDIR", "/tmp")) / "cac-scores.db"
    if os.environ.get("VERCEL")
    else BASE_DIR / "scores.db"
)


def env_flag(name: str, *, default: bool = False) -> bool:
    value = os.environ.get(name)
    return default if value is None else value.strip().lower() in TRUE_ENV_VALUES


def ssl_context_from_env() -> tuple[str, str] | None:
    certificate = os.environ.get("CAC_SSL_CERT")
    private_key = os.environ.get("CAC_SSL_KEY")
    if bool(certificate) != bool(private_key):
        raise RuntimeError("CAC_SSL_CERT and CAC_SSL_KEY must be set together.")
    return (certificate, private_key) if certificate and private_key else None
SUBJECT_ORDER = ["ART", "ENG", "FL", "HUM", "MATH", "MS", "MUS", "SCI", "SS", "TECH"]
SUBJECT_COLORS = {
    "ART": "coral",
    "ENG": "violet",
    "FL": "rose",
    "HUM": "amber",
    "MATH": "blue",
    "MS": "slate",
    "MUS": "plum",
    "SCI": "teal",
    "SS": "gold",
    "TECH": "cyan",
}
TRANSLATION = str.maketrans(
    {
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "−": "-",
        "–": "-",
        "—": "-",
        "×": "*",
        "÷": "/",
        "⁄": "/",
        "#": " sharp ",
        "♯": " sharp ",
        "♭": " flat ",
        "％": "%",
        "π": "pi",
    }
)
UNIT_ALIASES = {
    "%": "percent",
    "percent": "percent",
    "percentage": "percent",
    "degree": "degree",
    "degrees": "degree",
    "°": "degree",
    "°c": "celsius",
    "degree celsius": "celsius",
    "degrees celsius": "celsius",
    "celsius": "celsius",
    "°f": "fahrenheit",
    "degree fahrenheit": "fahrenheit",
    "degrees fahrenheit": "fahrenheit",
    "fahrenheit": "fahrenheit",
    "k": "kelvin",
    "kelvin": "kelvin",
    "kelvins": "kelvin",
    "radian": "radian",
    "radians": "radian",
    "unit": "unit",
    "units": "unit",
    "square unit": "square_unit",
    "square units": "square_unit",
    "cubic unit": "cubic_unit",
    "cubic units": "cubic_unit",
    "meter": "meter",
    "meters": "meter",
    "metre": "meter",
    "metres": "meter",
    "m": "meter",
    "centimeter": "centimeter",
    "centimeters": "centimeter",
    "centimetre": "centimeter",
    "centimetres": "centimeter",
    "cm": "centimeter",
    "millimeter": "millimeter",
    "millimeters": "millimeter",
    "mm": "millimeter",
    "kilometer": "kilometer",
    "kilometers": "kilometer",
    "kilometre": "kilometer",
    "kilometres": "kilometer",
    "km": "kilometer",
    "mile": "mile",
    "miles": "mile",
    "mi": "mile",
    "foot": "foot",
    "feet": "foot",
    "ft": "foot",
    "inch": "inch",
    "inches": "inch",
    "in": "inch",
    "second": "second",
    "seconds": "second",
    "s": "second",
    "sec": "second",
    "minute": "minute",
    "minutes": "minute",
    "min": "minute",
    "hour": "hour",
    "hours": "hour",
    "hr": "hour",
    "gram": "gram",
    "grams": "gram",
    "g": "gram",
    "kilogram": "kilogram",
    "kilograms": "kilogram",
    "kg": "kilogram",
    "liter": "liter",
    "liters": "liter",
    "litre": "liter",
    "litres": "liter",
    "l": "liter",
    "newton": "newton",
    "newtons": "newton",
    "n": "newton",
    "joule": "joule",
    "joules": "joule",
    "j": "joule",
    "watt": "watt",
    "watts": "watt",
    "w": "watt",
    "volt": "volt",
    "volts": "volt",
    "v": "volt",
    "ampere": "ampere",
    "amperes": "ampere",
    "amp": "ampere",
    "amps": "ampere",
    "a": "ampere",
    "hertz": "hertz",
    "hz": "hertz",
}
UNIT_SUFFIX = re.compile(
    r"(?i)\s*(%|°\s*[cf]|degrees?\s+(?:celsius|fahrenheit)|celsius|fahrenheit|"
    r"kelvins?|square\s+units?|cubic\s+units?|degrees?|radians?|"
    r"percent(?:age)?|units?|meters?|metres?|centimeters?|centimetres?|"
    r"millimeters?|kilometers?|kilometres?|miles?|feet|foot|inches?|"
    r"seconds?|minutes?|hours?|grams?|kilograms?|liters?|litres?|"
    r"newtons?|joules?|watts?|volts?|amperes?|amps?|hertz|hz|"
    r"cm|mm|km|mi|ft|in|sec|min|hr|kg|m|s|g|l|n|j|w|v|a|k)\s*$"
)

ANSWER_EQUIVALENCE_GROUPS = (
    ("Encomienda system", "Encomienda"),
    ("Domain Name System", "DNS"),
    ("demographic transition model", "demographic transition"),
    ("Indian Ocean trade network", "Indian Ocean trade"),
    ("Silk Road network", "Silk Road", "Silk Roads"),
    ("Impressionist movement", "Impressionism", "Impressionist"),
    ("Modernist movement", "Modernism"),
    ("Romantic movement", "Romanticism"),
    ("Enclosure movement", "Enclosure"),
    ("Inca Empire", "Incan Empire", "Inca"),
    ("Mongol Empire", "Mongols"),
    ("Ottoman Empire", "Ottomans"),
    ("Safavid Empire", "Safavids"),
    ("Mughal Empire", "Mughals"),
    ("Treaty of Versailles", "Versailles Treaty", "Versailles"),
    ("Le Châtelier's principle", "Le Chatelier's principle", "Le Chatelier principle"),
    ("Lenz's law", "Lenz law"),
    ("First Great Awakening", "Great Awakening"),
    ("United States", "U.S.", "US", "USA", "United States of America"),
    ("United Kingdom", "U.K.", "UK", "Great Britain", "Britain"),
    ("Soviet Union", "USSR", "Union of Soviet Socialist Republics"),
    ("gross domestic product", "GDP"),
    ("application programming interface", "API"),
    ("Internet Protocol address", "IP address"),
)


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    hosted_on_vercel = bool(os.environ.get("VERCEL"))
    force_https = env_flag("CAC_FORCE_HTTPS", default=hosted_on_vercel)
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=secrets.token_hex(32),
        DATABASE=str(BASE_DIR / "demo-scores.db"),
        DATABASE_URL=None,
        QUESTION_FILE=str(BASE_DIR / "data" / "questions.json"),
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        SESSION_COOKIE_NAME=os.environ.get("CAC_SESSION_COOKIE_NAME", "session"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=force_https,
        FORCE_HTTPS=force_https,
        TRUST_PROXY_HEADERS=env_flag("CAC_TRUST_PROXY_HEADERS", default=hosted_on_vercel),
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)

    if app.config["TRUST_PROXY_HEADERS"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    @app.before_request
    def enforce_https():
        if app.config["FORCE_HTTPS"] and not request.is_secure:
            return redirect(request.url.replace("http://", "https://", 1), code=308)
        return None

    @app.after_request
    def add_security_headers(response):
        if request.path.startswith("/api/"):
            response.cache_control.no_store = True
        if request.is_secure:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=63072000; includeSubDomains; preload",
            )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
        )
        content_security_policy = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        if request.is_secure:
            content_security_policy += "; upgrade-insecure-requests"
        response.headers.setdefault("Content-Security-Policy", content_security_policy)
        return response

    questions = load_questions(Path(app.config["QUESTION_FILE"]))
    app.extensions["questions"] = questions
    app.extensions["question_index"] = {question["id"]: question for question in questions}
    answer_vocabulary: dict[str, set[str]] = {}
    for question in questions:
        subject_code = str(question["subject_code"]).upper()
        subject_answers = answer_vocabulary.setdefault(subject_code, set())
        for accepted in question["accepted_answers"]:
            preserve_accents = bool(question.get("requires_accents"))
            subject_answers.add(normalize_answer(str(accepted), preserve_accents))
            if subject_code != "FL":
                subject_answers.update(
                    equivalent_answer_forms(str(accepted), preserve_accents)
                )
    app.extensions["answer_vocabulary"] = answer_vocabulary

    app.teardown_appcontext(close_db)

    @app.get("/")
    def index():
        metadata = question_metadata()
        return render_template("index.html", metadata=metadata)

    @app.get("/head-to-head")
    def head_to_head():
        metadata = question_metadata()
        return render_template("head_to_head.html", metadata=metadata)

    @app.get("/api/head-to-head/state")
    def head_to_head_state():
        return jsonify(head_to_head_payload())

    @app.post("/api/head-to-head/buzz")
    def head_to_head_buzz():
        ensure_head_to_head_state()
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or payload.get("player") not in (1, 2):
            return api_error("Player must be 1 or 2.", 400)
        player = int(payload["player"])
        if session.get("h2h_answered") or session.get("h2h_buzzed_player"):
            return api_error("This question is already locked.", 409)
        if player in session.get("h2h_passed_players", []):
            return api_error(f"Player {player} has already passed.", 409)
        session["h2h_buzzed_player"] = player
        return jsonify(head_to_head_payload())

    @app.post("/api/head-to-head/pass")
    def head_to_head_pass():
        ensure_head_to_head_state()
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or payload.get("player") not in (1, 2):
            return api_error("Player must be 1 or 2.", 400)
        player = int(payload["player"])
        if session.get("h2h_answered") or session.get("h2h_buzzed_player"):
            return api_error("A player has already buzzed.", 409)
        passed_players = [int(value) for value in session.get("h2h_passed_players", [])]
        if player in passed_players:
            return api_error(f"Player {player} has already passed.", 409)
        passed_players.append(player)
        if len(passed_players) == 2:
            choose_next_head_to_head_question()
        else:
            session["h2h_passed_players"] = passed_players
        return jsonify(head_to_head_payload())

    @app.post("/api/head-to-head/answer")
    def head_to_head_answer():
        ensure_head_to_head_state()
        if session.get("h2h_answered"):
            return api_error("This question has already been scored.", 409)
        buzzed_player = session.get("h2h_buzzed_player")
        if buzzed_player not in (1, 2):
            return api_error("A player must buzz before answering.", 409)
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not isinstance(payload.get("answer"), str):
            return api_error("Answer must be typed text.", 400)
        user_answer = payload["answer"].strip()
        if not user_answer:
            return api_error("Type an answer before submitting.", 400)
        if len(user_answer) > 300:
            return api_error("That answer is too long.", 400)

        question = current_head_to_head_question()
        if question is None:
            return api_error("The current question is unavailable. Reset the match.", 409)
        is_correct = answers_match(question, user_answer)
        delta = 5 if is_correct else -5
        scores = [int(value) for value in session.get("h2h_scores", [0, 0])]
        scores[int(buzzed_player) - 1] += delta
        session.update(
            h2h_scores=scores,
            h2h_answered=True,
            h2h_result={
                "correct": is_correct,
                "delta": delta,
                "player": int(buzzed_player),
                "user_answer": user_answer,
                "answer": question["answer"],
                "accepted_answers": display_aliases(question),
            },
        )
        return jsonify(head_to_head_payload())

    @app.post("/api/head-to-head/next")
    def head_to_head_next():
        ensure_head_to_head_state()
        if not session.get("h2h_answered"):
            return api_error("Answer the question before moving on.", 409)
        choose_next_head_to_head_question()
        return jsonify(head_to_head_payload())

    @app.post("/api/head-to-head/reset")
    def head_to_head_reset():
        for key in HEAD_TO_HEAD_SESSION_KEYS:
            session.pop(key, None)
        ensure_head_to_head_state()
        return jsonify(head_to_head_payload())

    @app.get("/api/state")
    def api_state():
        return jsonify(state_payload())

    @app.post("/api/session")
    def start_session():
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return api_error("Request body must be a JSON object.", 400)
        if not isinstance(payload.get("player_name", ""), str):
            return api_error("Player name must be text.", 400)
        player_name = clean_player_name(payload.get("player_name", ""))
        if not player_name:
            return api_error("Enter a player or team name (1–24 characters).", 400)

        available_codes = {question["subject_code"] for question in get_questions()}
        requested_codes = payload.get("subjects")
        if requested_codes is None:
            subject_codes = sorted(available_codes, key=subject_sort_key)
        elif not isinstance(requested_codes, list):
            return api_error("Subjects must be a list.", 400)
        else:
            subject_codes = sorted(
                {str(code).upper() for code in requested_codes} & available_codes,
                key=subject_sort_key,
            )
        if not subject_codes:
            return api_error("Choose at least one subject.", 400)

        existing_run_id = session.get("run_id")
        existing_player_name = clean_player_name(session.get("player_name", ""))
        if existing_run_id and existing_player_name.casefold() == player_name.casefold():
            hydrate_session_from_run()
            if session.get("run_id") == existing_run_id:
                session["subject_codes"] = subject_codes
                current = current_question()
                if (
                    current is None
                    or current["subject_code"] not in subject_codes
                    or session.get("answered")
                ):
                    choose_next_question()
                else:
                    persist_session_state()
                return jsonify(state_payload())

        run_id = secrets.token_urlsafe(12)
        now = database_timestamp()
        db = get_db()
        db.execute(
            """
            INSERT INTO practice_runs
                (id, player_name, score, correct, incorrect, streak, best_streak,
                 subject_codes, current_question_id, answered, last_result,
                 started_at, updated_at)
            VALUES (?, ?, 0, 0, 0, 0, 0, ?, NULL, 0, NULL, ?, ?)
            """,
            (run_id, player_name, json.dumps(subject_codes), now, now),
        )
        db.commit()

        session.clear()
        session.permanent = True
        session.update(
            run_id=run_id,
            player_name=player_name,
            started_at=now,
            score=0,
            correct=0,
            incorrect=0,
            streak=0,
            best_streak=0,
            subject_codes=subject_codes,
            answered=False,
        )
        choose_next_question()
        persist_session_state()
        return jsonify(state_payload()), 201

    @app.post("/api/answer")
    def submit_answer():
        if not session.get("run_id"):
            return api_error("Start a practice run first.", 409)
        hydrate_session_from_run()
        if session.get("answered"):
            return api_error("This question has already been completed. Move to the next question.", 409)

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return api_error("Request body must be a JSON object.", 400)
        if not isinstance(payload.get("answer"), str):
            return api_error("Answer must be typed text.", 400)
        user_answer = payload["answer"].strip()
        if not user_answer:
            return api_error("Type an answer before submitting.", 400)
        if len(user_answer) > 300:
            return api_error("That answer is too long.", 400)

        question = current_question()
        if question is None:
            return api_error("The current question is unavailable. Start a new run.", 409)

        is_correct = answers_match(question, user_answer)
        delta = 5 if is_correct else -5
        score = int(session.get("score", 0)) + delta
        correct = int(session.get("correct", 0)) + (1 if is_correct else 0)
        incorrect = int(session.get("incorrect", 0)) + (0 if is_correct else 1)
        streak = int(session.get("streak", 0)) + 1 if is_correct else 0
        best_streak = max(int(session.get("best_streak", 0)), streak)
        result = {
            "outcome": "correct" if is_correct else "incorrect",
            "correct": is_correct,
            "delta": delta,
            "user_answer": user_answer,
            "answer": question["answer"],
            "accepted_answers": display_aliases(question),
            "requires_accents": bool(question.get("requires_accents")),
        }
        session.update(
            score=score,
            correct=correct,
            incorrect=incorrect,
            streak=streak,
            best_streak=best_streak,
            answered=True,
            last_result=result,
        )

        persist_session_state()
        return jsonify(state_payload())

    @app.post("/api/pass")
    def pass_question():
        if not session.get("run_id"):
            return api_error("Start a practice run first.", 409)
        hydrate_session_from_run()
        if session.get("answered"):
            return api_error("This question has already been completed. Move to the next question.", 409)

        question = current_question()
        if question is None:
            return api_error("The current question is unavailable. Start a new run.", 409)

        result = {
            "outcome": "passed",
            "correct": None,
            "delta": 0,
            "user_answer": "",
            "answer": question["answer"],
            "accepted_answers": display_aliases(question),
            "requires_accents": bool(question.get("requires_accents")),
        }
        session.update(
            streak=0,
            answered=True,
            last_result=result,
        )

        persist_session_state()
        return jsonify(state_payload())

    @app.post("/api/next")
    def next_question():
        if not session.get("run_id"):
            return api_error("Start a practice run first.", 409)
        hydrate_session_from_run()
        if not session.get("answered"):
            return api_error("Submit an answer or pass before moving on.", 409)
        choose_next_question()
        return jsonify(state_payload())

    @app.get("/api/leaderboard")
    def leaderboard():
        return jsonify({"leaderboard": leaderboard_rows()})

    with app.app_context():
        init_db()

    return app


def load_questions(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise RuntimeError(
            f"Question bank not found at {path}. Run scripts/build_question_bank.py first."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise RuntimeError("Question bank must be a non-empty JSON array.")

    required = {
        "id",
        "type",
        "subject_code",
        "subject",
        "question",
        "answer",
        "accepted_answers",
        "requires_accents",
    }
    ids: set[str] = set()
    for position, question in enumerate(data):
        missing = required - set(question)
        if missing:
            raise RuntimeError(f"Question {position} is missing: {', '.join(sorted(missing))}")
        if question["id"] in ids:
            raise RuntimeError(f"Duplicate question id: {question['id']}")
        ids.add(question["id"])
        if not isinstance(question["accepted_answers"], list) or not question["accepted_answers"]:
            raise RuntimeError(f"Question {question['id']} needs at least one accepted answer.")
        if question["answer"] not in question["accepted_answers"]:
            question["accepted_answers"].insert(0, question["answer"])
        question["subject_code"] = str(question["subject_code"]).upper()
    return data


def get_questions() -> list[dict[str, Any]]:
    return current_app.extensions["questions"]


def get_question_index() -> dict[str, dict[str, Any]]:
    return current_app.extensions["question_index"]


def question_metadata() -> dict[str, Any]:
    questions = get_questions()
    counts: dict[str, dict[str, Any]] = {}
    years: list[int] = []
    for question in questions:
        code = question["subject_code"]
        counts.setdefault(
            code,
            {
                "code": code,
                "name": question["subject"],
                "count": 0,
                "color": SUBJECT_COLORS.get(code, "slate"),
            },
        )["count"] += 1
        year = (question.get("source") or {}).get("year")
        if isinstance(year, int):
            years.append(year)
    subjects = sorted(counts.values(), key=lambda item: subject_sort_key(item["code"]))
    return {
        "total": len(questions),
        "original": sum(question["type"] == "original" for question in questions),
        "generated": sum(question["type"] == "generated" for question in questions),
        "year_min": min(years) if years else None,
        "year_max": max(years) if years else None,
        "subjects": subjects,
    }


def subject_sort_key(code: str) -> tuple[int, str]:
    try:
        return SUBJECT_ORDER.index(code), code
    except ValueError:
        return len(SUBJECT_ORDER), code


def clean_player_name(value: Any) -> str:
    value = " ".join(str(value).split())
    value = "".join(character for character in value if unicodedata.category(character)[0] != "C")
    return value[:24] if 1 <= len(value) <= 24 else ""


class DatabaseConnection:
    def __init__(self, connection: Any, *, postgres: bool) -> None:
        self.connection = connection
        self.postgres = postgres

    def execute(self, statement: str, parameters: tuple[Any, ...] = ()):
        if self.postgres:
            statement = statement.replace("?", "%s")
        return self.connection.execute(statement, parameters)

    def commit(self) -> None:
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()


def get_db() -> DatabaseConnection:
    if "db" not in g:
        database_url = current_app.config.get("DATABASE_URL")
        if database_url:
            if psycopg is None:
                raise RuntimeError("Postgres support requires psycopg.")
            connection = psycopg.connect(database_url, row_factory=dict_row)
            g.db = DatabaseConnection(connection, postgres=True)
        else:
            database = Path(current_app.config["DATABASE"])
            database.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(database)
            connection.row_factory = sqlite3.Row
            g.db = DatabaseConnection(connection, postgres=False)
    return g.db


def close_db(_: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS practice_runs (
            id TEXT PRIMARY KEY,
            player_name TEXT NOT NULL,
            score INTEGER NOT NULL DEFAULT 0,
            correct INTEGER NOT NULL DEFAULT 0,
            incorrect INTEGER NOT NULL DEFAULT 0,
            streak INTEGER NOT NULL DEFAULT 0,
            best_streak INTEGER NOT NULL DEFAULT 0,
            subject_codes TEXT NOT NULL DEFAULT '[]',
            current_question_id TEXT,
            answered INTEGER NOT NULL DEFAULT 0,
            last_result TEXT,
            started_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS served_questions (
            run_id TEXT NOT NULL,
            question_id TEXT NOT NULL,
            question_family TEXT NOT NULL,
            prompt_key TEXT,
            times_served INTEGER NOT NULL DEFAULT 1,
            last_served_at TEXT NOT NULL,
            PRIMARY KEY (run_id, question_id)
        )
        """
    )
    db.execute(
        "CREATE INDEX IF NOT EXISTS served_questions_run_idx ON served_questions (run_id)"
    )
    required_columns = {
        "streak": "INTEGER NOT NULL DEFAULT 0",
        "subject_codes": "TEXT NOT NULL DEFAULT '[]'",
        "current_question_id": "TEXT",
        "answered": "INTEGER NOT NULL DEFAULT 0",
        "last_result": "TEXT",
    }
    if db.postgres:
        for column, definition in required_columns.items():
            db.execute(
                f"ALTER TABLE practice_runs ADD COLUMN IF NOT EXISTS {column} {definition}"
            )
    else:
        existing_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(practice_runs)").fetchall()
        }
        for column, definition in required_columns.items():
            if column not in existing_columns:
                db.execute(f"ALTER TABLE practice_runs ADD COLUMN {column} {definition}")
    if db.postgres:
        db.execute("ALTER TABLE served_questions ADD COLUMN IF NOT EXISTS prompt_key TEXT")
    else:
        served_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(served_questions)").fetchall()
        }
        if "prompt_key" not in served_columns:
            db.execute("ALTER TABLE served_questions ADD COLUMN prompt_key TEXT")
    db.commit()


def database_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_run_record() -> None:
    """Restore a missing leaderboard row from the signed browser session.

    Vercel's local SQLite file can disappear between function instances. The
    Flask session cookie is signed and HTTP-only, so it can safely repopulate
    the player's own run without trusting editable browser storage.
    """
    run_id = session.get("run_id")
    player_name = clean_player_name(session.get("player_name", ""))
    if not run_id or not player_name:
        return
    now = database_timestamp()
    started_at = str(session.get("started_at") or now)
    db = get_db()
    db.execute(
        """
        INSERT INTO practice_runs
            (id, player_name, score, correct, incorrect, streak, best_streak,
             subject_codes, current_question_id, answered, last_result,
             started_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO NOTHING
        """,
        (
            run_id,
            player_name,
            int(session.get("score", 0)),
            int(session.get("correct", 0)),
            int(session.get("incorrect", 0)),
            int(session.get("streak", 0)),
            int(session.get("best_streak", 0)),
            json.dumps(session.get("subject_codes", [])),
            session.get("current_question_id"),
            1 if session.get("answered") else 0,
            json.dumps(session.get("last_result")) if session.get("last_result") else None,
            started_at,
            now,
        ),
    )
    db.commit()


def hydrate_session_from_run() -> bool:
    run_id = session.get("run_id")
    if not run_id:
        return False
    row = get_db().execute(
        """
        SELECT id, player_name, score, correct, incorrect, streak, best_streak,
               subject_codes, current_question_id, answered, last_result, started_at
        FROM practice_runs
        WHERE id = ?
        """,
        (run_id,),
    ).fetchone()
    if row is None:
        ensure_run_record()
        row = get_db().execute(
            """
            SELECT id, player_name, score, correct, incorrect, streak, best_streak,
                   subject_codes, current_question_id, answered, last_result, started_at
            FROM practice_runs
            WHERE id = ?
            """,
            (run_id,),
        ).fetchone()
    if row is None:
        return False
    try:
        subject_codes = json.loads(row["subject_codes"] or "[]")
    except (TypeError, json.JSONDecodeError):
        subject_codes = []
    try:
        last_result = json.loads(row["last_result"]) if row["last_result"] else None
    except (TypeError, json.JSONDecodeError):
        last_result = None
    session.permanent = True
    session.update(
        run_id=row["id"],
        player_name=row["player_name"],
        score=int(row["score"]),
        correct=int(row["correct"]),
        incorrect=int(row["incorrect"]),
        streak=int(row["streak"]),
        best_streak=int(row["best_streak"]),
        subject_codes=subject_codes,
        current_question_id=row["current_question_id"],
        answered=bool(row["answered"]),
        started_at=row["started_at"],
    )
    if last_result is None:
        session.pop("last_result", None)
    else:
        session["last_result"] = last_result
    return True


def persist_session_state() -> None:
    run_id = session.get("run_id")
    if not run_id:
        return
    db = get_db()
    db.execute(
        """
        UPDATE practice_runs
        SET player_name = ?, score = ?, correct = ?, incorrect = ?, streak = ?,
            best_streak = ?, subject_codes = ?, current_question_id = ?,
            answered = ?, last_result = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            clean_player_name(session.get("player_name", "")),
            int(session.get("score", 0)),
            int(session.get("correct", 0)),
            int(session.get("incorrect", 0)),
            int(session.get("streak", 0)),
            int(session.get("best_streak", 0)),
            json.dumps(session.get("subject_codes", [])),
            session.get("current_question_id"),
            1 if session.get("answered") else 0,
            json.dumps(session.get("last_result")) if session.get("last_result") else None,
            database_timestamp(),
            run_id,
        ),
    )
    db.commit()


def current_question() -> dict[str, Any] | None:
    question_id = session.get("current_question_id")
    return get_question_index().get(question_id) if question_id else None


def choose_next_question() -> None:
    codes = set(session.get("subject_codes", []))
    candidates = [question for question in get_questions() if question["subject_code"] in codes]
    if not candidates:
        raise RuntimeError("No questions are available for the selected subjects.")

    history = get_db().execute(
        """
        SELECT question_id, question_family, prompt_key, times_served
        FROM served_questions
        WHERE run_id = ?
        """,
        (session["run_id"],),
    ).fetchall()
    question_counts = {row["question_id"]: row["times_served"] for row in history}
    seen_question_ids = set(question_counts)
    seen_prompt_keys = {
        row["prompt_key"]
        or (
            question_prompt_key(get_question_index()[row["question_id"]])
            if row["question_id"] in get_question_index()
            else None
        )
        for row in history
    }
    seen_prompt_keys.discard(None)
    family_counts: dict[str, int] = {}
    for row in history:
        family_counts[row["question_family"]] = (
            family_counts.get(row["question_family"], 0) + row["times_served"]
        )

    current_id = session.get("current_question_id")
    eligible = [question for question in candidates if question["id"] != current_id] or candidates
    unseen_prompts_and_families = [
        question
        for question in eligible
        if question["id"] not in seen_question_ids
        and question_prompt_key(question) not in seen_prompt_keys
        and str(question.get("question_family") or question["id"]) not in family_counts
    ]
    unseen_prompts = [
        question
        for question in eligible
        if question["id"] not in seen_question_ids
        and question_prompt_key(question) not in seen_prompt_keys
    ]
    unseen_questions = [
        question for question in eligible if question["id"] not in seen_question_ids
    ]
    pool = unseen_prompts_and_families or unseen_prompts or unseen_questions or eligible

    weights = []
    for candidate in pool:
        family = str(candidate.get("question_family") or candidate["id"])
        weights.append(
            question_selection_weight(
                question_counts.get(candidate["id"], 0),
                family_counts.get(family, 0),
            )
        )
    ticket = secrets.randbelow(sum(weights))
    question = pool[-1]
    for candidate, weight in zip(pool, weights):
        if ticket < weight:
            question = candidate
            break
        ticket -= weight

    family = str(question.get("question_family") or question["id"])
    prompt_key = question_prompt_key(question)
    db = get_db()
    db.execute(
        """
        INSERT INTO served_questions
            (run_id, question_id, question_family, prompt_key, times_served, last_served_at)
        VALUES (?, ?, ?, ?, 1, ?)
        ON CONFLICT(run_id, question_id) DO UPDATE SET
            question_family = excluded.question_family,
            prompt_key = excluded.prompt_key,
            times_served = served_questions.times_served + 1,
            last_served_at = excluded.last_served_at
        """,
        (session["run_id"], question["id"], family, prompt_key, database_timestamp()),
    )
    db.commit()
    session.update(
        current_question_id=question["id"],
        answered=False,
    )
    session.pop("last_result", None)
    persist_session_state()


def question_selection_weight(question_count: int, family_count: int) -> int:
    """Return a positive weight that sharply decays after a question is served."""
    exact_penalty = 1 + max(0, question_count) * 9
    family_penalty = 1 + max(0, family_count) * 2
    return max(1, 1000 // (exact_penalty * family_penalty))


def question_prompt_key(question: dict[str, Any]) -> str:
    normalized = re.sub(r"[^\w]+", " ", str(question["question"]).casefold()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def public_question(question: dict[str, Any]) -> dict[str, Any]:
    source = question.get("source") or {}
    source_label = "Generated practice"
    if question["type"] == "original":
        source_label = "Archived practice"
        if source.get("year"):
            source_label += f" · {source['year']}"
        if source.get("set"):
            source_label += f" · Set {source['set']}"
    return {
        "id": question["id"],
        "subject_code": question["subject_code"],
        "subject": question["subject"],
        "topic": question.get("topic", "Practice"),
        "question": question["question"],
        "type": question["type"],
        "requires_accents": bool(question.get("requires_accents")),
        "source_label": source_label,
        "color": SUBJECT_COLORS.get(question["subject_code"], "slate"),
    }


HEAD_TO_HEAD_SESSION_KEYS = (
    "h2h_question_id",
    "h2h_scores",
    "h2h_buzzed_player",
    "h2h_passed_players",
    "h2h_answered",
    "h2h_result",
    "h2h_recent_question_ids",
    "h2h_question_number",
)


def current_head_to_head_question() -> dict[str, Any] | None:
    question_id = session.get("h2h_question_id")
    return get_question_index().get(question_id) if question_id else None


def ensure_head_to_head_state() -> None:
    scores = session.get("h2h_scores")
    if not isinstance(scores, list) or len(scores) != 2:
        session["h2h_scores"] = [0, 0]
    if current_head_to_head_question() is None:
        choose_next_head_to_head_question(initial=True)


def choose_next_head_to_head_question(*, initial: bool = False) -> None:
    questions = get_questions()
    current_id = session.get("h2h_question_id")
    recent_ids = [
        str(question_id)
        for question_id in session.get("h2h_recent_question_ids", [])
        if str(question_id) in get_question_index()
    ]
    candidates = [
        question
        for question in questions
        if question["id"] != current_id and question["id"] not in recent_ids
    ]
    if not candidates:
        recent_ids = []
        candidates = [question for question in questions if question["id"] != current_id] or questions
    question = secrets.choice(candidates)
    recent_ids.append(question["id"])
    session.update(
        h2h_question_id=question["id"],
        h2h_scores=[int(value) for value in session.get("h2h_scores", [0, 0])],
        h2h_buzzed_player=None,
        h2h_passed_players=[],
        h2h_answered=False,
        h2h_recent_question_ids=recent_ids[-20:],
        h2h_question_number=(1 if initial else int(session.get("h2h_question_number", 0)) + 1),
    )
    session.pop("h2h_result", None)


def head_to_head_payload() -> dict[str, Any]:
    ensure_head_to_head_state()
    question = current_head_to_head_question()
    assert question is not None
    scores = [int(value) for value in session.get("h2h_scores", [0, 0])]
    passed_players = {int(value) for value in session.get("h2h_passed_players", [])}
    payload: dict[str, Any] = {
        "question": public_question(question),
        "question_number": int(session.get("h2h_question_number", 1)),
        "question_bank_size": len(get_questions()),
        "scores": {"1": scores[0], "2": scores[1]},
        "buzzed_player": session.get("h2h_buzzed_player"),
        "passed_players": {"1": 1 in passed_players, "2": 2 in passed_players},
        "answered": bool(session.get("h2h_answered")),
    }
    if session.get("h2h_answered"):
        payload["result"] = session.get("h2h_result")
    return payload


def state_payload() -> dict[str, Any]:
    active = bool(session.get("run_id"))
    if active:
        hydrate_session_from_run()
    question = current_question() if active else None
    if active and question is None:
        session.clear()
        active = False
    payload: dict[str, Any] = {
        "active": active,
        "metadata": question_metadata(),
        "leaderboard": leaderboard_rows(),
    }
    if not active:
        return payload
    assert question is not None
    attempts = int(session.get("correct", 0)) + int(session.get("incorrect", 0))
    payload.update(
        player_name=session.get("player_name"),
        score=int(session.get("score", 0)),
        correct=int(session.get("correct", 0)),
        incorrect=int(session.get("incorrect", 0)),
        streak=int(session.get("streak", 0)),
        best_streak=int(session.get("best_streak", 0)),
        accuracy=round(int(session.get("correct", 0)) * 100 / attempts) if attempts else 0,
        selected_subjects=session.get("subject_codes", []),
        answered=bool(session.get("answered")),
        question=public_question(question),
    )
    if session.get("answered"):
        payload["result"] = session.get("last_result")
    return payload


def leaderboard_rows() -> list[dict[str, Any]]:
    rows = get_db().execute(
        """
        SELECT id, player_name, score, correct, incorrect, best_streak, updated_at
        FROM practice_runs
        WHERE correct + incorrect > 0
        ORDER BY score DESC, correct DESC, incorrect ASC, updated_at ASC
        LIMIT 10
        """
    ).fetchall()
    return [
        {
            "rank": index,
            "player_name": row["player_name"],
            "score": row["score"],
            "correct": row["correct"],
            "incorrect": row["incorrect"],
            "best_streak": row["best_streak"],
            "is_current": row["id"] == session.get("run_id"),
        }
        for index, row in enumerate(rows, start=1)
    ]


def normalize_answer(value: str, preserve_accents: bool) -> str:
    value = unicodedata.normalize("NFC", value).translate(TRANSLATION).casefold().strip()
    if not preserve_accents:
        value = "".join(
            character
            for character in unicodedata.normalize("NFKD", value)
            if not unicodedata.combining(character)
        )
    value = value.replace("&", " and ")
    value = re.sub(r"\b([a-g])\s*[- ]?\s*(sharp|flat)\b", r"\1 \2", value)
    value = re.sub(r"\b(?:a|an|the)\s+", "", value, count=1)
    value = re.sub(r"[^\w\s+\-*/=^.%]", " ", value, flags=re.UNICODE)
    value = re.sub(r"\s*([+\-*/=^])\s*", r"\1", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" .")


MUSIC_ORDINALS = {
    "first": "1st", "second": "2nd", "third": "3rd", "fourth": "4th",
    "fifth": "5th", "sixth": "6th", "seventh": "7th", "eighth": "8th",
    "ninth": "9th", "tenth": "10th", "eleventh": "11th", "twelfth": "12th",
    "thirteenth": "13th", "fourteenth": "14th", "fifteenth": "15th",
    "sixteenth": "16th", "seventeenth": "17th", "eighteenth": "18th",
    "nineteenth": "19th", "twentieth": "20th",
}


def normalize_music_ordinals(value: str) -> str:
    """Treat written and numeric ordinal interval/chord labels identically."""
    for word, numeric in MUSIC_ORDINALS.items():
        value = re.sub(rf"\b{word}\b", numeric, value)
    return value


@lru_cache(maxsize=4096)
def equivalent_answer_forms(value: str, preserve_accents: bool) -> frozenset[str]:
    """Return curated, semantically equivalent forms of a non-FL answer."""
    normalized = normalize_answer(value, preserve_accents)
    forms = {normalized}
    for group in ANSWER_EQUIVALENCE_GROUPS:
        normalized_group = {
            normalize_answer(member, preserve_accents) for member in group
        }
        if normalized in normalized_group:
            forms.update(normalized_group)
    return frozenset(forms)


def numeric_value(value: str) -> tuple[str, Any, str | None] | None:
    normalized = unicodedata.normalize("NFKC", value).translate(TRANSLATION).casefold().strip()
    normalized = normalized.replace(",", "")
    unit: str | None = None
    unit_match = UNIT_SUFFIX.search(normalized)
    if unit_match:
        raw_unit = re.sub(r"\s+", " ", unit_match.group(1).strip())
        raw_unit = raw_unit.replace("° ", "°")
        unit = UNIT_ALIASES[raw_unit]
        normalized = normalized[: unit_match.start()].strip()
    normalized = re.sub(r"\s+", "", normalized)

    pi_match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d+)?|\d+/\d+)?)\*?pi", normalized)
    if pi_match:
        coefficient = pi_match.group(1)
        if coefficient in {"", "+"}:
            coefficient = "1"
        elif coefficient == "-":
            coefficient = "-1"
        try:
            return "pi", Fraction(coefficient), unit
        except (ValueError, ZeroDivisionError):
            return None

    try:
        if re.fullmatch(r"[+-]?\d+/[+-]?\d+", normalized):
            value_number: Any = Fraction(normalized)
        elif re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?", normalized):
            value_number = Decimal(normalized)
        else:
            return None
    except (ValueError, ZeroDivisionError, InvalidOperation):
        return None
    if unit == "percent":
        value_number /= 100
    return "number", value_number, unit


def numeric_equal(left: tuple[str, Any, str | None], right: tuple[str, Any, str | None]) -> bool:
    if left[0] != right[0]:
        return False
    if left[0] == "pi":
        return left[1] == right[1]

    def as_decimal(value: Any) -> Decimal:
        if isinstance(value, Fraction):
            return Decimal(value.numerator) / Decimal(value.denominator)
        return Decimal(value)

    try:
        return abs(as_decimal(left[1]) - as_decimal(right[1])) <= Decimal("1e-10")
    except (AttributeError, InvalidOperation, TypeError, ValueError):
        return left[1] == right[1]


def significant_figure_count(value: str) -> int:
    mantissa = value.strip().casefold().split("e", 1)[0].lstrip("+-")
    digits = mantissa.replace(".", "").lstrip("0")
    if not digits:
        return 0
    if "." not in mantissa and "e" not in value.casefold():
        digits = digits.rstrip("0")
    return len(digits)


def answer_format_allows(question: dict[str, Any], user_answer: str) -> bool:
    answer_format = question.get("answer_format")
    compact = user_answer.strip().replace(",", "")
    if answer_format == "evaluated_integer":
        return bool(re.fullmatch(r"[+-]?\d+", compact))
    if answer_format == "exact_fraction":
        return bool(re.fullmatch(r"[+-]?\d+\s*/\s*[+-]?\d+", compact))
    digits = question.get("rounding_digits")
    if answer_format == "rounded_decimal" and isinstance(digits, int):
        if digits == 0:
            return bool(re.fullmatch(r"[+-]?\d+", compact))
        return bool(re.fullmatch(rf"[+-]?\d+\.\d{{{digits}}}", compact))
    if answer_format == "significant_figures" and isinstance(digits, int):
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?", compact, re.I):
            return False
        return significant_figure_count(compact) == digits
    return True

KEYBOARD_NEIGHBOR_PAIRS = {
    frozenset(pair)
    for pair in (
        "qw we er rt ty yu ui io op as sd df fg gh hj jk kl zx xc cv vb bn nm "
        "qa ws ed rf tg yh uj ik ol az sx dc fv gb hn jm"
    ).split()
}


def spelling_distance(left: str, right: str) -> int:
    """Weighted Damerau-Levenshtein distance tuned for common typing slips."""
    rows = [[0] * (len(right) + 1) for _ in range(len(left) + 1)]
    for index in range(len(left) + 1):
        rows[index][0] = index
    for index in range(len(right) + 1):
        rows[0][index] = index

    for left_index, left_character in enumerate(left, start=1):
        for right_index, right_character in enumerate(right, start=1):
            if left_character == right_character:
                substitution_cost = 0
            elif frozenset((left_character, right_character)) in KEYBOARD_NEIGHBOR_PAIRS:
                substitution_cost = 1
            else:
                substitution_cost = 2
            rows[left_index][right_index] = min(
                rows[left_index - 1][right_index] + 1,
                rows[left_index][right_index - 1] + 1,
                rows[left_index - 1][right_index - 1] + substitution_cost,
            )
            if (
                left_index > 1
                and right_index > 1
                and left_character == right[right_index - 2]
                and left[left_index - 2] == right_character
            ):
                rows[left_index][right_index] = min(
                    rows[left_index][right_index],
                    rows[left_index - 2][right_index - 2] + 1,
                )
    return rows[-1][-1]


def spelling_answers_match(user_answer: str, accepted_answer: str) -> bool:
    """Accept conservative spelling slips in non-numeric, non-symbolic text."""
    if not user_answer or not accepted_answer:
        return False
    allowed = {" ", "-"}
    if not all(character.isalpha() or character in allowed for character in user_answer):
        return False
    if not all(character.isalpha() or character in allowed for character in accepted_answer):
        return False

    letter_count = sum(character.isalpha() for character in accepted_answer)
    if letter_count < 5:
        return False
    tolerance = 1 if letter_count <= 8 else 2 if letter_count <= 15 else 3
    return spelling_distance(user_answer, accepted_answer) <= tolerance


def expected_answer_unit(question: dict[str, Any]) -> str | None:
    explicit = question.get("answer_unit")
    if isinstance(explicit, str) and explicit in set(UNIT_ALIASES.values()):
        return explicit

    prompt = unicodedata.normalize("NFKC", str(question.get("question", ""))).casefold()
    patterns = {
        "degree": r"\b(?:degree measure|in degrees?|nearest (?:whole )?degree)\b",
        "radian": r"\b(?:in radians?|nearest (?:whole )?radian)\b",
        "celsius": r"(?:°\s*c\b|\b(?:in |degrees? )celsius\b)",
        "fahrenheit": r"(?:°\s*f\b|\b(?:in |degrees? )fahrenheit\b)",
        "kelvin": r"\b(?:in kelvins?|degrees? kelvin)\b",
        "square_unit": r"\b(?:in square units?|square-unit)\b",
        "cubic_unit": r"\b(?:in cubic units?|cubic-unit)\b",
        "unit": r"\b(?:in units?|unit (?:length|distance))\b",
        "meter": r"\b(?:in meters?|in metres?)\b",
        "centimeter": r"\b(?:in centimeters?|in centimetres?)\b",
        "millimeter": r"\b(?:in millimeters?)\b",
        "kilometer": r"\b(?:in kilometers?|in kilometres?)\b",
        "mile": r"\b(?:in miles?)\b",
        "foot": r"\b(?:in feet|in foot)\b",
        "inch": r"\b(?:in inches?)\b",
        "second": r"\b(?:in seconds?)\b",
        "minute": r"\b(?:in minutes?)\b",
        "hour": r"\b(?:in hours?)\b",
        "gram": r"\b(?:in grams?)\b",
        "kilogram": r"\b(?:in kilograms?)\b",
        "liter": r"\b(?:in liters?|in litres?)\b",
        "newton": r"\b(?:in newtons?)\b",
        "joule": r"\b(?:in joules?)\b",
        "watt": r"\b(?:in watts?)\b",
        "volt": r"\b(?:in volts?)\b",
        "ampere": r"\b(?:in amperes?|in amps?)\b",
        "hertz": r"\b(?:in hertz|in hz)\b",
        "percent": r"\b(?:as a percentage|in percent|to the nearest percent)\b",
    }
    matches: list[tuple[int, str]] = []
    for unit, pattern in patterns.items():
        matches.extend((match.start(), unit) for match in re.finditer(pattern, prompt))
    return max(matches)[1] if matches else None


def units_allow_numeric_match(
    question: dict[str, Any],
    user_number: tuple[str, Any, str | None],
    accepted_number: tuple[str, Any, str | None],
) -> bool:
    user_unit = user_number[2]
    accepted_unit = accepted_number[2]
    if user_unit is None:
        return True
    if accepted_unit is not None:
        return user_unit == accepted_unit
    return user_unit == expected_answer_unit(question)


def answers_match(question: dict[str, Any], user_answer: str) -> bool:
    preserve_accents = bool(question.get("requires_accents"))
    subject_code = str(question.get("subject_code", "")).upper()
    foreign_language = subject_code == "FL"
    if not answer_format_allows(question, user_answer):
        return False
    user_normalized = normalize_answer(user_answer, preserve_accents)
    if subject_code == "MUS":
        user_normalized = normalize_music_ordinals(user_normalized)
    user_number = numeric_value(user_answer)
    accepted_texts = [str(accepted) for accepted in question["accepted_answers"]]
    accepted_normalized = {
        normalize_answer(accepted, preserve_accents) for accepted in accepted_texts
    }
    if subject_code == "MUS":
        accepted_normalized = {
            normalize_music_ordinals(accepted) for accepted in accepted_normalized
        }
    if not foreign_language:
        for accepted in accepted_texts:
            accepted_normalized.update(equivalent_answer_forms(accepted, preserve_accents))
        if subject_code == "MUS":
            accepted_normalized = {
                normalize_music_ordinals(accepted) for accepted in accepted_normalized
            }
    if user_normalized in accepted_normalized:
        return True

    for accepted_form in accepted_normalized:
        if not foreign_language and spelling_answers_match(
            user_normalized,
            accepted_form,
        ):
            known_answers = (
                current_app.extensions.get("answer_vocabulary", {}).get(subject_code, set())
                if has_app_context()
                else set()
            )
            if user_normalized not in known_answers:
                return True
    for accepted_text in accepted_texts:
        accepted_number = numeric_value(accepted_text)
        if (
            user_number is not None
            and accepted_number is not None
            and units_allow_numeric_match(question, user_number, accepted_number)
            and numeric_equal(user_number, accepted_number)
        ):
            return True
    return False


def display_aliases(question: dict[str, Any]) -> list[str]:
    canonical_key = normalize_answer(str(question["answer"]), bool(question.get("requires_accents")))
    aliases: list[str] = []
    seen = {canonical_key}
    for answer in question["accepted_answers"]:
        key = normalize_answer(str(answer), bool(question.get("requires_accents")))
        if key not in seen and len(aliases) < 6:
            aliases.append(str(answer))
            seen.add(key)
    return aliases


def api_error(message: str, status: int):
    return jsonify({"error": message}), status


app = create_app()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
        ssl_context=ssl_context_from_env(),
    )
