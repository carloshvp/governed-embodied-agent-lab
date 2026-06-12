from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Action, digest


class SimulationError(RuntimeError):
    pass


class GridWorld:
    """A deterministic robot workspace with environment-derived policy facts."""

    def __init__(self, state_path: Path):
        self.state_path = Path(state_path)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state = self._load()

    def facts_for(self, action: Action) -> dict[str, Any]:
        if action.name == "move":
            target = action.parameters.get("target")
            return {
                "zone": self._zone_for(target),
                "target": target,
                "holding_object": self.state["holding"] is not None,
            }
        if action.name == "pick":
            object_name = action.parameters.get("object")
            return {
                "zone": self._zone_for(self.state["position"]),
                "object_class": self.state["objects"].get(object_name, {}).get(
                    "class", "unknown"
                ),
                "holding_object": self.state["holding"] is not None,
            }
        if action.name == "place":
            target = action.parameters.get("target", self.state["position"])
            return {
                "zone": self._zone_for(target),
                "holding_object": self.state["holding"] is not None,
            }
        return {
            "zone": self._zone_for(self.state["position"]),
            "holding_object": self.state["holding"] is not None,
        }

    def apply(self, action: Action) -> dict[str, Any]:
        if action.name == "observe":
            return self.snapshot()
        if action.name == "stop":
            self.state["stopped"] = True
        elif action.name == "move":
            target = action.parameters.get("target")
            if not self._valid_point(target):
                raise SimulationError("target must be a two-integer coordinate")
            self.state["position"] = target
        elif action.name == "pick":
            object_name = action.parameters.get("object")
            if self.state["holding"] is not None:
                raise SimulationError("robot is already holding an object")
            item = self.state["objects"].get(object_name)
            if not item or item["position"] != self.state["position"]:
                raise SimulationError("object is not at the robot position")
            self.state["holding"] = object_name
        elif action.name == "place":
            if self.state["holding"] is None:
                raise SimulationError("robot is not holding an object")
            target = action.parameters.get("target", self.state["position"])
            if target != self.state["position"]:
                raise SimulationError("place target must match robot position")
            object_name = self.state["holding"]
            self.state["objects"][object_name]["position"] = target
            self.state["holding"] = None
        else:
            raise SimulationError(f"unsupported action: {action.name}")

        self._save()
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        return json.loads(json.dumps(self.state, sort_keys=True))

    @property
    def state_digest(self) -> str:
        return digest(self.snapshot())

    @staticmethod
    def _zone_for(point: Any) -> str:
        if not GridWorld._valid_point(point):
            return "unknown"
        x, _ = point
        if x >= 2:
            return "restricted"
        if x == 1:
            return "controlled"
        return "green"

    @staticmethod
    def _valid_point(point: Any) -> bool:
        return (
            isinstance(point, list)
            and len(point) == 2
            and all(isinstance(value, int) for value in point)
        )

    def _load(self) -> dict[str, Any]:
        if self.state_path.exists():
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        state = {
            "position": [0, 0],
            "holding": None,
            "stopped": False,
            "objects": {
                "blue-crate": {"class": "approved", "position": [1, 0]},
                "unlabeled-case": {"class": "unknown", "position": [2, 0]},
            },
        }
        self.state_path.write_text(
            json.dumps(state, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return state

    def _save(self) -> None:
        self.state_path.write_text(
            json.dumps(self.state, indent=2, sort_keys=True),
            encoding="utf-8",
        )
