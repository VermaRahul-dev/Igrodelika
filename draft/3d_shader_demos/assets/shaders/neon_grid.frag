#ifdef GL_ES
precision highp float;
#endif

varying vec2 tex_coord0;
uniform float u_time;
uniform vec2 u_resolution;

void main(void) {
    // Координаты с сохранением пропорций экрана
    vec2 uv = (tex_coord0 * u_resolution) / min(u_resolution.x, u_resolution.y);

    // Плавный медленный дрейф сетки
    vec2 drift = vec2(u_time * 0.03, u_time * 0.02);
    vec2 grid_uv = (uv + drift) * 6.0;

    // Основная крупная сетка
    vec2 g1 = abs(fract(grid_uv - 0.5) - 0.5);
    float line1 = 1.0 - smoothstep(0.0, 0.03, min(g1.x, g1.y));

    // Мелкая внутренняя подсетка
    vec2 sub_uv = grid_uv * 2.0;
    vec2 g2 = abs(fract(sub_uv - 0.5) - 0.5);
    float line2 = 1.0 - smoothstep(0.0, 0.045, min(g2.x, g2.y));

    // Мягкая диагональная волна-сканер
    float wave = sin((uv.x + uv.y) * 2.5 - u_time * 1.4) * 0.5 + 0.5;
    wave = pow(wave, 4.0);

    // Глубокий тёмный фон + изумрудно-бирюзовый неон
    vec3 bg_color = vec3(0.03, 0.05, 0.09);
    vec3 grid_color = vec3(0.08, 0.75, 0.55);

    float intensity = line1 * (0.14 + wave * 0.16) + line2 * 0.04;
    vec3 col = bg_color + grid_color * intensity;

    // Лёгкая виньетка по краям
    vec2 centered = tex_coord0 - 0.5;
    float vignette = 1.0 - dot(centered, centered) * 0.65;
    col *= clamp(vignette, 0.4, 1.0);

    gl_FragColor = vec4(col, 1.0);
}
