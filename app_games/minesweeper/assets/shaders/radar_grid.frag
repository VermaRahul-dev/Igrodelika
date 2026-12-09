#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;
uniform vec4 color;

void main(void) {
    vec2 uv = tex_coord0;
    vec2 aspect_uv = uv * vec2(u_resolution.x / max(u_resolution.y, 1.0), 1.0);

    // Статичная тактическая сетка
    vec2 grid_uv = fract(aspect_uv * 14.0);
    vec2 dist_edge = min(grid_uv, 1.0 - grid_uv);
    float line = 1.0 - smoothstep(0.0, 0.045, min(dist_edge.x, dist_edge.y));

    // Быстрая диагональная волна сканера (бежит слева-снизу вправо-вверх)
    float scan_pos = fract(u_time * 0.45); // скорость прохода волны (раз в ~2.2 сек)
    float diag = (aspect_uv.x * 0.45 + aspect_uv.y * 0.55);
    float dist_to_wave = fract(scan_pos - diag);
    // Острый передний фронт и плавный затухающий шлейф позади
    float wave = smoothstep(0.35, 0.0, dist_to_wave) * step(dist_to_wave, 0.35);

    // Мягкая виньетка по краям
    float vignette = 1.0 - 0.25 * length(uv - 0.5);
    vec3 base = color.rgb * vignette;

    // Контрастный акцент под светлую и тёмную тему
    float lum = dot(color.rgb, vec3(0.299, 0.587, 0.114));
    vec3 accent = lum < 0.5 ? (base + vec3(0.16, 0.28, 0.38)) : (base * 0.65);

    // Линии сетки всегда слегка видны (0.25), а при проходе волны ярко вспыхивают
    float intensity = line * (0.25 + 0.75 * wave) + wave * 0.16;
    vec3 final_col = mix(base, accent, clamp(intensity, 0.0, 0.9));

    gl_FragColor = vec4(final_col, color.a);
}
