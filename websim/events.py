"""Shared event / hook names (Section 5 of the Phase 2 assignment).

Final names are locked by the whole team; keep this file as the single source.
"""
from enum import Enum


class EventType(str, Enum):
    REQUEST_ARRIVE = "REQUEST_ARRIVE"   # a request reaches a station (new or resume)
    QUEUE_ENTER = "QUEUE_ENTER"         # request accepted, joins the FIFO line
    SERVICE_START = "SERVICE_START"     # a server begins serving it
    SERVICE_END = "SERVICE_END"         # service finished, server released
    REQUEST_REJECT = "REQUEST_REJECT"   # new request refused (station full, "503")
    REQUEST_EXIT = "REQUEST_EXIT"       # request leaves the whole system
    STATE_CHANGE = "STATE_CHANGE"       # station counts changed (for time-weighted L, Lq, U)
    RESUME_HOLD = "RESUME_HOLD"         # PROPOSED addition: resume parked outside a full station
