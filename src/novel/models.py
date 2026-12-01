"""Validated identities and proposals at the model/world trust boundary."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CharacterSheet(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    history: str = Field(min_length=1)
    formative_experiences: list[str] = Field(default_factory=list)
    occupation: str = ''
    expertise: list[str] = Field(default_factory=list)
    intellectual_limitations: list[str] = Field(default_factory=list)
    values: list[str] = Field(default_factory=list)
    prejudices: list[str] = Field(default_factory=list)
    fears: list[str] = Field(default_factory=list)
    aspirations: list[str] = Field(default_factory=list)
    short_term_objectives: list[str] = Field(default_factory=list)
    long_term_ambitions: list[str] = Field(default_factory=list)
    relationships: dict[str, str] = Field(default_factory=dict)
    speech_register: str = 'conversational'
    vocabulary: list[str] = Field(default_factory=list)
    cadence: str = ''
    conversational_habits: list[str] = Field(default_factory=list)
    emotional_tendencies: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    private_knowledge: list[str] = Field(default_factory=list)
    secrets: list[str] = Field(default_factory=list)
    misconceptions: list[str] = Field(default_factory=list)


class ActionProposal(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['speak', 'whisper', 'think', 'wait', 'inspect', 'share', 'move',
                  'take', 'drop', 'give', 'use', 'request', 'respond', 'refuse', 'conceal', 'investigate']
    target: str | None = None
    object_id: str | None = None
    request_id: str | None = None
    content: str = Field(default='', max_length=4000)
    reason: str = Field(default='', max_length=2000)
