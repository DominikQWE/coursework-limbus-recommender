
from dataclasses import dataclass, field, asdict
from typing import Any


SOURCE_TYPES = {
    "identity_skill",
    "identity_defense_skill",
    "identity_passive",
    "ego_skill",
    "ego_passive",
}

EFFECT_TYPES = {
    "apply",
    "gain",
    "gain_amplification",
    "conditional_benefit",
    "consume",
    "convert",
    "modify_power",
    "modify_count",
    "prevent_count_loss",
    "amplify_application",
    "heal",
    "protect",
    "modify_damage",
    "resource_change",
    "trigger_other_skill",
    "unknown",
}

RECIPIENTS = {
    "self",
    "ally",
    "all_allies",
    "enemy",
    "target",
    "unknown",
}

CONDITION_STATUSES = {
    "unparsed",
    "parsed_candidate",
    "verified",
    "unconditional_verified",
}


@dataclass
class MechanicEffect:
    effect_id: str
    source_component_key: str
    source_entity_type: str
    source_text: str

    mechanic: str | None = None
    effect_type: str = "unknown"
    recipient: str = "unknown"
    recipient_selector: str | None = None

    potency_delta: float | None = None
    count_delta: float | None = None
    other_value: float | None = None
    other_value_unit: str | None = None

    trigger: str | None = None
    conditions: list[dict[str, Any]] = field(
        default_factory=list
    )
    conditions_status: str = "unparsed"

    source_group: str | None = None
    source_clause_index: int | None = None
    source_url: str | None = None
    source_snapshot_sha256: str | None = None

    source_standard: dict[str, Any] | None = None
    target_standard: dict[str, Any] | None = None

    extraction_status: str = "extracted_candidate"
    semantic_review_status: str = "pending"
    target_standard_verified: bool = False
    mechanics_verified: bool = False

    ambiguity_notes: str | None = None

    def __post_init__(self):
        if not self.effect_id.strip():
            raise ValueError("effect_id cannot be empty")

        if not self.source_component_key.strip():
            raise ValueError(
                "source_component_key cannot be empty"
            )

        if not self.source_text.strip():
            raise ValueError("source_text cannot be empty")

        if self.source_entity_type not in SOURCE_TYPES:
            raise ValueError("Invalid source_entity_type")

        if self.effect_type not in EFFECT_TYPES:
            raise ValueError("Invalid effect_type")

        if self.recipient not in RECIPIENTS:
            raise ValueError("Invalid recipient")

        if self.conditions_status not in CONDITION_STATUSES:
            raise ValueError("Invalid conditions_status")

        if (
            self.conditions
            and self.conditions_status
            == "unconditional_verified"
        ):
            raise ValueError(
                "Conditional effect cannot be unconditional"
            )

        if (
            self.conditions_status == "unconditional_verified"
            and not self.mechanics_verified
        ):
            raise ValueError(
                "Unconditional status requires verification"
            )

        if self.source_clause_index is not None:
            if self.source_clause_index < 0:
                raise ValueError(
                    "source_clause_index cannot be negative"
                )

        if self.mechanics_verified:
            if self.semantic_review_status != "verified":
                raise ValueError(
                    "Verified mechanics require semantic review"
                )

            if not self.source_url:
                raise ValueError(
                    "Verified mechanics require source URL"
                )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
