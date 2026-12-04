#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;
uniform float u_ship_x;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main(void) {
    vec2 uv = tex_coord0 - 0.5;
    uv.x *= u_resolution.x / max(u_resolution.y, 1.0);

    // Глубокий космический фон с лёгким градиентом туманности
    vec3 col = vec3(0.02, 0.02, 0.06) + vec3(0.03, 0.01, 0.06) * (1.0 - length(uv));

    // 4 слоя звёзд с разной скоростью и горизонтальным параллаксом от движения корабля
    for (float i = 0.0; i < 4.0; i += 1.0) {
        float depth = (i + 1.0) / 4.0;
        float scale = mix(22.0, 7.0, depth);
        vec2 layer_uv = uv * scale + vec2(
            u_ship_x * (0.15 + depth * 0.65),
            u_time * (0.25 + depth * 0.85)
        );

        vec2 gv = fract(layer_uv) - 0.5;
        vec2 id = floor(layer_uv);

        float rnd = hash21(id + i * 31.0);
        if (rnd > 0.84) {
            vec2 offset = vec2(fract(rnd * 31.7) - 0.5, fract(rnd * 73.1) - 0.5) * 0.65;
            float d = length(gv - offset);

            // Мерцание звезды
            float twinkle = 0.75 + 0.25 * sin(u_time * 4.0 + rnd * 62.8);
            float star = smoothstep(0.09, 0.0, d) * (0.35 + 0.65 * depth) * twinkle;

            // Лёгкий оттенок звёзд (от голубого до тёплого белого)
            vec3 star_color = mix(vec3(0.65, 0.82, 1.0), vec3(1.0, 0.92, 0.78), fract(rnd * 19.3));
            col += star_color * star;
        }
    }

    gl_FragColor = vec4(col, 1.0);
}
