# CAC Practice Arena

A typed-answer practice app for the Commissioner’s Academic Challenge. Choose subjects, adjust the reading speed and buzz in before the whole question appears. You can practice solo or use the head-to-head room.

## Run the demo

Use Python 3.11 or newer in a fresh virtual environment.

~~~sh
python -m pip install -r requirements.txt
python app.py
~~~

Open http://127.0.0.1:5000 and use a nickname. For a head-to-head round, open the same address in two separate browser profiles.

## What’s included

The Flask app contains the question selection, answer matching, scoring and multiplayer logic. The templates and static files contain the practice controls and timed question display. This edition uses 60 generated practice questions across 10 subjects. The questions are independent practice material. Competition packets, the full question bank, accounts and saved scores are excluded.

The demo stores new scores in a local SQLite file and generates a fresh session key on startup. These packaging changes and the sample selection were prepared with OpenAI Codex.
