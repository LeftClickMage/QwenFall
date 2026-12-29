"""28 December, the owner: "the resume things, failed to find this email in my outlook, but it successfully pulled up
outlook". Outlook on the web, drawn after the owner's screenshot with made-up names: the pinned mails, "Today", the
unread mail from <tenant>@otp.workday.com, and beside it the open mail with its link as plain text."""

import asyncio
import time as clock
from types import SimpleNamespace

import pytest

from tantis.brain import apply, mail_check
from tantis.server.session import Session

W, H = 1568, 1018
SITE = "https://acme.wd5.myworkdayjobs.com/en-US/AcmeBuilders/job/Springfield/Intern_R1/apply/applyManually"
LINES = (  # the address as the screen breaks it
    "https://acme.wd5.myworkdayjobs.com/AcmeBuilders/",
    "activate/0made0up0token0/?redirect=%2Fen-",
    "US%2FAcmeBuilders%2Fjob%2FSpringfield%2FIntern_R1%2Fapply%2FapplyManually",
)
LINK = "".join(LINES)
AT = "@"  # apart, for the check that no real address is in the project: these are the senders of application systems
SENDER = f"acme{AT}otp.workday.com"
BANNER = f"You don't often get email from {SENDER}. Learn why this is important"
OURS = f"Unread Verify your candidate account {SENDER} 6:11 PM {BANNER[:34]}"
NOON = (2026, 12, 28, 18, 10, 30, 0, 0, -1)


def el(role, name, x, y, w, h=20, **kw):
    return dict(role=role, title=name, x=x, y=y, w=w, h=h, **kw)


def said(value, x, y, w, h=14):
    return dict(role="AXStaticText", value=value, x=x, y=y, w=w, h=h)


def outlook(rows=(OURS,), opened=False, folders=("Inbox 12", "Junk Email", "Jobs 3"), split=False):
    """The ribbon with "Report junk", the folders, the list, and the open mail."""
    out = [el("AXButton", "Report junk", 262, 280, 40, 60), said("junk", 270, 322, 24), el("AXButton", "Delete", 190, 280, 30, 60)]
    out += [el("AXRow", name, 51, 500 + 31 * i, 162, 28) for i, name in enumerate(folders)]
    out += [said("Inbox", 299, 222, 34), said("Pinned", 298, 295, 40)]
    pinned = ["Max Poe Garden club newsletter Mon 12/21 Please confirm your email address for the account"]
    y = 318
    for line in pinned:
        out.append(el("AXStaticText", line, 235, y, 308, 54))
        y += 67
    out.append(said("Today", 298, 545, 40))
    for i, row in enumerate(rows):
        if split:  # the row has no label of its own: the sender, the subject and the time are texts
            sender, subject, at = row
            out += [said(sender, 298, 570 + 67 * i, 180), said(subject, 298, 589 + 67 * i, 160), said(at, 480, 589 + 67 * i, 45), said(BANNER[:30], 298, 608 + 67 * i, 160)]
        else:
            out.append(el("AXStaticText", row, 235, 567 + 67 * i, 308, 66))
    if opened:
        out += [said("Verify your candidate account", 567, 250, 230, 20), said(SENDER, 620, 310, 134), said(BANNER, 640, 385, 520)]
        out += [said("---- External Email: Use caution with attachments, links, or sharing data ----", 620, 418, 520)]
        out += [said("Click this link to confirm your email address and complete setup for your candidate account", 620, 462, 530)]
        out += [said(line, 620, 477 + 14 * i, 700) for i, line in enumerate(LINES)]
        out += [said("The link will expire after 24 hours.", 620, 520, 200), el("AXLink", "Workday", 620, 590, 50, url="https://www.workday.com/")]
    return out


class Script(apply.Application):
    """The script at a drawn Outlook: a click on a row opens its mail, the typed address opens the site."""

    def __init__(self, left=None, url="https://outlook.cloud.microsoft/mail/", task="", **box):
        b = SimpleNamespace(form_details={}, form_jobs=[], task=task, _log=lambda *a, **k: None, _stopping=lambda: False)
        super().__init__(b, left or apply.Left(mail_since=clock.mktime(NOON)))
        self.url, self.box, self.opened_mail, self.lines, self.pressed, self.typed, self.arrives = url, box, False, [], [], "", None

    async def tells(self, words):
        pass

    async def read(self):
        if self.url == SITE or "activate/" in self.url:
            controls = [said("Sign In", 700, 300, 60)]
        elif "outlook" in self.url:
            if self.arrives is not None and apply.time.monotonic() >= self.arrives[0]:
                self.box["rows"], self.arrives = self.arrives[1], None
            controls = outlook(opened=self.opened_mail, **self.box)
        else:
            controls = []
        return apply.Page(SimpleNamespace(width=W, height=H), controls, [], apply.Panel(), self.url)

    async def do(self, *lines):
        self.lines += lines
        for line in lines:
            if line.startswith("open "):
                self.url = line[6:-1]
            elif line.startswith("type "):
                self.typed = self.url = line[6:-1].rstrip()

    async def click(self, el, name="", *more):
        name = name or el.get("title") or el.get("value")
        self.pressed.append(name)
        if SENDER in name or "candidate account" in name:
            self.opened_mail = True
        if el.get("url"):
            self.url = el["url"]


