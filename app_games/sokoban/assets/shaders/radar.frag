//radar.frag
#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;
uniform vec4 color;

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

void main(void) {
    vec2 uv = tex_coord0;
    vec2 aspect_uv = (uv - 0.5) * vec2(u_resolution.x / max(u_resolution.y, 1.0), 1.0);

    // Плавный дрейф камеры над бесконечным складом
    vec2 drift = vec2(u_time * 0.14, u_time * 0.08);
    vec2 grid_uv = aspect_uv * 9.0 + drift;
    vec2 cell_id = floor(grid_uv);
    vec2 cell_f = fract(grid_uv);
    vec2 dist_edge = min(cell_f, 1.0 - cell_f);
    float line = 1.0 - smoothstep(0.0, 0.032, min(dist_edge.x, dist_edge.y));

    // Угловые крестики на пересечениях плит
    float corner = step(dist_edge.x, 0.12) * step(dist_edge.y, 0.018)
                 + step(dist_edge.y, 0.12) * step(dist_edge.x, 0.018);
    corner = clamp(corner, 0.0, 1.0);

    // Диагональный сканер (раз в ~3.5 сек)
    float scan_pos = fract(u_time * 0.28);
    float diag = fract((uv.x * 0.55 + uv.y * 0.45));
    float dist_to_wave = fract(scan_pos - diag);
    float wave = smoothstep(0.32, 0.0, dist_to_wave) * step(dist_to_wave, 0.32);

    // Декоративные «ящики» и «цели» в отдельных ячейках чертежа
    vec2 centered = cell_f - 0.5;
    float rnd = hash21(cell_id);
    float symbol = 0.0;

    if (rnd > 0.84) {
        // Контур ящика с диагональной перекладиной
        float box_outer = step(max(abs(centered.x), abs(centered.y)), 0.26);
        float box_inner = step(max(abs(centered.x), abs(centered.y)), 0.20);
        float brace = 1.0 - smoothstep(0.0, 0.03, abs(centered.x - centered.y));
        symbol = (box_outer - box_inner) + brace * box_inner * 0.7;
    } else if (rnd < 0.14) {
        // Ромб-маркер точки назначения
        float diamond = abs(centered.x) + abs(centered.y);
        symbol = smoothstep(0.16, 0.12, diamond) - smoothstep(0.09, 0.05, diamond);
    }

    // Приглушаем узор за центральной доской и усиливаем на пустых боковых полях
    float side_focus = 0.45 + 0.55 * smoothstep(0.18, 0.52, abs(aspect_uv.x));

    // Мягкая виньетка
    float vignette = 1.0 - 0.22 * length(uv - 0.5);
    vec3 base = color.rgb * vignette;

    // Автоматический акцент под светлую и тёмную тему
    float lum = dot(color.rgb, vec3(0.299, 0.587, 0.114));
    vec3 accent = lum < 0.5 ? (base + vec3(0.15, 0.27, 0.38)) : (base * 0.68);

    float intensity = (
        line * (0.18 + 0.65 * wave) +
        corner * (0.22 + 0.55 * wave) +
        symbol * (0.12 + 0.75 * wave) +
        wave * 0.12
    ) * side_focus;

    vec3 final_col = mix(base, accent, clamp(intensity, 0.0, 0.85));
    gl_FragColor = vec4(final_col, color.a);
}
