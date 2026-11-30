from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Relation(Enum):
    """Diplomatic stance between two teams."""

    NEUTRAL = 0
    ALLY = 1
    ENEMY = 2


@dataclass
class TeamConfig:
    """Configuration and runtime resource pool for a single team."""

    team_id: int
    name: str
    color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    is_player: bool = False
    resources: dict[str, int] = field(default_factory=dict)


class TeamManager:
    """Manages team registrations, inter-team diplomacy, and team resources."""

    def __init__(self, team_count: int = 2) -> None:
        """Initialize neutral team 0 and ``team_count`` active teams."""
        self._teams: dict[int, TeamConfig] = {}
        self._relations: dict[tuple[int, int], Relation] = {}

        self.register_team(
            TeamConfig(team_id=0, name='Neutral', color=(0.6, 0.6, 0.6, 1.0))
        )

        for tid in range(1, team_count + 1):
            self.register_team(
                TeamConfig(
                    team_id=tid,
                    name=f'Team {tid}',
                    is_player=(tid == 1),
                )
            )

    def register_team(self, config: TeamConfig) -> None:
        """Register a new team and populate default diplomatic relations."""
        self._teams[config.team_id] = config
        self._relations[(config.team_id, config.team_id)] = Relation.ALLY

        for other_id in self._teams:
            if other_id == config.team_id:
                continue
            rel = (
                Relation.NEUTRAL
                if (config.team_id == 0 or other_id == 0)
                else Relation.ENEMY
            )
            self._relations.setdefault((config.team_id, other_id), rel)
            self._relations.setdefault((other_id, config.team_id), rel)

    def get_team(self, team_id: int) -> TeamConfig | None:
        """Return the configuration for ``team_id``, or ``None`` if unregistered."""
        return self._teams.get(team_id)

    def set_relation(
        self,
        team_a: int,
        team_b: int,
        relation: Relation,
        mutual: bool = True,
    ) -> None:
        """Set the diplomatic stance from ``team_a`` toward ``team_b``."""
        self._relations[(team_a, team_b)] = relation
        if mutual:
            self._relations[(team_b, team_a)] = relation

    def get_relation(self, team_a: int, team_b: int) -> Relation:
        """Return the diplomatic stance between ``team_a`` and ``team_b``."""
        if team_a == team_b:
            return Relation.ALLY
        return self._relations.get((team_a, team_b), Relation.NEUTRAL)

    def are_enemies(self, team_a: int, team_b: int) -> bool:
        """Return ``True`` if ``team_a`` considers ``team_b`` hostile."""
        return self.get_relation(team_a, team_b) == Relation.ENEMY

    def are_allies(self, team_a: int, team_b: int) -> bool:
        """Return ``True`` if ``team_a`` considers ``team_b`` allied."""
        return self.get_relation(team_a, team_b) == Relation.ALLY
