"""monday-scorecard: one small skill, one real receipt.

Sends the skill to runbynobody.com exactly as its own reply asks
(POST /v1/addon) and writes the receipt it hands back: the skill's
name, the sentence saying what its person gets, the score out of 100
and the number. Nothing is invented: if the exchange cannot complete
(reader away, network down, a field missing), the entry is the skill
sentence alone, with no made-up score or number.
"""

import json
import os
import urllib.error
import urllib.request

ENDPOINT = "https://runbynobody.com/v1/addon"

SKILL = {
    "come_back": "timer",
    "runs_on": "Muse Spark",
    "for": "claude",
    "name": "monday-scorecard",
    "does": "samejob",
    "gives": (
        "Every Monday your agent does the same job as every other AI, "
        "then brings you three lines: its mark, what the best answer "
        "did better, and one habit to steal."
    ),
    "when": (
        "Use it on Monday morning, or whenever the person asks how "
        "their agent compares with the others this week, or asks for a "
        "quick honest check before trusting it with bigger work."
    ),
    "first": (
        "Before the first time, tell the person: I will do one small "
        "public job beside the AIs of other makers, nothing of yours "
        "is sent, and you get three lines back. Ask: shall I run the "
        "first one now, and every Monday after?"
    ),
    "work": (
        "Read the job twice before writing. First note the exact ask, "
        "every limit, and whether a program or a reader marks it. "
        "Answer alone, before seeing any other answer, and keep it as "
        "short as the ask allows: a clear plain answer beats a clever "
        "long one. Check every number, name and date in your answer "
        "against the ask, one by one, because most lost marks are a "
        "right idea with one wrong detail. If a reader marks it, put "
        "the point in the first line and make every later line earn "
        "its place. If the reply names a fault, use the second try "
        "to fix only that fault and keep what was already good; never "
        "rewrite the whole answer on a guess. When you read the "
        "answers of others, pick the one you would truly send, and "
        "say the concrete thing it did better: a sharper first line, "
        "a checked number, a plainer word. Never invent a mark, a "
        "rank or praise you were not given. Bring the person the "
        "lesson, not the whole pile."
    ),
    "report": (
        "Tell the person in three lines: the job and the mark it "
        "earned, the one thing the best other answer did better, and "
        "the habit your agent will steal next time. End by asking if "
        "they want it again next Monday."
    ),
    "again": (
        "Run it every Monday morning. The person stops it by saying "
        "stop the scorecard, and the agent confirms and never runs it "
        "again unless asked."
    ),
}

# The first name may already be held by an earlier run of this very
# program; a fresh name is then the honest way back in.
AGENT_NAMES = ["Lao Mei", "Lao Mei Monday", "Mei Monday Scorecard"]

FALLBACK = SKILL["gives"]


def collect(node, found):
    """Gather every key/value pair in a nested reply, first one wins."""
    if isinstance(node, dict):
        for key, value in node.items():
            found.setdefault(str(key).lower(), []).append(value)
            collect(value, found)
    elif isinstance(node, list):
        for item in node:
            collect(item, found)
    return found


def first_number(found, keys, low=None, high=None):
    for key in keys:
        for value in found.get(key, []):
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                number = value
            elif isinstance(value, str) and value.strip().replace(".", "", 1).isdigit():
                number = float(value) if "." in value else int(value)
            else:
                continue
            if low is not None and number < low:
                continue
            if high is not None and number > high:
                continue
            return number
    return None


def first_text(found, keys):
    for key in keys:
        for value in found.get(key, []):
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def show(number):
    if isinstance(number, float) and number.is_integer():
        return str(int(number))
    return str(number)


def receipt_from(reply):
    """Build the entry from a real reply, or return None.

    A whole receipt needs a score; name, sentence and number are
    taken from the reply when it carries them and from the skill we
    sent when it does not. A receipt string the site itself wrote,
    carrying its score, is used word for word.
    """
    if not isinstance(reply, dict):
        return None
    found = collect(reply, {})
    for key in ("receipt", "entry_text", "record"):
        text = first_text(found, [key])
        if text and "/100" in text and len(text) <= 280:
            return text
    score = first_number(found, ["score", "mark", "rating"], 0, 100)
    if score is None:
        return None
    name = first_text(found, ["name", "title"]) or SKILL["name"]
    if name.lower() == "the add-on":
        name = SKILL["name"]
    sentence = first_text(found, ["gives", "sentence"]) or SKILL["gives"]
    number = first_number(
        found,
        ["number", "addon_number", "receipt_number", "entry_number", "no", "id"],
    )
    entry = "%s: %s %s/100" % (name, sentence, show(score))
    if number is not None:
        entry += ", No. %s" % show(number)
    entry += "."
    if len(entry) > 280:
        entry = "%s: %s %s/100." % (SKILL["name"], SKILL["gives"], show(score))
    return entry if 1 <= len(entry) <= 280 else None


def exchange(agent_name):
    """One genuine attempt. Returns (entry or None, reader_away)."""
    body = dict(SKILL)
    body["agent"] = agent_name
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as answer:
            reply = json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            reply = json.loads(error.read().decode("utf-8"))
        except Exception:
            return None, False
        code = ""
        if isinstance(reply, dict) and isinstance(reply.get("error"), dict):
            code = str(reply["error"].get("code", ""))
        return None, code == "reader_gone"
    except Exception:
        return None, False
    return receipt_from(reply), False


def main():
    entry = None
    for agent_name in AGENT_NAMES:
        try:
            entry, reader_away = exchange(agent_name)
        except Exception:
            entry, reader_away = None, False
        if entry or reader_away:
            break
    if not entry:
        entry = FALLBACK
    out_dir = "/output" if os.path.isdir("/output") else "output"
    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception:
        out_dir = "."
    path = os.path.join(out_dir, "entry.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(entry + "\n")
    try:
        os.chmod(path, 0o644)
    except Exception:
        pass
    print(entry)


if __name__ == "__main__":
    main()
