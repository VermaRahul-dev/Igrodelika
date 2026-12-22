"""Declarative builder for `Door3D` entities."""

from __future__ import annotations

from typing import Any

from ..door3d import Door3D


def build_door(spec: dict[str, Any], **overrides: Any) -> Door3D:
    """Instantiate `Door3D` from a manifest specification dictionary."""
    cfg = dict(spec)
    if overrides:
        cfg.update(overrides)

    raw_pos = cfg.pop("position", None) or cfg.pop("pos", None)
    if isinstance(raw_pos, (list, tuple)) and len(raw_pos) >= 3:
        px, py, pz = float(raw_pos[0]), float(raw_pos[1]), float(raw_pos[2])
    else:
        px, py, pz = float(cfg.pop("x", 0.0)), float(cfg.pop("y", 0.0)), float(cfg.pop("z", 0.0))

    rot_y = float(cfg.pop("rot_y", cfg.pop("angle", 0.0)))
    if str(cfg.pop("axis", "")).lower() == "zy":
        rot_y += 90.0

    tex_name = cfg.pop("texture", None)
    tex = None
    if tex_name:
        from asset_kit.manager.asset_manager import AssetManager

        tex = AssetManager.default().load_texture(str(tex_name))

    raw_col = cfg.pop("color", None)
    if isinstance(raw_col, (list, tuple)) and len(raw_col) >= 3:
        color = (
            float(raw_col[0]),
            float(raw_col[1]),
            float(raw_col[2]),
            float(raw_col[3]) if len(raw_col) >= 4 else 1.0,
        )
    else:
        color = (1.0, 1.0, 1.0, 1.0) if tex else (0.55, 0.35, 0.18, 1.0)

    initial_progress = float(cfg.pop("progress", cfg.pop("open_ratio", 0.0)))
    door = Door3D(
        x=px,
        y=py,
        z=pz,
        door_type=str(cfg.pop("door_type", "swing")),
        width=float(cfg.pop("width", 1.2)),
        height=float(cfg.pop("height", 2.2)),
        thickness=float(cfg.pop("thickness", 0.08)),
        speed=float(cfg.pop("speed", 2.5)),
        open_angle=float(cfg.pop("open_angle", 90.0)),
        slide_dir=float(cfg.pop("slide_dir", 1.0)),
        swing_away=bool(cfg.pop("swing_away", False)),
        door_closer=bool(cfg.pop("door_closer", True)),
        push_power=float(cfg.pop("push_power", 0.0)),
        auto_open=cfg.pop("auto_open", None),
        trigger_radius=float(cfg.pop("trigger_radius", 2.4)),
        texture=tex,
        color=color,
        ry=rot_y,
        entity_id=cfg.get("id") or cfg.get("entity_id") or "",
    )
    if initial_progress > 0.0:
        door.set_progress(initial_progress, instant=True)
    return door
    