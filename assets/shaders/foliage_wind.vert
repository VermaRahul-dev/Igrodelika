#ifdef GL_ES
    precision highp float;
#endif

attribute vec3 vPosition;
attribute vec3 vNormal;
attribute vec2 vTexCoords0;

uniform mat4 modelview_mat;
uniform mat4 projection_mat;
uniform mat4 u_model_mat;

uniform float u_time;
uniform vec2 u_wind_speed;
uniform float u_wind_strength;

varying vec2 tex_coord0;
varying vec3 v_norm;
varying vec3 v_world_pos;
varying float v_cam_dist;

void main(void) {
    tex_coord0 = vTexCoords0;

    // Расстояние от камеры до вершины в пространстве вида (View Space)
    vec4 view_pos = modelview_mat * vec4(vPosition, 1.0);
    float cam_dist = length(view_pos.xyz);
    v_cam_dist = cam_dist;

    // Затухание амплитуды ветра начиная с 8 м (полностью спокойно дальше 28 м)
    float wind_fade = 1.0 - smoothstep(8.0, 28.0, cam_dist);

    vec4 world_pos = u_model_mat * vec4(vPosition, 1.0);
    float h = clamp(vTexCoords0.y, 0.0, 1.0);
    float bend_mask = h * h;

    float speed_len = length(u_wind_speed);
    vec2 wind_dir = speed_len > 0.0001 ? (u_wind_speed / speed_len) : vec2(0.85, 0.52);
    float freq = 1.8 + speed_len * 28.0;
    float amp = (u_wind_strength > 0.0 ? u_wind_strength : 0.11) * (0.6 + speed_len * 18.0) * wind_fade;

    float phase = dot(world_pos.xz, vec2(0.75, 0.62)) + u_time * freq;
    float gust = sin(phase) * 0.65 + sin(phase * 2.13 + world_pos.z * 0.4) * 0.35;

    // Смещение вершины от ветра в локальном пространстве (у травы масштаб 1.0)
    vec3 local_displaced = vPosition;
    local_displaced.xz += wind_dir * (gust * amp * bend_mask);
    local_displaced.y -= abs(gust) * amp * 0.18 * bend_mask;

    v_world_pos = (u_model_mat * vec4(local_displaced, 1.0)).xyz;
    v_norm = mat3(u_model_mat) * vNormal;

    gl_Position = projection_mat * modelview_mat * vec4(local_displaced, 1.0);
}
