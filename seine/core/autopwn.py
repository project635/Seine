"""Auto-Pwn decision engine - Seine's flagship.

Given a target, pick the best attack path automatically and stop at the first
success. Default policy (clientless first, cheapest first):

    1. WPA3-only (SAE)         -> skip, flagged unsupported in v1
    2. not crackable + no WPS  -> skip (OPEN; WEP is intentionally unsupported)
    3. PMKID                   -> clientless, fast, no deauth
    4. Handshake               -> deauth-driven 4-way capture
    5. WPS Pixie-Dust          -> if WPS advertised and unlocked

The policy is a list of editable PolicyStep objects (order + enabled flag), so
Pro mode can reorder or disable steps and Easy mode just runs the default.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..attacks.base import Attack, AttackContext
from ..attacks.handshake import HandshakeModule
from ..attacks.pmkid import PmkidModule
from ..attacks.wps import WpsModule
from ..core.events import Event, EventKind
from ..core.models import (
    AttackResult, AttackType, LootItem, LootStatus, LootType, Target,
)


@dataclass
class PolicyStep:
    """One step in the Auto-Pwn policy - an attack plus when it applies.

    `enabled` and ordering are user-editable (Pro mode); `applies` gates the
    step to targets it makes sense for (e.g. WPS only when advertised)."""
    attack: Attack
    label: str
    applies: Callable[[Target], bool]
    enabled: bool = True


def default_policy() -> list[PolicyStep]:
    return [
        PolicyStep(PmkidModule(), "PMKID (clientless)", lambda t: t.is_crackable_wpa),
        PolicyStep(HandshakeModule(), "Handshake (deauth)", lambda t: t.is_crackable_wpa),
        PolicyStep(WpsModule(), "WPS Pixie-Dust", lambda t: t.wps and not t.wps_locked),
    ]


def loot_from_result(result: AttackResult, target: Target) -> LootItem | None:
    """Translate a successful attack result into a loot item (shared by the
    engine and by Pro-mode manual attacks)."""
    if result.attack == AttackType.PMKID:
        return LootItem(LootType.PMKID, target.bssid, target.essid,
                        source_path=result.artifact or "", hash_path=result.artifact)
    if result.attack == AttackType.HANDSHAKE:
        return LootItem(LootType.HANDSHAKE, target.bssid, target.essid,
                        source_path=result.artifact or "")
    if result.attack == AttackType.WPS_PIXIE:
        # WPS recovers the PSK directly - record it as already cracked.
        psk = result.detail.split("PSK=", 1)[-1] if "PSK=" in result.detail else None
        return LootItem(LootType.HANDSHAKE, target.bssid, target.essid,
                        source_path="(wps-pixie)", status=LootStatus.CRACKED,
                        password=psk)
    return None


@dataclass
class AutoPwnOutcome:
    target: Target
    results: list[AttackResult] = field(default_factory=list)
    loot: list[LootItem] = field(default_factory=list)
    skipped: str | None = None

    @property
    def succeeded(self) -> bool:
        return any(r.success for r in self.results)


class AutoPwn:
    def __init__(self, ctx: AttackContext, policy: list[PolicyStep] | None = None) -> None:
        self.ctx = ctx
        self.policy = policy if policy is not None else default_policy()

    def run(self, target: Target) -> AutoPwnOutcome:
        outcome = AutoPwnOutcome(target=target)

        if target.is_wpa3_only:
            outcome.skipped = "WPA3/SAE only - not supported in v1"
            self._log(outcome.skipped, target)
            return outcome

        if not target.is_crackable_wpa and not target.wps:
            outcome.skipped = f"{target.encryption.value} - nothing to capture"
            self._log(outcome.skipped, target)
            return outcome

        for step in self.policy:
            if not step.enabled or not step.applies(target):
                continue
            if not step.attack.available(self.ctx):
                self.ctx.events.emit(Event(
                    EventKind.LOG,
                    f"skip {step.attack.name}: missing {step.attack.missing_tools(self.ctx)}"))
                continue

            result = step.attack.run(self.ctx, target)
            outcome.results.append(result)
            if result.success:
                loot = loot_from_result(result, target)
                if loot:
                    outcome.loot.append(loot)
                break  # stop at first win

        return outcome

    def _log(self, message: str, target: Target) -> None:
        self.ctx.events.emit(Event(EventKind.LOG,
                                   f"{target.essid or target.bssid}: {message}"))