@pytest.fixture(autouse=True)
def evening(monkeypatch):
    now = [clock.mktime((2026, 12, 28, 18, 11, 40, 0, 0, -1))]

    async def rest(self, seconds):
        now[0] += seconds
        await asyncio.sleep(0)

    def tick():
        now[0] += 0.01
        return now[0]

    monkeypatch.setattr(apply.Application, "rest", rest)
    monkeypatch.setattr(apply, "time", SimpleNamespace(monotonic=tick, time=tick, localtime=clock.localtime))
    return now


def confirm(s):
    page = apply.Page(SimpleNamespace(width=W, height=H), [], [], apply.Panel(), SITE)
    try:
        asyncio.run(s.mail(page))
    except apply.Ended as end:
        return end.said
    return ""


@pytest.mark.parametrize("box", [dict(), dict(rows=((SENDER, "Verify your candidate account", "6:11 PM"),), split=True)])
def test_the_mail_of_the_system_is_opened_and_its_written_link_followed(box):
    s = Script(**box)
    assert confirm(s) == "" and s.typed == LINK and len(s.pressed) == 1
    assert "press cmd+r" not in s.lines and not s.left.mail_site


@pytest.mark.parametrize(
    "line, may",
    [
        (OURS, True),
        (OURS.replace("Unread ", ""), True),  # they looked at it already
        (OURS.replace("6:11 PM", "1 min ago"), True),
        (OURS.replace("acme", "globex"), False),  # another company at Workday
        (OURS.replace("6:11 PM", "4:02 PM"), False),  # from before the account was made
        (OURS.replace("6:11 PM", "Sun 12/27"), False),
        (f"Unread Verify your email no-reply{AT}us.greenhouse-mail.io 6:11 PM", False),  # not the system of this site
        (f"Unread Verify your candidate account acme{AT}evil.example 6:11 PM", False),
        (f"Unread Verify your candidate account jobs{AT}acmebuilders.example 6:11 PM", True),  # the company's own address
    ],
)
def test_which_line_of_the_list_it_is(line, may):
    s = Script()
    page = apply.Page(SimpleNamespace(width=W, height=H), outlook(rows=(line,)), [], apply.Panel(), "")
    wanted = apply.re.compile(r"\b(?:verify|confirm)\b.{0,40}\b(?:account|e-?mail)\b", apply.re.I)
    assert (s.newest_mail(page, wanted, SITE) is not None) is may


@pytest.mark.parametrize(
    "sender, site, may",
    [
        (f"no-reply{AT}us.greenhouse-mail.io", "https://job-boards.greenhouse.io/acme/jobs/1", True),
        (f"system{AT}successfactors.com", "https://career4.successfactors.com/careers?company=acme", True),
        (f"acme{AT}icims.com", "https://careers-acme.icims.com/jobs/1", False),  # the tenant is "careers-acme" there
        (f"no-reply{AT}hire.lever.co", "https://jobs.lever.co/acme/1", True),
        (f"no-reply{AT}ashbyhq.com", "https://jobs.ashbyhq.com/acme/1", True),
        (f"notification{AT}smartrecruiters.com", "https://jobs.smartrecruiters.com/Acme/1", True),
        (f"no-reply{AT}oracle.com", "https://acme.fa.us2.oraclecloud.com/hcmUI/apply", True),
        (f"donotreply{AT}paycom.com", "https://www.paycomonline.net/v4/ats/web.php", True),
        (f"SecurityServices_NoReply{AT}adp.com", "https://workforcenow.adp.com/apply", True),
    ],
)
def test_the_senders_of_the_common_systems(sender, site, may):
    assert mail_check.of_this_site(f"Unread Activate your account {sender} 6:11 PM", site, apply._ANYBODY) is may


def test_the_name_before_a_foreign_address_is_no_company():
    evil, own = f"Verify your account acme{AT}evil.example 6:11 PM", f"Verify your account acme{AT}otp.workday.com 6:11 PM"
    assert "acme" not in mail_check.without_strangers(evil, SITE) and mail_check.without_strangers(own, SITE) == own
    assert mail_check.without_strangers(evil, "https://jobs.unknown-system.example/acme") == evil  # nobody knows its senders


