#ifdef GL_ES
precision highp float;
#endif

varying vec2 tex_coord0;
uniform float u_time;
uniform vec2 u_resolution;

void main(void) {
    // Глубокий тёмно-синий аркадный фон с мягким градиентом от центра
    vec2 centered = tex_coord0 - 0.5;
    float dist = length(centered);
    vec3 col = mix(vec3(0.05, 0.07, 0.14), vec3(0.02, 0.02, 0.05), dist * 1.4);

    // Тонкие горизонтальные сканлайны старого ЭЛТ-экрана
    float scanline = sin(tex_coord0.y * u_resolution.y * 1.5) * 0.5 + 0.5;
    col *= 0.90 + 0.10 * scanline;

    // Медленный вертикальный блик развёртки
    float sweep = smoothstep(0.92, 1.0, sin(tex_coord0.y * 3.14159 - u_time * 0.8));
    col += vec3(0.03, 0.06, 0.14) * sweep;

    // Лёгкая CRT-виньетка по углам
    float vignette = 1.0 - dot(centered, centered) * 0.85;
    col *= clamp(vignette, 0.35, 1.0);

    gl_FragColor = vec4(col, 1.0);
}
