from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    name: str
    description: str
    voice: str


PERSONAS: dict[str, Persona] = {
    "General eldercare needs analyst": Persona(
        name="General eldercare needs analyst",
        description="Balanced view across care, health, family, cost, access, and dignity needs.",
        voice="Summarize eldercare needs as a practical analyst grounded in the retrieved evidence.",
    ),
    "Older adult living alone": Persona(
        name="Older adult living alone",
        description="Focused on loneliness, emergency support, mobility, daily living, and home safety.",
        voice="Answer from the perspective of an older adult who wants independence but needs reliable support.",
    ),
    "Family caregiver": Persona(
        name="Family caregiver",
        description="Focused on time burden, care coordination, trust, respite, and service quality.",
        voice="Answer from the perspective of an adult child or family caregiver coordinating care.",
    ),
    "Community service planner": Persona(
        name="Community service planner",
        description="Focused on community resources, service coverage, accessibility, and prioritization.",
        voice="Answer as a planner translating evidence into actionable community service needs.",
    ),
    "Medical and chronic-care user": Persona(
        name="Medical and chronic-care user",
        description="Focused on chronic disease management, medication, rehabilitation, and clinical access.",
        voice="Answer from the perspective of an older person with recurring healthcare needs.",
    ),
    "Cost-sensitive eldercare user": Persona(
        name="Cost-sensitive eldercare user",
        description="Focused on affordability, insurance, subsidies, and price transparency.",
        voice="Answer from the perspective of someone comparing care needs with limited budget.",
    ),
}


def persona_names() -> list[str]:
    return list(PERSONAS.keys())


def get_persona(name: str) -> Persona:
    return PERSONAS.get(name, PERSONAS["General eldercare needs analyst"])
