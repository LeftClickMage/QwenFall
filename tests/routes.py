"""Where a request goes, without running it: for test_wordings.py and the
benchmark that scores wordings a model made up (benchmarks/wordings.py)."""

from tantis import chores, files, instant
from tantis.brain import pages
from tantis.brain.prompt import page_is_here
from tantis.brain.video_asks import video_ask
from tantis.brain.videos import hunt_for, pick_for
from tantis.brain.views import views_for
from tantis.skips import skip_request
from tantis.websites import website


def route(text, app="Safari"):
    """What a rule makes of `text`; None when it goes to the model."""
    if s := skip_request(text):
        if s.seconds == 0 and not s.by and not s.middle:
            return ("instant", "video", "restart", (), 0, 0.0)  # the same key
        return ("skip", s)
    if chore := chores.asked(text):
        return ("chore", chore.kind, chore.value)
    steps = files.file_request(text, app, False)
    if steps and steps[0].do != "undo":
        return ("files", str(steps))
    if i := instant.match(text, platform="macos", app=app):
        opened = (website(i.text) or i.text).lower().replace("//youtube", "//www.youtube")
        return ("instant", i.kind, opened if i.kind == "open" else i.text, i.keys, i.dy, i.pages)
    if pages.asks_for_their_channel(text):
        return ("channel",)
    if v := video_ask(text):
        return ("ask", v.kind)
    h = hunt_for(text) if views_for(text) is None else None
    if h is None or not h.name and not (page_is_here(text) or h.here):
        h = pick_for(text) or h
    if h and h.nth:
        return ("nth", h.nth)
    if h:
        here = bool(h.name) or page_is_here(text) or h.here
        return ("hunt", h.name.lower(), h.age, h.plays, h.topic, h.views, here)
    return None


def sets(path):
    """(what they all mean, the wordings) of tests/data/wordings.txt; ("!", ...) for those that mean none of it."""
    meant = ""
    for line in path.read_text().splitlines():
        if line.startswith("= "):
            meant = line[2:]
        elif line == "!":
            meant = "!"
        elif line and not line.startswith("#"):
            yield meant, line.split("|")
