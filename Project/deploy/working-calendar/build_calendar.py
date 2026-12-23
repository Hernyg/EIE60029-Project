"""Build the Fudan working calendar snapshot for M2 approval deadlines (EIE-74).

Run from this folder: python build_calendar.py  (writes fudan-2026-2027.json)

Sources, all checked on 21 December 2026:
- Fudan University 2026-2027 academic calendar (复旦大学2026-2027学年校历), published
  2026-06-15: https://xxgk.fudan.edu.cn/f3/b0/c5229a783280/page.htm
  First semester 2026-08-30 to 2027-01-09, second semester 2027-02-14 to 2027-06-26.
  Public holidays follow the university office's notices (以学校办通知为准).
- State Council notice on the 2027 holidays (国办发明电〔2026〕10号), 2026-11-05:
  https://www.gov.cn/zhengce/content/202611/content_7085101.htm
- Fudan HR office hours (人事处办公时间), Monday-Friday 08:00-11:30 and 13:30-17:00:
  https://hr.fudan.edu.cn/_t261/main.htm

Team decisions (Javid, 21 December 2026): office hours as above on every working day; the
winter break between the semesters is closed, including the Sunday 31 January make-up day.
Dates outside the covered range are left out, so M2 refuses to start a stage it cannot time.
"""

import json
from datetime import date, timedelta
from pathlib import Path

REVISION = "fudan-2026-2027-r1"
FIRST, LAST = date(2026, 12, 1), date(2027, 6, 26)  # coverage ends with the second semester
SESSIONS = (("08:00", "11:30"), ("13:30", "17:00"))

HOLIDAYS = {  # State Council 2027 notice, days off
    *(date(2027, 1, d) for d in range(1, 4)),  # New Year
    *(date(2027, 2, d) for d in range(5, 14)),  # Spring Festival
    *(date(2027, 4, d) for d in range(3, 6)),  # Qingming
    *(date(2027, 5, d) for d in range(1, 6)),  # Labour Day
    date(2027, 6, 9),  # Dragon Boat Festival
}
MAKE_UP_WORKDAYS = {date(2027, 1, 31), date(2027, 2, 14), date(2027, 5, 8)}
WINTER_BREAK = (date(2027, 1, 10), date(2027, 2, 13))  # between the two semesters


def is_working(day):
    if WINTER_BREAK[0] <= day <= WINTER_BREAK[1] or day in HOLIDAYS:
        return False
    return day in MAKE_UP_WORKDAYS or day.weekday() < 5


def build():
    days = {}
    day = FIRST
    while day <= LAST:
        sessions = SESSIONS if is_working(day) else ()
        days[day.isoformat()] = [
            {"starts_at": f"{day}T{start}:00+08:00", "ends_at": f"{day}T{end}:00+08:00"}
            for start, end in sessions
        ]
        day += timedelta(days=1)
    return {"revision": REVISION, "days": days}


if __name__ == "__main__":
    target = Path(__file__).with_name("fudan-2026-2027.json")
    target.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {target.name}: {REVISION}")
