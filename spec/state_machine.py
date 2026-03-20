class InvalidStateTransition(ValueError):
    pass


OUTBOUND_TRANSITIONS = {
    ("draft", "funded"): "funding",
    ("funding", "recipient_opened"): "pending_claim",
    ("pending_claim", "recipient_opened"): "pending_claim",
    ("pending_claim", "sweep_broadcast"): "finalizing",
    ("finalizing", "confirmations_reached"): "finalized",
    ("draft", "cancelled"): "cancelled",
    ("funding", "cancelled"): "cancelled",
    ("pending_claim", "cancelled"): "cancelled",
    ("finalizing", "cancelled"): "finalizing",
    ("finalized", "cancelled"): "finalized",
    ("pending_claim", "expired"): "expired",
    ("finalizing", "expired"): "expired",
}

INBOUND_TRANSITIONS = {
    ("received_link", "lookup_started"): "verifying",
    ("verifying", "lookup_succeeded"): "claimable",
    ("claimable", "finalize_started"): "finalizing",
    ("finalizing", "confirmations_reached"): "finalized",
    ("received_link", "cancelled"): "cancelled",
    ("verifying", "cancelled"): "cancelled",
    ("claimable", "cancelled"): "cancelled",
    ("finalizing", "cancelled"): "cancelled",
    ("finalizing", "expired"): "expired",
}


def advance_outbound_status(current_status, event):
    try:
        return OUTBOUND_TRANSITIONS[(current_status, event)]
    except KeyError as error:
        raise InvalidStateTransition(
            f"invalid outbound transition from {current_status!r} via {event!r}"
        ) from error


def advance_inbound_status(current_status, event):
    try:
        return INBOUND_TRANSITIONS[(current_status, event)]
    except KeyError as error:
        raise InvalidStateTransition(
            f"invalid inbound transition from {current_status!r} via {event!r}"
        ) from error

