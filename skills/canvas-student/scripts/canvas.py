#!/usr/bin/env python3
"""canvas-student: read-only Canvas LMS helper for students.

Standard library only. Every command prints JSON to stdout so an agent (or a
human with `jq`) can work with it. Nothing here ever submits, edits or deletes
anything in Canvas: all requests are GET.

Configuration (first match wins):
  1. env vars CANVAS_BASE_URL + CANVAS_TOKEN
  2. ~/.config/canvas-student/config.json  {"base_url": ..., "token": ...}
Run `canvas.py setup` once to create the config file (token read with getpass).
Use `--demo` on any command to run against bundled fake data.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("CANVAS_STUDENT_CONFIG", Path.home() / ".config" / "canvas-student" / "config.json"))
DEMO_PATH = Path(__file__).resolve().parent.parent / "demo" / "demo_data.json"
UTC = dt.timezone.utc


# --------------------------------------------------------------------------- client
class CanvasError(Exception):
    pass


class Client:
    """Tiny read-only Canvas REST client with Link-header pagination."""

    def __init__(self, base_url: str, token: str):
        self.base = base_url.rstrip("/")
        if not self.base.startswith("https://"):
            raise CanvasError("base_url must start with https://")
        self.token = token

    def get(self, path: str, params: dict | list | None = None, paginate: bool = True):
        url = path if path.startswith("http") else f"{self.base}/api/v1/{path.lstrip('/')}"
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
        out: list = []
        while url:
            if not url.startswith(self.base + "/"):
                raise CanvasError("refusing to follow a URL outside the configured Canvas host")
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8") or "null")
                    link = resp.headers.get("Link", "")
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    raise CanvasError("401 Unauthorized: token missing, expired or revoked") from None
                if e.code == 403:
                    raise CanvasError(f"403 Forbidden for {path}: your account cannot read this") from None
                if e.code == 404:
                    raise CanvasError(f"404 Not found: {path}") from None
                raise CanvasError(f"HTTP {e.code} for {path}") from None
            except urllib.error.URLError as e:
                raise CanvasError(f"network error: {e.reason}") from None
            if not isinstance(data, list) or not paginate:
                return data
            out.extend(data)
            m = re.search(r'<([^>]+)>;\s*rel="next"', link)
            url = m.group(1) if m else None
        return out


class DemoClient:
    """Serves bundled fake data with the same shapes the commands need."""

    def __init__(self):
        self.d = json.loads(DEMO_PATH.read_text(encoding="utf-8"))

    def get(self, path: str, params=None, paginate=True):
        d = self.d
        p = path.split("?")[0].strip("/")
        if p == "users/self":
            return d["user"]
        if p == "courses":
            return d["courses"]
        m = re.fullmatch(r"courses/(\d+)/assignment_groups", p)
        if m:
            return d["assignment_groups"].get(m.group(1), [])
        m = re.fullmatch(r"courses/(\d+)/assignments", p)
        if m:
            return d["assignments"].get(m.group(1), [])
        if p == "announcements":
            return d["announcements"]
        m = re.fullmatch(r"courses/(\d+)/modules", p)
        if m:
            return d["modules"].get(m.group(1), [])
        m = re.fullmatch(r"courses/(\d+)/pages/(.+)", p)
        if m:
            return d["pages"].get(m.group(2), {"title": m.group(2), "body": ""})
        raise CanvasError(f"demo data has no route for {path}")


def load_client(demo: bool):
    if demo:
        dc = DemoClient()
        os.environ.setdefault("CANVAS_STUDENT_NOW", dc.d["now"])
        return dc
    base, token = os.environ.get("CANVAS_BASE_URL"), os.environ.get("CANVAS_TOKEN")
    if not (base and token) and CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        base, token = base or cfg.get("base_url"), token or cfg.get("token")
    if not (base and token):
        raise CanvasError("not configured: run `canvas.py setup` or set CANVAS_BASE_URL and CANVAS_TOKEN (or use --demo)")
    return Client(base, token)


# --------------------------------------------------------------------------- helpers
def now() -> dt.datetime:
    fixed = os.environ.get("CANVAS_STUDENT_NOW")  # used by tests and demo for stable output
    return dt.datetime.fromisoformat(fixed.replace("Z", "+00:00")) if fixed else dt.datetime.now(UTC)


def parse_ts(s: str | None):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def strip_html(s: str | None) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", s, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    s = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", s))
    return re.sub(r"\s+([.,;:!?])", r"\1", s).strip()


def active_courses(c) -> list[dict]:
    cs = c.get("courses", {"enrollment_state": "active", "include[]": ["total_scores", "term"], "per_page": 100})
    return [x for x in cs if isinstance(x, dict) and x.get("name")]


def course_assignments(c, cid) -> list[dict]:
    return c.get(f"courses/{cid}/assignments", {"include[]": ["submission"], "per_page": 100})


def sub(a: dict) -> dict:
    return a.get("submission") or {}


def is_done(a: dict) -> bool:
    s = sub(a)
    return bool(s.get("submitted_at")) or s.get("workflow_state") in ("submitted", "graded", "pending_review") or s.get("excused")


def out(obj):
    json.dump(obj, sys.stdout, ensure_ascii=False, indent=2, default=str)
    sys.stdout.write("\n")


# --------------------------------------------------------------------------- commands
def cmd_setup(args):
    base = (args.base_url or input("Canvas URL (e.g. https://school.instructure.com): ")).strip().rstrip("/")
    token = os.environ.get("CANVAS_TOKEN") or getpass.getpass("Canvas access token (input hidden): ").strip()
    me = Client(base, token).get("users/self", paginate=False)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps({"base_url": base, "token": token}), encoding="utf-8")
    os.chmod(CONFIG_PATH, 0o600)
    out({"ok": True, "user": me.get("name"), "config": str(CONFIG_PATH)})


def cmd_whoami(c, args):
    me = c.get("users/self", paginate=False)
    out({"name": me.get("name"), "id": me.get("id")})


def cmd_courses(c, args):
    res = []
    for x in active_courses(c):
        e = (x.get("enrollments") or [{}])[0]
        res.append({"id": x["id"], "name": x["name"], "term": (x.get("term") or {}).get("name"),
                    "current_score": e.get("computed_current_score"), "final_score": e.get("computed_final_score")})
    out(res)


def cmd_grades(c, args):
    courses = [x for x in active_courses(c) if not args.course or str(x["id"]) == str(args.course)]
    res = []
    for x in courses:
        e = (x.get("enrollments") or [{}])[0]
        items = []
        for a in course_assignments(c, x["id"]):
            s = sub(a)
            items.append({"name": a.get("name"), "points_possible": a.get("points_possible"), "score": s.get("score"),
                          "state": s.get("workflow_state"), "missing": bool(s.get("missing")), "late": bool(s.get("late")),
                          "due_at": a.get("due_at"), "group_id": a.get("assignment_group_id")})
        res.append({"id": x["id"], "name": x["name"], "current_score": e.get("computed_current_score"),
                    "final_score": e.get("computed_final_score"), "assignments": items})
    out(res)


def cmd_upcoming(c, args):
    t0 = now(); t1 = t0 + dt.timedelta(days=args.days)
    res = []
    for x in active_courses(c):
        for a in course_assignments(c, x["id"]):
            due = parse_ts(a.get("due_at"))
            if due and t0 <= due <= t1 and not is_done(a):
                res.append({"course": x["name"], "course_id": x["id"], "name": a.get("name"), "due_at": a.get("due_at"),
                            "lock_at": a.get("lock_at"), "unlock_at": a.get("unlock_at"),
                            "points_possible": a.get("points_possible"), "url": a.get("html_url")})
    out(sorted(res, key=lambda r: r["due_at"]))


def cmd_missing(c, args):
    t0 = now(); res = []
    for x in active_courses(c):
        for a in course_assignments(c, x["id"]):
            s = sub(a); due = parse_ts(a.get("due_at")); lock = parse_ts(a.get("lock_at"))
            if s.get("missing") or (due and due < t0 and not is_done(a) and (a.get("points_possible") or 0) > 0):
                res.append({"course": x["name"], "name": a.get("name"), "due_at": a.get("due_at"),
                            "points_possible": a.get("points_possible"),
                            "still_open": bool(lock is None or lock > t0), "lock_at": a.get("lock_at")})
    out(sorted(res, key=lambda r: r["due_at"] or ""))


def cmd_announcements(c, args):
    courses = active_courses(c)
    if not courses:
        return out([])
    start = (now() - dt.timedelta(days=args.days)).date().isoformat()
    params = [("context_codes[]", f"course_{x['id']}") for x in courses] + [("start_date", start), ("end_date", (now() + dt.timedelta(days=1)).date().isoformat()), ("per_page", 50)]
    names = {f"course_{x['id']}": x["name"] for x in courses}
    res = [{"course": names.get(a.get("context_code"), a.get("context_code")), "posted_at": a.get("posted_at"),
            "title": a.get("title"), "message": strip_html(a.get("message"))[: args.chars]} for a in c.get("announcements", params)]
    out(sorted(res, key=lambda r: r["posted_at"] or "", reverse=True))


def what_if(groups: list[dict], assignments: list[dict], weighted: bool, target: float, at: dt.datetime | None = None) -> dict:
    """Uniform percentage needed on every not-yet-graded assignment to reach `target` (0-100).

    Ungraded work that can still be submitted counts as "remaining". Work that was not
    submitted and whose lock date already passed counts as 0 (it can no longer be done).
    Drop-lowest rules and retake/substitution policies are not modelled (see `notes`).
    """
    at = at or now()
    closed = 0
    by_group: dict = {}
    for a in assignments:
        if a.get("omit_from_final_grade") or not (a.get("points_possible") or 0):
            continue
        g = by_group.setdefault(a.get("assignment_group_id"), {"earned": 0.0, "graded": 0.0, "remaining": 0.0})
        s = sub(a)
        if s.get("excused"):
            continue
        lock = parse_ts(a.get("lock_at"))
        if s.get("score") is not None and s.get("workflow_state") == "graded":
            g["earned"] += float(s["score"]); g["graded"] += float(a["points_possible"])
        elif lock and lock < at and not is_done(a):
            g["graded"] += float(a["points_possible"]); closed += 1
        else:
            g["remaining"] += float(a["points_possible"])
    notes = ["Retake/substitution rules (e.g. a retake replacing a missed exam) are not modelled; ask your instructor."]
    if closed:
        notes.append(f"{closed} assignment(s) closed without submission were counted as 0.")
    if any((g.get("rules") or {}) for g in groups):
        notes.append("Some assignment groups have drop rules; they are ignored in this estimate.")
    gw = {g["id"]: float(g.get("group_weight") or 0) for g in groups}
    if weighted:
        # final = Σ w_g * (earned_g + x*rem_g)/total_g / Σ w_g   over groups that have points
        active = {gid: v for gid, v in by_group.items() if (v["graded"] + v["remaining"]) > 0 and gw.get(gid, 0) > 0}
        W = sum(gw[g] for g in active) or 1.0
        base = sum(gw[g] * v["earned"] / (v["graded"] + v["remaining"]) for g, v in active.items()) / W
        slope = sum(gw[g] * v["remaining"] / (v["graded"] + v["remaining"]) for g, v in active.items()) / W
        current = sum(gw[g] * (v["earned"] / v["graded"]) for g, v in active.items() if v["graded"]) / (sum(gw[g] for g, v in active.items() if v["graded"]) or 1)
    else:
        E = sum(v["earned"] for v in by_group.values()); G = sum(v["graded"] for v in by_group.values()); R = sum(v["remaining"] for v in by_group.values())
        tot = (G + R) or 1.0
        base, slope, current = E / tot, R / tot, (E / G if G else 0.0)
    t = target / 100.0
    needed = None if slope == 0 else (t - base) / slope
    return {
        "current_percent_on_graded": round(100 * current, 2),
        "guaranteed_if_zero_on_rest": round(100 * base, 2),
        "max_possible": round(100 * (base + slope), 2),
        "target": target,
        "needed_percent_on_remaining": None if needed is None else round(100 * needed, 1),
        "verdict": ("already reached" if base >= t else "not reachable" if base + slope < t else "reachable"),
        "notes": notes,
    }


def cmd_whatif(c, args):
    courses = [x for x in active_courses(c) if str(x["id"]) == str(args.course) or args.course.lower() in x["name"].lower()]
    if not courses:
        raise CanvasError(f"no active course matches {args.course!r}")
    x = courses[0]
    groups = c.get(f"courses/{x['id']}/assignment_groups", {"per_page": 100})
    full = c.get(f"courses/{x['id']}", paginate=False) if not isinstance(c, DemoClient) else {"apply_assignment_group_weights": c.d["weighted"].get(str(x["id"]), False)}
    res = what_if(groups, course_assignments(c, x["id"]), bool(full.get("apply_assignment_group_weights")), args.target)
    res.update({"course": x["name"], "weighted_groups": bool(full.get("apply_assignment_group_weights")),
                "groups": [{"name": g.get("name"), "weight": g.get("group_weight")} for g in groups]})
    out(res)


def cmd_calendar(c, args):
    t0 = now(); t1 = t0 + dt.timedelta(days=args.days)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//canvas-student//EN", "CALSCALE:GREGORIAN"]
    n = 0
    for x in active_courses(c):
        for a in course_assignments(c, x["id"]):
            due = parse_ts(a.get("due_at"))
            if not due or not (t0 <= due <= t1) or (is_done(a) and not args.include_done):
                continue
            stamp = due.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
            summary = f"{a.get('name')} — {x['name']}".replace(",", "\\,").replace(";", "\\;")
            lines += ["BEGIN:VEVENT", f"UID:canvas-{x['id']}-{a.get('id')}@canvas-student", f"DTSTAMP:{now().strftime('%Y%m%dT%H%M%SZ')}",
                      f"DTSTART:{stamp}", f"DTEND:{stamp}", f"SUMMARY:{summary}",
                      f"DESCRIPTION:{(a.get('html_url') or '')}", "BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY",
                      "DESCRIPTION:Prazo amanhã / Due tomorrow", "END:VALARM", "END:VEVENT"]
            n += 1
    lines.append("END:VCALENDAR")
    Path(args.out).write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    out({"file": str(Path(args.out).resolve()), "events": n})


def cmd_study(c, args):
    """Readable text of a course's module pages, for building study notes."""
    courses = [x for x in active_courses(c) if str(x["id"]) == str(args.course) or args.course.lower() in x["name"].lower()]
    if not courses:
        raise CanvasError(f"no active course matches {args.course!r}")
    x = courses[0]
    res = []
    for m in c.get(f"courses/{x['id']}/modules", {"include[]": ["items"], "per_page": 50}):
        if args.module and args.module.lower() not in (m.get("name") or "").lower():
            continue
        for it in m.get("items") or []:
            if it.get("type") == "Page" and it.get("page_url"):
                pg = c.get(f"courses/{x['id']}/pages/{it['page_url']}", paginate=False)
                res.append({"module": m.get("name"), "title": pg.get("title"), "text": strip_html(pg.get("body"))[: args.chars]})
    out({"course": x["name"], "pages": res})


