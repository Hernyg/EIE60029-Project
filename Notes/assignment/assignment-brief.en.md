# Software Process Management and Engineering Ethics

## Course Practice Project (PJ) Assignment Brief

Fudan University, School of Computing and Intelligent Innovation · Autumn semester, academic year 2026–2027

**Source date:** 8 October 2026.  
**Original:** [Chinese assignment brief](Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf), six pages.
**Translation note:** This is a full English translation of the brief, including Appendix 1. Headings, tables and lists have been reformatted for Markdown; repeating page headers and footers are omitted. The Chinese PDF is the authoritative source. This document does not add team decisions or a numerical marking rubric.

## 1. Project description

This semester's practical project is a **Campus Resource Service Platform**. It centers on study-seat reservations and extends to campus-space requests and maintenance.

The project requires the use of **AI programming assistants** (intelligent agents such as Codex or Qoder). Assessment focuses less on the number of implemented features and more on whether you can use intelligent agents in an organized way to develop a deliverable system.

In assessment, a thoughtful, planned development process takes priority over accumulating features.

Choose your own technology stack; an enterprise-grade approach is recommended. No starter code or scaffolding is provided.

## 2. Teams and modules

### Team organization

- Form project teams of approximately six people. Each team independently completes a full system.
- Each project team must contain at least three module groups, each taking responsibility for one module.
- Each project team has its own exclusive development, test and production environments. Module groups within that team share the team's environments.
- The project team is the unit for environments and grading; the module group is the unit for development and division of work.

### Module breakdown

| Module | Name | Main functions |
| --- | --- | --- |
| M1 | Study-seat reservation | Search seats by criteria, reserve time slots, check in, record violations, reuse booking history |
| M2 | Whole-classroom reservation and approval | Permission thresholds, application submission, multilevel approval (approve/reject), automatic cancellation on timeout |
| M3 | Facilities repair tickets | Fault reporting, dispatch, repair-in-progress status, escalation on timeout, completion acceptance and evaluation |
| D | Shared layer | RBAC-based identity and permissions, space and seat master data, notification services, operation auditing, etc. |

The project team decides ownership of shared layer D: one module group may take responsibility, or ownership may be split by subdomain. Weigh workload balance, contract governance and fault accountability, among other factors. Produce a written decision record explaining the chosen approach, the considerations, the supporting rationale and how the team reached agreement.

See **Appendix 1** for M1. Refine requirements for M2, M3 and D through interaction with AI, based on your own understanding.

### Cross-module integration

The following two state write-back flows and one seat-state traceability requirement are examples of cross-module integration. Each team must discuss whether additional integration points are needed.

- **M3 → M1:** When a study room has a repair ticket in the "under repair" state, all seats in that room are automatically removed from the reservable list. They are automatically restored after the repair ticket passes acceptance.
- **M2 → M1:** Once a whole-classroom reservation is approved, all seats in that room are occupied for the reserved period and unavailable for individual reservations. Roll this back if approval is rejected or the application is automatically cancelled on timeout.
- **M1 seat-state traceability:** Seat state must record its write source: M1's own reservation, M2 approval-based occupation, or M3 repair-based removal. This supports traceability and acceptance checks.

## 3. Assessment priorities

### Human–AI collaboration

Assessment considers how humans and AI divide work, verify results and apply constraints. The following are required:

| Aspect | Requirement |
| --- | --- |
| Providing rules | Record project conventions in machine-readable form, such as `AGENTS.md` or a specification, and version them alongside the code. Do not repeat them in every conversation. AI should not need to be told the same thing repeatedly. |
| Task delegation | Tasks delegated to AI must have clear scope, constraints and acceptance criteria. Produce a plan before implementation. |
| Quality assurance | Be able to explain quality risks in AI-generated code and how you address them. |

### Engineering practice

#### Version control

Use version control throughout the project, starting with the first commit. Commit history is the primary evidence of the development process; AI conversation logs cannot replace it.

