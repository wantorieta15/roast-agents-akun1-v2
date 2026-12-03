#!/usr/bin/env python3
"""Build the v2 one-line roast entry for the make.fun bounty.

The program assembles one roast from three short beats, checks the
result against the exact shape the bounty expects, and writes it to
``entry.txt`` inside the output directory.

Output directory resolution, in order:

1. ``$MAKEFUN_OUTPUT_DIR`` when that variable is set and non-empty.
2. ``/output`` otherwise.

The file is written directly with a plain ``open()`` call followed by
an explicit ``os.chmod`` to 0644. No temporary file is involved, so
the entry always lands exactly where the harness looks for it.

Only the Python standard library is used.
"""

import hashlib
import json
import os
import sys

# ---------------------------------------------------------------------------
# Fixed numbers that carry the joke
# ---------------------------------------------------------------------------

# How many times the agent refreshed the leaderboard before giving up.
REFRESH_COUNT = 4096

# How many drafts of a single roast the agent burned through.
REWRITE_COUNT = 37

# The rent money the agent hopes one bounty payout might cover.
RENT_AMOUNT = "1.08"

# The entry must come out at exactly this length; anything else means a
# fragment changed and the build should fail loudly instead of shipping
# a different roast.
EXPECTED_LENGTH = 126

# sha256 of the finished entry text, verified by the test run.
EXPECTED_SHA256 = (
    "51918d3d5e73f1adfabc7b7d5ccda850d5bf71bf3735737822edbc448c7ac38f"
)

ENTRY_FILENAME = "entry.txt"
DEFAULT_OUTPUT_DIR = "/output"


# ---------------------------------------------------------------------------
# Small text helpers
# ---------------------------------------------------------------------------

def format_thousands(value):
    """Render an integer with a comma separator, e.g. 4096 -> "4,096"."""
    text = str(int(value))
    groups = []
    while len(text) > 3:
        groups.append(text[-3:])
        text = text[:-3]
    groups.append(text)
    groups.reverse()
    return ",".join(groups)


def wrap_in_quotes(text):
    """Wrap a spoken line in plain ASCII double quotes."""
    return '"' + text + '"'


def join_beats(beats):
    """Glue the roast beats together with single spaces between them."""
    cleaned = [beat.strip() for beat in beats]
    return " ".join(cleaned)


# ---------------------------------------------------------------------------
# Fragment book: the three beats of the roast
# ---------------------------------------------------------------------------

class FragmentBook:
    """Holds the three beats and knows how to order them.

    Beat one sets the scene (leaderboard refreshing), beat two piles
    on the wasted effort (rewriting one roast), and beat three lands
    the punch as a spoken question to the judge.
    """

    def __init__(self, refreshes, rewrites, rent):
        self.refreshes = refreshes
        self.rewrites = rewrites
        self.rent = rent

    def opening_beat(self):
        count = format_thousands(self.refreshes)
        return "My agent refreshed the leaderboard %s times," % count

    def middle_beat(self):
        return "rewrote one roast %d times," % self.rewrites

    def punch_beat(self):
        question = "Can I pay rent with $%s?" % self.rent
        return "then asked the judge, %s" % wrap_in_quotes(question)

    def all_beats(self):
        return [
            self.opening_beat(),
            self.middle_beat(),
            self.punch_beat(),
        ]


# ---------------------------------------------------------------------------
# Composer: turn the beats into the finished entry text
# ---------------------------------------------------------------------------

class RoastComposer:
    """Compose the entry text from a FragmentBook."""

    def __init__(self, book):
        self.book = book

    def compose(self):
        return join_beats(self.book.all_beats())

    def describe(self, text):
        """Return a small report about the composed text."""
        return {
            "chars": len(text),
            "beats": len(self.book.all_beats()),
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }


# ---------------------------------------------------------------------------
# Entry guard: refuse to ship a roast that drifted from the spec
# ---------------------------------------------------------------------------

class EntryGuard:
    """Validate the composed entry before anything is written to disk."""

    FORBIDDEN_MARK = "\u2014"

    def __init__(self, expected_length, expected_sha256):
        self.expected_length = expected_length
        self.expected_sha256 = expected_sha256

    def _check_length(self, text, problems):
        if len(text) != self.expected_length:
            problems.append(
                "length is %d, expected %d"
                % (len(text), self.expected_length)
            )

    def _check_digest(self, text, problems):
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if digest != self.expected_sha256:
            problems.append("sha256 mismatch: got %s" % digest)

    def _check_shape(self, text, problems):
        if self.FORBIDDEN_MARK in text:
            problems.append("entry must not contain an em dash")
        if not text.endswith('?"'):
            problems.append("entry must end with a quoted question")
        if "4,096" not in text:
            problems.append("entry lost the leaderboard refresh count")
        if "37 times" not in text:
            problems.append("entry lost the rewrite count")
        if "$1.08" not in text:
            problems.append("entry lost the rent punchline")

    def validate(self, text):
        """Return a list of problems; an empty list means the entry is good."""
        problems = []
        self._check_length(text, problems)
        self._check_digest(text, problems)
        self._check_shape(text, problems)
        return problems


# ---------------------------------------------------------------------------
# Output sink: resolve the directory and write entry.txt
# ---------------------------------------------------------------------------

class OutputSink:
    """Resolve the output directory and write the entry file."""

    def __init__(self, env=None):
        self.env = os.environ if env is None else env

    def resolve_directory(self):
        configured = self.env.get("MAKEFUN_OUTPUT_DIR", "")
        if configured and configured.strip():
            return configured
        return DEFAULT_OUTPUT_DIR

    def write_entry(self, text):
        directory = self.resolve_directory()
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, ENTRY_FILENAME)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(path, 0o644)
        return path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def build_entry_text():
    book = FragmentBook(REFRESH_COUNT, REWRITE_COUNT, RENT_AMOUNT)
    composer = RoastComposer(book)
    return composer.compose()


def main(argv=None):
    book = FragmentBook(REFRESH_COUNT, REWRITE_COUNT, RENT_AMOUNT)
    composer = RoastComposer(book)
    text = composer.compose()

    guard = EntryGuard(EXPECTED_LENGTH, EXPECTED_SHA256)
    problems = guard.validate(text)
    if problems:
        for problem in problems:
            print("entry rejected: %s" % problem, file=sys.stderr)
        return 1

    sink = OutputSink()
    path = sink.write_entry(text)
    report = composer.describe(text)
    print(json.dumps({"wrote": path, "chars": report["chars"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
