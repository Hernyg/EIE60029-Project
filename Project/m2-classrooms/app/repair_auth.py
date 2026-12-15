"""EIE-48 repair coordination authentication (Herman's decisions, 9 December 2026).

M3 proves itself with a route-scoped shared secret in `X-Service-Token`. Commands also carry
the technician's current D session in `Authorization: Bearer`; M2 resolves it with D's
`/auth/me` and never stores or logs it. M2 relies on M3 for the ticket assignment check and
independently checks M1's `M3_REPAIR/{ticket}` protection before recording a cancellation.
"""

import hmac

from app.errors import Problem

SERVICE_HEADER = "X-Service-Token"
COORDINATION_PREFIX = "/api/v1/repair-coordination"
M3_SERVICE_ACTOR = "m3-service"


def unauthenticated(message):
    return Problem(401, "UNAUTHENTICATED", message)


class M3ServiceAuthorizer:
    def __init__(self, identity, service_token: str):
        self.identity = identity
        self.service_token = service_token.encode()

    def presents_service_token(self, request) -> bool:
        presented = request.headers.get(SERVICE_HEADER)
        return bool(self.service_token and presented) and hmac.compare_digest(
            presented.encode(), self.service_token
        )

    def authorize_service(self, request) -> str:
        if not self.service_token:
            raise Problem(
                503,
                "REPAIR_AUTHORIZATION_UNAVAILABLE",
                "Repair coordination authorization could not be verified.",
            )
        if not self.presents_service_token(request):
            raise unauthenticated("A valid M3 service credential is required.")
        return M3_SERVICE_ACTOR

    def authorize(self, request, *, ticket_id, room_id) -> str:
        self.authorize_service(request)
        if not ticket_id or not room_id:
            raise Problem(403, "FORBIDDEN", "Repair commands must name a ticket and room.")
        scheme, _, session = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not session.strip():
            raise unauthenticated("The technician's D session is required.")
        actor = self.identity.actor(session.strip())
        if "technician" not in actor.roles:
            raise Problem(403, "FORBIDDEN", "Only a repair technician may coordinate repairs.")
        return actor.id
