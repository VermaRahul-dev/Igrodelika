#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
varying vec3 v_normal;

uniform vec4 color;
uniform vec4 u_horizon_color;
uniform vec3 u_sun_dir;
uniform vec4 u_sun_color;

uniform vec3 u_moon_dir;
uniform vec4 u_moon_color;
uniform float u_moon_phase;      // -1.0 .. 1.0 (0.0 = новолуние, 0.35 = полумесяц, 1.0 = полнолуние)
uniform float u_stars_intensity; // 0.0 .. 1.0
uniform float u_time;

uniform float u_cloud_coverage;  // 0.0 = ясно .. 1.0 = сплошные тучи
uniform float u_cloud_density;   // 0.0 .. 1.0 непрозрачность облаков
uniform vec2 u_wind_speed;
uniform vec4 u_cloud_color;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm_clouds(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    for (int i = 0; i < 4; i++) {
        v += amp * value_noise(p);
        p = p * 2.03 + vec2(17.1, 31.7);
        amp *= 0.5;
    }
    return v;
}

void main(void) {
    float h = clamp(tex_coord0.y, 0.0, 1.0);
    float factor = pow(h, 0.65);
    vec3 sky = mix(u_horizon_color.rgb, color.rgb, factor);

    vec3 view_dir = normalize(-v_normal);
    vec3 s_dir = normalize(u_sun_dir);
    vec3 m_dir = normalize(u_moon_dir);

    // 1. Процедурные звёзды (проявляются в сумерках и ночью выше горизонта)
    float night_factor = smoothstep(0.18, -0.18, s_dir.y);
    float star_vis = u_stars_intensity * night_factor * smoothstep(0.02, 0.25, view_dir.y);
    if (star_vis > 0.001) {
        vec2 star_uv = (view_dir.xz / (view_dir.y + 0.35)) * 95.0;
        vec2 cell = floor(star_uv);
        vec2 local = fract(star_uv) - 0.5;
        float rnd = hash21(cell);
        if (rnd > 0.986) {
            float dist_star = length(local);
            float twinkle = 0.65 + 0.35 * sin(u_time * (1.5 + rnd * 4.0) + rnd * 62.8);
            float star_spot = smoothstep(0.22, 0.02, dist_star) * twinkle * ((rnd - 0.986) / 0.014);
            sky += vec3(0.85, 0.90, 1.0) * (star_spot * star_vis * 1.6);
        }
    }

    // 2. Солнце
    float sun_dot = max(dot(view_dir, s_dir), 0.0);
    float sun_vis = smoothstep(-0.08, 0.08, s_dir.y);
    float sun_halo = pow(sun_dot, 14.0) * 0.35;
    float sun_disc = smoothstep(0.9965, 0.9992, sun_dot) * 1.5;
    sky += u_sun_color.rgb * (sun_halo + sun_disc) * sun_vis;

    // 3. Луна с фазами (полумесяц / полнолуние)
    float moon_vis = smoothstep(-0.08, 0.08, m_dir.y) * abs(u_moon_phase);
    if (moon_vis > 0.001) {
        vec3 up_ref = abs(m_dir.y) < 0.99 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
        vec3 m_right = normalize(cross(up_ref, m_dir));
        vec3 m_up = cross(m_dir, m_right);

        // Локальные координаты на диске луны
        vec2 m_uv = vec2(dot(view_dir, m_right), dot(view_dir, m_up));
        float m_forward = dot(view_dir, m_dir);
        float m_rad = 0.042;
        float r_dist = length(m_uv);

        if (m_forward > 0.0 && r_dist < m_rad * 3.0) {
            // Ореол вокруг луны
            float m_halo = exp(-r_dist * 28.0) * 0.16 * moon_vis;
            sky += u_moon_color.rgb * m_halo;

            // Основной диск и теневой диск для полумесяца
            float disc_mask = smoothstep(m_rad, m_rad * 0.92, r_dist);
            float phase_shift = (1.0 - abs(u_moon_phase)) * m_rad * 1.65 * sign(u_moon_phase);
            float shadow_dist = length(m_uv - vec2(phase_shift, 0.0));
            float crescent = disc_mask * smoothstep(m_rad * 0.88, m_rad * 1.04, shadow_dist);

            // Тёмная сторона диска перекрывает звёзды, светлая сторона светится
            sky = mix(sky, color.rgb * 0.7, disc_mask * 0.85);
            sky += u_moon_color.rgb * u_moon_color.a * (crescent * 1.35 * smoothstep(-0.08, 0.08, m_dir.y));
        }
    }

    // 4. Многослойные облака и тучи разной прозрачности
    if (u_cloud_coverage > 0.005 && u_cloud_density > 0.005 && view_dir.y > -0.02) {
        vec2 cloud_uv = view_dir.xz / (max(view_dir.y, 0.0) + 0.18);
        float n1 = fbm_clouds(cloud_uv * 1.35 + u_time * u_wind_speed);
        float n2 = fbm_clouds(cloud_uv * 2.80 - u_time * u_wind_speed * 0.65 + vec2(4.2, 8.7));
        float cloud_shape = n1 * 0.68 + n2 * 0.32;

        float thresh = 1.0 - clamp(u_cloud_coverage, 0.0, 1.0);
        float cloud_mask = smoothstep(thresh, thresh + 0.32, cloud_shape);
        float horizon_fade = smoothstep(-0.02, 0.14, view_dir.y);
        float alpha_cloud = clamp(cloud_mask * u_cloud_density * horizon_fade, 0.0, 1.0);

        // Подсветка облаков от солнца/луны и затемнение густых грозовых туч
        vec3 lit_tint = mix(u_moon_color.rgb * 0.65, u_sun_color.rgb, sun_vis);
        vec3 base_cloud = u_cloud_color.rgb * mix(0.35, 1.05, cloud_shape) * mix(vec3(0.45), lit_tint, 0.65);
        vec3 storm_dark = u_horizon_color.rgb * 0.55;
        vec3 final_cloud = mix(base_cloud, storm_dark, clamp(u_cloud_coverage * 0.65, 0.0, 0.75));

        sky = mix(sky, final_cloud, alpha_cloud);
    }

    gl_FragColor = vec4(sky, 1.0);
}