| Aspect | Requirement |
| --- | --- |
| Artifact coverage | Version code, project rule files, requirements and decision records, migration scripts, pipeline configuration and other artifacts. Commit continuously as the project progresses instead of submitting everything at the end. |
| Commit quality | Commit messages must correspond to tasks or requirements and explain what changed and why. AI-generated changes must undergo human acceptance before being committed. Avoid large batches of changes that cannot be reviewed. |
| Branching and merging | Define a clear branching and merging strategy. Changes must be reviewed through merge requests before merging. Humans must handle code conflicts; AI must not merge conflicts on its own. |
| Version tags | Deployed versions must have traceable tags. Be able to trace a deployment back to its commit and explain which changes each release includes. |

#### Delivery pipeline

Automate deployment to the test server and production environment as early as possible.

| Stage | Requirement |
| --- | --- |
| Build | Commits and merge requests automatically trigger builds. If tests fail, later stages must not run. |
| Quality gates | Changes cannot merge if tests fail. Cross-module, shared-layer and schema changes require review within the team. |
| Test environment | The pipeline deploys automatically without manual intervention. One deployment covers all modules delivered by the team. |
| Production environment | Releases require manual approval and must support rollback. Be able to explain which version is currently running. |
| Release coordination | Each team has an exclusive production environment, unaffected by other project teams. Within the team, module release order must be coordinated. |

#### Data evolution

Continuously evolve the database schema and initialization data during iterations.

| Aspect | Requirement |
| --- | --- |
| Schema migrations | Submit structural changes as versioned migration scripts that can be executed repeatably. Manual database changes are prohibited. It must be possible to replay all migrations from an empty database to the latest version in a single run. |
| Seed data | Use scripted, idempotent seed data, separate from business data, and update it alongside structural changes. |

Agree on deployment windows or an equivalent mechanism to prevent another module's integration tests from reporting false failures while a module is being deployed.

#### Other requirements

- Establish a clear, traceable requirements baseline. Every requirement must identify its implementation and verification method. Explicitly record unfinished items instead of removing them from the list. A requirement without acceptance criteria is incomplete.
- Tests must actually verify behavior. AI can easily generate tests that look complete but test nothing: asserting constants, covering empty branches or mocking away the logic under test. Verify test effectiveness by deliberately breaking the implementation and observing whether tests fail.
- Script infrastructure as far as possible instead of relying on manual, command-by-command server operations. Docker or similar containerization approaches and associated configuration are recommended.

### Architecture and decisions

Understand and evaluate the candidate approaches proposed by AI instead of directly accepting its first suggestion.

A separate individual course paper is also required, discussing process management and engineering ethics in the context of the team's practice.

## 4. Integrating engineering ethics

This course also assesses engineering ethics. During development, each team must consider how to integrate engineering ethics into every project stage in the context of its own system, instead of writing about it retrospectively after the project ends. Each member must ultimately include this material in their individual course paper.

### Reflection in individual reports

Each member must connect their analysis and reflections to work they personally participated in: which ethical issues the team identified or encountered, how it responded and which questions remain unresolved. The analysis must be based on actual circumstances in the team's development process.

## 5. Additional task: a natural-language conversational business agent

After completing the requirements above, additionally implement an agent that carries out business operations through natural-language conversation. It should support the system's main operations.

This is an additional requirement and does not change the need to fulfill any preceding requirement.

### Business scope

Conversation should cover the principal operations of all three business modules:

| Module | Example operations |
| --- | --- |
| M1: Study-seat reservation | Find available seats, make reservations, query history |
| M2: Whole-classroom reservation and approval | Submit classroom reservation applications, query application status, withdraw applications |
| M3: Facilities repair tickets | Report faults, query ticket status, cancel tickets |

These are examples only. Generalize the capabilities as far as possible where feasible.

### Implementation approach

This project concerns the same technical system as the **DeepSeek Harness ("Everything is a Plugin.")** analyzed in the course's individual lab. Therefore, implementing the agent as a DSH plugin is recommended:

- Invoke business capabilities through each module's public interfaces, without coupling to module internals.
- Include plugin installation, configuration and invocation in this project's deployment pipeline.

### Evaluation points

The real value of this additional task is to check whether integration between the preceding modules actually works. Assessment therefore focuses on:

