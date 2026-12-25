#ifdef GL_ES
    precision highp float;
#endif

attribute vec3 vPosition;
attribute vec3 vNormal;
attribute vec2 vTexCoords0;

// Атрибуты GPU Instancing (в режиме батчинга не привязаны -> по умолчанию (0,0,0,1) и 0.0)
attribute vec4 i_pos_scale; // xyz = позиция куста в мире/чанке, w = масштаб
attribute float i_rot_y;    // поворот куста вокруг оси Y (в радианах)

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

    // 1. Оцениваем дистанцию до центра куста
    vec3 inst_offset = i_pos_scale.xyz;
    float cam_dist = length((modelview_mat * vec4(vPosition + inst_offset, 1.0)).xyz);
    v_cam_dist = cam_dist;

    // Умеренное утолщение травинок вдали (без нахлёста кустов друг на друга)
    float pixel_widen = 1.0 + smoothstep(10.0, 45.0, cam_dist) * 0.85;

    // 2. Трансформация инстанса (масштаб + поворот вокруг Y + сдвиг в точку спавна)
    float inst_scale = i_pos_scale.w > 0.0001 ? i_pos_scale.w : 1.0;
    float c = cos(i_rot_y);
    float s = sin(i_rot_y);

    vec3 local_pos = vPosition * inst_scale;
    local_pos.xz *= pixel_widen;

    vec3 base_pos = local_pos;
    base_pos.xz = mat2(c, -s, s, c) * base_pos.xz;
    base_pos += inst_offset;

    vec3 base_norm = vNormal;
    base_norm.xz = mat2(c, -s, s, c) * base_norm.xz;

    // 3. Физика ветра: при слабом ветре гнётся только кончик (h^4), при сильном — весь стебель (h^1.4)
    vec4 world_pos = u_model_mat * vec4(base_pos, 1.0);
    float h = clamp(vTexCoords0.y, 0.0, 1.0);

    float speed_len = length(u_wind_speed);
    vec2 wind_dir = speed_len > 0.0001 ? (u_wind_speed / speed_len) : vec2(0.85, 0.52);
    float strength = max(u_wind_strength, 0.0);

    // Коэффициент силы ветра от 0.0 (штиль/лёгкий бриз) до 1.0 (шторм/триггер ветра)
    float wind_power = clamp(speed_len * 22.0, 0.0, 1.0);
    float bend_exponent = mix(4.0, 1.4, wind_power);
    float bend_mask = pow(h, bend_exponent);

    // Постоянный наклон травы в сторону ветра (чем сильнее ветер, тем сильнее пригнута к земле)
    float steady_bend = clamp(speed_len * 14.0, 0.0, 1.2) * strength * 1.4;

    // Порывы полностью затухают к 9 метрам, а частота колебаний максимально плавная
    float gust_fade = 1.0 - smoothstep(2.5, 9.0, cam_dist);
    float freq = 0.22 + speed_len * 3.0;
    float phase = dot(world_pos.xz, vec2(0.75, 0.62)) + u_time * freq;
    float gust_wave = sin(phase) * 0.65 + sin(phase * 2.13 + world_pos.z * 0.4) * 0.35;
    float gust = gust_wave * strength * (0.40 + speed_len * 8.0) * gust_fade;

    // Итоговый сдвиг по горизонтали и опускание кончика вниз при сильном изгибе
    float total_bend = (steady_bend + gust) * bend_mask;
    vec3 local_displaced = base_pos;
    local_displaced.xz += wind_dir * total_bend;
    local_displaced.y -= min(0.32 * inst_scale, abs(total_bend) * 0.42);

    v_world_pos = (u_model_mat * vec4(local_displaced, 1.0)).xyz;
    v_norm = mat3(u_model_mat) * base_norm;

    gl_Position = projection_mat * modelview_mat * vec4(local_displaced, 1.0);
}
