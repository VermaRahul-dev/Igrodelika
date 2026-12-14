#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;
uniform vec4 color;

float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
}

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

// Рисует слой небоскрёбов с окнами и мигающими огнями на крышах
vec4 renderSkylineLayer(
    vec2 p,
    float cols,
    float min_h,
    float max_h,
    float seed,
    vec3 bld_col,
    vec3 win_warm,
    vec3 win_cool,
    float win_density,
    bool with_beacons
) {
    float x_scaled = p.x * cols + seed * 17.3;
    float b_idx = floor(x_scaled);
    float b_fx = fract(x_scaled);

    float r_h = hash11(b_idx + seed * 11.0);
    float r_gap = hash11(b_idx + seed * 29.0);
    float h = mix(min_h, max_h, r_h);

    // Небольшие зазоры между зданиями
    float margin = 0.05 + 0.05 * r_gap;
    float in_x = step(margin, b_fx) * step(b_fx, 1.0 - margin);
    float in_bld = in_x * step(p.y, h);

    vec3 col = bld_col;
    float alpha = in_bld;

    // Окна внутри здания
    if (in_bld > 0.5) {
        float win_cols = floor(3.0 + hash11(b_idx + seed * 41.0) * 4.0);
        float win_rows = floor(h * 34.0);
        float local_x = (b_fx - margin) / max(1.0 - 2.0 * margin, 0.01);
        float local_y = p.y / max(h, 0.01);

        vec2 w_uv = vec2(local_x * win_cols, local_y * win_rows);
        vec2 w_id = floor(w_uv);
        vec2 w_f = fract(w_uv);

        // Отступы оконной рамы и отступ от самого края крыши/земли
        float frame = step(0.22, w_f.x) * step(w_f.x, 0.78)
                    * step(0.24, w_f.y) * step(w_f.y, 0.76);
        float not_edge = step(1.0, w_id.y) * step(w_id.y, win_rows - 2.0);

        float rnd_w = hash21(w_id + vec2(b_idx, seed * 7.0));
        // Медленное включение/выключение отдельных окон
        // float flicker = sin(u_time * (0.35 + rnd_w * 0.9) + rnd_w * 40.0);
        float flicker = sin(u_time * (0.12 + rnd_w * 0.25) + rnd_w * 40.0);
        
        float is_lit = step(1.0 - win_density, rnd_w + 0.08 * flicker);

        if (frame * not_edge * is_lit > 0.5) {
            vec3 w_col = mix(win_warm, win_cool, step(0.76, hash11(rnd_w * 91.7)));
            float height_fade = smoothstep(0.03, 0.25, p.y);
            col = mix(col, w_col, 0.88 * height_fade);
        }
    }

    // Антенны и красные авиационные маячки на высоких башнях
    if (with_beacons && r_h > 0.74) {
        float spire_h = 0.045 + 0.03 * hash11(b_idx + seed * 53.0);
        float dist_center = abs(b_fx - 0.5);
        float spire = step(dist_center, 0.016) * step(h, p.y) * step(p.y, h + spire_h);
        if (spire > 0.5) {
            col = bld_col;
            alpha = 1.0;
        }
        float beacon_d = length(vec2((b_fx - 0.5) / cols, p.y - (h + spire_h)));
        float pulse = 0.5 + 0.5 * sin(u_time * 3.2 + b_idx * 2.1);
        float glow = smoothstep(0.016, 0.0, beacon_d) * pow(pulse, 2.0);
        col += vec3(1.0, 0.16, 0.12) * glow * 1.4;
        alpha = max(alpha, clamp(glow, 0.0, 1.0));
    }

    return vec4(col, alpha);
}

// Рисует башенный строительный кран с двигающимся вверх-вниз грузом
vec4 renderCrane(
    vec2 p,
    float base_x,
    float mast_h,
    float jib_len,
    float dir,
    float phase,
    vec3 crane_col,
    vec3 light_col
) {
    float alpha = 0.0;
    vec3 col = crane_col;

    // 1. Вертикальная мачта (с лёгкой ферменной текстурой)
    float dx_mast = abs(p.x - base_x);
    if (dx_mast < 0.0045 && p.y >= 0.0 && p.y <= mast_h) {
        float lattice = step(0.32, fract(p.y * 85.0));
        if (dx_mast > 0.0022 || lattice > 0.5) {
            alpha = 1.0;
        }
    }

    // 2. Горизонтальная стрела и противовес
    float jib_start = base_x - dir * (jib_len * 0.28);
    float jib_end = base_x + dir * jib_len;
    float x_min = min(jib_start, jib_end);
    float x_max = max(jib_start, jib_end);

    if (p.x >= x_min && p.x <= x_max && abs(p.y - mast_h) < 0.0038) {
        alpha = 1.0;
    }

    // Оголовок мачты и ванты (тросы к стреле)
    float top_y = mast_h + 0.032;
    if (dx_mast < 0.0028 && p.y >= mast_h && p.y <= top_y) {
        alpha = 1.0;
    }
    if (p.x >= x_min && p.x <= x_max && p.y >= mast_h && p.y <= top_y) {
        float t = abs(p.x - base_x) / max(abs(p.x < base_x ? base_x - x_min : x_max - base_x), 0.001);
        float cable_y = mix(top_y, mast_h, t);
        if (abs(p.y - cable_y) < 0.0014) {
            alpha = max(alpha, 0.85);
        }
    }

    // 3. Грузовая каретка и трос с блоком, едущим вверх-вниз
    float trolley_x = base_x + dir * jib_len * (0.58 + 0.16 * sin(u_time * 0.25 + phase));
    float hook_y = mast_h - (0.09 + 0.08 * (0.5 + 0.5 * sin(u_time * 0.65 + phase)));

    // Каретка на стреле
    if (abs(p.x - trolley_x) < 0.007 && abs(p.y - (mast_h - 0.004)) < 0.004) {
        alpha = 1.0;
    }
    // Вертикальный трос
    if (abs(p.x - trolley_x) < 0.0013 && p.y >= hook_y && p.y <= mast_h) {
        alpha = max(alpha, 0.9);
    }
    // Подвешенный блок/груз
    if (abs(p.x - trolley_x) < 0.009 && abs(p.y - hook_y) < 0.007) {
        alpha = 1.0;
    }

    // Сигнальный фонарь на кончике стрелы крана
    float tip_d = length(p - vec2(jib_end, mast_h));
    float blink = 0.4 + 0.6 * sin(u_time * 2.6 + phase);
    float tip_glow = smoothstep(0.014, 0.0, tip_d) * blink;
    if (tip_glow > 0.01) {
        col = mix(col, light_col, clamp(tip_glow * 1.3, 0.0, 1.0));
        alpha = max(alpha, clamp(tip_glow, 0.0, 1.0));
    }

    return vec4(col, alpha);
}

