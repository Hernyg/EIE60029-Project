# Meeting summary - 30 October 2026 (OBS)

**Source:** the complete [timestamped machine transcript](meeting-2026-10-30-transcript.md) of OBS recording `2026-10-30 13-00-51.mp4`, approximately 23 minutes 7 seconds. Date comes from the filename, corroborated by file creation time and OBS start/stop logs; local time is interpreted as Asia/Shanghai. Prepared 3 November 2026. This is the second meeting according to its opening, not the already documented Tencent meeting of 25 October.

**Status:** evidence-backed summary of machine-transcribed discussion, pending human review against audio. Speakers are not reliably identified. The recording ends during cloud-account troubleshooting, so no later decisions are captured. This summary does not approve proposals or change the requirements baseline.

## Recorded working direction

| Topic | What the recording supports | Time |
| --- | --- | --- |
| Review before main | The opening explicitly requires a pull request and review by one other team member before merging into main. A later comment suggests direct pushes for documentation; do not treat that as an agreed exception. The maintained [project rules](../../AGENTS.md) require PR review for documentation too. | 00:00-01:15 |
| Review module preparations | The meeting reviews Ayman's repair proposal and Javid's availability/allowance work; preparation documents should also be in repository Notes, with Linear linking the work. | 00:30-07:18; 11:35-13:28 |
| Backend and local setup | The foundation presenter describes four Python/FastAPI services (D, M1, M2, M3), one PostgreSQL instance per environment, separate module schemas, SQLAlchemy/Alembic and Docker Compose starting all four backends. This is presented as the existing direction, without an item-by-item all-owner approval record. The spoken suggestion to transfer data between databases does not authorize cross-module database access; public interfaces remain required. | 08:15-09:08 |
| Frontend direction | A WeChat Mini Program is described as running separately in its development tools. Student, teacher and technician views are discussed, with shared navigation and a consistent theme/style. | 09:08-10:30 |
| Start with an MVP | Participants favor implementing basic booking/core behavior and refining complex restrictions through small changes, rather than extending planning indefinitely. Required rules remain tracked; the conversation does not remove them from scope. | 15:29-18:15 |

## Proposals and unresolved policies

**M3 acceptance and reopening (02:26-07:18).** Repairs block room availability through M1. The discussion asks whether technician completion immediately reopens a room or whether requester/admin acceptance must happen first, and what rejection after reopening would do to bookings. Photo evidence and manual/automatic acceptance are discussed. The deadline is inconsistent: the machine text contains seven weeks, seven days and a suggestion of five days. No final numeric deadline or complete transition/recovery rule is established. Preserve the assignment's acceptance-based reopening requirement and resolve the exact workflow with Ayman and affected owners. Dispatcher and technician terminology also needs clarification; the conversation alone does not establish a new role model.

**Temporary frontend and design (09:17-11:35).** A basic unstyled HTML client is proposed for early backend/MVP work. Shared style guidance and a common design project/library are suggested. One speaker volunteers to prepare low-fidelity Figma designs and present alternatives at the next meeting; that person's identity is not verified by this transcript. No frontend framework, final visual system or complete frontend ownership allocation is finalized here.

**M1 allowance and booking limits (12:15-17:22).** Back-to-back four-hour bookings may allow eight continuous hours, raising the assignment's fatigue/fairness concern. A one-hour buffer is discussed but has drawbacks; no replacement policy is finalized. A nearest-hour rounding proposal is raised for early checkout (less than 30 minutes down, more than 30 minutes up), but the exact midpoint and consistency with minute-based allowance accounting are unresolved. Check-in around T-10/T+15, penalty thresholds and 72-hour advance booking are mentioned, but the spoken penalty durations, teacher exemptions and active-booking/rolling-window wording are ambiguous. Do not replace the existing M1 draft with these phrases. Javid and Herman should reconcile them against the allowance examples and retain explicit unanswered decisions.

**MVP target (17:45-18:15).** One or two weeks is proposed; participants respond that one week should be feasible for a basic MVP. If counted from the recording date, one week is 6 November 2026; this is a derived planning target, not a verified committed deadline. The recording calls for deciding each member's MVP task, but does not capture a complete task breakdown with acceptance criteria.

**Cloud access (17:22-23:07).** Javid is reported to have logged in and may help other members. The remaining discussion troubleshoots Huawei Cloud invitation links, account lockouts, password resets and SMS-dependent administration. Access for everyone and deployment readiness are not demonstrated. The transcribed balance/credit amount is low confidence and is intentionally not treated as reliable evidence. No credentials are reproduced in this summary.

## Follow-up actions supported by the discussion

These are follow-ups to confirm, not newly assigned Linear tickets or invented agreement.

| Follow-up | Participating owner / confirmation needed | Existing reference |
| --- | --- | --- |
| Reconcile repair states, dispatcher/technician naming, manual/automatic acceptance, reopening and the numeric deadline; preserve M1 blocking until the agreed acceptance event. | Ayman, Javid and affected consumers | [M3 requirements](../requirements/m3-repairs.md); EIE-53 / EIE-63 / EIE-48 |
| Review Javid's availability endpoints with M2 and M3; finalize existing-booking conflicts and recovery behavior. | Javid, Natalia, Ayman; Herman for D dependencies | [Availability proposal](../decisions/m1-availability-contract-proposal.md); EIE-48 / EIE-61 |
| Resolve back-to-back use, checkout rounding, teacher exemptions, exact allowance limits and penalty wording; keep fairness concerns visible. | Javid and Herman, with affected owners | [M1 requirements](../requirements/m1-seat-booking.md); EIE-51 / EIE-61 |
| Record whether the described setup is agreed; choose remaining versions/tooling and public-interface/data-access rules. Identity and catalogue details are not reviewed in this recording. | Herman and all owners | [Shared foundation proposals](../decisions/shared-foundation-proposals.md); EIE-60 / EIE-45 / EIE-46 |
| Confirm the low-fidelity-design volunteer and prepare Figma alternatives plus common style guidance. | Volunteer at approximately 11:10; name to confirm | EIE-50 / EIE-64 |
| Define one small MVP task per owner with acceptance criteria, dependencies and a confirmed deadline. Distinguish an initial slice from unfinished required rules. | All owners; Herman coordinates | EIE-50 / EIE-64 |
| Help teammates verify separate cloud access and resolve invitation/lockout/SMS issues before claiming deployment readiness. | Javid offered as a possible helper; cloud/account owners to confirm | EIE-50 / shared delivery decisions |

## Verification and limitations

The entire 23:06.965 decoded audio was processed locally with Whisper turbo in five-minute sections; the transcript includes all 201 emitted segments with timestamps. No external transcription service was used, the original video was preserved, and intermediate files remain outside the repository. Document/link checks verify the artifacts, not speech accuracy. No manual listening pass, speaker diarization, audio-accuracy measurement, application implementation or application tests are claimed. Review the flagged passages before making policy decisions. In particular, this recording is evidence of discussing proposals; it is not proof of unanimous approval of the full stack, identity/catalogue contracts or all business rules.
