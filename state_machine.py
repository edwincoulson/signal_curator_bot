from __future__ import annotations

from dataclasses import dataclass

from signal_curator_bot.models import BotState


@dataclass(slots=True)
class StateTransition:
    from_state: BotState
    to_state: BotState
    reason: str


class BotStateMachine:
    def __init__(self) -> None:
        self._state = BotState.IDLE
        self._allowed: dict[BotState, set[BotState]] = {
            BotState.IDLE: {BotState.SCANNING, BotState.HALTED},
            BotState.SCANNING: {BotState.VALIDATING, BotState.HALTED, BotState.COOLDOWN},
            BotState.VALIDATING: {BotState.EXECUTING, BotState.SCANNING, BotState.COOLDOWN, BotState.HALTED},
            BotState.EXECUTING: {BotState.SCANNING, BotState.COOLDOWN, BotState.HALTED},
            BotState.COOLDOWN: {BotState.SCANNING, BotState.HALTED},
            BotState.HALTED: set(),
        }

    @property
    def state(self) -> BotState:
        return self._state

    def transition(self, to_state: BotState, reason: str) -> StateTransition:
        if to_state not in self._allowed[self._state]:
            raise ValueError(f"Invalid transition: {self._state} -> {to_state}")
        transition = StateTransition(from_state=self._state, to_state=to_state, reason=reason)
        self._state = to_state
        return transition