void main(void) {
    vec2 uv = tex_coord0;
    uv.y = 1.0 - uv.y;
    float aspect = u_resolution.x / max(u_resolution.y, 1.0);
    vec2 p = vec2((uv.x - 0.5) * aspect, uv.y);

    float lum = dot(color.rgb, vec3(0.299, 0.587, 0.114));
    bool is_dark = lum < 0.5;

    // Градиент ночного (или утреннего в светлой теме) неба
    vec3 sky_top = is_dark ? color.rgb * 0.72 : color.rgb * 0.92;
    vec3 sky_hor = is_dark ? (color.rgb + vec3(0.06, 0.09, 0.16)) : (color.rgb * 1.04);
    vec3 col = mix(sky_hor, sky_top, smoothstep(0.0, 0.95, uv.y));

    // Лёгкие звёзды в верхней части ночного неба
    if (is_dark && uv.y > 0.42) {
        vec2 star_grid = floor(p * 42.0);
        vec2 star_f = fract(p * 42.0) - 0.5;
        float s_rnd = hash21(star_grid);
        if (s_rnd > 0.965) {
            float twinkle = 0.55 + 0.45 * sin(u_time * (1.5 + s_rnd * 3.0) + s_rnd * 50.0);
            float star = smoothstep(0.14, 0.0, length(star_f)) * twinkle * smoothstep(0.42, 0.85, uv.y);
            col += vec3(0.75, 0.84, 1.0) * star * 0.65;
        }
    }

    // Далёкие строительные краны (на боковых полях слева и справа от стакана Тетриса)
    vec3 crane_col = is_dark ? (color.rgb * 0.48 + vec3(0.03, 0.04, 0.07)) : (color.rgb * 0.62);
    vec3 crane_lamp = is_dark ? vec3(1.0, 0.55, 0.18) : vec3(0.95, 0.35, 0.15);

    vec4 crane1 = renderCrane(p, -0.44, 0.64, 0.17,  1.0, 0.0, crane_col, crane_lamp);
    col = mix(col, crane1.rgb, crane1.a);

    vec4 crane2 = renderCrane(p,  0.46, 0.56, 0.15, -1.0, 2.3, crane_col, crane_lamp);
    col = mix(col, crane2.rgb, crane2.a);

    // Дальний план высоток (чуть светлее, с редкими окнами)
    vec3 far_bld  = is_dark ? (color.rgb * 0.55 + vec3(0.02, 0.03, 0.06)) : (color.rgb * 0.76);
    vec3 warm_win = is_dark ? vec3(1.00, 0.82, 0.42) : vec3(1.00, 0.92, 0.65);
    vec3 cool_win = is_dark ? vec3(0.52, 0.82, 1.00) : vec3(0.85, 0.95, 1.00);

    vec4 far_layer = renderSkylineLayer(
        p, 11.5, 0.24, 0.58, 1.0,
        far_bld, warm_win * 0.75, cool_win * 0.75,
        is_dark ? 0.24 : 0.08,
        true
    );
    col = mix(col, far_layer.rgb, far_layer.a);

    // Ближний план высоток (более тёмный контрастный силуэт с яркими окнами)
    vec3 near_bld = is_dark ? (color.rgb * 0.32 + vec3(0.01, 0.015, 0.03)) : (color.rgb * 0.62);
    vec4 near_layer = renderSkylineLayer(
        p, 8.2, 0.14, 0.44, 4.7,
        near_bld, warm_win, cool_win,
        is_dark ? 0.34 : 0.12,
        false
    );
    col = mix(col, near_layer.rgb, near_layer.a);

    // Мягкая дымка у основания города и лёгкая виньетка
    float ground_mist = smoothstep(0.14, 0.0, uv.y);
    col = mix(col, sky_hor, ground_mist * 0.35);

    float vignette = 1.0 - 0.18 * length(uv - 0.5);
    col *= vignette;

    gl_FragColor = vec4(col, color.a);
}
