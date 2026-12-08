"""Watch Edugate's public "offered courses" list and email when a watched section opens.

    python watcher.py MINUTES      check every 30 s for MINUTES minutes (0 = one check)

Email goes through a Google Apps Script web link in the MAIL_URL secret (no password stored anywhere).
"""
import http.cookiejar, os, re, sys, time, urllib.parse, urllib.request

WATCH = [  # (course code, lecture section, label)
    ("429", "88549", "429 أمن الحاسبات (Mon/Wed 4-5:50pm, tutorial 88550)"),
    ("457", "88551", "457 تقنيات الانترنت (Mon/Wed 2-3:50pm, tutorial 88552)"),
]
DEPT_INDEX = "14_0_0"  # CS department in the guest tree (lists both sections)
EVERY = 30             # seconds between checks

TREE = "https://edugate.ksu.edu.sa/ksu/ui/guest/timetable/index/scheduleTreeCoursesIndex.faces"
LIST = "https://edugate.ksu.edu.sa/ksu/ui/guest/timetable/index/scheduleCoursesIndex.faces"
ADD = "https://edugate.ksu.edu.sa/ksu/ui/student/registration/index/forwardMainReg.faces"


class Edugate:
    def __init__(self):
        self.vs = None

    def _open(self, url, fields=None):
        data = urllib.parse.urlencode(fields).encode() if fields else None
        req = urllib.request.Request(url, data, headers={"Referer": url})
        return self.op.open(req, timeout=40).read().decode("utf-8", "replace")

    def _view_state(self, html):
        m = re.search(r'ViewState:2" value="([^"]*)"', html)
        if not m:
            raise RuntimeError("no ViewState on page")
        return m.group(1)

    def _new_session(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.op.addheaders = [("User-Agent", "Mozilla/5.0")]
        html = self._open(TREE)
        html = self._open(TREE, {"myForm": "myForm", "myForm:select2": "1", "myForm:select1": "4",
                                 "myForm:indexs": DEPT_INDEX, "myForm:commandLink": "myForm:commandLink",
                                 "javax.faces.ViewState": self._view_state(html)})
        self.vs = self._view_state(html)

    def status(self, course, section):
        for _ in range(2):
            if not self.vs:
                self._new_session()
            html = self._open(LIST, {"myForm": "myForm", "myForm:tableItem": "0", "myForm:sectionTypeItem": "0",
                                     "myForm:sectionStatusItem": "-1", "myForm:courseCodeId": course,
                                     "myForm:courseNameId": "", "myForm:searchTimeCmd": "myForm:searchTimeCmd",
                                     "javax.faces.ViewState": self.vs})
            i = html.find("<td>%s</td>" % section)
            m = re.search(r'<span style="color:[^"]*">\s*([^<\s]+)\s*</span>', html[i:html.find("</tr>", i)]) if i >= 0 else None
            if m:
                self.vs = self._view_state(html)
                return m.group(1)
            self.vs = None  # session expired: start over once
        raise RuntimeError("section %s not found for course %s" % (section, course))


def email(subject, body):
    url = os.environ.get("MAIL_URL")
    print("EMAIL:", subject, "|", body.replace("\n", " / "), flush=True)
    if not url:
        print("  (MAIL_URL not set, not sent)", flush=True)
        return
    q = urllib.parse.urlencode({"subject": subject, "body": body})
    r = urllib.request.urlopen(url + ("&" if "?" in url else "?") + q, timeout=60).read().decode("utf-8", "replace")
    print("  sent:", r[:80], flush=True)


def main():
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 0
    end = time.time() + minutes * 60
    eg, last, fails = Edugate(), {}, 0
    while True:
        try:
            now = {s: eg.status(c, s) for c, s, _ in WATCH}
            print(time.strftime("%H:%M:%S"), now, flush=True)
            fails = 0
            opened = [(s, label) for c, s, label in WATCH if now[s] == "مفتوحة" and last.get(s) != "مفتوحة"]
            if opened:
                email("OPEN NOW: %s on Edugate" % " + ".join(s for s, _ in opened),
                      "\n".join("%s - lecture %s is OPEN" % (label, s) for s, label in opened) + "\n\nAdd it now: " + ADD)
            last = now
        except Exception as e:
            fails += 1
            eg.vs = None
            print(time.strftime("%H:%M:%S"), "check failed (%d in a row): %s" % (fails, e), flush=True)
            if minutes == 0:
                sys.exit(1)
        if time.time() + EVERY > end:
            break
        time.sleep(EVERY)


if __name__ == "__main__":
    main()
