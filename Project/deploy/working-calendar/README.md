# Fudan working calendar (EIE-74)

`fudan-2026-2027.json` is the working calendar snapshot that D serves to M2 for approval deadlines: 24 elapsed hours per stage, pausing on closed dates in Asia/Shanghai. The format is described in the [working calendar contract](../../contracts/d-approval-calendar.md). Production mounts the file read-only: set `CAMPUS_WORKING_CALENDAR_PATH` to its absolute path (see the [deploy README](../README.md)).

## What it contains

- **Coverage:** 1 December 2026 to 26 June 2027, the end of the second semester. A date outside that range is missing, so M2 refuses to start a stage whose deadline it cannot calculate. A stage starting at 08:00 on Friday 25 June cannot finish within this snapshot.
- **Working days:** Monday to Friday, plus the State Council make-up workdays. Each working date counts from local midnight to the following midnight. A stage starting Friday 18 December 2026 at 15:00 expires Monday 21 December at 15:00.
- **Closed days:** weekends, the 2027 public holidays and the winter break, 10 January to 13 February 2027. This includes the Sunday 31 January make-up day, which falls inside the break.

## Sources

| Source | Used for |
| --- | --- |
| [Fudan University 2026–2027 academic calendar](https://xxgk.fudan.edu.cn/f3/b0/c5229a783280/page.htm), published 15 June 2026 | Semester dates and the winter break |
| [State Council notice 国办发明电〔2026〕10号](https://www.gov.cn/zhengce/content/202611/content_7085101.htm), 5 November 2026 | 2027 holidays and make-up workdays. The Fudan calendar says holidays follow the university office's notices. |

Revision r2 implements the EIE-71/EIE-74 decision in [PR #40](https://github.com/Hernyg/EIE60029-Project/pull/40).
It replaces the seven-hour office schedule and keeps the r1 date classifications.
The team treats Sunday 14 February 2027 as open because it is a make-up day
outside the winter closure. Staff availability has not been verified.

## Updates and corrections

1. Change the rules in `build_calendar.py`, bump `REVISION` (for example `fudan-2026-2027-r3`), and run `python build_calendar.py`.
2. Run `m2-classrooms/tests/test_fudan_calendar.py` and update its expected dates.
3. Open a pull request. The D owner (Herman) and the M2 owner (Natália) must both approve it, because the calendar changes M2 deadlines.
4. After it merges, replace the file on the production host and restart D. D reads the file only at startup.

Existing stages keep the deadline stored when they started. Only new stages use the corrected calendar.
