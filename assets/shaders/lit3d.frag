#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
varying vec3 v_normal;
varying vec3 v_world_pos;
varying float v_cam_dist;

uniform vec4 color;
uniform sampler2D texture0;

// Опциональное слияние земли с травой на дистанции (alpha = 0.0 для обычных объектов, 1.0 для земли)
uniform vec4 u_grass_blend_color;

// Глобальный свет (Солнце / Луна)
uniform vec3 u_sun_dir;
uniform vec4 u_sun_color;
uniform float u_ambient;

// Точечные источники света (фонари, факелы, лампы)
uniform int u_light_count;
uniform vec3 u_light_pos[8];
uniform vec4 u_light_color[8];
uniform float u_light_radius[8];

void main(void) {
    vec4 tex_color = texture2D(texture0, tex_coord0);
    float alpha = tex_color.a * color.a;
    if (alpha < 0.78) discard;

    vec3 norm = normalize(v_normal);

    // Базовый цвет поверхности (вблизи — тёмная почва из color/texture0)
    vec3 albedo = tex_color.rgb * color.rgb;

    // Если включён режим луга (u_grass_blend_color.a > 0.0), плавно превращаем почву в траву на 12..42 м
    if (u_grass_blend_color.a > 0.001) {
        float dist_factor = smoothstep(12.0, 42.0, v_cam_dist);
        // На вертикальных обрывах (norm.y < 0.35) трава не растёт, остаётся грунт/скала
        float slope_mask = smoothstep(0.35, 0.70, norm.y);
        float blend = dist_factor * slope_mask * clamp(u_grass_blend_color.a, 0.0, 1.0);
        albedo = mix(albedo, u_grass_blend_color.rgb, blend);
    }

    // Безопасный дефолт, если в сцене нет SkyDome3D / источников света
    bool has_sun = length(u_sun_dir) > 0.001;
    vec3 sun_d = has_sun ? normalize(u_sun_dir) : normalize(vec3(0.4, 0.8, 0.5));
    vec3 sun_c = has_sun ? u_sun_color.rgb : vec3(1.0, 1.0, 1.0);
    float amb = has_sun ? u_ambient : 0.65;

    float sun_ndotl = max(dot(norm, sun_d), 0.0);
    float sun_vis = has_sun ? smoothstep(-0.15, 0.25, sun_d.y) : 1.0;
    vec3 total_light = vec3(amb) + sun_c * (0.35 * sun_ndotl * sun_vis);

    // Суммируем до 8 точечных источников света
    for (int i = 0; i < 8; i++) {
        if (i >= u_light_count) break;
        vec3 to_light = u_light_pos[i] - v_world_pos;
        float dist = length(to_light);
        float rad = max(u_light_radius[i], 0.001);
        if (dist < rad) {
            float att = clamp(1.0 - dist / rad, 0.0, 1.0);
            att = att * att;
            float ndotl = 0.35 + 0.65 * max(dot(norm, to_light / max(dist, 0.0001)), 0.0);
            total_light += u_light_color[i].rgb * u_light_color[i].a * (att * ndotl);
        }
    }

    gl_FragColor = vec4(albedo * total_light, alpha);
}
