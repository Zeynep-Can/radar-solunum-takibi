from __future__ import annotations

from enum import Enum

from config import DEFAULT, StateSettings


class AppState(str, Enum):
    NO_PRESENCE = "NO_PRESENCE"
    DETERMINE_DISTANCE = "DETERMINE_DISTANCE"
    ESTIMATE_BREATHING = "ESTIMATE_BREATHING"
    MOVING = "MOVING"


class StateMachine:
    def __init__(self, s: StateSettings = DEFAULT.state):
        self.s = s
        self.state = AppState.NO_PRESENCE
        self._empty_since: float | None = None
        self._calm_since: float | None = None

    def on_label(self, label: str, t: float) -> bool:
        prev = self.state
        if label == "empty":
            self._empty_since = t if self._empty_since is None else self._empty_since
            if t - self._empty_since >= self.s.empty_hold_s:
                self.state = AppState.NO_PRESENCE
        else:
            self._empty_since = None
            if label == "moving":
                self.state = AppState.MOVING
                self._calm_since = None
            elif self.state in (AppState.NO_PRESENCE,):
                self.state = AppState.DETERMINE_DISTANCE
            elif self.state == AppState.MOVING:
                self._calm_since = t if self._calm_since is None else self._calm_since
                if t - self._calm_since >= self.s.moving_hold_s:
                    self.state = AppState.DETERMINE_DISTANCE
        return self.state == AppState.DETERMINE_DISTANCE and prev != AppState.DETERMINE_DISTANCE

    def segment_found(self):
        if self.state == AppState.DETERMINE_DISTANCE:
            self.state = AppState.ESTIMATE_BREATHING