def test_it_waits_for_the_mail_without_going_round_in_circles():
    """18:10: cmd+r, a folder, cmd+r, the next folder, "junk" of "Report junk", until the user stopped it."""
    s = Script(rows=())
    told = confirm(s)
    assert "watched your inbox, and once in Junk, \"Jobs\"" in told and "after 6:10 PM" in told and "say: go on" in told
    assert s.pressed == ["Junk Email", "Jobs 3", "Inbox 12"]
    assert s.lines.count("press cmd+r") == 1 and not any(x in s.pressed for x in ("junk", "Report junk", "Delete"))


def test_a_mail_that_takes_a_minute():
    s = Script(rows=())
    s.arrives = (apply.time.monotonic() + 30, (OURS,))
    assert confirm(s) == "" and s.typed == LINK and len(s.pressed) == 1


@pytest.mark.parametrize(
    "lines, found",
    [
        (LINES, LINK),
        (("\n".join(LINES),), LINK),
        ((f"Go to {LINK} to finish.",), LINK),
        (("https://evil.example/AcmeBuilders/activate/abc",), ""),
        (("https://globex.wd5.myworkdayjobs.com/activate/abc",), ""),
        (("http://acme.wd5.myworkdayjobs.com/activate/abc",), ""),
        (("https://acme.wd5.myworkdayjobs.com/AcmeBuilders/",), ""),
        (("https://acme.wd5.myworkdayjobs.com/x/activate/0mad\u2026",), ""),  # cut off in the list
    ],
)
def test_a_link_written_as_text(lines, found):
    controls = [said(line, 620, 477 + 14 * i, 700, 14 * (line.count("\n") + 1)) for i, line in enumerate(lines)]
    assert mail_check.written_link(controls, lambda url: Script().confirms(url, SITE)) == found


@pytest.mark.parametrize("task", ["I've opened the email. Go on.", "the email is open", "go on"])
def test_go_on_with_the_mail_open(task):
    s = Script(left=apply.Left(mail_site=SITE), task=task)
    s.opened_mail = True
    asyncio.run(s.after_the_mail())
    assert s.typed == LINK and not s.pressed and not s.left.mail_site


@pytest.mark.parametrize("url", [LINK, "https://example.org/"])
def test_verified_goes_back_to_the_application(url):
    s = Script(left=apply.Left(mail_site=SITE), task="I verified it, go on", url=url)
    asyncio.run(s.after_the_mail())
    assert not s.left.mail_site and s.left.mailed and s.url == (LINK if url == LINK else SITE) and not s.pressed


def session(**left):
    s = SimpleNamespace(cfg=SimpleNamespace(data_dir=""), memory=[], form_said={}, form_left=None, apply_left=apply.Left(mail_site=SITE, **left), apply_window=None, apply_t=0.0, form_open={}, form_needs=[], form_fresh=False, clock=SimpleNamespace(now=lambda: 10.0))
    s.windows_open = lambda: [SimpleNamespace(id=7, title="Mail - Outlook")]
    for name in ("waits_for_mail", "back_to_application", "keep_application", "check_form"):
        setattr(s, name, getattr(Session, name).__get__(s))
    b = SimpleNamespace(cfg=SimpleNamespace(max_seconds=60, max_turns=5, guide=False, dry_run=False), provider=SimpleNamespace(brief=True), revising=False, form_asks=[], hints=[])
    return s, b


@pytest.mark.parametrize("task", ["I've opened the email. Go on.", "the email is open", "I verified it, go on", "Go on.", "ok I have verified my email, continue", "I clicked the link, go on"])
def test_those_words_reach_the_application(task):
    s, b = session()
    assert s.check_form(b, task, {}) and b.apply_on and b.form_goes_on and b.apply_left is s.apply_left


@pytest.mark.parametrize("task", ["open the email from Nora", "I opened the email from Nora, reply to her", "Open Excel."])
def test_other_words_do_not(task):
    s, b = session()
    assert not (s.check_form(b, task, {}) and b.apply_on)


def test_an_application_that_was_stopped_is_kept():
    """18:12: it was stopped with Esc, and nothing of it was kept, so "go on" went to the planner."""
    s, b = session()
    s.apply_left = None
    b.apply_on, b.apply_sent, b.apply_left = True, False, apply.Left(mail_site=SITE)
    s.keep_application(b)
    assert s.apply_left is b.apply_left and s.apply_t == 10.0 and s.check_form(b, "Go on.", {}) and b.form_goes_on
