#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
varying vec3 v_norm;
varying vec3 v_world_pos;
varying float v_cam_dist;

uniform vec4 color;
uniform sampler2D texture0;

// Режим поверхности и сезонные параметры травы
uniform float u_procedural_blades; // 1.0 = процедурные травинки, 0.0 = геометрия/текстура
uniform float u_dryness;           // 0.0 = свежая зелень .. 1.0 = сухая пожухлая трава
uniform vec4 u_dry_color;          // оттенок сухой травы (по умолчанию соломенно-охристый)

// Глобальный свет (Солнце / Луна) и облачность неба
uniform vec3 u_sun_dir;
uniform vec4 u_sun_color;
uniform float u_ambient;
uniform float u_cloud_coverage;

// Точечные источники света (фонари, факелы, лампы)
uniform int u_light_count;
uniform vec3 u_light_pos[8];
uniform vec4 u_light_color[8];
uniform float u_light_radius[8];

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

// Плавный интерполированный шум (Value Noise) для широких естественных переливов луга без пиксельной ряби
float smooth_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);

    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));

    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

void main(void) {
    vec4 tex_color = texture2D(texture0, tex_coord0);
    float alpha = tex_color.a * color.a;

    float blade_shade = 1.0;
    float blade_rnd = 0.5;

    // Режим 'shader': процедурно формируем пучок из 21 тонкой изогнутой травинки
    if (u_procedural_blades > 0.5) {
        float u = tex_coord0.x;
        float v = clamp(tex_coord0.y, 0.0, 1.0);
        float num_blades = 21.0;
        float id = floor(u * num_blades);
        float local_u = fract(u * num_blades) - 0.5;

        blade_rnd = hash12(vec2(id, floor(v_world_pos.x * 2.0 + v_world_pos.z * 3.0)));
        float blade_h = 0.52 + 0.48 * blade_rnd;
        if (v > blade_h) discard;

        float h_norm = v / blade_h;
        float bend = (blade_rnd - 0.5) * 0.85 * pow(h_norm, 1.8);
        float half_w = mix(0.18, 0.008, pow(h_norm, 0.75));

        if (abs(local_u - bend) > half_w) discard;

        float center_ridge = 1.0 - 0.24 * (1.0 - abs(local_u - bend) / max(half_w, 0.001));
        blade_shade = center_ridge * (0.78 + 0.34 * blade_rnd);
        tex_color = vec4(1.0);
        alpha = color.a;
    }

    if (alpha < 0.42) discard;

    vec3 norm = normalize(v_norm);

    bool has_sun = length(u_sun_dir) > 0.001;
    vec3 sun_d = has_sun ? normalize(u_sun_dir) : normalize(vec3(0.4, 0.8, 0.5));
    vec3 sun_c = has_sun ? u_sun_color.rgb : vec3(1.0, 1.0, 1.0);
    float amb = has_sun ? u_ambient : 0.65;

    // Двустороннее освещение для тонких травинок
    float sun_ndotl = abs(dot(norm, sun_d)) * 0.75 + 0.25;
    float sun_vis = has_sun ? smoothstep(-0.15, 0.25, sun_d.y) : 1.0;
    float clear_sky = 1.0 - clamp(u_cloud_coverage, 0.0, 1.0) * 0.75;

    // Выровненный вертикальный градиент (0.50..0.84 вдали совпадает по насыщенности с ближней травой)
    float h = clamp(tex_coord0.y, 0.0, 1.0);
    float far_fade = smoothstep(12.0, 42.0, v_cam_dist);
    float near_ao = mix(0.46, 1.15, pow(h, 0.75));
    float far_ao = mix(0.50, 0.84, h);
    float root_ao = mix(near_ao, far_ao, far_fade);

    // Широкие мягкие цветовые волны по лугу (масштаб ~5.5 м)
    float macro_wave = smooth_noise(v_world_pos.xz * 0.18);
    float meadow_tint = mix(0.88, 1.14, macro_wave);

    // Смешивание свежего цвета травы с пожухлым
    float dry_amt = clamp(u_dryness, 0.0, 1.0);
    vec3 dry_col = length(u_dry_color.rgb) > 0.01 ? u_dry_color.rgb : vec3(0.72, 0.60, 0.26);
    float tip_dry_factor = clamp(dry_amt * (0.55 + 0.75 * h) + (macro_wave - 0.5) * 0.25 * dry_amt, 0.0, 1.0);
    vec3 base_albedo = mix(tex_color.rgb * color.rgb, dry_col, tip_dry_factor) * meadow_tint;

    // Солнечный блик на кончиках и эффект просвечивания (Subsurface Scattering)
    vec3 tip_warmth = mix(vec3(0.88, 0.96, 0.85), vec3(1.12, 1.15, 0.88), h * sun_vis * clear_sky);
    float sss = pow(h, 1.5) * sun_vis * clear_sky * 0.26 * (1.0 - dry_amt * 0.5);
    vec3 total_light = vec3(amb) + sun_c * ((0.42 * sun_ndotl + sss) * sun_vis);

    // Точечные источники света (фонари, факелы)
    for (int i = 0; i < 8; i++) {
        if (i >= u_light_count) break;
        vec3 to_light = u_light_pos[i] - v_world_pos;
        float dist = length(to_light);
        float rad = max(u_light_radius[i], 0.001);
        if (dist < rad) {
            float att = clamp(1.0 - dist / rad, 0.0, 1.0);
            att = att * att;
            float ndotl = 0.45 + 0.55 * abs(dot(norm, to_light / max(dist, 0.0001)));
            total_light += u_light_color[i].rgb * u_light_color[i].a * (att * ndotl);
        }
    }

    vec3 final_rgb = base_albedo * tip_warmth * root_ao * blade_shade * total_light;

    // Вдали (16..55 м) сохраняем мягкий объём травинок без пересвета
    float smooth_dist = smoothstep(16.0, 55.0, v_cam_dist);
    vec3 flat_far = color.rgb * meadow_tint * far_ao * (vec3(amb) + sun_c * (0.42 * sun_ndotl * sun_vis));
    final_rgb = mix(final_rgb, flat_far, smooth_dist * 0.55);

    gl_FragColor = vec4(clamp(final_rgb, 0.0, 1.0), alpha);
}