| Evaluation point | Explanation |
| --- | --- |
| Real calls rather than simulation | Business capabilities must be called through each module's public interfaces. Direct access to another module's database or internal implementation is prohibited. If business logic is reimplemented inside the agent for convenience, this task is considered incomplete. |
| Handling uncertainty | If the intended operation is unclear, the agent should ask follow-up questions instead of acting on its own. For example, for "I want to reserve a classroom," the agent asks about time and location. |

## 6. Review milestones

There are no uniform deadlines for completing each stage. Each project team arranges its own pace.

| Milestone | Deliverables |
| --- | --- |
| Project kickoff | Team formation complete; modules claimed by module groups; internal division of work; shared-layer ownership approach and decision record |
| First review | Requirements baseline; task breakdown and dependencies; architecture setup and first-iteration functionality; project-level rule files and AI collaboration approach; risk identification |
| Second review | Main functionality complete and integration flows working; integration tests passing; schema migrations executed automatically in the pipeline; demonstrable end-to-end flow from commit to deployment; quality assurance methods |
| Final demonstration | Full functionality demonstration plus an explanation of human–AI collaboration and engineering practice |

## 7. Final demonstration requirements

Presentation material must include **live demonstrations, rather than screenshots**, of the following:

1. Start from a completely new environment and deploy through the pipeline.
2. Submit a change and observe the automatically triggered build and tests.
3. Execute a deployment containing a schema change and explain how the data evolves. You may select an example from project history.
4. Demonstrate a production release and rollback.
5. Demonstrate a cross-module flow: module A calls module B over the network, showing the resulting state write-back.

If you implement the additional task in Section 5, also demonstrate a business operation driven by natural-language conversation.

## 8. Matters left to each team's discretion

The following are left to each project team: how requirements documents are organized (user stories, use cases, prototypes, etc.), scheduling and technology choices, choice of AI tools and the shared-layer ownership approach.

Freedom of choice does not remove the underlying requirements. Requirements must be traceable, progress must be visible, decisions must have supporting reasons and AI output must be verifiable.

## Appendix 1: Study-room reservation system description

### System overview

The university opens a number of study rooms for students. Seat utilization is low: students often struggle to find seats while bags occupy seats whose users are absent. To improve utilization and turnover, the university is considering dynamically adjusting the number of study rooms and using information technology to improve seat utilization.

**Student interface:** The student interface may be implemented on mobile as a WeChat Mini Program or in a web browser as a web application.

### Basic concepts

**Study room:** A place for students to study, including ordinary classrooms, dedicated library study rooms and study spaces in other areas. Study rooms may be centrally managed by the university or belong to departments. Department-owned study rooms are open only to students from that department. Administrators centrally manage study-room registration, deregistration and availability.

**Study seat:** A registered seat in a study room, with a unique identifier, which can be reserved as needed. Administrators centrally manage seat registration, deregistration and availability.

### Specific requirements

1. **Configuration management:** System administrators can manage all system configuration, roles and permissions through the study-seat reservation system.
   - Configure available study rooms and their opening hours.
   - Define new roles and permissions, such as room administrators (managing study rooms and seats) and operations administrators (viewing statistics and reservations). Each role has its own permissions and scope of content it can manage or participate in.
2. **Reservations:** Students can view available study rooms and reserve study time. To improve seat utilization and reduce fatigue from continuous study, reservations use whole-hour units, with a maximum of four hours per reservation (adjustable through a system parameter).
3. **Check-in:** Students must be able to check in after arriving at their reserved seats. The study-room display must show a dynamic room-associated code or QR code each day. For web check-in, students enter the code; for WeChat check-in, they scan the QR code.
4. **Reminders and violation records:** Send a push reminder 15 minutes before the reservation starts (for example, by email or a WeChat service account). If the student has not checked in 10 minutes after the start time, send another reminder. If they have not checked in after 15 minutes, automatically cancel the reservation, release the seat, notify the student and record one violation in the backend.
5. **Search and history:** Students must be able to conveniently search for seats matching their needs, view past reservations and reserve a previously booked seat again.
6. **Operations management:** Administrators view study-room and seat reservations to adjust management strategies and improve resource utilization.
7. **Special seat indicators:** Mark seats near fixed electrical outlets or movable power-track outlets so students using electronic devices can identify them. Students must also be able to use this attribute as a search criterion.
