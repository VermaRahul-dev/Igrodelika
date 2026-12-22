# 3D World Manifest Specification (`world: type: 3d`)

Declarative YAML schema for defining 3D scenes, lighting, static level geometry, colliders, entity prefabs, and initial spawns.

---

## 1. Root Sections

| Key | Type | Description |
| :--- | :--- | :--- |
| `textures` | `dict` | Named texture definitions (`source`, `wrap`, `frame_size`). |
| `world` | `dict` | Core 3D world configuration, environment geometry, prefabs, and spawns. |

### `textures`
```yaml
textures:
  brick: { source: brick, wrap: repeat }
  trees: { source: trees_sheet.png, frame_size: [ 128, 128 ] }
```
* `source`: Asset filename or alias resolved via `AssetManager`.
* `wrap`: Optional UV wrap mode (`repeat` | `clamp`).
* `frame_size`: Optional `[width, height]` in pixels for sprite-sheet atlases.

---

## 2. `world` Global Settings

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `type` | `str` | `"3d"` | Must be `"3d"` for `World3DBuilder`. |
| `ground_y` | `float \| null` | `0.0` | Infinite horizontal ground plane height (`null` disables floor plane). |
| `gravity` | `float` | `0.0` | Global vertical acceleration along `Y` axis ($\text{m/s}^2$, e.g. `-18.0`). |
| `camera` | `dict` | `{}` | Initial camera configuration (`target`, `mode`, `distance`, `shoulder_offset`). |
| `lights` | `list[dict]` | `[]` | Point light sources (`id`, `position`, `color`, `radius`, `intensity`). |
| `colliders` | `list` | `[]` | Invisible world-space AABB blockers (`{ pos: [...], size: [...] }` or `[min_x, min_y, min_z, max_x, max_y, max_z]`). |

---

## 3. Static `geometry` Entries

Each item in `world.geometry` builds a static visual model and optionally registers static physics colliders.

### Common Keys
* `type`: Geometry generator type (`floor`, `wall`, `doorway`, `window_wall`, `stairs`, `ceiling`, `box`, `mountain`, `terrain`, `atlas_tree`, `rock`, `bush`, `grass`, `water`, `ground_disk`, `road`).
* `position` / `pos`: `[x, y, z]` world coordinates.
* `rot_y` / `angle`: Rotation around vertical `Y` axis in degrees.
* `axis`: Optional orientation shortcut (`"zy"` adds `+90°` to `rot_y`).
* `scale`: Uniform float or `[sx, sy, sz]`.
* `texture`: Primary texture name from `textures`.
* `*_texture`: Any extra texture keys (e.g., `bark_texture: bark`) are automatically loaded and forwarded to `ModelFactory.build_geometry`.
* `color`: `[r, g, b, a]` tint (`0.0`–`1.0`).
* `uv_scale`: Texture tiling multiplier.
* `solid`: `bool` (default `true`). Set `false` for non-colliding decorations (grass, water surface, foliage).
* `collider`: Optional override (`"mesh"` forces an exact triangle-mesh collider instead of AABB boxes).

### Automatic Mesh Colliders
Entries with `collider: mesh` or `type` in `{mountain, terrain, hill, slope, ramp}` (when returning no box list) register a **spatial-hashed triangle-mesh collider** directly from their visual mesh, allowing dynamic entities to climb slopes up to `max_slope_angle`.

---

## 4. `object_types` (Entity Prefabs)

Reusable templates referenced by `type` inside `world.spawn`.

```yaml
object_types:
  character:
    entity_type: unit          # 'unit' | 'decoration' | 'item' | 'building' | 'door' | 'sky'
    model: mych                # Model asset name
    fit_height: 1.7            # Uniformly scales model so height = 1.7m and aligns base to Y=0
    gpu_skinning: true         # Enables hardware skeletal animation
    props:
      max_slope_angle: 50.0    # Max climbable terrain incline in degrees
      step_height: 0.45        # Max stair/ledge height for automatic step-up
      pushable: false          # Allows kinematic entities to be pushed by others
      restitution: 0.0         # Bounce factor (0.0 = smooth wall sliding)
    collider: ...              # Collider definition (see below)
    colliders_by_state: ...    # Optional per-animation-state collider overrides
    camera:                    # Optional attached Camera3D
      mode: third_person
      distance: 2.6
      shoulder_offset: 0.35
    rigid_body:                # Optional dynamic physics body
      mass: 80.0
      drag: 3.0
```

### Collider Formats (`collider` & `colliders_by_state`)

1. **Auto-generated from Mesh:**
   * `collider: complex` — slices mesh silhouette along `Y` into merged AABBs (per animation clip if skinned).
   * `collider: mesh` — exact triangle-mesh collider for static 3D entities.
   * `collider: aabb` / `collider: sphere` — single bounding primitive fitted to model bounds.

2. **Explicit Primitives:**
   ```yaml
   collider:
     shape: aabb               # 'aabb' | 'sphere'
     size: [ 0.55, 1.7, 0.45 ] # Required for 'aabb'
     radius: 0.5               # Required for 'sphere'
     offset: [ 0.0, 0.85, 0.0 ]
     is_trigger: false         # If true, emits CollisionEvent without physical pushback
   ```

3. **Compound Multi-Part (`complex`) & State Overrides:**
   ```yaml
   collider:
     shape: complex
     parts: [
       { shape: aabb, size: [ 0.45, 0.75, 0.40 ], offset: [ 0.0, 0.375, 0.0 ] },
       { shape: aabb, size: [ 0.55, 0.65, 0.45 ], offset: [ 0.0, 1.075, 0.0 ] },
       { shape: sphere, radius: 0.18, offset: [ 0.0, 1.55, 0.0 ] }
     ]
   colliders_by_state:
     crouch:
       shape: complex
       parts: [
         { shape: aabb, size: [ 0.50, 0.70, 0.45 ], offset: [ 0.0, 0.35, 0.0 ] },
         { shape: sphere, radius: 0.18, offset: [ 0.0, 0.85, 0.0 ] }
       ]
   ```

---

## 5. `spawn` (Scene Instances)

List of entities instantiated on world build. Instance fields override matching keys from their `type` prefab.

* `id`: Unique `entity_id` string (used by `camera.target` or scripts).
* `type`: Name of a prefab in `object_types`.
* `position`: `[x, y, z]` spawn coordinates.
* `angle` / `ry`: Initial yaw rotation in degrees.
* Built-in special entities:
  * `entity_type: sky` (`radius`, `below_horizon`, `time_of_day`, `time_scale`, `transition_speed`).
  * `entity_type: door` (`door_type`: `swing` | `slide_up` | `slide_side` | `double_slide` | `revolving`, `width`, `height`, `auto_open`, `trigger_radius`, `speed`).
