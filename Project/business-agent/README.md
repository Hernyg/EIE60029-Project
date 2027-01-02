# Conversational business tools

The stdio MCP server gives a conversational host access to the campus modules through their public HTTP APIs. A single server process uses one signed-in user's D session. The campus services retain permission checks, booking rules and state transitions. See [assignment §5](../../Notes/assignment/assignment-brief.en.md#5-additional-task-a-natural-language-conversational-business-agent).

| Module | Operations |
| --- | --- |
| M1 | Find available seats by period, optional room and outlet type, reserve a seat, view booking history |
| M2 | Submit a classroom application, view its status or list your applications, withdraw the current version |
| M3 | Report a fault, view ticket status or list accessible tickets, cancel a ticket |

## Attach to a conversational host

1. From this directory, run **uv sync --locked --no-dev**.
2. In the host's stdio MCP configuration, set the command to **uv** and the arguments to **--directory**, this directory's absolute path, **run**, **--locked**, **--no-dev**, and **campus_tools.py**, in that order.
3. Supply **CAMPUS_SESSION_TOKEN** to the process through the host's secret configuration. Obtain a user-scoped bearer session from D's login flow. The module origins default to **http://127.0.0.1:8001** for M1, **:8003** for M2, and **:8002** for M3. Override them with **CAMPUS_M1_URL**, **CAMPUS_M2_URL**, and **CAMPUS_M3_URL**. Use trusted HTTPS endpoints for remote services.
4. In the host, require user approval for **confirm_action**. The host asks for missing or ambiguous details and displays the prepared payload before requesting approval. A prepared action can be used once within five minutes. The host approval setting supplies the user's consent. The server enforces that only the prepared payload can be submitted.

Try “I want to reserve a classroom.” The host should ask for the missing room, period, and purpose before preparing the application. The returned application ID can be used to check status or prepare a withdrawal.

## Verify

Run **uv run --locked python -m pytest -q** and **uv run --locked ruff check .** from this directory. The business-agent CI workflow installs the locked project, runs these checks, and starts an MCP stdio session without contacting any modules.

A live smoke passed with a new local PostgreSQL database and all four services from the delivery draft. It authenticated through D and used the actual MCP transport for M1 seat search, booking and history, M2 submission, status and withdrawal, and M3 reporting, status and cancellation. The smoke also checked that a missing-field request produced clarification and that preparation and replay did not create an extra booking.

Validation used an MCP client with preselected tool calls. A live conversation in the team's chosen host and its production installation and invocation still need verification. DeepSeek Harness packaging depends on the team's host choice and plugin interface. See the [MCP server guide](https://modelcontextprotocol.io/docs/develop/build-server).

## Live host acceptance (EIE-49)

Use a synthetic account. Require an approval prompt on every **confirm_action** call.
If the host cannot enforce this, leave write tools disabled.

1. Prepare a classroom application. Check the host shows the room, period and purpose.
   Decline the request. Have the host call **decline_action** with that ID.
   Check application history is unchanged and the discarded ID cannot be confirmed.
2. Prepare a new application and explicitly approve the displayed details.
   Check history shows exactly one matching application. Reusing the ID must fail.
3. Record the host, version, approval setting and observed results without tokens or personal data.

The server can discard a proposal when instructed. It cannot observe a host-side denial
on its own. Live host acceptance remains pending until both paths are observed.