# --------------------------------------------------------------------------- main
def main(argv=None):
    p = argparse.ArgumentParser(prog="canvas.py", description="Read-only Canvas LMS helper (JSON output).")
    p.add_argument("--demo", action="store_true", help="use bundled fake data")
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("setup"); s.add_argument("--base-url")
    sp.add_parser("whoami")
    sp.add_parser("courses")
    s = sp.add_parser("grades"); s.add_argument("--course")
    s = sp.add_parser("upcoming"); s.add_argument("--days", type=int, default=14)
    sp.add_parser("missing")
    s = sp.add_parser("announcements"); s.add_argument("--days", type=int, default=14); s.add_argument("--chars", type=int, default=600)
    s = sp.add_parser("whatif"); s.add_argument("course"); s.add_argument("--target", type=float, default=60.0)
    s = sp.add_parser("calendar"); s.add_argument("--days", type=int, default=60); s.add_argument("--out", default="canvas-deadlines.ics"); s.add_argument("--include-done", action="store_true")
    s = sp.add_parser("study"); s.add_argument("course"); s.add_argument("--module"); s.add_argument("--chars", type=int, default=4000)
    args = p.parse_args(argv)
    try:
        if args.cmd == "setup":
            return cmd_setup(args)
        c = load_client(args.demo)
        {"whoami": cmd_whoami, "courses": cmd_courses, "grades": cmd_grades, "upcoming": cmd_upcoming, "missing": cmd_missing,
         "announcements": cmd_announcements, "whatif": cmd_whatif, "calendar": cmd_calendar, "study": cmd_study}[args.cmd](c, args)
    except CanvasError as e:
        out({"error": str(e)})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
