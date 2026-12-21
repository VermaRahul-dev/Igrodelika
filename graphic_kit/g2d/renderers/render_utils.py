from __future__ import annotations

from typing import Any
import numpy as np

from graphic_kit.g3d.m3d.mesh import Mesh, VertexFormat

DEFAULT_QUAD_UVS: tuple[float, ...] = (0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0)


def resolve_tex_coords(
    texture: Any,
    override: tuple[float, ...] | None = None,
) -> tuple[float, ...]:
    """Return 8-float UV tuple for a texture or fallback to full-quad UVs."""
    if override is not None:
        return override
    if texture is not None:
        tc = getattr(texture, 'tex_coords', None)
        if tc is not None:
            return tuple(tc)
    return DEFAULT_QUAD_UVS


def build_ortho_quad_mesh(
    dr: np.ndarray,
    dc: np.ndarray,
    min_r: int,
    min_c: int,
    total_rows: int,
    *,
    cell_size: float,
    spacing: float = 0.0,
    elevation_step_px: float = 0.0,
    height_slice: np.ndarray | None = None,
    uvs: tuple[float, ...] = DEFAULT_QUAD_UVS,
) -> Mesh:
    """Build a batched 2D quad ``Mesh(format=VertexFormat.POS2_UV)`` for ortho cells."""
    cnt = len(dr)
    if cnt == 0:
        return Mesh(
            vertices=np.empty(0, dtype=np.float32),
            indices=np.empty(0, dtype=np.int32),
            format=VertexFormat.POS2_UV,
        )

    cell = float(cell_size)
    stride = cell + float(spacing)
    pad = 0.25 if float(spacing) <= 0.0 else 0.0

    left = (min_c + dc).astype(np.float32) * stride - pad
    bot = (total_rows - 1 - (min_r + dr)).astype(np.float32) * stride - pad
    if height_slice is not None and elevation_step_px != 0.0:
        bot = bot + height_slice[dr, dc].astype(np.float32) * float(elevation_step_px)

    right = left + cell + 2.0 * pad
    top = bot + cell + 2.0 * pad

    buf = np.empty((cnt, 4, 4), dtype=np.float32)
    buf[:, 0, 0], buf[:, 0, 1] = left, bot
    buf[:, 1, 0], buf[:, 1, 1] = right, bot
    buf[:, 2, 0], buf[:, 2, 1] = right, top
    buf[:, 3, 0], buf[:, 3, 1] = left, top
    buf[:, :, 2:4] = np.asarray(uvs, dtype=np.float32).reshape(4, 2)

    offsets = (np.arange(cnt, dtype=np.int32) * 4)[:, None]
    tri = np.asarray((0, 1, 2, 0, 2, 3), dtype=np.int32)[None, :]

    return Mesh(
        vertices=buf.ravel(),
        indices=(offsets + tri).ravel(),
        format=VertexFormat.POS2_UV,
    )


def build_lines_mesh(lines: list[tuple[float, float, float, float]]) -> Mesh:
    """Build a ``Mesh(format=VertexFormat.POS2_UV)`` for line segments (mode='lines')."""
    cnt = len(lines)
    if cnt == 0:
        return Mesh(
            vertices=np.empty(0, dtype=np.float32),
            indices=np.empty(0, dtype=np.int32),
            format=VertexFormat.POS2_UV,
        )

    arr = np.asarray(lines, dtype=np.float32)  # (cnt, 4): x0, y0, x1, y1
    verts = np.zeros((cnt, 2, 4), dtype=np.float32)
    verts[:, 0, 0:2] = arr[:, 0:2]
    verts[:, 1, 0:2] = arr[:, 2:4]

    indices = np.arange(cnt * 2, dtype=np.int32)
    return Mesh(
        vertices=verts.ravel(),
        indices=indices,
        format=VertexFormat.POS2_UV,
    )


def compute_visible_cell_rect(
    corners_rc: list[tuple[float, float]],
    *,
    cull_margin: int,
    total_rows: int,
    total_cols: int,
) -> tuple[int, int, int, int] | None:
    """Clamp world-space corner coordinates to valid ``(min_r, min_c, max_r, max_c)`` bounds."""
    if not corners_rc or total_rows <= 0 or total_cols <= 0:
        return None

    rows_vals = [r for r, _ in corners_rc]
    cols_vals = [c for _, c in corners_rc]
    margin = int(cull_margin)

    r_min = max(0, int(min(rows_vals)) - margin)
    r_max = min(total_rows - 1, int(max(rows_vals)) + margin)
    c_min = max(0, int(min(cols_vals)) - margin)
    c_max = min(total_cols - 1, int(max(cols_vals)) + margin)

    if r_min > r_max or c_min > c_max:
        return None
    return (r_min, c_min, r_max, c_max)
