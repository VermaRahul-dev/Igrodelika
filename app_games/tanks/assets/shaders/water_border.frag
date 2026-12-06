#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;

void main(void) {
    vec2 uv = tex_coord0 - 0.5;
    uv.x *= u_resolution.x / max(u_resolution.y, 1.0);

    // Две пересекающиеся волны для эффекта водной ряби (каустики)
    vec2 p = uv * 8.0;
    float t = u_time * 0.9;
    float w1 = sin(p.x * 1.4 + t + cos(p.y * 1.2 - t * 0.7));
    float w2 = cos(p.y * 1.6 - t * 0.8 + sin(p.x * 1.3 + t * 0.5));
    float ripples = smoothstep(0.4, 1.3, w1 + w2);

    // Контрастная палитра: глубокий сине-бирюзовый + светлые блики на гребнях волн
    vec3 deepWater = vec3(0.04, 0.14, 0.22);
    vec3 waveCrest = vec3(0.14, 0.36, 0.48);

    vec3 col = mix(deepWater, waveCrest, ripples);

    // Лёгкое затемнение у самых краёв монитора
    float vignette = 1.0 - length(tex_coord0 - 0.5) * 0.55;
    gl_FragColor = vec4(col * vignette, 1.0);
}
